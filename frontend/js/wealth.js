import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';

let currentExtraPayment = 200;

export async function initWealthTracker() {
  await loadWealthSummary();
  setupWealthControls();
}

export async function loadWealthSummary() {
  const kpiEl = document.getElementById('wealth-kpis');
  const itemsEl = document.getElementById('wealth-items-list');
  const payoffEl = document.getElementById('wealth-payoff-comparison');
  if (!kpiEl) return;

  try {
    const data = await api.getWealthSummary(currentExtraPayment);

    kpiEl.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">Total Assets</span><span>🏦</span></div>
        <div class="kpi-value" style="color: var(--color-success);">${formatCurrency(data.total_assets)}</div>
        <div class="kpi-footer">Cash, investments & property</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">Total Liabilities</span><span>💳</span></div>
        <div class="kpi-value" style="color: var(--color-danger);">${formatCurrency(data.total_debt)}</div>
        <div class="kpi-footer">Debt-to-Asset ratio: ${data.debt_to_asset_ratio_pct}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">True Net Worth</span><span>💎</span></div>
        <div class="kpi-value" style="color: ${data.net_worth >= 0 ? 'var(--brand-primary)' : 'var(--color-danger)'};">${formatCurrency(data.net_worth)}</div>
        <div class="kpi-footer">${data.recommended_strategy}</div>
      </div>
    `;

    if (payoffEl) {
      payoffEl.innerHTML = `
        <div class="kpi-card">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>🏔️ Debt Avalanche (Highest APR First)</strong>
            <span class="badge badge-income">${data.avalanche.months_to_debt_free} mo</span>
          </div>
          <div style="font-size:0.85rem; color:var(--text-secondary);">Total Interest: <strong>${formatCurrency(data.avalanche.total_interest_paid)}</strong></div>
          <div style="font-size:0.85rem; color:var(--color-success); font-weight:700;">Interest Saved vs Minimums: ${formatCurrency(data.avalanche.interest_saved_vs_minimum)}</div>
          <div style="font-size:0.75rem; color:var(--text-muted);">Order: ${data.avalanche.payoff_order.join(' → ') || 'No debts added'}</div>
        </div>
        <div class="kpi-card">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>❄️ Debt Snowball (Lowest Balance First)</strong>
            <span class="badge badge-info">${data.snowball.months_to_debt_free} mo</span>
          </div>
          <div style="font-size:0.85rem; color:var(--text-secondary);">Total Interest: <strong>${formatCurrency(data.snowball.total_interest_paid)}</strong></div>
          <div style="font-size:0.85rem; color:var(--color-success); font-weight:700;">Interest Saved vs Minimums: ${formatCurrency(data.snowball.interest_saved_vs_minimum)}</div>
          <div style="font-size:0.75rem; color:var(--text-muted);">Order: ${data.snowball.payoff_order.join(' → ') || 'No debts added'}</div>
        </div>
      `;
    }

    if (itemsEl) {
      if (data.items.length === 0) {
        itemsEl.innerHTML = `<div style="padding: 24px; text-align: center; color: var(--text-muted);">Add your checking/investment accounts and credit cards/loans above to calculate live Net Worth and Payoff Dates.</div>`;
      } else {
        itemsEl.innerHTML = data.items.map(item => `
          <div style="display:flex; justify-content:space-between; align-items:center; padding:12px 16px; background:var(--bg-primary); border:1px solid var(--border-subtle); border-radius:var(--radius-md);">
            <div>
              <strong style="color:var(--text-primary);">${item.name}</strong>
              <span class="badge ${item.kind === 'asset' ? 'badge-income' : 'badge-expense'}" style="margin-left:8px;">${item.kind.toUpperCase()} • ${item.category}</span>
              ${item.kind === 'debt' ? `<div style="font-size:0.75rem; color:var(--text-muted); margin-top:2px;">APR: ${item.apr}% • Min Payment: ${formatCurrency(item.min_payment)}/mo</div>` : ''}
            </div>
            <div style="display:flex; align-items:center; gap:12px;">
              <strong style="font-size:1rem; color:${item.kind === 'asset' ? 'var(--color-success)' : 'var(--color-danger)'};">${formatCurrency(item.balance)}</strong>
              <button class="btn btn-icon btn-sm btn-delete-wealth" data-id="${item.id}" style="color:var(--color-danger);">🗑️</button>
            </div>
          </div>
        `).join('');

        document.querySelectorAll('.btn-delete-wealth').forEach(btn => {
          btn.addEventListener('click', async () => {
            try {
              await api.deleteWealthItem(btn.getAttribute('data-id'));
              showToast('Account item removed.', 'info');
              await loadWealthSummary();
            } catch (err) {
              showToast(err.message, 'error');
            }
          });
        });
      }
    }
  } catch (err) {
    kpiEl.innerHTML = `<div style="color: var(--color-danger);">Failed to load net worth: ${err.message}</div>`;
  }
}

function setupWealthControls() {
  const slider = document.getElementById('wealth-extra-slider');
  const sliderVal = document.getElementById('wealth-extra-val');
  const form = document.getElementById('wealth-item-form');
  const kindSelect = document.getElementById('wealth-kind-input');
  const debtFields = document.getElementById('wealth-debt-fields');

  if (kindSelect && debtFields) {
    kindSelect.addEventListener('change', () => {
      debtFields.style.display = kindSelect.value === 'debt' ? 'grid' : 'none';
    });
  }

  let debounce;
  if (slider && sliderVal) {
    slider.addEventListener('input', () => {
      currentExtraPayment = parseFloat(slider.value || '0');
      sliderVal.textContent = `+${formatCurrency(currentExtraPayment)}/mo`;
      clearTimeout(debounce);
      debounce = setTimeout(() => loadWealthSummary(), 250);
    });
  }

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const kind = document.getElementById('wealth-kind-input').value;
      const name = document.getElementById('wealth-name-input').value.trim();
      const category = document.getElementById('wealth-cat-input').value;
      const balance = parseFloat(document.getElementById('wealth-balance-input').value);
      const apr = parseFloat(document.getElementById('wealth-apr-input').value || '0');
      const minPayment = parseFloat(document.getElementById('wealth-minpay-input').value || '0');

      try {
        await api.createWealthItem({ name, kind, category, balance, apr, min_payment: minPayment });
        showToast(`${kind === 'asset' ? 'Asset' : 'Debt'} account saved!`, 'success');
        form.reset();
        if (debtFields) debtFields.style.display = 'none';
        await loadWealthSummary();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
}
