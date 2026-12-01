/**
 * Interactive Three.js 3D WebGL Financial Charts Engine
 * Renders draggable 3D extruded bars, 3D exploded donut rings,
 * 3D isometric velocity waves, and 3D dual-tube backtesting graphs
 * with raycast hover tooltips & clean numeric legends.
 */

const _activeCharts = new Map();
let _globalPaused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function destroy3DChart(key) {
  if (_activeCharts.has(key)) {
    _activeCharts.get(key).destroy();
    _activeCharts.delete(key);
  }
}

window.addEventListener('finance:toggle3d', (e) => {
  _globalPaused = Boolean(e.detail?.paused);
  _activeCharts.forEach((ctrl) => ctrl.setPaused(_globalPaused));
});

function ensureContainerOverlay(canvas) {
  const parent = canvas.parentElement;
  if (!parent) return { tooltip: null, legend: null };
  parent.style.position = 'relative';

  let tooltip = parent.querySelector('.chart-3d-tooltip');
  if (!tooltip) {
    tooltip = document.createElement('div');
    tooltip.className = 'chart-3d-tooltip';
    tooltip.style.cssText =
      'position:absolute; top:8px; left:10px; z-index:8; pointer-events:none; padding:6px 11px; border-radius:9999px; font-size:0.75rem; font-weight:700; color:#F8FAFC; background:rgba(6,10,22,0.88); border:1px solid rgba(0,212,255,0.45); backdrop-filter:blur(10px); box-shadow:0 6px 18px rgba(0,0,0,0.45); opacity:0; transition:opacity 0.15s ease;';
    parent.appendChild(tooltip);
  }

  let legend = parent.querySelector('.chart-3d-legend');
  if (!legend) {
    legend = document.createElement('div');
    legend.className = 'chart-3d-legend';
    legend.style.cssText =
      'position:absolute; bottom:4px; left:6px; right:6px; z-index:6; display:flex; flex-wrap:wrap; justify-content:center; gap:8px; pointer-events:none; font-size:0.7rem; color:#CBD5E1;';
    parent.appendChild(legend);
  }

  return { tooltip, legend };
}

function draw2DChartFallback(canvas, text) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const w = (canvas.width = canvas.clientWidth || 400);
  const h = (canvas.height = canvas.clientHeight || 260);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#94A3B8';
  ctx.font = '13px Inter, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(text, w / 2, h / 2);
}

function setupSceneController(canvas, key, { camPos, initialRotX = 0.25, initialRotY = -0.35 }) {
  if (_activeCharts.has(key)) {
    _activeCharts.get(key).destroy();
    _activeCharts.delete(key);
  }

  if (typeof THREE === 'undefined') {
    draw2DChartFallback(canvas, '3D WebGL Chart');
    return null;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (_) {
    draw2DChartFallback(canvas, '3D WebGL unavailable');
    return null;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(camPos[0], camPos[1], camPos[2]);
  camera.lookAt(0, 0.4, 0);

  // Studio Lights (Warm coral key + cool cyan fill)
  scene.add(new THREE.AmbientLight(0xdbeafe, 0.85));
  const keyLight = new THREE.DirectionalLight(0xff8a4c, 1.35);
  keyLight.position.set(5, 8, 6);
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0x00d4ff, 1.25);
  rimLight.position.set(-6, 5, -5);
  scene.add(rimLight);

  const root = new THREE.Group();
  root.rotation.x = initialRotX;
  root.rotation.y = initialRotY;
  scene.add(root);

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2(-9, -9);
  let interactables = [];
  let hoveredMesh = null;
  let dragging = false;
  let prevX = 0;
  let prevY = 0;
  let paused = _globalPaused;
  let rafId = null;

  const { tooltip, legend } = ensureContainerOverlay(canvas);
  canvas.style.cursor = 'grab';
  canvas.style.display = 'block';

  const resize = () => {
    const parent = canvas.parentElement;
    const w = parent ? parent.clientWidth : (canvas.clientWidth || 420);
    const h = parent ? parent.clientHeight : (canvas.clientHeight || 280);
    if (w <= 0 || h <= 0) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  window.addEventListener('resize', resize);

  const onDown = (e) => {
    dragging = true;
    prevX = e.clientX;
    prevY = e.clientY;
    canvas.style.cursor = 'grabbing';
  };
  const onUp = () => {
    dragging = false;
    canvas.style.cursor = 'grab';
  };
  const onMove = (e) => {
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((e.clientX - rect.left) / Math.max(rect.width, 1)) * 2 - 1;
    pointer.y = -((e.clientY - rect.top) / Math.max(rect.height, 1)) * 2 + 1;

    if (dragging) {
      root.rotation.y += (e.clientX - prevX) * 0.008;
      root.rotation.x = Math.max(-0.45, Math.min(0.85, root.rotation.x + (e.clientY - prevY) * 0.006));
      prevX = e.clientX;
      prevY = e.clientY;
      if (paused) renderOnce();
    } else if (paused) {
      checkHover();
      renderOnce();
    }
  };
  const onLeave = () => {
    dragging = false;
    pointer.set(-9, -9);
    if (tooltip) tooltip.style.opacity = '0';
    if (hoveredMesh && hoveredMesh.userData.onHover) hoveredMesh.userData.onHover(false);
    hoveredMesh = null;
  };

  canvas.addEventListener('pointerdown', onDown);
  window.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerleave', onLeave);

  function checkHover() {
    if (!interactables.length) return;
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(interactables, false);
    const next = hits.length > 0 ? hits[0].object : null;
    if (next !== hoveredMesh) {
      if (hoveredMesh && hoveredMesh.userData.onHover) hoveredMesh.userData.onHover(false);
      hoveredMesh = next;
      if (hoveredMesh && hoveredMesh.userData.onHover) hoveredMesh.userData.onHover(true);
    }
    if (tooltip) {
      if (hoveredMesh && hoveredMesh.userData.label) {
        tooltip.textContent = hoveredMesh.userData.label;
        tooltip.style.opacity = '1';
      } else {
        tooltip.style.opacity = '0';
      }
    }
  }

  let onTickCallback = null;
  let lastTs = performance.now();

  function renderOnce() {
    renderer.render(scene, camera);
  }

  function loop(now) {
    const dt = Math.min((now - lastTs) / 1000, 0.05);
    lastTs = now;
    if (!paused) {
      if (!dragging) root.rotation.y += dt * 0.12;
      if (onTickCallback) onTickCallback(dt, now * 0.001);
      checkHover();
    }
    renderOnce();
    if (!paused) {
      rafId = requestAnimationFrame(loop);
    } else {
      rafId = null;
    }
  }

  const ctrl = {
    scene,
    root,
    legend,
    setInteractables(list) {
      interactables = list;
    },
    onTick(fn) {
      onTickCallback = fn;
    },
    setPaused(next) {
      paused = Boolean(next);
      if (paused && rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!paused && !rafId) {
        lastTs = performance.now();
        rafId = requestAnimationFrame(loop);
      }
    },
    start() {
      resize();
      if (onTickCallback) onTickCallback(0.016, performance.now() * 0.001);
      renderOnce();
      if (!paused) rafId = requestAnimationFrame(loop);
    },
    destroy() {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
      canvas.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerleave', onLeave);
      scene.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) {
          if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
          else obj.material.dispose();
        }
      });
      renderer.dispose();
    },
  };

  _activeCharts.set(key, ctrl);
  return ctrl;
}

/** 1. 3D Monthly Cash Flow Twin Bars */
export function render3DCashflowBars(canvas, data, currency, formatCurrency) {
  const ctrl = setupSceneController(canvas, 'cashflow', { camPos: [0, 3.6, 8.2], initialRotX: 0.2, initialRotY: -0.25 });
  if (!ctrl) return;
  const { root, legend } = ctrl;

  const grid = new THREE.GridHelper(9, 12, 0x38bdf8, 0x1e293b);
  grid.position.y = -1.2;
  root.add(grid);

  if (!data || data.length === 0) {
    if (legend) legend.textContent = 'Add transactions to render 3D Cash Flow pillars';
    ctrl.start();
    return;
  }

  const maxVal = Math.max(1, ...data.flatMap((d) => [d.total_income, d.total_expense]));
  const spacing = Math.min(1.5, 6.2 / Math.max(data.length, 1));
  const offset = ((data.length - 1) * spacing) / 2;
  const interactables = [];

  data.forEach((d, idx) => {
    const xBase = idx * spacing - offset;

    const specs = [
      { val: d.total_income, dx: -0.18, color: 0x10b981, emissive: 0x059669, tag: 'Income' },
      { val: d.total_expense, dx: 0.18, color: 0xff5e1a, emissive: 0xc2410c, tag: 'Expense' },
    ];

    specs.forEach((sp) => {
      const targetH = Math.max(0.12, (sp.val / maxVal) * 3.1);
      const geom = new THREE.BoxGeometry(0.3, 1, 0.34);
      const mat = new THREE.MeshStandardMaterial({
        color: sp.color,
        emissive: sp.emissive,
        emissiveIntensity: 0.35,
        roughness: 0.25,
        metalness: 0.45,
        transparent: true,
        opacity: 0.92,
      });
      const bar = new THREE.Mesh(geom, mat);
      bar.position.set(xBase + sp.dx, -1.2 + targetH / 2, 0);
      bar.scale.set(1, targetH, 1);
      bar.userData = {
        label: `${d.month_label} • ${sp.tag}: ${formatCurrency(sp.val, currency)}`,
        baseEmissive: 0.35,
        onHover(active) {
          bar.material.emissiveIntensity = active ? 0.95 : 0.35;
          bar.scale.x = active ? 1.18 : 1.0;
          bar.scale.z = active ? 1.18 : 1.0;
        },
      };
      root.add(bar);
      interactables.push(bar);
    });
  });

  if (legend) {
    legend.innerHTML =
      `<span style="color:#10B981;">■ Income</span> <span style="color:#FF5E1A;">■ Expenses</span> • ${data.map((d) => d.month_label).join(' · ')} <span style="opacity:.7;">(Drag 3D)</span>`;
  }

  ctrl.setInteractables(interactables);
  ctrl.start();
}

/** 2. 3D Extruded Category Donut Ring */
export function render3DCategoryTorus(canvas, categories, formatCurrency) {
  const ctrl = setupSceneController(canvas, 'category', { camPos: [0, 3.3, 6.2], initialRotX: 0.45, initialRotY: 0.15 });
  if (!ctrl) return;
  const { root, legend } = ctrl;

  if (!categories || categories.length === 0) {
    if (legend) legend.textContent = 'No expense categories yet';
    ctrl.start();
    return;
  }

  const total = categories.reduce((acc, c) => acc + c.total_amount, 0) || 1;
  let angle = 0;
  const interactables = [];

  categories.forEach((cat) => {
    const sliceAngle = Math.max(0.06, (cat.total_amount / total) * Math.PI * 2);
    const gap = Math.min(0.03, sliceAngle * 0.12);

    const shape = new THREE.Shape();
    const outerR = 2.0;
    const innerR = 1.05;
    const startA = angle + gap / 2;
    const endA = angle + sliceAngle - gap / 2;

    shape.absarc(0, 0, outerR, startA, endA, false);
    shape.lineTo(Math.cos(endA) * innerR, Math.sin(endA) * innerR);
    shape.absarc(0, 0, innerR, endA, startA, true);
    shape.closePath();

    const geom = new THREE.ExtrudeGeometry(shape, {
      depth: 0.55,
      bevelEnabled: true,
      bevelThickness: 0.06,
      bevelSize: 0.05,
      bevelSegments: 2,
      curveSegments: 24,
    });
    geom.rotateX(-Math.PI / 2);

    const col = new THREE.Color(cat.category_color || '#38BDF8');
    const mat = new THREE.MeshStandardMaterial({
      color: col,
      emissive: col,
      emissiveIntensity: 0.25,
      roughness: 0.25,
      metalness: 0.4,
    });

    const mesh = new THREE.Mesh(geom, mat);
    mesh.position.y = 0.15;
    const midAngle = (startA + endA) / 2;
    mesh.userData = {
      label: `${cat.category_name}: ${formatCurrency(cat.total_amount)} (${cat.percentage_of_total.toFixed(1)}%)`,
      onHover(active) {
        const pull = active ? 0.22 : 0;
        mesh.position.x = Math.cos(midAngle) * pull;
        mesh.position.z = -Math.sin(midAngle) * pull;
        mesh.position.y = active ? 0.32 : 0.15;
        mesh.material.emissiveIntensity = active ? 0.78 : 0.25;
      },
    };
    root.add(mesh);
    interactables.push(mesh);

    angle += sliceAngle;
  });

  if (legend) {
    legend.innerHTML =
      categories
        .slice(0, 4)
        .map((c) => `<span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:50%;background:${c.category_color};display:inline-block;"></i>${c.category_name}</span>`)
        .join(' ') + ' <span style="opacity:.7;">(Drag 3D)</span>';
  }

  ctrl.setInteractables(interactables);
  ctrl.start();
}

/** 3. 3D Spending Velocity Wave Terrain */
export function render3DVelocityWave(canvas, trend, currency, formatCurrency) {
  const ctrl = setupSceneController(canvas, 'velocity', { camPos: [0, 3.0, 7.6], initialRotX: 0.18, initialRotY: -0.22 });
  if (!ctrl) return;
  const { root, legend } = ctrl;

  const grid = new THREE.GridHelper(9, 14, 0x00d4ff, 0x1e293b);
  grid.position.y = -1.1;
  root.add(grid);

  if (!trend || trend.length === 0) {
    ctrl.start();
    return;
  }

  const maxVal = Math.max(1, ...trend.map((d) => d.amount));
  const width = 6.8;
  const pts = trend.map((d, i) => {
    const x = (i / Math.max(trend.length - 1, 1)) * width - width / 2;
    const y = -1.0 + (d.amount / maxVal) * 2.8;
    const z = Math.sin(i * 0.35) * 0.25;
    return new THREE.Vector3(x, y, z);
  });

  const curve = new THREE.CatmullRomCurve3(pts);
  const tubeGeom = new THREE.TubeGeometry(curve, 64, 0.075, 10, false);
  const tubeMat = new THREE.MeshStandardMaterial({
    color: 0x00d4ff,
    emissive: 0x4f46e5,
    emissiveIntensity: 0.65,
    roughness: 0.2,
    metalness: 0.5,
  });
  root.add(new THREE.Mesh(tubeGeom, tubeMat));

  // Translucent neon ribbon beneath spline
  const interactables = [];
  trend.forEach((d, i) => {
    const p = pts[i];
    if (d.amount <= 0 && i % 4 !== 0) return;
    const h = Math.max(0.08, p.y - (-1.1));
    const pillar = new THREE.Mesh(
      new THREE.CylinderGeometry(0.055, 0.055, h, 10),
      new THREE.MeshStandardMaterial({
        color: d.amount > maxVal * 0.6 ? 0xff5e1a : 0x38bdf8,
        emissive: d.amount > maxVal * 0.6 ? 0xff4d00 : 0x0284c7,
        emissiveIntensity: 0.4,
        transparent: true,
        opacity: 0.86,
      })
    );
    pillar.position.set(p.x, -1.1 + h / 2, p.z);
    pillar.userData = {
      label: `${d.date}: ${formatCurrency(d.amount, currency)}`,
      onHover(active) {
        pillar.scale.set(active ? 1.5 : 1, 1, active ? 1.5 : 1);
        pillar.material.emissiveIntensity = active ? 1.0 : 0.4;
      },
    };
    root.add(pillar);
    interactables.push(pillar);
  });

  if (legend) {
    legend.innerHTML = `<span style="color:#38BDF8;">● Daily Velocity Spline</span> <span style="color:#FF5E1A;">■ Spend Spikes</span> <span style="opacity:.7;">(Drag 3D)</span>`;
  }

  ctrl.setInteractables(interactables);
  ctrl.start();
}

/** 4. 3D Dual-Tube Ridge Backtesting Graph */
export function render3DBacktestRibbon(canvas, backtests, formatCurrency) {
  const ctrl = setupSceneController(canvas, 'backtest', { camPos: [0, 3.0, 7.6], initialRotX: 0.2, initialRotY: -0.2 });
  if (!ctrl) return;
  const { root, legend } = ctrl;

  const grid = new THREE.GridHelper(8.4, 12, 0x6366f1, 0x1e293b);
  grid.position.y = -1.1;
  root.add(grid);

  if (!backtests || backtests.length === 0) return;

  const maxVal = Math.max(1, ...backtests.flatMap((b) => [b.actual_expense, b.predicted_expense]));
  const span = Math.min(5.6, Math.max(2.6, backtests.length * 1.4));
  const actPts = [];
  const predPts = [];
  const interactables = [];

  backtests.forEach((b, idx) => {
    const x = backtests.length === 1 ? 0 : (idx / (backtests.length - 1)) * span - span / 2;
    const yAct = -1.0 + (b.actual_expense / maxVal) * 2.8;
    const yPred = -1.0 + (b.predicted_expense / maxVal) * 2.8;
    actPts.push(new THREE.Vector3(x, yAct, 0.55));
    predPts.push(new THREE.Vector3(x, yPred, -0.55));

    const addNode = (pos, colorHex, emissiveHex, tag, val) => {
      const sphere = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 18, 18),
        new THREE.MeshStandardMaterial({ color: colorHex, emissive: emissiveHex, emissiveIntensity: 0.55 })
      );
      sphere.position.copy(pos);
      sphere.userData = {
        label: `${b.month_label} • ${tag}: ${formatCurrency(val)}`,
        onHover(active) {
          sphere.scale.setScalar(active ? 1.45 : 1.0);
        },
      };
      root.add(sphere);
      interactables.push(sphere);
    };

    addNode(actPts[idx], 0x10b981, 0x059669, 'Actual', b.actual_expense);
    addNode(predPts[idx], 0x00d4ff, 0x4f46e5, 'Ridge Predicted', b.predicted_expense);
  });

  if (actPts.length >= 2) {
    const actTube = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(actPts), 40, 0.065, 10, false),
      new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x059669, emissiveIntensity: 0.45 })
    );
    const predTube = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(predPts), 40, 0.065, 10, false),
      new THREE.MeshStandardMaterial({ color: 0x00d4ff, emissive: 0x6366f1, emissiveIntensity: 0.55 })
    );
    root.add(actTube, predTube);
  }

  if (legend) {
    legend.innerHTML =
      `<span style="color:#10B981;">● Actual</span> <span style="color:#00D4FF;">● Ridge Predicted</span> • ${backtests.map((b) => b.month_label).join(' · ')} <span style="opacity:.7;">(Drag 3D)</span>`;
  }

  ctrl.setInteractables(interactables);
  ctrl.start();
}
