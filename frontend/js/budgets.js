import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';

export async function initBudgets() {
  await populateBudgetCategories();
  await loadBudgetsDashboard();
  setupBudgetForm();
}

async function populateBudgetCategories() {
  try {
    const cats = await api.getCategories();
    const sel = document.getElementById('budget-category-select');
    if (sel) {
      const expenseCats = cats.filter(c => c.type === 'expense');
      sel.innerHTML = expenseCats.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
    }
  } catch (err) {
    console.error('Failed to populate budget categories:', err);
  }
}

export async function loadBudgetsDashboard() {
  const container = document.getElementById('budgets-grid');
  const kpiRow = document.getElementById('budgets-kpi-summary');
  if (!container) return;

  try {
    const data = await api.getBudgets();

    if (kpiRow) {
      kpiRow.innerHTML = `
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Active Period</span><span>📅</span></div>
          <div class="kpi-value" style="font-size: 1.4rem;">${data.month_label}</div>
          <div class="kpi-footer">Day ${data.days_elapsed} of ${data.days_in_month}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Total Budgeted</span><span>🛡️</span></div>
          <div class="kpi-value" style="font-size: 1.4rem;">${formatCurrency(data.total_budgeted)}</div>
          <div class="kpi-footer">Monthly category caps</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-header"><span class="kpi-title">Tracked Spend</span><span>💳</span></div>
          <div class="kpi-value" style="font-size: 1.4rem;">${formatCurrency(data.total_spent_in_budgets)}</div>
          <div class="kpi-footer">${data.alerts_count} category alerts active</div>
        </div>
      `;
    }

    if (data.budgets.length === 0) {
      container.innerHTML = `
        <div style="grid-column: 1 / -1; text-align: center; padding: 40px; background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg);">
          <div style="font-size: 2.2rem; margin-bottom: 10px;">📊</div>
          <h4 style="color: var(--text-primary); margin-bottom: 6px;">No Category Budgets Configured Yet</h4>
          <p style="color: var(--text-muted); font-size: 0.85rem;">Use the form above to set a monthly spending cap and get real-time burn-rate warnings.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = data.budgets.map(b => {
      const barPct = Math.min(100, b.utilization_pct);
      const barColor = b.alert_level === 'exceeded' ? 'var(--color-danger)'
        : b.alert_level === 'warning' ? 'var(--color-warning)'
        : 'var(--color-success)';
      const badgeClass = b.alert_level === 'exceeded' ? 'badge-expense'
        : b.alert_level === 'warning' ? 'badge-warning'
        : 'badge-income';
      const badgeText = b.alert_level === 'exceeded' ? 'OVER BUDGET'
        : b.alert_level === 'warning' ? 'PACE ALERT'
        : 'ON TRACK';

      return `
        <div class="kpi-card" style="gap: 12px;">
          <div style="display: flex; align-items: center; justify-content: space-between;">
            <strong style="font-size: 1rem; color: var(--text-primary);">${b.category_name}</strong>
            <div style="display: flex; align-items: center; gap: 6px;">
              <span class="badge ${badgeClass}">${badgeText}</span>
              <button class="btn btn-icon btn-sm btn-delete-budget" data-id="${b.id}" title="Remove Budget" style="color: var(--color-danger);">🗑️</button>
            </div>
          </div>
          <div style="display: flex; justify-content: space-between; align-items: baseline;">
            <span style="font-size: 1.35rem; font-weight: 800; color: var(--text-primary);">${formatCurrency(b.current_spend)}</span>
            <span style="font-size: 0.82rem; color: var(--text-muted);">of ${formatCurrency(b.monthly_limit)} cap</span>
          </div>
          <div style="width: 100%; height: 10px; background: var(--bg-primary); border-radius: var(--radius-full); overflow: hidden; border: 1px solid var(--border-subtle);">
            <div style="width: ${barPct}%; height: 100%; background: ${barColor}; transition: width 0.4s ease;"></div>
          </div>
          <div style="display: flex; justify-content: space-between; font-size: 0.76rem; color: var(--text-secondary);">
            <span>${b.utilization_pct}% used</span>
            <span>${b.remaining >= 0 ? `${formatCurrency(b.remaining)} left` : `${formatCurrency(Math.abs(b.remaining))} over`}</span>
          </div>
          <div style="font-size: 0.78rem; padding: 8px 10px; border-radius: var(--radius-md); background: var(--bg-primary); border: 1px solid var(--border-subtle); color: var(--text-secondary);">
            ${b.pace_message}
          </div>
        </div>
      `;
    }).join('');

    document.querySelectorAll('.btn-delete-budget').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api.deleteBudget(btn.getAttribute('data-id'));
          showToast('Category budget removed.', 'info');
          await loadBudgetsDashboard();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });
    });
  } catch (err) {
    container.innerHTML = `<div style="color: var(--color-danger); padding: 20px;">Failed to load budgets: ${err.message}</div>`;
  }
}

function setupBudgetForm() {
  const form = document.getElementById('budget-upsert-form');
  if (!form) return;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const categoryId = parseInt(document.getElementById('budget-category-select').value, 10);
    const limit = parseFloat(document.getElementById('budget-limit-input').value);
    const threshold = parseFloat(document.getElementById('budget-threshold-input').value || '0.8');

    try {
      await api.upsertBudget({
        category_id: categoryId,
        monthly_limit: limit,
        alert_threshold: threshold,
      });
      showToast('Monthly category budget saved!', 'success');
      document.getElementById('budget-limit-input').value = '';
      await loadBudgetsDashboard();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}
