-- ============================================================
--  PayFlow Payroll System  -  SQLite database schema
--
--  users          login accounts
--  settings       rates & rules (SSS, PhilHealth, Pag-IBIG, OT ...) - editable in the app
--  tax_brackets   BIR withholding tax table (monthly + semi-monthly)
--  employees      employee master list (+ government numbers)
--  payroll        one row = one payslip (all earnings, deductions, employer shares)
--  v_payslips     ready-made report joining payroll + employees
-- ============================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,                      -- hashed, never plain text
    role           TEXT NOT NULL DEFAULT 'admin'
);

CREATE TABLE IF NOT EXISTS settings (
    key     TEXT PRIMARY KEY,
    value   TEXT NOT NULL,
    label   TEXT NOT NULL,
    grp     TEXT NOT NULL,                             -- group shown on the Settings page
    sort    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tax_brackets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    frequency  TEXT NOT NULL CHECK (frequency IN ('Monthly', 'Semi-monthly')),
    lower      REAL NOT NULL,                          -- taxable income starts here
    base_tax   REAL NOT NULL,                          -- fixed tax for this bracket
    rate       REAL NOT NULL,                          -- % of the excess over `lower`
    UNIQUE (frequency, lower)
);

CREATE TABLE IF NOT EXISTS employees (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_no       TEXT NOT NULL UNIQUE,
    full_name         TEXT NOT NULL,
    department        TEXT NOT NULL DEFAULT '',
    position          TEXT NOT NULL DEFAULT '',
    employment_type   TEXT NOT NULL DEFAULT 'Regular'
                      CHECK (employment_type IN ('Regular', 'Probationary', 'Contractual', 'Part-time')),
    email             TEXT NOT NULL DEFAULT '',
    phone             TEXT NOT NULL DEFAULT '',
    date_hired        TEXT NOT NULL DEFAULT '',        -- YYYY-MM-DD
    monthly_salary    REAL NOT NULL DEFAULT 0 CHECK (monthly_salary >= 0),
    monthly_allowance REAL NOT NULL DEFAULT 0 CHECK (monthly_allowance >= 0),
    pay_frequency     TEXT NOT NULL DEFAULT 'Monthly'
                      CHECK (pay_frequency IN ('Monthly', 'Semi-monthly')),
    tin               TEXT NOT NULL DEFAULT '',
    sss_no            TEXT NOT NULL DEFAULT '',
    philhealth_no     TEXT NOT NULL DEFAULT '',
    pagibig_no        TEXT NOT NULL DEFAULT '',
    status            TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Inactive'))
);

CREATE TABLE IF NOT EXISTS payroll (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id          INTEGER NOT NULL,
    -- period
    period_month         TEXT NOT NULL,                -- YYYY-MM
    cutoff               TEXT NOT NULL CHECK (cutoff IN ('Monthly', '1st', '2nd')),
    period_start         TEXT NOT NULL,
    period_end           TEXT NOT NULL,
    pay_period           TEXT NOT NULL,                -- readable label, e.g. "Dec 1-15, 2026"
    -- rates used (saved so old payslips never change)
    monthly_salary       REAL NOT NULL,
    daily_rate           REAL NOT NULL,
    hourly_rate          REAL NOT NULL,
    -- attendance / time inputs
    absent_days          REAL NOT NULL DEFAULT 0,
    late_minutes         REAL NOT NULL DEFAULT 0,
    ot_hours             REAL NOT NULL DEFAULT 0,
    restday_hours        REAL NOT NULL DEFAULT 0,
    holiday_hours        REAL NOT NULL DEFAULT 0,
    nd_hours             REAL NOT NULL DEFAULT 0,
    -- earnings
    basic_pay            REAL NOT NULL,
    absence_deduction    REAL NOT NULL DEFAULT 0,
    late_deduction       REAL NOT NULL DEFAULT 0,
    overtime_pay         REAL NOT NULL DEFAULT 0,
    restday_pay          REAL NOT NULL DEFAULT 0,
    holiday_pay          REAL NOT NULL DEFAULT 0,
    nd_pay               REAL NOT NULL DEFAULT 0,
    allowances           REAL NOT NULL DEFAULT 0,
    bonus                REAL NOT NULL DEFAULT 0,
    nontaxable_benefits  REAL NOT NULL DEFAULT 0,      -- de minimis etc.
    gross_pay            REAL NOT NULL,
    -- deductions (employee side)
    sss_ee               REAL NOT NULL DEFAULT 0,
    philhealth_ee        REAL NOT NULL DEFAULT 0,
    pagibig_ee           REAL NOT NULL DEFAULT 0,
    taxable_income       REAL NOT NULL DEFAULT 0,
    withholding_tax      REAL NOT NULL DEFAULT 0,
    sss_loan             REAL NOT NULL DEFAULT 0,
    pagibig_loan         REAL NOT NULL DEFAULT 0,
    cash_advance         REAL NOT NULL DEFAULT 0,
    other_deductions     REAL NOT NULL DEFAULT 0,
    total_deductions     REAL NOT NULL DEFAULT 0,
    net_pay              REAL NOT NULL CHECK (net_pay >= 0),
    -- employer side (not deducted from the employee)
    sss_er               REAL NOT NULL DEFAULT 0,
    sss_ec               REAL NOT NULL DEFAULT 0,
    philhealth_er        REAL NOT NULL DEFAULT 0,
    pagibig_er           REAL NOT NULL DEFAULT 0,
    created_at           TEXT NOT NULL,
    UNIQUE (employee_id, period_month, cutoff),        -- no double payroll for same period
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_employees_name   ON employees(full_name);
CREATE INDEX IF NOT EXISTS idx_payroll_employee ON payroll(employee_id);
CREATE INDEX IF NOT EXISTS idx_payroll_month    ON payroll(period_month);

CREATE VIEW IF NOT EXISTS v_payslips AS
SELECT  p.id AS payslip_id, e.employee_no, e.full_name, e.department,
        p.period_month, p.cutoff, p.pay_period,
        p.gross_pay, p.total_deductions, p.net_pay,
        p.sss_ee, p.philhealth_ee, p.pagibig_ee, p.withholding_tax
FROM    payroll p JOIN employees e ON e.id = p.employee_id;
