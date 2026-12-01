import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';

export async function initGoals() {
  await loadGoalsList();
  setupGoalModal();
}

export async function loadGoalsList() {
  const container = document.getElementById('goals-container');
  if (!container) return;

  container.innerHTML = '<div style="text-align: center; padding: 32px; color: var(--text-muted);">Loading financial targets...</div>';

  try {
    const goals = await api.getGoals();

    if (goals.length === 0) {
      container.innerHTML = `
        <div style="grid-column: 1 / -1; text-align: center; padding: 48px; background: var(--bg-surface); border-radius: var(--radius-lg); border: 1px solid var(--border-subtle);">
          <div style="font-size: 2.8rem; margin-bottom: 12px;">🎯</div>
          <h4 style="font-weight: 700; font-size: 1.15rem; color: var(--text-primary); margin-bottom: 6px;">No Savings Goals Set Yet</h4>
          <p style="color: var(--text-muted); font-size: 0.88rem; max-width: 420px; margin: 0 auto 20px auto;">
            Track your progress toward an Emergency Fund, Vacation, or Major Investment. Our engine automatically calculates your completion date based on your net monthly savings velocity.
          </p>
          <button id="btn-empty-add-goal" class="btn btn-primary">+ Create First Goal</button>
        </div>
      `;
      const emptyBtn = document.getElementById('btn-empty-add-goal');
      if (emptyBtn) {
        emptyBtn.addEventListener('click', () => {
          document.getElementById('add-goal-modal').classList.add('active');
        });
      }
      return;
    }

    container.innerHTML = goals.map(g => {
      const isCompleted = g.on_track_status === 'completed';
      const statusBadge = isCompleted ? '<span class="badge badge-income">COMPLETED</span>'
        : g.on_track_status === 'ahead' ? '<span class="badge badge-income">AHEAD OF TARGET</span>'
        : g.on_track_status === 'on_track' ? '<span class="badge badge-info">ON TRACK</span>'
        : '<span class="badge badge-warning">BEHIND PACE</span>';

      const remainingAmt = Math.max(0, g.target_amount - g.current_amount);

      return `
        <div class="goal-card" style="background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: var(--radius-lg); padding: 22px; box-shadow: var(--shadow-sm); display: flex; flex-direction: column; gap: 14px;">
          <div style="display: flex; align-items: center; justify-content: space-between;">
            <div style="display: flex; align-items: center; gap: 10px;">
              <div style="width: 38px; height: 38px; border-radius: var(--radius-md); background: ${g.color}22; color: ${g.color}; display: flex; align-items: center; justify-content: center; font-size: 1.2rem;">
                🎯
              </div>
              <div>
                <h4 style="font-weight: 700; font-size: 1rem; color: var(--text-primary);">${g.title}</h4>
                <span style="font-size: 0.75rem; color: var(--text-muted);">${g.category}</span>
              </div>
            </div>
            ${statusBadge}
          </div>

          <div>
            <div style="display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px;">
              <span style="font-size: 1.45rem; font-weight: 800; color: var(--text-primary);">${formatCurrency(g.current_amount)}</span>
              <span style="font-size: 0.85rem; color: var(--text-muted);">Target: ${formatCurrency(g.target_amount)}</span>
            </div>
            
            <!-- Progress Bar -->
            <div style="width: 100%; height: 10px; background: var(--bg-primary); border-radius: var(--radius-full); overflow: hidden; border: 1px solid var(--border-subtle);">
              <div style="width: ${g.progress_percentage}%; height: 100%; background: linear-gradient(90deg, ${g.color}, var(--brand-accent)); border-radius: var(--radius-full); transition: width 0.5s ease;"></div>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--text-muted); margin-top: 4px;">
              <span>${g.progress_percentage}% achieved</span>
              <span>${formatCurrency(remainingAmt)} to go</span>
            </div>
          </div>

          <div style="background: var(--bg-primary); border-radius: var(--radius-md); padding: 10px 14px; border: 1px solid var(--border-subtle); display: flex; align-items: center; justify-content: space-between; font-size: 0.8rem;">
            <div>
              <div style="color: var(--text-muted);">Projected Completion</div>
              <strong style="color: var(--text-primary);">${g.projected_completion_date}</strong>
            </div>
            ${g.months_remaining !== null && g.months_remaining > 0 ? `
              <div style="text-align: right;">
                <div style="color: var(--text-muted);">ETA</div>
                <strong style="color: var(--brand-primary);">${g.months_remaining} months</strong>
              </div>
            ` : ''}
          </div>

          <div style="display: flex; align-items: center; justify-content: flex-end; gap: 8px; margin-top: 4px;">
            <button class="btn btn-secondary btn-sm btn-fund-goal" data-id="${g.id}" data-current="${g.current_amount}">+ Add Funds</button>
            <button class="btn btn-icon btn-sm btn-delete-goal" data-id="${g.id}" style="color: var(--color-danger);" title="Delete Goal">🗑️</button>
          </div>
        </div>
      `;
    }).join('');

    // Attach actions
    document.querySelectorAll('.btn-fund-goal').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const curr = parseFloat(btn.getAttribute('data-current'));
        const addAmt = prompt('Enter amount to contribute to this goal ($):');
        if (addAmt && !isNaN(parseFloat(addAmt)) && parseFloat(addAmt) > 0) {
          try {
            await api.updateGoal(id, { current_amount: curr + parseFloat(addAmt) });
            showToast('Goal funds updated!', 'success');
            await loadGoalsList();
          } catch (err) {
            showToast(err.message, 'error');
          }
        }
      });
    });

    document.querySelectorAll('.btn-delete-goal').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        if (confirm('Delete this goal?')) {
          try {
            await api.deleteGoal(id);
            showToast('Goal deleted.', 'info');
            await loadGoalsList();
          } catch (err) {
            showToast(err.message, 'error');
          }
        }
      });
    });

  } catch (err) {
    container.innerHTML = `<div style="color: var(--color-danger); padding: 24px;">Failed to load goals: ${err.message}</div>`;
  }
}

function setupGoalModal() {
  const openBtn = document.getElementById('btn-open-goal-modal');
  const closeBtn = document.getElementById('btn-close-goal-modal');
  const modal = document.getElementById('add-goal-modal');
  const form = document.getElementById('add-goal-form');

  if (openBtn && modal) {
    openBtn.addEventListener('click', () => modal.classList.add('active'));
  }

  if (closeBtn && modal) {
    closeBtn.addEventListener('click', () => modal.classList.remove('active'));
  }

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const title = document.getElementById('goal-title').value.trim();
      const targetAmount = parseFloat(document.getElementById('goal-target').value);
      const currentAmount = parseFloat(document.getElementById('goal-current').value || 0);
      const targetDate = document.getElementById('goal-date').value || null;
      const category = document.getElementById('goal-cat').value;

      try {
        await api.createGoal({
          title,
          target_amount: targetAmount,
          current_amount: currentAmount,
          target_date: targetDate,
          category
        });

        showToast('Savings target created!', 'success');
        modal.classList.remove('active');
        form.reset();
        await loadGoalsList();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
}
