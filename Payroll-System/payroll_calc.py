"""
PayFlow - payroll & benefits computation.

Everything about HOW MUCH to pay or deduct lives in this one file
(no web code here), so every formula is easy to find, explain and test.

    benefits for one salary ........ sss(), philhealth(), pagibig(), withholding_tax()
    one payslip .................... compute_payroll()
    period dates / label ........... period_info()
    13th month pay ................. thirteenth_month()
    reading rates from the database  load_config()
"""
import calendar
import math
from datetime import datetime

# Every column of the `payroll` table that compute_payroll() fills in.
PAYROLL_COLUMNS = [
    'employee_id', 'period_month', 'cutoff', 'period_start', 'period_end', 'pay_period',
    'monthly_salary', 'daily_rate', 'hourly_rate',
    'absent_days', 'late_minutes', 'ot_hours', 'restday_hours', 'holiday_hours', 'nd_hours',
    'basic_pay', 'absence_deduction', 'late_deduction', 'overtime_pay', 'restday_pay',
    'holiday_pay', 'nd_pay', 'allowances', 'bonus', 'nontaxable_benefits', 'gross_pay',
    'sss_ee', 'philhealth_ee', 'pagibig_ee', 'taxable_income', 'withholding_tax',
    'sss_loan', 'pagibig_loan', 'cash_advance', 'other_deductions', 'total_deductions',
    'net_pay', 'sss_er', 'sss_ec', 'philhealth_er', 'pagibig_er', 'created_at',
]

# Inputs the user can type on the payroll form (all numbers, default 0)
INPUT_FIELDS = [
    'absent_days', 'late_minutes', 'ot_hours', 'restday_hours', 'holiday_hours', 'nd_hours',
    'allowances', 'bonus', 'nontaxable_benefits',
    'sss_loan', 'pagibig_loan', 'cash_advance', 'other_deductions',
]


def money2(x):
    """Round to centavos (half up), avoiding float surprises like 2.675 -> 2.67."""
    return math.floor(x * 100 + 0.5 + 1e-9) / 100


def num(value, default=0.0):
    """Turn form text into a non-negative number; bad input becomes `default`."""
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------
# Reading the rates saved in the database (Settings page)
# ------------------------------------------------------------------
def load_config(conn):
    """Return (cfg, brackets). cfg = {setting: number or text}, brackets = {frequency: [rows]}."""
    cfg = {}
    for row in conn.execute('SELECT key, value FROM settings'):
        try:
            cfg[row['key']] = float(row['value'])
        except ValueError:
            cfg[row['key']] = row['value']
    brackets = {'Monthly': [], 'Semi-monthly': []}
    for row in conn.execute('SELECT frequency, lower, base_tax, rate FROM tax_brackets ORDER BY lower'):
        brackets[row['frequency']].append((row['lower'], row['base_tax'], row['rate']))
    return cfg, brackets


# ------------------------------------------------------------------
# GOVERNMENT BENEFITS  (all figures are MONTHLY amounts)
# ------------------------------------------------------------------
def sss(monthly_pay, cfg):
    """
    SSS = 15% of the Monthly Salary Credit (MSC): employee 5%, employer 10%,
    plus a small employer-only EC premium (P10, or P30 if MSC >= P15,000).
    MSC = salary rounded to the nearest P500, but never below P5,000 or above P35,000.
    """
    msc = math.floor(monthly_pay / 500 + 0.5) * 500
    msc = min(max(msc, cfg['sss_msc_min']), cfg['sss_msc_max'])
    if monthly_pay <= 0:
        return {'msc': 0, 'ee': 0.0, 'er': 0.0, 'ec': 0.0}
    ec = cfg['sss_ec_high'] if msc >= cfg['sss_ec_limit'] else cfg['sss_ec_low']
    return {'msc': msc,
            'ee': money2(msc * cfg['sss_rate_ee'] / 100),
            'er': money2(msc * cfg['sss_rate_er'] / 100),
            'ec': ec}


def philhealth(monthly_basic, cfg):
    """
    PhilHealth = 5% of monthly basic salary, shared 50/50 by employee and employer.
    Salary used is at least P10,000 and at most P100,000.
    """
    if monthly_basic <= 0:
        return {'base': 0, 'total': 0.0, 'ee': 0.0, 'er': 0.0}
    base = min(max(monthly_basic, cfg['philhealth_floor']), cfg['philhealth_ceiling'])
    total = money2(base * cfg['philhealth_rate'] / 100)
    return {'base': base, 'total': total, 'ee': money2(total / 2), 'er': money2(total / 2)}


def pagibig(monthly_pay, cfg):
    """
    Pag-IBIG (HDMF) = 2% employee + 2% employer of the fund salary.
    Fund salary is capped at P10,000, so the most anyone pays is P200 per side.
    Employee rate is 1% only if salary is P1,500 or below.
    """
    if monthly_pay <= 0:
        return {'base': 0, 'ee': 0.0, 'er': 0.0}
    base = min(monthly_pay, cfg['pagibig_max_fund'])
    ee_rate = cfg['pagibig_rate_ee_low'] if monthly_pay <= cfg['pagibig_low_limit'] else cfg['pagibig_rate_ee']
    return {'base': base,
            'ee': money2(base * ee_rate / 100),
            'er': money2(base * cfg['pagibig_rate_er'] / 100)}


def withholding_tax(taxable_income, frequency, brackets):
    """
    BIR withholding tax on compensation (TRAIN law table).
    tax = base tax of the bracket + rate x (taxable income - bracket start)
    """
    rows = brackets.get(frequency) or brackets['Monthly']
    bracket = rows[0]
    for row in rows:                      # rows are sorted by `lower`
        if taxable_income >= row[0]:
            bracket = row
    lower, base_tax, rate = bracket
    return money2(base_tax + (taxable_income - lower) * rate / 100)


def monthly_benefits(monthly_salary, cfg, brackets):
    """Summary used by the Benefits Calculator and the employee profile."""
    s, p, h = sss(monthly_salary, cfg), philhealth(monthly_salary, cfg), pagibig(monthly_salary, cfg)
    taxable = max(0.0, monthly_salary - s['ee'] - p['ee'] - h['ee'])
    tax = withholding_tax(taxable, 'Monthly', brackets)
    total_ee = money2(s['ee'] + p['ee'] + h['ee'] + tax)
    total_er = money2(s['er'] + s['ec'] + p['er'] + h['er'])
    return {'salary': monthly_salary, 'sss': s, 'philhealth': p, 'pagibig': h,
            'taxable': taxable, 'tax': tax,
            'total_ee': total_ee, 'take_home': money2(monthly_salary - total_ee),
            'total_er': total_er, 'cost_to_company': money2(monthly_salary + total_er),
            'thirteenth': money2(monthly_salary)}


# ------------------------------------------------------------------
# PAY PERIOD
# ------------------------------------------------------------------
def period_info(period_month, cutoff):
    """('2026-12', '1st') -> ('2026-12-01', '2026-12-15', 'Dec 1-15, 2026')"""
    year, month = int(period_month[:4]), int(period_month[5:7])
    last = calendar.monthrange(year, month)[1]
    first_day, last_day = {'1st': (1, 15), '2nd': (16, last)}.get(cutoff, (1, last))
    name = datetime(year, month, 1).strftime('%b')
    if cutoff == 'Monthly':
        label = datetime(year, month, 1).strftime('%B %Y')
    else:
        label = '%s %d-%d, %d' % (name, first_day, last_day, year)
    return ('%04d-%02d-%02d' % (year, month, first_day),
            '%04d-%02d-%02d' % (year, month, last_day), label)


# ------------------------------------------------------------------
# ONE PAYSLIP
# ------------------------------------------------------------------
def compute_payroll(emp, period_month, cutoff, inputs, cfg, brackets):
    """
    Compute a full payslip. `emp` is an employee row, `inputs` is a dict of the
    INPUT_FIELDS. Returns a dict with every column in PAYROLL_COLUMNS.

    EARNINGS
      basic pay        = monthly salary (Monthly)  or  half of it (each semi-monthly cutoff)
      - absences       = absent days x daily rate
      - lates          = late minutes x (hourly rate / 60)
      + overtime       = hours x hourly rate x 1.25
      + rest day work  = hours x hourly rate x 1.30
      + regular holiday work (additional) = hours x hourly rate x 1.00
      + night diff     = hours x hourly rate x 0.10
      + allowances + bonus + non-taxable benefits
      = GROSS PAY
    DEDUCTIONS
      SSS + PhilHealth + Pag-IBIG (employee share)
      + withholding tax on (taxable gross - those contributions)
      + loans, cash advance, other
      = TOTAL DEDUCTIONS      NET PAY = gross - total deductions
    """
    v = {k: num(inputs.get(k)) for k in INPUT_FIELDS}
    monthly = float(emp['monthly_salary'])
    per_month = 1 if cutoff == 'Monthly' else 2            # pay runs per month

    daily = monthly * 12 / cfg['work_days_per_year']
    hourly = daily / cfg['hours_per_day']

    # ---- earnings ----
    basic = monthly / per_month
    absence = v['absent_days'] * daily
    late = v['late_minutes'] * hourly / 60
    ot = v['ot_hours'] * hourly * cfg['ot_rate']
    restday = v['restday_hours'] * hourly * cfg['restday_rate']
    holiday = v['holiday_hours'] * hourly * cfg['holiday_rate']
    nd = v['nd_hours'] * hourly * cfg['nd_rate']
    gross = (basic - absence - late + ot + restday + holiday + nd
             + v['allowances'] + v['bonus'] + v['nontaxable_benefits'])
    gross = max(0.0, gross)

    # ---- government contributions (based on the monthly salary) ----
    s, p, h = sss(monthly, cfg), philhealth(monthly, cfg), pagibig(monthly, cfg)
    if per_month == 1 or cfg['contrib_schedule'] == 'split':
        share = 1 / per_month                               # half each cutoff (or all if monthly)
    else:
        share = 1.0 if cutoff == '2nd' else 0.0             # everything on the 2nd cutoff
    sss_ee, ph_ee, pi_ee = (money2(s['ee'] * share), money2(p['ee'] * share), money2(h['ee'] * share))
    sss_er, sss_ec = money2(s['er'] * share), money2(s['ec'] * share)
    ph_er, pi_er = money2(p['er'] * share), money2(h['er'] * share)

    # ---- withholding tax ----
    taxable = max(0.0, gross - v['nontaxable_benefits'] - sss_ee - ph_ee - pi_ee)
    tax = withholding_tax(taxable, 'Monthly' if per_month == 1 else 'Semi-monthly', brackets)

    total_ded = (sss_ee + ph_ee + pi_ee + tax + v['sss_loan'] + v['pagibig_loan']
                 + v['cash_advance'] + v['other_deductions'])

    start, end, label = period_info(period_month, cutoff)
    rec = {
        'employee_id': emp['id'], 'period_month': period_month, 'cutoff': cutoff,
        'period_start': start, 'period_end': end, 'pay_period': label,
        'monthly_salary': monthly, 'daily_rate': money2(daily), 'hourly_rate': money2(hourly),
        'absent_days': v['absent_days'], 'late_minutes': v['late_minutes'],
        'ot_hours': v['ot_hours'], 'restday_hours': v['restday_hours'],
        'holiday_hours': v['holiday_hours'], 'nd_hours': v['nd_hours'],
        'basic_pay': money2(basic), 'absence_deduction': money2(absence),
        'late_deduction': money2(late), 'overtime_pay': money2(ot),
        'restday_pay': money2(restday), 'holiday_pay': money2(holiday), 'nd_pay': money2(nd),
        'allowances': money2(v['allowances']), 'bonus': money2(v['bonus']),
        'nontaxable_benefits': money2(v['nontaxable_benefits']),
        'sss_ee': sss_ee, 'philhealth_ee': ph_ee, 'pagibig_ee': pi_ee,
        'taxable_income': money2(taxable), 'withholding_tax': tax,
        'sss_loan': money2(v['sss_loan']), 'pagibig_loan': money2(v['pagibig_loan']),
        'cash_advance': money2(v['cash_advance']), 'other_deductions': money2(v['other_deductions']),
        'sss_er': sss_er, 'sss_ec': sss_ec, 'philhealth_er': ph_er, 'pagibig_er': pi_er,
    }
    rec['gross_pay'] = money2(gross)
    rec['total_deductions'] = money2(total_ded)
    rec['net_pay'] = money2(gross - total_ded)             # may be negative -> app refuses to save
    rec['created_at'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    return rec


def insert_payroll(conn, rec):
    """Save one computed payslip."""
    cols = ', '.join(PAYROLL_COLUMNS)
    marks = ', '.join('?' * len(PAYROLL_COLUMNS))
    conn.execute('INSERT INTO payroll (%s) VALUES (%s)' % (cols, marks),
                 [rec[c] for c in PAYROLL_COLUMNS])


def update_payroll(conn, pay_id, rec):
    """Replace an existing payslip with a recomputed one."""
    sets = ', '.join('%s=?' % c for c in PAYROLL_COLUMNS if c != 'created_at')
    conn.execute('UPDATE payroll SET %s WHERE id=?' % sets,
                 [rec[c] for c in PAYROLL_COLUMNS if c != 'created_at'] + [pay_id])


# ------------------------------------------------------------------
# 13TH MONTH PAY
# ------------------------------------------------------------------
def thirteenth_month(total_basic_earned):
    """13th month pay = total basic salary earned in the year / 12 (PD 851)."""
    return money2(total_basic_earned / 12)
