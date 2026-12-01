import { api } from './api.js?v=20261129d';
import { formatCurrency } from './dashboard.js?v=20261129d';

let debounceTimer = null;

export function initSimulator() {
  const diningSlider = document.getElementById('sim-dining');
  const shoppingSlider = document.getElementById('sim-shopping');
  const entSlider = document.getElementById('sim-ent');
  const incomeSlider = document.getElementById('sim-income');

  if (!diningSlider) return;

  const updateSim = () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(runSimulation, 150);
  };

  [diningSlider, shoppingSlider, entSlider, incomeSlider].forEach(slider => {
    if (slider) {
      slider.addEventListener('input', (e) => {
        const valSpan = document.getElementById(`${e.target.id}-val`);
        if (valSpan) {
          if (e.target.id === 'sim-income') {
            const val = parseFloat(e.target.value);
            valSpan.textContent = val >= 0 ? `+$${val}` : `-$${Math.abs(val)}`;
          } else {
            valSpan.textContent = `-${e.target.value}%`;
          }
        }
        updateSim();
      });
    }
  });

  // Run initial simulation
  runSimulation();
}

async function runSimulation() {
  const diningCut = parseFloat(document.getElementById('sim-dining')?.value || 0);
  const shoppingCut = parseFloat(document.getElementById('sim-shopping')?.value || 0);
  const entCut = parseFloat(document.getElementById('sim-ent')?.value || 0);
  const incomeChange = parseFloat(document.getElementById('sim-income')?.value || 0);

  try {
    const res = await api.simulateScenario({
      dining_cut_pct: diningCut,
      shopping_cut_pct: shoppingCut,
      entertainment_cut_pct: entCut,
      income_change: incomeChange
    });

    const expEl = document.getElementById('sim-res-expense');
    const monthlyBoostEl = document.getElementById('sim-res-monthly-boost');
    const annualBoostEl = document.getElementById('sim-res-annual-boost');
    const rateEl = document.getElementById('sim-res-rate');
    const fundEl = document.getElementById('sim-res-fund');
    const recEl = document.getElementById('sim-res-rec');

    if (expEl) expEl.textContent = formatCurrency(res.simulated_expense);
    if (monthlyBoostEl) monthlyBoostEl.textContent = `+${formatCurrency(res.monthly_savings_boost)}/mo`;
    if (annualBoostEl) annualBoostEl.textContent = `+${formatCurrency(res.annual_savings_boost)}/yr`;
    if (rateEl) rateEl.textContent = `${res.simulated_savings_rate.toFixed(1)}%`;
    if (fundEl) fundEl.textContent = res.months_saved_to_10k_goal > 0 ? `Accelerates 10k fund by ${res.months_saved_to_10k_goal} months` : 'Maintain steady target';
    if (recEl) recEl.textContent = res.ai_recommendation;

  } catch (err) {
    console.error('Failed to run simulation:', err);
  }
}
