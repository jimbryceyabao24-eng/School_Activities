"""
Create / reset the SQLite database for PayFlow.

    python init_db.py                   -> create payroll.db EMPTY (admin login + default rates)
    python init_db.py --reset           -> delete the old payroll.db first, then create it EMPTY
    python init_db.py --reset --sample  -> same, but also add demo employees and payslips

The default is an EMPTY database: you add the employees and payroll yourself.
"""
import os, sys, sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'payroll.db')
sys.path.insert(0, os.path.join(BASE_DIR, 'vendor'))      # bundled libraries
from werkzeug.security import generate_password_hash
import payroll_calc as calc


def _read(name):
    with open(os.path.join(BASE_DIR, 'database', name), encoding='utf-8') as f:
        return f.read()


def create_database(with_sample_data=False, reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys = ON')
        conn.executescript(_read('schema.sql'))           # tables
        conn.executescript(_read('defaults.sql'))         # SSS / PhilHealth / Pag-IBIG / tax rates
        if not conn.execute("SELECT 1 FROM users WHERE username='admin'").fetchone():
            conn.execute('INSERT INTO users (username, password_hash, role) VALUES (?,?,?)',
                         ('admin', generate_password_hash('admin123'), 'admin'))
        if with_sample_data:
            add_sample_data(conn)
        conn.commit()
    finally:
        conn.close()


def add_sample_data(conn):
    """Demo employees + 3 months of payslips (computed with the real formulas)."""
    people = [  # no, name, dept, position, type, salary, allowance, frequency, hired
        ('EMP-001', 'Maria Santos',    'Human Resources',  'HR Manager',        'Regular',      45000, 2500, 'Monthly',      '2021-02-15'),
        ('EMP-002', 'Juan Dela Cruz',  'Information Technology', 'Software Developer', 'Regular', 38000, 2000, 'Semi-monthly', '2022-06-01'),
        ('EMP-003', 'Ana Reyes',       'Finance',          'Accountant',        'Regular',      35000, 1500, 'Monthly',      '2022-01-10'),
        ('EMP-004', 'Carlo Bautista',  'Sales',            'Sales Executive',   'Probationary', 28000, 1500, 'Semi-monthly', '2026-03-20'),
        ('EMP-005', 'Liza Garcia',     'Marketing',        'Marketing Specialist', 'Regular',   18000, 1000, 'Semi-monthly', '2023-08-07'),
        ('EMP-006', 'Grace Mendoza',   'Customer Support', 'Support Agent',     'Regular',      12000,  500, 'Monthly',      '2024-01-15'),
    ]
    for p in people:
        conn.execute('''INSERT INTO employees (employee_no, full_name, department, position, employment_type,
                        monthly_salary, monthly_allowance, pay_frequency, date_hired, status)
                        VALUES (?,?,?,?,?,?,?,?,?,'Active')''', p)
    cfg, brackets = calc.load_config(conn)
    for emp in conn.execute('SELECT * FROM employees').fetchall():
        for month in ('2026-10', '2026-11', '2026-12'):
            cutoffs = ['Monthly'] if emp['pay_frequency'] == 'Monthly' else ['1st', '2nd']
            for cutoff in cutoffs:
                per = 1 if cutoff == 'Monthly' else 2
                data = {'allowances': emp['monthly_allowance'] / per,
                        'ot_hours': 4 if emp['id'] % 2 == 0 else 0,
                        'late_minutes': 30 if emp['id'] == 4 else 0}
                calc.insert_payroll(conn, calc.compute_payroll(emp, month, cutoff, data, cfg, brackets))


if __name__ == '__main__':
    args = set(sys.argv[1:])
    create_database(with_sample_data='--sample' in args, reset='--reset' in args)
    print('Database ready:', DB_PATH)
    print('Mode:', 'with sample data' if '--sample' in args else 'EMPTY (no employees / payroll yet)')
    print('Login -> username: admin   password: admin123')
