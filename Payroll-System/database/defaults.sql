-- ============================================================
--  Default rates (2026) - loaded automatically, safe to re-run.
--  Sources: RA 11199 (SSS 15%), PhilHealth 5%, HDMF Circular 460,
--  TRAIN Law RA 10963 / BIR RR 11-2018 Annex E.
--  Rates can be changed in the app under Settings.
-- ============================================================
INSERT OR IGNORE INTO settings (key, value, label, grp, sort) VALUES
 ('company_name',        'PayFlow Company', 'Company name (printed on payslips)',      '1. Company',        1),
 ('work_days_per_year',  '261',   'Working days per year (261 = Mon-Fri, 313 = Mon-Sat)', '2. Pay rules',    1),
 ('hours_per_day',       '8',     'Hours per day',                                      '2. Pay rules',      2),
 ('contrib_schedule',    'split', 'Semi-monthly contributions: split = half on each cutoff, second = all on 2nd cutoff', '2. Pay rules', 3),
 ('sss_rate_ee',         '5',     'Employee share (%)',                                 '3. SSS',            1),
 ('sss_rate_er',         '10',    'Employer share (%)',                                 '3. SSS',            2),
 ('sss_msc_min',         '5000',  'Minimum monthly salary credit',                      '3. SSS',            3),
 ('sss_msc_max',         '35000', 'Maximum monthly salary credit',                      '3. SSS',            4),
 ('sss_ec_low',          '10',    'Employer EC premium (MSC below the limit below)',    '3. SSS',            5),
 ('sss_ec_high',         '30',    'Employer EC premium (MSC at/above the limit below)', '3. SSS',            6),
 ('sss_ec_limit',        '15000', 'MSC where EC changes from low to high',              '3. SSS',            7),
 ('philhealth_rate',     '5',     'Total premium rate (%) - split 50/50',               '4. PhilHealth',     1),
 ('philhealth_floor',    '10000', 'Salary floor',                                       '4. PhilHealth',     2),
 ('philhealth_ceiling',  '100000','Salary ceiling',                                     '4. PhilHealth',     3),
 ('pagibig_rate_ee',     '2',     'Employee rate (%)',                                  '5. Pag-IBIG',       1),
 ('pagibig_rate_ee_low', '1',     'Employee rate (%) if salary is at/below the low limit', '5. Pag-IBIG',    2),
 ('pagibig_low_limit',   '1500',  'Low salary limit',                                   '5. Pag-IBIG',       3),
 ('pagibig_rate_er',     '2',     'Employer rate (%)',                                  '5. Pag-IBIG',       4),
 ('pagibig_max_fund',    '10000', 'Maximum fund salary',                                '5. Pag-IBIG',       5),
 ('ot_rate',             '1.25',  'Overtime on ordinary day (x hourly rate)',           '6. Overtime & premiums', 1),
 ('restday_rate',        '1.30',  'Work on rest day / special holiday (x hourly rate)', '6. Overtime & premiums', 2),
 ('holiday_rate',        '1.00',  'Work on regular holiday - ADDITIONAL pay (x hourly rate)', '6. Overtime & premiums', 3),
 ('nd_rate',             '0.10',  'Night differential, 10PM-6AM (x hourly rate)',       '6. Overtime & premiums', 4);

INSERT OR IGNORE INTO tax_brackets (frequency, lower, base_tax, rate) VALUES
 ('Monthly',      0,      0,          0),
 ('Monthly',      20833,  0,          15),
 ('Monthly',      33333,  1875,       20),
 ('Monthly',      66667,  8541.80,    25),
 ('Monthly',      166667, 33541.80,   30),
 ('Monthly',      666667, 183541.80,  35),
 ('Semi-monthly', 0,      0,          0),
 ('Semi-monthly', 10417,  0,          15),
 ('Semi-monthly', 16667,  937.50,     20),
 ('Semi-monthly', 33333,  4270.70,    25),
 ('Semi-monthly', 83333,  16770.70,   30),
 ('Semi-monthly', 333333, 91770.70,   35);
