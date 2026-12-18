/* ============================================================
   PayFlow Payroll System - front-end JavaScript
   Loaded on every page (see templates/base.html).

   Sections:
     1. Close (dismiss) alert messages
     2. Show / hide password on the login page
     3. Live payslip computation on the "Process payroll" form
   ============================================================ */


/* ------------------------------------------------------------
   1. Close alert messages  (the "×" button)
   ------------------------------------------------------------ */
function setupAlertDismiss() {
  document.querySelectorAll('.dismiss').forEach(function (button) {
    button.addEventListener('click', function () {
      const alertBox = button.closest('.alert');
      if (alertBox) {
        alertBox.remove();
      }
    });
  });
}


/* ------------------------------------------------------------
   2. Show / hide password (login page)
   ------------------------------------------------------------ */
function setupPasswordToggle() {
  const passwordInput = document.getElementById('password');
  const toggleButton = document.getElementById('toggle-password');

  if (!passwordInput || !toggleButton) {
    return;   // not the login page
  }

  toggleButton.addEventListener('click', function () {
    const isHidden = passwordInput.type === 'password';
    passwordInput.type = isHidden ? 'text' : 'password';
    toggleButton.textContent = isHidden ? 'Hide' : 'Show';
  });
}


/* ------------------------------------------------------------
   3. Live payslip computation (Process payroll / Edit payslip)

   This file does NOT contain any payroll formula. Every time the user
   types, the form is sent to the server (/api/payroll/preview), where
   payroll_calc.py computes the payslip. The answer is shown in the
   "Payslip computation" card. So the preview always matches the
   saved payslip exactly.
   ------------------------------------------------------------ */

// 12345.5 -> "₱12,345.50"
function formatPeso(amount) {
  const sign = amount < 0 ? '-' : '';
  return sign + '₱' + Math.abs(amount).toLocaleString('en-PH', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });
}

function setupPayrollPreview() {
  const form = document.getElementById('payroll-form');
  if (!form) {
    return;   // not the payroll form
  }

  const employee = document.getElementById('employee-select');
  const cutoff = document.getElementById('cutoff');
  const allowanceInput = form.querySelector('[name="allowances"]');
  const errorBox = document.getElementById('pv-error');
  const periodLabel = document.getElementById('pv-period');
  const saveButton = document.getElementById('save-btn');
  const isEdit = form.dataset.edit === '1';

  // Once the user types their own allowance, stop auto-filling it.
  let allowanceTouched = isEdit || Number(allowanceInput.value) > 0;
  allowanceInput.addEventListener('input', function () { allowanceTouched = true; });

  // The chosen employee's <option> (or the hidden input when editing)
  function chosenEmployee() {
    return employee.tagName === 'SELECT' ? employee.selectedOptions[0] : employee;
  }

  function fillAllowance() {
    const option = chosenEmployee();
    const runsPerMonth = cutoff.value === 'Monthly' ? 1 : 2;
    const monthly = Number(option ? option.dataset.allowance : 0) || 0;
    allowanceInput.value = (monthly / runsPerMonth).toFixed(2);
  }

  // When another employee is picked: match the cutoff to how they are paid.
  function onEmployeeChange() {
    const option = chosenEmployee();
    if (!isEdit && option && option.value) {
      if (option.dataset.freq === 'Monthly') {
        cutoff.value = 'Monthly';
      } else if (cutoff.value === 'Monthly') {
        cutoff.value = '1st';
      }
      if (!allowanceTouched) {
        fillAllowance();
      }
    }
    refresh();
  }

  // Put the server's answer into the card
  function showResult(r) {
    const n = function (key) { return Number(r[key]) || 0; };
    const values = {
      basic_pay: n('basic_pay'),
      absent_late: n('absence_deduction') + n('late_deduction'),
      premiums: n('overtime_pay') + n('restday_pay') + n('holiday_pay') + n('nd_pay'),
      other_earn: n('allowances') + n('bonus') + n('nontaxable_benefits'),
      gross_pay: n('gross_pay'),
      sss_ee: n('sss_ee'),
      philhealth_ee: n('philhealth_ee'),
      pagibig_ee: n('pagibig_ee'),
      withholding_tax: n('withholding_tax'),
      loans: n('sss_loan') + n('pagibig_loan') + n('cash_advance') + n('other_deductions'),
      total_deductions: n('total_deductions'),
      net_pay: n('net_pay'),
      taxable_income: n('taxable_income'),
      employer: n('sss_er') + n('sss_ec') + n('philhealth_er') + n('pagibig_er')
    };
    document.querySelectorAll('[data-pv]').forEach(function (element) {
      element.textContent = formatPeso(values[element.dataset.pv] || 0);
    });
    periodLabel.textContent = r.period_label || '—';
  }

  let requestNumber = 0;   // ignore slow, outdated answers

  function refresh() {
    const thisRequest = ++requestNumber;

    fetch('/api/payroll/preview', { method: 'POST', body: new FormData(form) })
      .then(function (response) { return response.json(); })
      .then(function (result) {
        if (thisRequest !== requestNumber) {
          return;
        }
        if (result.basic_pay !== undefined) {
          showResult(result);
        }
        errorBox.hidden = !result.error;
        errorBox.textContent = result.error || '';
        saveButton.disabled = !result.ok;
      })
      .catch(function () {
        errorBox.hidden = false;
        errorBox.textContent = 'Could not reach the server. Is PayFlow still running?';
      });
  }

  // Recompute 0.25 seconds after the user stops typing
  let timer = null;
  form.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(refresh, 250);
  });
  form.addEventListener('change', refresh);
  employee.addEventListener('change', onEmployeeChange);
  cutoff.addEventListener('change', function () {
    if (!allowanceTouched) {
      fillAllowance();
    }
    refresh();
  });

  onEmployeeChange();   // first calculation when the page opens
}


/* ------------------------------------------------------------
   Start everything (script is loaded with "defer")
   ------------------------------------------------------------ */
setupAlertDismiss();
setupPasswordToggle();
setupPayrollPreview();
