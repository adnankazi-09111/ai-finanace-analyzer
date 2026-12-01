import { api } from './api.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';
import { render3DBacktestRibbon, destroy3DChart } from './charts_3d.js?v=20261129d';
import { getGraphMode, resetCanvasElement } from './charts_mode.js?v=20261129d';

let actualVsPredChart = null;
let _lastPredictionRes = null;

window.addEventListener('finance:graphModeChanged', () => {
  if (_lastPredictionRes) drawBacktestGraph(_lastPredictionRes);
});

export async function initMLViews() {
  await Promise.all([
    loadPredictionsView(),
    loadAnomaliesView(),
    loadClustersView()
  ]);
}

async function loadPredictionsView() {
  const container = document.getElementById('view-forecasting');
  const ctx = document.getElementById('actual-vs-pred-chart');
  const catForecastsEl = document.getElementById('category-forecast-list');
  if (!container) return;

  try {
    const res = await api.getPrediction();

    const predAmtEl = document.getElementById('pred-amount');
    const predLabelEl = document.getElementById('pred-label');
    const predConfEl = document.getElementById('pred-confidence');
    const predTrendEl = document.getElementById('pred-trend');
    const predModelDescEl = document.getElementById('pred-model-desc');
    const predMaeCompEl = document.getElementById('pred-mae-comparison');

    if (predAmtEl) predAmtEl.textContent = formatCurrency(res.predicted_next_month_expense);
    if (predLabelEl) predLabelEl.textContent = `Forecast for ${res.predicted_next_month_label}`;
    if (predConfEl) {
      const lvl = (res.confidence_level || 'low').toUpperCase();
      predConfEl.textContent = `${lvl} CONFIDENCE (${Math.round(res.confidence_score * 100)}%)`;
      predConfEl.className = `badge ${lvl === 'HIGH' ? 'badge-income' : lvl === 'MEDIUM' ? 'badge-info' : 'badge-warning'}`;
    }
    if (predModelDescEl) {
      predModelDescEl.textContent = res.confidence_note || res.model_used;
    }
    if (predMaeCompEl && Array.isArray(res.model_comparison) && res.model_comparison.length > 0) {
      predMaeCompEl.innerHTML = res.model_comparison.map(m => `
        <div style="padding: 6px 10px; border-radius: 8px; border: 1px solid ${m.is_selected ? 'rgba(56, 189, 248, 0.55)' : 'var(--border-subtle)'}; background: ${m.is_selected ? 'rgba(56, 189, 248, 0.12)' : 'var(--bg-primary)'}; font-size: 0.76rem;">
          <strong style="color: ${m.is_selected ? '#38BDF8' : 'var(--text-primary)'};">${m.model_name}${m.is_selected ? ' ✓' : ''}</strong>
          <span style="color: var(--text-muted); margin-left: 6px;">MAE: ${formatCurrency(m.mae)}</span>
          <span style="color: var(--text-secondary); margin-left: 6px;">(${formatCurrency(m.predicted_next_month)})</span>
        </div>
      `).join('');
    } else if (predMaeCompEl) {
      predMaeCompEl.innerHTML = '';
    }
    if (predTrendEl) {
      predTrendEl.textContent = res.trend_direction.toUpperCase();
      predTrendEl.className = `badge ${res.trend_direction === 'decreasing' ? 'badge-income' : res.trend_direction === 'increasing' ? 'badge-expense' : 'badge-info'}`;
    }

    _lastPredictionRes = res;
    drawBacktestGraph(res);

    // Render Category Projected Allocations
    if (catForecastsEl) {
      if (!res.category_forecasts || res.category_forecasts.length === 0) {
        catForecastsEl.innerHTML = '<div style="color: var(--text-muted); font-size: 0.85rem; padding: 16px;">Add or import expense transactions across 2+ months to generate per-category forecasts.</div>';
      } else {
        catForecastsEl.innerHTML = res.category_forecasts.map(c => `
          <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; background: var(--bg-primary); border-radius: var(--radius-md); border: 1px solid var(--border-subtle);">
            <div style="display: flex; align-items: center; gap: 8px;">
              <div style="width: 10px; height: 10px; border-radius: 50%; background: ${c.category_color};"></div>
              <strong style="font-size: 0.86rem;">${c.category_name}</strong>
            </div>
            <div style="text-align: right;">
              <div style="font-weight: 700; font-size: 0.88rem;">${formatCurrency(c.predicted_amount)}</div>
              <div style="font-size: 0.75rem; color: var(--text-muted);">${c.percentage_of_total.toFixed(1)}% of budget</div>
            </div>
          </div>
        `).join('');
      }
    }

  } catch (err) {
    console.error('Failed to load predictions:', err);
  }
}

function drawBacktestGraph(res) {
  const el = document.getElementById('actual-vs-pred-chart');
  if (!el || !res) return;
  const chartWrap = el.parentElement;
  if (chartWrap) {
    chartWrap.querySelectorAll('.chart-empty-state').forEach((n) => n.remove());
  }

  if (!res.actual_vs_predicted || res.actual_vs_predicted.length === 0) {
    el.style.display = 'none';
    if (chartWrap) {
      const emptyMsg = document.createElement('div');
      emptyMsg.className = 'chart-empty-state';
      emptyMsg.style.cssText = 'color: var(--text-muted); font-size: 0.85rem; padding: 32px 16px; text-align: center;';
      emptyMsg.textContent = 'Import or add expense transactions across 2+ months to compare Actual vs. Model Predicted spending.';
      chartWrap.appendChild(emptyMsg);
    }
    return;
  }

  if (actualVsPredChart) {
    actualVsPredChart.destroy();
    actualVsPredChart = null;
  }
  destroy3DChart('backtest');
  const canvas = resetCanvasElement(el);

  if (getGraphMode() === '2d' && typeof Chart !== 'undefined') {
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    const tickColor = isLight ? '#475569' : '#CBD5E1';
    const gridColor = isLight ? 'rgba(148, 163, 184, 0.22)' : 'rgba(148, 163, 184, 0.14)';
    const legendColor = isLight ? '#1E293B' : '#E2E8F0';

    actualVsPredChart = new Chart(canvas, {
      type: 'line',
      data: {
        labels: res.actual_vs_predicted.map((b) => b.month_label),
        datasets: [
          {
            label: 'Actual Spend',
            data: res.actual_vs_predicted.map((b) => b.actual_expense),
            borderColor: '#38BDF8',
            backgroundColor: 'rgba(56, 189, 248, 0.18)',
            fill: true,
            tension: 0.3,
            pointRadius: 4,
          },
          {
            label: 'Model Predicted',
            data: res.actual_vs_predicted.map((b) => b.predicted_expense),
            borderColor: '#818CF8',
            borderDash: [6, 4],
            fill: false,
            tension: 0.3,
            pointRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: legendColor } },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.parsed.y)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: tickColor }, grid: { color: gridColor } },
          y: {
            ticks: {
              color: tickColor,
              callback: (v) => formatCurrency(v),
            },
            grid: { color: gridColor },
          },
        },
      },
    });
  } else {
    render3DBacktestRibbon(canvas, res.actual_vs_predicted, formatCurrency);
  }
}

async function loadAnomaliesView() {
  const container = document.getElementById('anomalies-list-container');
  const countEl = document.getElementById('anomalies-count-badge');
  if (!container) return;

  try {
    const res = await api.getAnomalies();
    if (countEl) countEl.textContent = `${res.total_anomalies_detected} Flagged`;

    if (res.anomalies.length === 0) {
      container.innerHTML = `
        <div style="text-align: center; padding: 48px; background: var(--bg-surface); border-radius: var(--radius-lg); border: 1px solid var(--border-subtle);">
          <div style="font-size: 2.5rem; margin-bottom: 8px;">🛡️</div>
          <h4 style="font-weight: 700; font-size: 1.1rem; color: var(--text-primary);">Zero Outliers Detected</h4>
          <p style="color: var(--text-muted); font-size: 0.88rem; margin-top: 4px;">Isolation Forest analyzed ${res.total_transactions_analyzed} transactions with normal variance.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = res.anomalies.map(a => `
      <div class="anomaly-card">
        <div class="anomaly-left">
          <div style="display: flex; align-items: center; gap: 8px;">
            <strong style="font-size: 0.95rem; color: var(--text-primary);">${a.description}</strong>
            <span class="badge" style="background: ${a.category_color}22; color: ${a.category_color};">${a.category_name}</span>
            <span class="badge ${a.severity === 'high' ? 'badge-expense' : 'badge-warning'}">${a.severity.toUpperCase()} PRIORITY</span>
          </div>
          <div style="font-size: 0.82rem; color: var(--text-secondary); margin-top: 4px;">
            📅 ${a.date} &nbsp;•&nbsp; <strong>AI Reason:</strong> ${a.reason}
          </div>
        </div>
        <div style="text-align: right; min-width: 130px;">
          <div style="font-size: 1.25rem; font-weight: 800; color: var(--color-danger);">${formatCurrency(a.amount)}</div>
          <div style="font-size: 0.75rem; color: var(--text-muted);">Anomaly Score: ${Math.round(a.anomaly_score * 100)}%</div>
        </div>
      </div>
    `).join('');

  } catch (err) {
    console.error('Failed to load anomalies:', err);
  }
}

async function loadClustersView() {
  const container = document.getElementById('clusters-container');
  const summaryEl = document.getElementById('clusters-summary-text');
  if (!container) return;

  try {
    const res = await api.getClusters();
    if (summaryEl) summaryEl.textContent = res.summary_insight;

    container.innerHTML = res.clusters.map((c, idx) => {
      const gradient = idx === 0
        ? 'linear-gradient(135deg, rgba(79, 70, 229, 0.22), rgba(15, 23, 42, 0.92))'
        : 'rgba(15, 23, 42, 0.85)';

      return `
        <div class="cluster-card" style="background: ${gradient}; border-color: ${idx === 0 ? 'rgba(99, 102, 241, 0.45)' : 'var(--border-subtle)'};">
          <div style="display: flex; align-items: center; justify-content: space-between;">
            <span class="badge badge-info">Cluster #${idx + 1}</span>
            <span style="font-size: 0.8rem; font-weight: 700; color: var(--brand-primary);">${c.percentage_of_total_spend.toFixed(1)}% of total outflow</span>
          </div>
          <h4 style="font-size: 1.1rem; font-weight: 800; color: var(--text-primary);">${c.name}</h4>
          <p style="font-size: 0.85rem; color: var(--text-secondary);">${c.description}</p>
          
          <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 0; border-top: 1px solid var(--border-subtle); border-bottom: 1px solid var(--border-subtle); margin: 6px 0;">
            <div>
              <div style="font-size: 0.75rem; color: var(--text-muted);">Total Spend</div>
              <div style="font-weight: 700; font-size: 0.95rem;">${formatCurrency(c.total_spent)}</div>
            </div>
            <div>
              <div style="font-size: 0.75rem; color: var(--text-muted);">Avg Ticket</div>
              <div style="font-weight: 700; font-size: 0.95rem;">${formatCurrency(c.avg_amount)}</div>
            </div>
            <div>
              <div style="font-size: 0.75rem; color: var(--text-muted);">Count</div>
              <div style="font-weight: 700; font-size: 0.95rem;">${c.transaction_count} txns</div>
            </div>
          </div>

          <div style="display: flex; flex-direction: column; gap: 4px;">
            <div style="font-size: 0.75rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase;">Key Characteristics:</div>
            ${c.key_characteristics.map(ch => `<div style="font-size: 0.8rem; color: var(--text-secondary);">• ${ch}</div>`).join('')}
          </div>
        </div>
      `;
    }).join('');

  } catch (err) {
    console.error('Failed to load clusters:', err);
  }
}
