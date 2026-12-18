"""
PayFlow Payroll System - web application (Flask + SQLite).

Where things are:
    payroll_calc.py   all formulas (SSS, PhilHealth, Pag-IBIG, tax, overtime ...)
    init_db.py        creates payroll.db from database/schema.sql
    templates/        HTML pages          static/   CSS + JavaScript
This file only contains the web pages ("routes") and database helpers.
"""
import os, sys

if sys.version_info < (3, 9):
    print('\nPayFlow needs Python 3.9 or newer. You have %s.' % sys.version.split()[0])
    print('Download a newer version from https://www.python.org/downloads/\n')
    sys.exit(1)

import re, csv, io, sqlite3
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime
from functools import wraps

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)          # so payroll_calc.py / init_db.py are always found
DB_PATH = os.path.join(BASE_DIR, 'payroll.db')

# Use the bundled libraries in ./vendor when Flask isn't installed on this PC,
# so the project runs without `pip install` and without internet.
try:
    import flask  # noqa: F401
except ImportError:
    sys.path.insert(0, os.path.join(BASE_DIR, 'vendor'))

from flask import (Flask, render_template, request, redirect, url_for, session,
                   flash, make_response, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash

import payroll_calc as calc
import init_db

app = Flask(__name__)
app.secret_key = 'payflow-change-this-secret-key'

EMPLOYMENT_TYPES = ['Regular', 'Probationary', 'Contractual', 'Part-time']
CUTOFFS = [('Monthly', 'Whole month'), ('1st', '1st half (1st-15th)'), ('2nd', '2nd half (16th-end)')]
MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


# =====================================================================
# DATABASE HELPERS
# =====================================================================
@contextmanager
def db():
    """Open the database, save changes when done, always close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def setup_database():
    """Create payroll.db the first time. An old-version database is backed up, not lost."""
    if os.path.exists(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        cols = [r[1] for r in conn.execute('PRAGMA table_info(payroll)')]
        conn.close()
        if cols and 'period_month' not in cols:
            backup = DB_PATH.replace('.db', '_old_backup.db')
            os.replace(DB_PATH, backup)
            print('Old database found - saved as', os.path.basename(backup))
    init_db.create_database()          # safe to run every start


setup_database()


# =====================================================================
# TEMPLATE HELPERS
# =====================================================================
@app.template_filter('peso')
def peso(value):
    return '₱{:,.2f}'.format(value or 0)


@app.context_processor
def inject_globals():
    name = 'PayFlow'
    if session.get('user_id'):
        with db() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key='company_name'").fetchone()
            name = row['value'] if row else name
    return {'company': name, 'now_month': datetime.now().strftime('%Y-%m')}


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def valid_month(value, default=None):
    return value if value and MONTH_RE.match(value) else (default or datetime.now().strftime('%Y-%m'))


def csv_response(filename, header, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    resp = make_response('\ufeff' + out.getvalue())          # BOM so Excel shows ₱ and ñ correctly
    resp.headers['Content-Type'] = 'text/csv; charset=utf-8'
    resp.headers['Content-Disposition'] = 'attachment; filename=' + filename
    return resp


# =====================================================================
# LOGIN / LOGOUT
# =====================================================================
@app.route('/')
def index():
    return redirect(url_for('dashboard' if session.get('user_id') else 'login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        with db() as conn:
            user = conn.execute('SELECT * FROM users WHERE username=?',
                                (request.form.get('username', '').strip(),)).fetchone()
        if user and check_password_hash(user['password_hash'], request.form.get('password', '')):
            session['user_id'], session['username'] = user['id'], user['username']
            return redirect(url_for('dashboard'))
        flash('Wrong username or password.', 'error')
    return render_template('login.html', title='Sign in')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# =====================================================================
# DASHBOARD
# =====================================================================
@app.route('/dashboard')
@login_required
def dashboard():
    month = valid_month(request.args.get('month'))
    with db() as conn:
        employee_count = conn.execute("SELECT COUNT(*) FROM employees WHERE status='Active'").fetchone()[0]
        m = conn.execute('''
            SELECT COUNT(*) AS slips,
                   COALESCE(SUM(gross_pay), 0)         AS gross,
                   COALESCE(SUM(total_deductions), 0)  AS deductions,
                   COALESCE(SUM(net_pay), 0)           AS net,
                   COALESCE(SUM(basic_pay - absence_deduction - late_deduction), 0)        AS basic,
                   COALESCE(SUM(overtime_pay + restday_pay + holiday_pay + nd_pay), 0)     AS overtime,
                   COALESCE(SUM(allowances + bonus + nontaxable_benefits), 0)              AS other,
                   COALESCE(SUM(sss_ee), 0)            AS sss,
                   COALESCE(SUM(philhealth_ee), 0)     AS philhealth,
                   COALESCE(SUM(pagibig_ee), 0)        AS pagibig,
                   COALESCE(SUM(withholding_tax), 0)   AS tax,
                   COALESCE(SUM(sss_loan + pagibig_loan + cash_advance + other_deductions), 0) AS loans,
                   COALESCE(SUM(sss_er + sss_ec + philhealth_er + pagibig_er), 0)          AS employer
            FROM payroll WHERE period_month=?''', (month,)).fetchone()
        latest = conn.execute('''
            SELECT p.*, e.full_name, e.employee_no, e.department
            FROM payroll p JOIN employees e ON e.id = p.employee_id
            ORDER BY p.id DESC LIMIT 6''').fetchall()

    gross_parts = [m['basic'], m['overtime'], m['other']]
    total = sum(gross_parts) or 1
    pct = [round(x / total * 100) for x in gross_parts]
    pct[0] += 100 - sum(pct) if m['gross'] else 0                 # make the donut add up to 100
    ded_parts = [('SSS', m['sss']), ('PhilHealth', m['philhealth']), ('Pag-IBIG', m['pagibig']),
                 ('Withholding tax', m['tax']), ('Loans & others', m['loans'])]
    ded_max = max([v for _, v in ded_parts] + [1])
    return render_template('dashboard.html', title='Dashboard', month=month, m=m,
                           employee_count=employee_count, latest=latest, pct=pct,
                           ded_parts=ded_parts, ded_max=ded_max)


# =====================================================================
# EMPLOYEES
# =====================================================================
def read_employee_form(form):
    """Collect + validate the employee form. Returns (values dict, error text or None)."""
    v = {k: form.get(k, '').strip() for k in
         ('employee_no', 'full_name', 'department', 'position', 'email', 'phone', 'date_hired',
          'tin', 'sss_no', 'philhealth_no', 'pagibig_no')}
    v['monthly_salary'] = calc.num(form.get('monthly_salary'))
    v['monthly_allowance'] = calc.num(form.get('monthly_allowance'))
    v['employment_type'] = form.get('employment_type') if form.get('employment_type') in EMPLOYMENT_TYPES else 'Regular'
    v['pay_frequency'] = 'Semi-monthly' if form.get('pay_frequency') == 'Semi-monthly' else 'Monthly'
    v['status'] = 'Inactive' if form.get('status') == 'Inactive' else 'Active'
    error = None
    if not v['employee_no'] or not v['full_name']:
        error = 'Employee number and full name are required.'
    elif v['monthly_salary'] <= 0:
        error = 'Monthly salary must be more than 0.'
    return v, error


EMP_COLUMNS = ['employee_no', 'full_name', 'department', 'position', 'employment_type', 'email', 'phone',
               'date_hired', 'monthly_salary', 'monthly_allowance', 'pay_frequency', 'tin', 'sss_no',
               'philhealth_no', 'pagibig_no', 'status']


@app.route('/employees')
@login_required
def employees():
    q = request.args.get('q', '').strip()
    status = request.args.get('status', '')
    sql, args = 'SELECT * FROM employees WHERE 1=1', []
    if q:
        sql += ' AND (full_name LIKE ? OR employee_no LIKE ? OR department LIKE ? OR position LIKE ?)'
        args += ['%' + q + '%'] * 4
    if status in ('Active', 'Inactive'):
        sql += ' AND status=?'
        args.append(status)
    with db() as conn:
        rows = conn.execute(sql + ' ORDER BY full_name', args).fetchall()
    return render_template('employees.html', title='Employees', employees=rows, q=q, status=status)


@app.route('/employees/add', methods=['GET', 'POST'])
@login_required
def employee_add():
    values = None
    if request.method == 'POST':
        values, error = read_employee_form(request.form)
        if not error:
            try:
                with db() as conn:
                    conn.execute('INSERT INTO employees (%s) VALUES (%s)' % (
                        ', '.join(EMP_COLUMNS), ', '.join('?' * len(EMP_COLUMNS))),
                        [values[c] for c in EMP_COLUMNS])
                flash('Employee added successfully.', 'success')
                return redirect(url_for('employees'))
            except sqlite3.IntegrityError:
                error = 'That employee number already exists.'
        flash(error, 'error')
    return render_template('employee_form.html', title='Add employee', employee=values,
                           types=EMPLOYMENT_TYPES)


@app.route('/employees/<int:emp_id>/edit', methods=['GET', 'POST'])
@login_required
def employee_edit(emp_id):
    with db() as conn:
        emp = conn.execute('SELECT * FROM employees WHERE id=?', (emp_id,)).fetchone()
    if not emp:
        flash('Employee not found.', 'error')
        return redirect(url_for('employees'))
    values = emp
    if request.method == 'POST':
        values, error = read_employee_form(request.form)
        if not error:
            try:
                with db() as conn:
                    conn.execute('UPDATE employees SET %s WHERE id=?' % ', '.join(c + '=?' for c in EMP_COLUMNS),
                                 [values[c] for c in EMP_COLUMNS] + [emp_id])
                flash('Employee updated.', 'success')
                return redirect(url_for('employee_view', emp_id=emp_id))
            except sqlite3.IntegrityError:
                error = 'That employee number already exists.'
        flash(error, 'error')
    return render_template('employee_form.html', title='Edit employee', employee=values,
                           types=EMPLOYMENT_TYPES, emp_id=emp_id)


@app.route('/employees/<int:emp_id>')
@login_required
def employee_view(emp_id):
    with db() as conn:
        emp = conn.execute('SELECT * FROM employees WHERE id=?', (emp_id,)).fetchone()
        if not emp:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        history = conn.execute('SELECT * FROM payroll WHERE employee_id=? ORDER BY period_start DESC',
                               (emp_id,)).fetchall()
        cfg, brackets = calc.load_config(conn)
    benefits = calc.monthly_benefits(emp['monthly_salary'], cfg, brackets)
    return render_template('employee_view.html', title=emp['full_name'], emp=emp,
                           history=history, b=benefits)


@app.route('/employees/<int:emp_id>/delete', methods=['POST'])
@login_required
def employee_delete(emp_id):
    try:
        with db() as conn:
            conn.execute('DELETE FROM employees WHERE id=?', (emp_id,))
        flash('Employee deleted.', 'success')
    except sqlite3.IntegrityError:
        flash('This employee has payroll records and cannot be deleted. Set the status to Inactive instead.', 'error')
    return redirect(url_for('employees'))


# =====================================================================
# PAYROLL
# =====================================================================
def read_payroll_form(form):
    """Pull the typed numbers out of the payroll form."""
    return {k: calc.num(form.get(k)) for k in calc.INPUT_FIELDS}


def build_payslip(conn, form):
    """Compute a payslip from form data. Returns (record, employee, error)."""
    emp = conn.execute('SELECT * FROM employees WHERE id=?', (form.get('employee_id', type=int),)).fetchone()
    month = valid_month(form.get('period_month'))
    cutoff = form.get('cutoff') if form.get('cutoff') in ('Monthly', '1st', '2nd') else 'Monthly'
    if not emp:
        return None, None, 'Please select an employee.'
    if emp['pay_frequency'] == 'Monthly' and cutoff != 'Monthly':
        return None, emp, '%s is paid monthly - choose "Whole month".' % emp['full_name']
    if emp['pay_frequency'] == 'Semi-monthly' and cutoff == 'Monthly':
        return None, emp, '%s is paid semi-monthly - choose the 1st or 2nd half.' % emp['full_name']
    cfg, brackets = calc.load_config(conn)
    rec = calc.compute_payroll(emp, month, cutoff, read_payroll_form(form), cfg, brackets)
    if rec['net_pay'] < 0:
        return rec, emp, 'Deductions are more than the gross pay (net pay would be %s).' % peso(rec['net_pay'])
    return rec, emp, None


@app.route('/payroll')
@login_required
def payroll_list():
    month = request.args.get('month', '')
    q = request.args.get('q', '').strip()
    sql = '''SELECT p.*, e.full_name, e.employee_no, e.department
             FROM payroll p JOIN employees e ON e.id = p.employee_id WHERE 1=1'''
    args = []
    if MONTH_RE.match(month):
        sql += ' AND p.period_month=?'
        args.append(month)
    if q:
        sql += ' AND (e.full_name LIKE ? OR e.employee_no LIKE ?)'
        args += ['%' + q + '%'] * 2
    with db() as conn:
        rows = conn.execute(sql + ' ORDER BY p.period_start DESC, e.full_name', args).fetchall()
    totals = {k: sum(r[k] for r in rows) for k in ('gross_pay', 'total_deductions', 'net_pay')}
    return render_template('payroll.html', title='Payroll records', payroll=rows, month=month, q=q, totals=totals)


@app.route('/payroll/create', methods=['GET', 'POST'])
@login_required
def payroll_create():
    with db() as conn:
        emps = conn.execute("SELECT * FROM employees WHERE status='Active' ORDER BY full_name").fetchall()
        if request.method == 'POST':
            rec, emp, error = build_payslip(conn, request.form)
            if not error:
                try:
                    calc.insert_payroll(conn, rec)
                    flash('Payslip saved for %s (%s).' % (emp['full_name'], rec['pay_period']), 'success')
                    return redirect(url_for('payroll_list', month=rec['period_month']))
                except sqlite3.IntegrityError:
                    error = 'A payslip for %s in this period already exists.' % emp['full_name']
            flash(error, 'error')
    return render_template('payroll_form.html', title='Process payroll', employees=emps, cutoffs=CUTOFFS,
                           form=request.form if request.method == 'POST' else request.args, pay=None)


@app.route('/payroll/<int:pay_id>/edit', methods=['GET', 'POST'])
@login_required
def payroll_edit(pay_id):
    with db() as conn:
        pay = conn.execute('SELECT * FROM payroll WHERE id=?', (pay_id,)).fetchone()
        if not pay:
            flash('Payslip not found.', 'error')
            return redirect(url_for('payroll_list'))
        emps = conn.execute('SELECT * FROM employees WHERE id=?', (pay['employee_id'],)).fetchall()
        if request.method == 'POST':
            data = request.form.copy()
            data['employee_id'] = str(pay['employee_id'])
            data['period_month'], data['cutoff'] = pay['period_month'], pay['cutoff']   # period can't change
            rec, emp, error = build_payslip(conn, data)
            if not error:
                calc.update_payroll(conn, pay_id, rec)
                flash('Payslip updated and recalculated.', 'success')
                return redirect(url_for('payslip', pay_id=pay_id))
            flash(error, 'error')
        form = request.form if request.method == 'POST' else dict(pay)
    return render_template('payroll_form.html', title='Edit payslip', employees=emps, cutoffs=CUTOFFS,
                           form=form, pay=pay)


@app.route('/payroll/<int:pay_id>')
@login_required
def payslip(pay_id):
    with db() as conn:
        row = conn.execute('''SELECT p.*, e.full_name, e.employee_no, e.department, e.position, e.date_hired,
                                     e.tin, e.sss_no, e.philhealth_no, e.pagibig_no, e.employment_type
                              FROM payroll p JOIN employees e ON e.id = p.employee_id
                              WHERE p.id=?''', (pay_id,)).fetchone()
    if not row:
        flash('Payslip not found.', 'error')
        return redirect(url_for('payroll_list'))
    return render_template('payslip.html', title='Payslip', row=row)


@app.route('/payroll/<int:pay_id>/delete', methods=['POST'])
@login_required
def payroll_delete(pay_id):
    with db() as conn:
        conn.execute('DELETE FROM payroll WHERE id=?', (pay_id,))
    flash('Payslip deleted.', 'success')
    return redirect(url_for('payroll_list'))


@app.route('/payroll/generate', methods=['GET', 'POST'])
@login_required
def payroll_generate():
    """Create payslips for ALL active employees of one pay group in one click."""
    if request.method == 'POST':
        month = valid_month(request.form.get('period_month'))
        cutoff = request.form.get('cutoff') if request.form.get('cutoff') in ('Monthly', '1st', '2nd') else 'Monthly'
        frequency = 'Monthly' if cutoff == 'Monthly' else 'Semi-monthly'
        per_month = 1 if cutoff == 'Monthly' else 2
        created = skipped = 0
        with db() as conn:
            cfg, brackets = calc.load_config(conn)
            emps = conn.execute("SELECT * FROM employees WHERE status='Active' AND pay_frequency=?",
                                (frequency,)).fetchall()
            for emp in emps:
                data = {'allowances': emp['monthly_allowance'] / per_month}
                rec = calc.compute_payroll(emp, month, cutoff, data, cfg, brackets)
                try:
                    calc.insert_payroll(conn, rec)
                    created += 1
                except sqlite3.IntegrityError:
                    skipped += 1
        if not emps:
            flash('No active %s-paid employees found.' % frequency.lower(), 'error')
        else:
            flash('Created %d payslip(s). %d already existed and were skipped. '
                  'Open a payslip and press Edit to add overtime, absences or loans.' % (created, skipped), 'success')
        return redirect(url_for('payroll_list', month=month))
    return render_template('payroll_generate.html', title='Generate payroll', cutoffs=CUTOFFS)


@app.route('/api/payroll/preview', methods=['POST'])
@login_required
def payroll_preview():
    """Used by the payroll form: returns the live computation as JSON."""
    with db() as conn:
        rec, emp, error = build_payslip(conn, request.form)
    if rec is None:
        return jsonify(ok=False, error=error)
    rec['ok'] = error is None
    rec['error'] = error
    rec['period_label'] = rec['pay_period']
    return jsonify(rec)


@app.route('/payroll/export')
@login_required
def payroll_export():
    with db() as conn:
        rows = conn.execute('''SELECT e.employee_no, e.full_name, p.* FROM payroll p
                               JOIN employees e ON e.id = p.employee_id
                               ORDER BY p.period_start, e.full_name''').fetchall()
    header = ['employee_no', 'full_name'] + calc.PAYROLL_COLUMNS[1:]
    return csv_response('payroll_all_%s.csv' % datetime.now().strftime('%Y%m%d'), header,
                        [[r[h] for h in header] for r in rows])


# =====================================================================
# BENEFITS CALCULATOR
# =====================================================================
@app.route('/benefits')
@login_required
def benefits():
    salary = calc.num(request.args.get('salary'))
    result = None
    if salary > 0:
        with db() as conn:
            cfg, brackets = calc.load_config(conn)
        result = calc.monthly_benefits(salary, cfg, brackets)
    return render_template('benefits.html', title='Benefits calculator', salary=salary, b=result)


# =====================================================================
# REPORTS
# =====================================================================
@app.route('/reports/register')
@login_required
def report_register():
    month = valid_month(request.args.get('month'))
    with db() as conn:
        rows = conn.execute('''SELECT p.*, e.full_name, e.employee_no, e.department
                               FROM payroll p JOIN employees e ON e.id = p.employee_id
                               WHERE p.period_month=? ORDER BY p.period_start, e.full_name''', (month,)).fetchall()
    keys = ['basic_pay', 'overtime_pay', 'allowances', 'gross_pay', 'sss_ee', 'philhealth_ee', 'pagibig_ee',
            'withholding_tax', 'total_deductions', 'net_pay']
    totals = {k: sum(r[k] for r in rows) for k in keys}
    if request.args.get('csv'):
        header = ['Employee No', 'Name', 'Department', 'Period', 'Basic pay', 'Absences+Late', 'Overtime & premiums',
                  'Allowances/Bonus', 'Gross pay', 'SSS', 'PhilHealth', 'Pag-IBIG', 'Tax', 'Loans/Other',
                  'Total deductions', 'Net pay']
        return csv_response('payroll_register_%s.csv' % month, header, [[
            r['employee_no'], r['full_name'], r['department'], r['pay_period'], r['basic_pay'],
            r['absence_deduction'] + r['late_deduction'],
            r['overtime_pay'] + r['restday_pay'] + r['holiday_pay'] + r['nd_pay'],
            r['allowances'] + r['bonus'] + r['nontaxable_benefits'], r['gross_pay'], r['sss_ee'],
            r['philhealth_ee'], r['pagibig_ee'], r['withholding_tax'],
            r['sss_loan'] + r['pagibig_loan'] + r['cash_advance'] + r['other_deductions'],
            r['total_deductions'], r['net_pay']] for r in rows])
    return render_template('report_register.html', title='Payroll register', month=month, rows=rows, totals=totals)


@app.route('/reports/remittance')
@login_required
def report_remittance():
    month = valid_month(request.args.get('month'))
    with db() as conn:
        rows = conn.execute('''
            SELECT e.employee_no, e.full_name, e.tin, e.sss_no, e.philhealth_no, e.pagibig_no,
                   SUM(p.sss_ee) AS sss_ee, SUM(p.sss_er) AS sss_er, SUM(p.sss_ec) AS sss_ec,
                   SUM(p.philhealth_ee) AS ph_ee, SUM(p.philhealth_er) AS ph_er,
                   SUM(p.pagibig_ee) AS pi_ee, SUM(p.pagibig_er) AS pi_er, SUM(p.withholding_tax) AS tax
            FROM payroll p JOIN employees e ON e.id = p.employee_id
            WHERE p.period_month=? GROUP BY e.id ORDER BY e.full_name''', (month,)).fetchall()
    keys = ['sss_ee', 'sss_er', 'sss_ec', 'ph_ee', 'ph_er', 'pi_ee', 'pi_er', 'tax']
    t = {k: sum(r[k] for r in rows) for k in keys}
    summary = [('SSS', t['sss_ee'] + t['sss_er'] + t['sss_ec'], 'Employee + employer + EC'),
               ('PhilHealth', t['ph_ee'] + t['ph_er'], 'Employee + employer'),
               ('Pag-IBIG', t['pi_ee'] + t['pi_er'], 'Employee + employer'),
               ('BIR withholding tax', t['tax'], 'Withheld from employees')]
    if request.args.get('csv'):
        header = ['Employee No', 'Name', 'TIN', 'SSS No', 'PhilHealth No', 'Pag-IBIG No', 'SSS EE', 'SSS ER', 'SSS EC',
                  'PhilHealth EE', 'PhilHealth ER', 'Pag-IBIG EE', 'Pag-IBIG ER', 'Withholding tax']
        return csv_response('remittance_%s.csv' % month, header, [[
            r['employee_no'], r['full_name'], r['tin'], r['sss_no'], r['philhealth_no'], r['pagibig_no'],
            r['sss_ee'], r['sss_er'], r['sss_ec'], r['ph_ee'], r['ph_er'], r['pi_ee'], r['pi_er'], r['tax']]
            for r in rows])
    return render_template('report_remittance.html', title='Government remittances', month=month,
                           rows=rows, t=t, summary=summary)


@app.route('/reports/13th-month')
@login_required
def report_13th():
    year = request.args.get('year', datetime.now().strftime('%Y'))
    year = year if re.match(r'^\d{4}$', year) else datetime.now().strftime('%Y')
    with db() as conn:
        found = conn.execute('''
            SELECT e.employee_no, e.full_name, e.department,
                   SUM(p.basic_pay - p.absence_deduction - p.late_deduction) AS total_basic,
                   COUNT(DISTINCT p.period_month) AS months
            FROM payroll p JOIN employees e ON e.id = p.employee_id
            WHERE substr(p.period_month, 1, 4)=? GROUP BY e.id ORDER BY e.full_name''', (year,)).fetchall()
    rows = []
    for r in found:
        amount = calc.thirteenth_month(r['total_basic'])
        rows.append({**dict(r), 'amount': amount, 'exempt': min(amount, 90000.0),
                     'taxable': max(0.0, amount - 90000.0)})
    if request.args.get('csv'):
        return csv_response('13th_month_%s.csv' % year,
                            ['Employee No', 'Name', 'Department', 'Months with payroll', 'Basic salary earned',
                             '13th month pay'],
                            [[r['employee_no'], r['full_name'], r['department'], r['months'],
                              round(r['total_basic'], 2), r['amount']] for r in rows])
    return render_template('report_13th.html', title='13th month pay', year=year, rows=rows,
                           total=sum(r['amount'] for r in rows))


# =====================================================================
# SETTINGS
# =====================================================================
@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    with db() as conn:
        if request.method == 'POST':
            known = {r['key'] for r in conn.execute('SELECT key FROM settings')}
            bad = []
            for key in known:
                value = request.form.get(key)
                if value is None:
                    continue
                value = value.strip()
                if key == 'company_name':
                    value = value or 'PayFlow Company'
                elif key == 'contrib_schedule':
                    value = value if value in ('split', 'second') else 'split'
                else:
                    try:
                        if float(value) < 0:
                            raise ValueError
                    except ValueError:
                        bad.append(key)
                        continue
                conn.execute('UPDATE settings SET value=? WHERE key=?', (value, key))
            flash('Some values were not numbers and were not saved.' if bad else 'Settings saved.',
                  'error' if bad else 'success')
            return redirect(url_for('settings'))
        groups = OrderedDict()
        for r in conn.execute('SELECT * FROM settings ORDER BY grp, sort'):
            groups.setdefault(r['grp'], []).append(r)
        brackets = conn.execute('SELECT * FROM tax_brackets ORDER BY frequency DESC, lower').fetchall()
    return render_template('settings.html', title='Settings', groups=groups, brackets=brackets)


# =====================================================================
# USER ACCOUNTS  (add user, change username, change password, delete user)
# =====================================================================
USERNAME_RE = re.compile(r'^[A-Za-z0-9._-]{3,30}$')


def username_error(conn, username, ignore_id=None):
    """Return a message if the username is not allowed, otherwise None."""
    if not USERNAME_RE.match(username):
        return 'Username must be 3-30 characters: letters, numbers, dot, dash or underscore (no spaces).'
    taken = conn.execute('SELECT id FROM users WHERE lower(username)=lower(?)', (username,)).fetchone()
    if taken and taken['id'] != ignore_id:
        return 'That username is already taken.'
    return None


@app.route('/users')
@login_required
def users():
    with db() as conn:
        rows = conn.execute('SELECT id, username, role FROM users ORDER BY username').fetchall()
    return render_template('users.html', title='User accounts', users=rows)


@app.route('/users/add', methods=['POST'])
@login_required
def user_add():
    username = request.form.get('username', '').strip()
    password, confirm = request.form.get('password', ''), request.form.get('confirm_password', '')
    with db() as conn:
        error = username_error(conn, username)
        if not error and len(password) < 6:
            error = 'Password must be at least 6 characters.'
        elif not error and password != confirm:
            error = 'Passwords do not match.'
        if error:
            flash(error, 'error')
        else:
            conn.execute('INSERT INTO users (username, password_hash, role) VALUES (?,?,?)',
                         (username, generate_password_hash(password), 'admin'))
            flash('User "%s" added. They can now sign in.' % username, 'success')
    return redirect(url_for('users'))


@app.route('/users/username', methods=['POST'])
@login_required
def change_username():
    new_name = request.form.get('new_username', '').strip()
    with db() as conn:
        me = conn.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
        error = None
        if not check_password_hash(me['password_hash'], request.form.get('current_password', '')):
            error = 'Current password is wrong.'
        else:
            error = username_error(conn, new_name, ignore_id=me['id'])
        if error:
            flash(error, 'error')
        else:
            conn.execute('UPDATE users SET username=? WHERE id=?', (new_name, me['id']))
            session['username'] = new_name
            flash('Username changed to "%s". Use it the next time you sign in.' % new_name, 'success')
    return redirect(url_for('users'))


@app.route('/users/password', methods=['POST'])
@login_required
def change_password():
    with db() as conn:
        user = conn.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
        new, confirm = request.form.get('new_password', ''), request.form.get('confirm_password', '')
        if not check_password_hash(user['password_hash'], request.form.get('current_password', '')):
            flash('Current password is wrong.', 'error')
        elif len(new) < 6:
            flash('New password must be at least 6 characters.', 'error')
        elif new != confirm:
            flash('New passwords do not match.', 'error')
        else:
            conn.execute('UPDATE users SET password_hash=? WHERE id=?', (generate_password_hash(new), user['id']))
            flash('Password changed.', 'success')
    return redirect(url_for('users'))


@app.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def user_delete(user_id):
    if user_id == session['user_id']:
        flash('You cannot delete the account you are signed in with.', 'error')
    else:
        with db() as conn:
            conn.execute('DELETE FROM users WHERE id=?', (user_id,))
        flash('User deleted.', 'success')
    return redirect(url_for('users'))


# =====================================================================
# START THE SERVER
# =====================================================================
def find_free_port(start=5000):
    """Return the first port from `start` that nothing else is using."""
    import socket
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(('127.0.0.1', port)) != 0:       # nothing listening -> free
                return port
    return start


if __name__ == '__main__':
    import threading, webbrowser
    port = find_free_port()
    url = 'http://127.0.0.1:%d' % port
    print('=' * 56)
    print('  PayFlow is starting...')
    print('  Open this address in your browser:  ' + url)
    print('  Login:  admin / admin123')
    print('  Keep this window open. Press Ctrl+C to stop.')
    print('=' * 56)
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()   # open browser once server is ready
    app.run(host='127.0.0.1', port=port, debug=False)
