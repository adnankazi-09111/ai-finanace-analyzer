/**
 * Shared 2D (Chart.js) / 3D (Three.js WebGL) graph visualization mode state
 * and clean HTML5 canvas context reset helper.
 */

const STORAGE_KEY = 'finance_graph_mode';

export function getGraphMode() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === '2d' ? '2d' : '3d';
  } catch (_) {
    return '3d';
  }
}

export function setGraphMode(mode) {
  const normalized = mode === '2d' ? '2d' : '3d';
  try {
    localStorage.setItem(STORAGE_KEY, normalized);
  } catch (_) {}
  syncGraphModeButtons(normalized);
  window.dispatchEvent(new CustomEvent('finance:graphModeChanged', { detail: { mode: normalized } }));
  return normalized;
}

export function syncGraphModeButtons(mode = getGraphMode()) {
  const btn2d = document.getElementById('btn-graph-2d');
  const btn3d = document.getElementById('btn-graph-3d');
  if (!btn2d || !btn3d) return;

  const is2d = mode === '2d';
  btn2d.setAttribute('aria-pressed', String(is2d));
  btn3d.setAttribute('aria-pressed', String(!is2d));

  btn2d.style.background = is2d ? 'linear-gradient(135deg, #4F46E5, #0284C7)' : 'transparent';
  btn2d.style.color = is2d ? '#FFFFFF' : 'var(--text-secondary)';
  btn2d.style.fontWeight = is2d ? '700' : '600';

  btn3d.style.background = !is2d ? 'linear-gradient(135deg, #4F46E5, #0284C7)' : 'transparent';
  btn3d.style.color = !is2d ? '#FFFFFF' : 'var(--text-secondary)';
  btn3d.style.fontWeight = !is2d ? '700' : '600';
}

export function initGraphModeToggle() {
  const btn2d = document.getElementById('btn-graph-2d');
  const btn3d = document.getElementById('btn-graph-3d');
  syncGraphModeButtons();
  if (btn2d) btn2d.addEventListener('click', () => setGraphMode('2d'));
  if (btn3d) btn3d.addEventListener('click', () => setGraphMode('3d'));
}

/**
 * Replaces a <canvas> node with a completely clean un-dimensioned <canvas> so switching
 * between WebGL (3D) and 2D Canvas (Chart.js) never inherits HiDPI dimensions or locks contexts.
 */
export function resetCanvasElement(canvas) {
  if (!canvas || !canvas.parentElement) return canvas;
  const parent = canvas.parentElement;
  parent.querySelectorAll('.chart-3d-tooltip, .chart-3d-legend').forEach((el) => el.remove());

  const fresh = document.createElement('canvas');
  if (canvas.id) fresh.id = canvas.id;
  if (canvas.className) fresh.className = canvas.className;
  fresh.style.display = 'block';
  fresh.style.width = '100%';
  fresh.style.height = '100%';
  fresh.style.cursor = 'default';
  parent.replaceChild(fresh, canvas);
  return fresh;
}
