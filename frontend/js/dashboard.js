import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { render3DCashflowBars, render3DCategoryTorus, render3DVelocityWave, destroy3DChart } from './charts_3d.js?v=20261129d';
import { getGraphMode, resetCanvasElement } from './charts_mode.js?v=20261129d';

let cashflowChart = null;
let categoryChart = null;
let velocityChart = null;

let _cachedCashflow = null;
let _cachedCategories = null;
let _cachedVelocity = null;
let _cachedCurrency = 'USD';

function _chartThemeColors() {
  const isLight = document.documentElement.getAttribute('data-theme') === 'light';
  return {
    tick: isLight ? '#475569' : '#CBD5E1',
    grid: isLight ? 'rgba(148, 163, 184, 0.22)' : 'rgba(148, 163, 184, 0.14)',
    legend: isLight ? '#1E293B' : '#E2E8F0',
  };
}

function drawOverviewChartsFromCache() {
  if (_cachedCashflow) drawCashflowCanvas(_cachedCashflow, _cachedCurrency);
  if (_cachedCategories) drawCategoryCanvas(_cachedCategories);
  if (_cachedVelocity) drawVelocityCanvas(_cachedVelocity, _cachedCurrency);
}

window.addEventListener('finance:graphModeChanged', () => {
  drawOverviewChartsFromCache();
});

export function formatCurrency(amount, currency = null) {
  let activeCurr = currency;
  if (!activeCurr) {
    try {
      const savedUser = JSON.parse(localStorage.getItem('user') || '{}');
      activeCurr = savedUser.currency || 'USD';
    } catch (_) {
      activeCurr = 'USD';
    }
  }
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: activeCurr || 'USD',
    minimumFractionDigits: 2
  }).format(amount);
}

export async function loadUserProfile() {
  try {
    const user = await api.getMe();
    localStorage.setItem('user', JSON.stringify(user));

    const nameEl = document.getElementById('user-display-name');
    const emailEl = document.getElementById('user-display-email');
    const avatarEl = document.getElementById('user-avatar-initials');
    const currSel = document.getElementById('header-currency-select');

    if (nameEl) nameEl.textContent = user.full_name;
    if (emailEl) emailEl.textContent = user.email;
    if (currSel && user.currency) currSel.value = user.currency;
    if (avatarEl) {
      const initials = user.full_name.split(' ').map(n => n[0]).join('').toUpperCase().substring(0, 2);
      avatarEl.textContent = initials || 'U';
    }
    return user;
  } catch (err) {
    console.error('Failed to load user profile:', err);
  }
}

export function initCurrencySwitcher(onConverted) {
  const currSel = document.getElementById('header-currency-select');
  if (!currSel) return;
  currSel.addEventListener('change', async () => {
    const targetCurr = currSel.value;
    try {
      const updatedUser = await api.updateCurrency(targetCurr, true);
      localStorage.setItem('user', JSON.stringify(updatedUser));
      showToast(`Converted account currency to ${updatedUser.currency}!`, 'success');
      await loadDashboardMetrics();
      if (typeof onConverted === 'function') await onConverted();
    } catch (err) {
      showToast(`Currency switch failed: ${err.message}`, 'error');
    }
  });
}

export async function loadDashboardMetrics() {
  try {
    const summary = await api.getSummary();
    const curr = summary.currency;

    // Update KPI Card Numbers
    const incEl = document.getElementById('kpi-income');
    const expEl = document.getElementById('kpi-expense');
    const savEl = document.getElementById('kpi-savings');
    const rateEl = document.getElementById('kpi-rate');

    if (incEl) incEl.textContent = formatCurrency(summary.total_income, curr);
    if (expEl) expEl.textContent = formatCurrency(summary.total_expenses, curr);
    if (savEl) savEl.textContent = formatCurrency(summary.net_savings, curr);
    if (rateEl) rateEl.textContent = `${summary.savings_rate_percentage.toFixed(1)}%`;

    // Month-over-Month Pills
    const incPill = document.getElementById('kpi-income-delta');
    if (incPill && summary.mom_income_change_pct !== null) {
      const isUp = summary.mom_income_change_pct >= 0;
      incPill.className = `delta-pill ${isUp ? 'delta-up' : 'delta-down'}`;
      incPill.textContent = `${isUp ? '↑' : '↓'} ${Math.abs(summary.mom_income_change_pct)}% MoM`;
    }

    const expPill = document.getElementById('kpi-expense-delta');
    if (expPill && summary.mom_expense_change_pct !== null) {
      const isGood = summary.mom_expense_change_pct <= 0;
      expPill.className = `delta-pill ${isGood ? 'delta-up' : 'delta-down'}`;
      expPill.textContent = `${summary.mom_expense_change_pct >= 0 ? '↑' : '↓'} ${Math.abs(summary.mom_expense_change_pct)}% MoM`;
    }

    // Render Charts
    await Promise.all([
      renderCashflowChart(curr),
      renderCategoryChart(),
      renderVelocityChart(curr),
      renderLiveInsights()
    ]);

  } catch (err) {
    showToast(`Error updating dashboard: ${err.message}`, 'error');
  }
}

async function renderCashflowChart(currency) {
  const data = await api.getMonthlyCashflow(6);
  _cachedCashflow = data;
  _cachedCurrency = currency;
  drawCashflowCanvas(data, currency);
}

function drawCashflowCanvas(data, currency) {
  const el = document.getElementById('cashflow-chart');
  if (!el) return;
  if (cashflowChart) {
    cashflowChart.destroy();
    cashflowChart = null;
  }
  destroy3DChart('cashflow');
  const canvas = resetCanvasElement(el);

  if (getGraphMode() === '2d' && typeof Chart !== 'undefined') {
    const theme = _chartThemeColors();
    cashflowChart = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: data.map((d) => d.month_label),
        datasets: [
          {
            label: 'Income',
            data: data.map((d) => d.total_income),
            backgroundColor: 'rgba(16, 185, 129, 0.85)',
            borderRadius: 6,
          },
          {
            label: 'Expenses',
            data: data.map((d) => d.total_expense),
            backgroundColor: 'rgba(239, 68, 68, 0.85)',
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: theme.legend } },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.parsed.y, currency)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: theme.tick }, grid: { color: theme.grid } },
          y: {
            ticks: {
              color: theme.tick,
              callback: (v) => formatCurrency(v, currency),
            },
            grid: { color: theme.grid },
          },
        },
      },
    });
  } else {
    render3DCashflowBars(canvas, data, currency, formatCurrency);
  }
}

async function renderCategoryChart() {
  const categories = await api.getCategoryBreakdown();
  _cachedCategories = categories;
  drawCategoryCanvas(categories);
}

function drawCategoryCanvas(categories) {
  const el = document.getElementById('category-chart');
  if (!el) return;
  if (categoryChart) {
    categoryChart.destroy();
    categoryChart = null;
  }
  destroy3DChart('category');
  const canvas = resetCanvasElement(el);

  if (getGraphMode() === '2d' && typeof Chart !== 'undefined') {
    const theme = _chartThemeColors();
    categoryChart = new Chart(canvas, {
      type: 'doughnut',
      data: {
        labels: categories.map((c) => c.category_name),
        datasets: [
          {
            data: categories.map((c) => c.total_amount),
            backgroundColor: categories.map((c) => c.category_color || '#6366F1'),
            borderWidth: 1,
            borderColor: 'rgba(15, 23, 42, 0.6)',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '62%',
        plugins: {
          legend: { position: 'right', labels: { color: theme.legend, boxWidth: 12 } },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}: ${formatCurrency(ctx.parsed)}`,
            },
          },
        },
      },
    });
  } else {
    render3DCategoryTorus(canvas, categories, formatCurrency);
  }
}

async function renderVelocityChart(currency) {
  const trend = await api.getDailyTrend(30);
  _cachedVelocity = trend;
  _cachedCurrency = currency;
  drawVelocityCanvas(trend, currency);
}

function drawVelocityCanvas(trend, currency) {
  const el = document.getElementById('velocity-chart');
  if (!el) return;
  if (velocityChart) {
    velocityChart.destroy();
    velocityChart = null;
  }
  destroy3DChart('velocity');
  const canvas = resetCanvasElement(el);

  if (getGraphMode() === '2d' && typeof Chart !== 'undefined') {
    const theme = _chartThemeColors();
    velocityChart = new Chart(canvas, {
      type: 'line',
      data: {
        labels: trend.map((d) => d.date.slice(5)),
        datasets: [
          {
            label: 'Daily Expense',
            data: trend.map((d) => d.amount),
            borderColor: '#38BDF8',
            backgroundColor: 'rgba(56, 189, 248, 0.18)',
            fill: true,
            tension: 0.35,
            pointRadius: 2.5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: theme.legend } },
          tooltip: {
            callbacks: {
              label: (ctx) => `Outflow: ${formatCurrency(ctx.parsed.y, currency)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: theme.tick, maxTicksLimit: 10 }, grid: { color: theme.grid } },
          y: {
            ticks: {
              color: theme.tick,
              callback: (v) => formatCurrency(v, currency),
            },
            grid: { color: theme.grid },
          },
        },
      },
    });
  } else {
    render3DVelocityWave(canvas, trend, currency, formatCurrency);
  }
}

async function renderLiveInsights() {
  const container = document.getElementById('live-insights-container');
  if (!container) return;

  try {
    const res = await api.getInsights();
    const badgeColor = res.health_score >= 80 ? 'var(--color-success)' : res.health_score >= 60 ? 'var(--brand-primary)' : 'var(--color-warning)';

    let html = `
      <div style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 22px; box-shadow: var(--shadow-sm); margin-bottom: 24px;">
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px;">
          <h3 style="font-size: 1.05rem; font-weight: 700;">Financial Health Intelligence</h3>
          <div style="display: flex; align-items: center; gap: 8px;">
            <span style="font-size: 1.4rem; font-weight: 800; color: ${badgeColor};">${res.health_score}</span>
            <span style="font-size: 0.8rem; font-weight: 700; background: ${badgeColor}; color: #FFF; padding: 2px 8px; border-radius: var(--radius-full);">Grade ${res.health_grade}</span>
          </div>
        </div>
        <p style="font-size: 0.88rem; color: var(--text-secondary); margin-bottom: 16px;">${res.executive_summary}</p>
        <div style="display: flex; flex-direction: column; gap: 10px;">
    `;

    res.insights.forEach(item => {
      const icon = item.type === 'achievement' ? '🏆' : item.type === 'warning' ? '⚠️' : item.type === 'opportunity' ? '💡' : '🔮';
      html += `
        <div style="background: var(--bg-primary); border-radius: var(--radius-md); padding: 12px 16px; border: 1px solid var(--border-subtle);">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px;">
            <strong style="font-size: 0.86rem; color: var(--text-primary); display: flex; align-items: center; gap: 6px;">
              <span>${icon}</span> ${item.title}
            </strong>
            ${item.metric ? `<span class="badge badge-info">${item.metric}</span>` : ''}
          </div>
          <p style="font-size: 0.8rem; color: var(--text-secondary); margin-bottom: 4px;">${item.description}</p>
          <p style="font-size: 0.78rem; color: var(--brand-primary); font-weight: 600;">👉 ${item.actionable_recommendation}</p>
        </div>
      `;
    });

    html += `</div></div>`;
    container.innerHTML = html;
  } catch (err) {
    console.error('Failed to render insights:', err);
  }
}

export function initNavigation() {
  const links = document.querySelectorAll('.sidebar-nav .nav-link');
  const views = document.querySelectorAll('.spa-view');

  links.forEach(link => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const targetView = link.getAttribute('data-view');

      links.forEach(l => l.classList.remove('active'));
      link.classList.add('active');

      views.forEach(v => {
        if (v.id === targetView) {
          v.style.display = 'block';
        } else {
          v.style.display = 'none';
        }
      });

      // Update header title
      const titleEl = document.getElementById('view-title');
      if (titleEl) {
        titleEl.textContent = link.querySelector('span').textContent;
      }

      // Ensure Chart.js canvases resize cleanly and active tab refreshes when hidden tabs become visible
      window.dispatchEvent(new Event('resize'));
      window.dispatchEvent(new CustomEvent('finance:tabChanged', { detail: { viewId: targetView } }));
    });
  });
}
