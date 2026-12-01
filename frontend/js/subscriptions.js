import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';

export async function initSubscriptionsManager() {
  await loadSubscriptionsManager();
  setupCustomSubscriptionForm();
}

export async function loadSubscriptionsManager() {
  const listEl = document.getElementById('subs-manager-list');
  const kpiEl = document.getElementById('subs-manager-kpis');
  if (!listEl) return;

  try {
    const data = await api.getSubscriptionsManager();

    if (kpiEl) {
      kpiEl.innerHTML = `
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Active Subscriptions</span><span>🔁</span></div>
          <div class="kpi-value" style="font-size: 1.5rem;">${data.active_count}</div>
          <div class="kpi-footer">${data.canceled_sim_count} paused in savings simulation</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Monthly Burn</span><span>💸</span></div>
          <div class="kpi-value" style="font-size: 1.5rem; color: var(--color-danger);">${formatCurrency(data.active_monthly_total)}</div>
          <div class="kpi-footer">${formatCurrency(data.active_annual_total)} / year</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Simulated Annual Savings</span><span>✨</span></div>
          <div class="kpi-value" style="font-size: 1.5rem; color: var(--color-success);">${formatCurrency(data.simulated_annual_savings)}</div>
          <div class="kpi-footer">${formatCurrency(data.simulated_monthly_savings)} / month reclaimed</div>
        </div>
      `;
    }

    if (data.subscriptions.length === 0) {
      listEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--text-muted); background: var(--bg-surface); border-radius: var(--radius-lg); border: 1px solid var(--border-subtle);">No recurring subscriptions detected yet. Upload a CSV or add a recurring bill above.</div>`;
      return;
    }

    listEl.innerHTML = data.subscriptions.map(s => {
      const isPaused = s.status === 'canceled_sim';
      const nextAction = isPaused ? 'active' : 'canceled_sim';
      const hikeBadge = s.price_hike ? `<span class="badge badge-expense">Price Hike +${formatCurrency(s.price_delta)}</span>` : '';
      const renewalNote = s.days_until_renewal >= 0 ? `in ${s.days_until_renewal} days` : `due / expected`;

      return `
        <div style="display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 20px; background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-md); opacity: ${isPaused ? '0.72' : '1'};">
          <div>
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <strong style="font-size: 1rem; color: var(--text-primary); text-decoration: ${isPaused ? 'line-through' : 'none'};">${s.merchant}</strong>
              <span class="badge badge-info">${s.category}</span>
              ${hikeBadge}
              ${isPaused ? '<span class="badge badge-income">SAVINGS SIMULATED</span>' : ''}
            </div>
            <div style="font-size: 0.78rem; color: var(--text-muted); margin-top: 4px;">
              Next renewal: <strong>${s.next_expected_date}</strong> (${renewalNote}) • Last charge: ${s.latest_charge_date}
            </div>
          </div>
          <div style="display: flex; align-items: center; gap: 14px;">
            <div style="text-align: right;">
              <div style="font-weight: 800; font-size: 1.05rem; color: ${isPaused ? 'var(--color-success)' : 'var(--text-primary)'};">${formatCurrency(s.amount)}/mo</div>
              <div style="font-size: 0.74rem; color: var(--text-muted);">${formatCurrency(s.annual_cost)}/yr</div>
            </div>
            <button class="btn btn-sm ${isPaused ? 'btn-secondary' : 'btn-primary'} btn-toggle-sub"
              data-key="${s.merchant_key}" data-name="${s.merchant}" data-cat="${s.category}" data-next="${nextAction}">
              ${isPaused ? 'Keep Plan' : 'Simulate Cancel'}
            </button>
          </div>
        </div>
      `;
    }).join('');

    document.querySelectorAll('.btn-toggle-sub').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api.toggleSubscription({
            merchant_key: btn.getAttribute('data-key'),
            display_name: btn.getAttribute('data-name'),
            category_name: btn.getAttribute('data-cat'),
            status: btn.getAttribute('data-next'),
          });
          await loadSubscriptionsManager();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });
    });
  } catch (err) {
    listEl.innerHTML = `<div style="color: var(--color-danger); padding: 20px;">Failed to load subscriptions: ${err.message}</div>`;
  }
}

function setupCustomSubscriptionForm() {
  const form = document.getElementById('custom-sub-form');
  if (!form) return;
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const displayName = document.getElementById('sub-name-input').value.trim();
    const amount = parseFloat(document.getElementById('sub-amount-input').value);
    const billingDay = parseInt(document.getElementById('sub-day-input').value || '1', 10);

    try {
      await api.addCustomSubscription({
        display_name: displayName,
        amount,
        billing_day: billingDay,
      });
      showToast('Recurring bill tracked!', 'success');
      form.reset();
      await loadSubscriptionsManager();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}
