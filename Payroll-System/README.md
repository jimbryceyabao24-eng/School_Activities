# PayFlow Payroll System

A Philippine payroll system that computes **SSS, PhilHealth, Pag-IBIG, BIR withholding tax,
overtime, absences, 13th month pay** and prints payslips and government reports.

**Languages:** Python (Flask) · JavaScript · HTML / CSS · SQL (SQLite)

## How to run (Windows)

1. Install **Python 3.9 or newer** from https://www.python.org/downloads/ (tick **"Add Python to PATH"**).
2. **Extract the zip first** (right-click → Extract All).
3. Double-click **`run.bat`**. Your browser opens by itself. Keep the black window open.

No `pip install` and no internet needed (Flask is bundled in `vendor/`).
Mac / Linux: `./run.sh` or `python3 app.py`.

**Login:** `admin` / `admin123` (change it in *User accounts*).
The database starts **empty** - add your own employees and payroll.

## What the system does

| Menu | What it does |
|------|--------------|
| **Dashboard** | Totals for any month: gross, deductions, net pay, employer cost, charts, recent payslips |
| **Employees** | Add / edit / search. Salary, allowance, pay frequency, TIN, SSS, PhilHealth, Pag-IBIG numbers. Profile page shows the employee's benefits and payslip history |
| **Process payroll** | One payslip, with a **live computation** on the right while you type |
| **Generate for all** | Creates payslips for every active employee in one click |
| **Payroll records** | Search by month / name, edit, delete, print, export CSV |
| **Benefits calculator** | Type any salary → see SSS, PhilHealth, Pag-IBIG, tax, take-home, employer cost, 13th month |
| **Reports** | Payroll register · SSS/PhilHealth/Pag-IBIG/Tax remittance summary · 13th month pay (all printable, with CSV) |
| **Settings & rates** | All rates and rules are editable (company name, OT rates, SSS, PhilHealth, Pag-IBIG) |
| **User accounts** | Add new users, change your username, change your password, delete users |

## How everything is computed  (all in `payroll_calc.py`)

**Earnings**
```
Basic pay        = monthly salary            (monthly)   |  salary / 2  (each semi-monthly cutoff)
Daily rate       = monthly salary x 12 / 261 working days        Hourly rate = daily / 8
- Absences       = absent days x daily rate
- Late           = late minutes x hourly / 60
+ Overtime       = hours x hourly x 1.25          + Night differential = hours x hourly x 0.10
+ Rest day work  = hours x hourly x 1.30          + Regular holiday worked = hours x hourly x 1.00 (additional)
+ Allowances, bonus, non-taxable benefits
= GROSS PAY
```

**Government contributions (2026 rates, based on the monthly salary)**

| | Employee | Employer | Rule |
|---|---|---|---|
| **SSS** | 5% | 10% (+ EC ₱10 / ₱30) | Of the *monthly salary credit*: salary rounded to nearest ₱500, min ₱5,000, max ₱35,000. EC is ₱30 if MSC is ₱15,000 or more |
| **PhilHealth** | 2.5% | 2.5% | 5% total of basic salary, min ₱10,000, max ₱100,000 |
| **Pag-IBIG** | 2% (1% if salary ≤ ₱1,500) | 2% | Fund salary capped at ₱10,000 → max ₱200 each |

For semi-monthly employees the contribution is split half-and-half on each cutoff
(or all on the 2nd cutoff - choose in Settings).

**Withholding tax (BIR TRAIN table)**
```
Taxable income = gross - non-taxable benefits - SSS - PhilHealth - Pag-IBIG (employee shares)
Tax = base tax of the bracket + rate x (taxable income - bracket start)       e.g. ₱28,000 monthly -> ₱1,075.05
```
Net pay = Gross pay − (SSS + PhilHealth + Pag-IBIG + tax + loans + cash advance + other deductions)

**13th month pay** = total basic salary earned in the year ÷ 12 (the first ₱90,000 is tax-free).

## The database (SQLite)

File: **`payroll.db`**. Created from `database/schema.sql`; default rates are in `database/defaults.sql`.

| Table | Purpose |
|-------|---------|
| `users` | Login accounts (passwords are hashed) |
| `employees` | Employee master list + government numbers |
| `payroll` | One row per payslip: attendance, every earning, every deduction, employer shares |
| `settings` | SSS / PhilHealth / Pag-IBIG / overtime rates (editable in the app) |
| `tax_brackets` | BIR withholding tax table (monthly and semi-monthly) |
| `v_payslips` | Ready-made view joining payroll and employees |

One employee → many payslips. An employee with payslips can't be deleted (set to *Inactive* instead),
and one employee can't have two payslips for the same period.

```
python init_db.py --reset            # erase everything -> empty database
python init_db.py --reset --sample   # erase and load demo data (6 employees, 3 months)
```
Open `payroll.db` with [DB Browser for SQLite](https://sqlitebrowser.org/) to run your own SQL, e.g.
`SELECT full_name, SUM(net_pay) FROM v_payslips GROUP BY full_name;`

## Files

```
app.py            web pages (routes)             payroll_calc.py   ALL formulas
init_db.py        builds the database            database/         schema.sql, defaults.sql
templates/        HTML pages                     static/           style.css, app.js
vendor/           bundled Flask libraries        run.bat / run.sh  launchers
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `run.bat` closes or says app.py not found | Extract the zip first. Don't run it from inside the zip |
| "Python was not found" | Install Python and tick **Add Python to PATH** |
| Browser says "can't be reached" | Keep the black window open. Use the address it prints (port 5000, or 5001... if busy) |
| Still not working | Open the folder in VS Code → Terminal → `python app.py` (or `py app.py`) and read the error |

## Limits (good to mention in your presentation)

- Withholding tax uses the per-period BIR table; there is no year-end annualization (BIR Form 2316 adjustment).
- SSS / PhilHealth / Pag-IBIG are based on the *monthly salary*, not on overtime or bonuses.
- Overtime hours, absences and lates are typed in by the user; there is no biometric / time-clock or leave module.
- Rates are the 2026 rates at the time of writing - if the law changes, update them in *Settings*.
- This is a school / small-business tool. Change the admin password and the `secret_key` in `app.py` before real use.
