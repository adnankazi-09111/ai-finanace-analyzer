/**
 * Three.js Custom GLSL WebGL Plasma Neural Sphere & Spatial Backdrop
 * Inspired by high-contrast fiery-coral to electric-cyan WebGL energy shells.
 */

const SIMPLEX_GLSL = /* glsl */ `
  vec4 permute(vec4 x){return mod(((x*34.0)+1.0)*x, 289.0);}
  vec4 taylorInvSqrt(vec4 r){return 1.79284291400159 - 0.85373472095314 * r;}

  float snoise(vec3 v){
    const vec2 C = vec2(1.0/6.0, 1.0/3.0);
    const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
    vec3 i  = floor(v + dot(v, C.yyy));
    vec3 x0 = v - i + dot(i, C.xxx);
    vec3 g = step(x0.yzx, x0.xyz);
    vec3 l = 1.0 - g;
    vec3 i1 = min(g.xyz, l.zxy);
    vec3 i2 = max(g.xyz, l.zxy);
    vec3 x1 = x0 - i1 + C.xxx;
    vec3 x2 = x0 - i2 + C.yyy;
    vec3 x3 = x0 - D.yyy;
    i = mod(i, 289.0);
    vec4 p = permute(permute(permute(
              i.z + vec4(0.0, i1.z, i2.z, 1.0))
            + i.y + vec4(0.0, i1.y, i2.y, 1.0))
            + i.x + vec4(0.0, i1.x, i2.x, 1.0));
    float n_ = 0.142857142857;
    vec3 ns = n_ * D.wyz - D.xzx;
    vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
    vec4 x_ = floor(j * ns.z);
    vec4 y_ = floor(j - 7.0 * x_);
    vec4 x = x_ * ns.x + ns.yyyy;
    vec4 y = y_ * ns.x + ns.yyyy;
    vec4 h = 1.0 - abs(x) - abs(y);
    vec4 b0 = vec4(x.xy, y.xy);
    vec4 b1 = vec4(x.zw, y.zw);
    vec4 s0 = floor(b0)*2.0 + 1.0;
    vec4 s1 = floor(b1)*2.0 + 1.0;
    vec4 sh = -step(h, vec4(0.0));
    vec4 a0 = b0.xzyw + s0.xzyw*sh.xxyy;
    vec4 a1 = b1.xzyw + s1.xzyw*sh.zzww;
    vec3 p0 = vec3(a0.xy,h.x);
    vec3 p1 = vec3(a0.zw,h.y);
    vec3 p2 = vec3(a1.xy,h.z);
    vec3 p3 = vec3(a1.zw,h.w);
    vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
    p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
    vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
    m = m * m;
    return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
  }

  float fbmNoise(vec3 p) {
    float v = 0.0;
    float amp = 0.6;
    for (int i = 0; i < 3; i++) {
      v += amp * snoise(p);
      p = p * 2.02 + vec3(1.7, 9.2, 4.3);
      amp *= 0.48;
    }
    return v;
  }
`;

const LINE_VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uAmp;
  uniform float uFreq;
  uniform float uPulse;
  uniform vec2 uPointer;

  varying float vDisp;
  varying float vY;
  varying float vFresnel;

  ${SIMPLEX_GLSL}

  void main() {
    vec3 dir = normalize(position);
    float n1 = fbmNoise(dir * uFreq + vec3(uTime * 0.24, -uTime * 0.18, uTime * 0.14));
    float ripple = sin(length(dir.xy - uPointer * 0.85) * 9.0 - uTime * 3.8) * uPulse * 0.28;
    float disp = n1 * uAmp + ripple;

    vec3 displaced = dir * (length(position) + disp);
    vec4 mvPos = modelViewMatrix * vec4(displaced, 1.0);
    vec3 viewNormal = normalize(normalMatrix * dir);
    vec3 viewDir = normalize(-mvPos.xyz);

    vFresnel = pow(1.0 - clamp(abs(dot(viewNormal, viewDir)), 0.0, 1.0), 1.65);
    vDisp = disp;
    vY = dir.y;

    gl_Position = projectionMatrix * mvPos;
  }
`;

const LINE_FRAGMENT_SHADER = /* glsl */ `
  precision highp float;
  uniform float uOpacity;
  uniform float uWarmthShift;

  varying float vDisp;
  varying float vY;
  varying float vFresnel;

  void main() {
    vec3 deepCyan   = vec3(0.02, 0.62, 1.00);
    vec3 brightCyan = vec3(0.22, 0.90, 1.00);
    vec3 violetCore = vec3(0.60, 0.25, 0.96);
    vec3 fieryCoral = vec3(1.00, 0.29, 0.04);
    vec3 goldEmber  = vec3(1.00, 0.66, 0.22);

    float t = clamp((vY + 0.85 + uWarmthShift) * 0.58 + vDisp * 0.5, 0.0, 1.0);

    vec3 cool = mix(deepCyan, brightCyan, clamp(vFresnel * 1.15, 0.0, 1.0));
    vec3 mid  = mix(cool, violetCore, smoothstep(0.22, 0.52, t));
    vec3 warm = mix(fieryCoral, goldEmber, clamp(vFresnel + max(vDisp, 0.0) * 1.4, 0.0, 1.0));
    vec3 col  = mix(mid, warm, smoothstep(0.45, 0.82, t));

    // Incandescent highlight on outer plasma rim
    float rim = 0.22 + vFresnel * 1.25 + clamp(vDisp * 1.1, 0.0, 0.55);
    float alpha = clamp(uOpacity * (0.28 + vFresnel * 1.1), 0.08, 0.96);
    gl_FragColor = vec4(col * rim, alpha);
  }
`;

const POINT_VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uAmp;
  uniform float uFreq;
  uniform float uPulse;
  uniform float uPointSize;

  varying float vY;
  varying float vDisp;

  ${SIMPLEX_GLSL}

  void main() {
    vec3 dir = normalize(position);
    float n = fbmNoise(dir * (uFreq * 1.08) + vec3(uTime * 0.24, -uTime * 0.18, uTime * 0.14));
    float disp = n * uAmp * 1.12 + uPulse * 0.22;
    vec3 displaced = dir * (length(position) + disp);

    vY = dir.y;
    vDisp = disp;

    vec4 mvPos = modelViewMatrix * vec4(displaced, 1.0);
    gl_PointSize = uPointSize * (4.5 / max(-mvPos.z, 1.2));
    gl_Position = projectionMatrix * mvPos;
  }
`;

const POINT_FRAGMENT_SHADER = /* glsl */ `
  precision highp float;
  uniform float uOpacity;
  varying float vY;
  varying float vDisp;

  void main() {
    vec2 c = gl_PointCoord - vec2(0.5);
    float r = length(c);
    if (r > 0.5) discard;
    float glow = exp(-r * r * 14.0);

    float t = clamp((vY + 0.85) * 0.58 + vDisp * 0.5, 0.0, 1.0);
    vec3 cyan = vec3(0.18, 0.86, 1.0);
    vec3 amber = vec3(1.0, 0.42, 0.08);
    vec3 col = mix(cyan, amber, smoothstep(0.38, 0.78, t));

    gl_FragColor = vec4(col * 1.35, glow * uOpacity);
  }
`;

function buildSphereLineContours(radius, latCount, lonCount, segmentsPerRing) {
  const positions = [];

  // Latitude rings
  for (let i = 1; i < latCount; i++) {
    const phi = (i / latCount) * Math.PI;
    const y = Math.cos(phi) * radius;
    const r = Math.sin(phi) * radius;
    for (let j = 0; j < segmentsPerRing; j++) {
      const a0 = (j / segmentsPerRing) * Math.PI * 2;
      const a1 = ((j + 1) / segmentsPerRing) * Math.PI * 2;
      positions.push(
        Math.cos(a0) * r, y, Math.sin(a0) * r,
        Math.cos(a1) * r, y, Math.sin(a1) * r
      );
    }
  }

  // Meridian contours
  for (let k = 0; k < lonCount; k++) {
    const theta = (k / lonCount) * Math.PI * 2;
    const cosT = Math.cos(theta);
    const sinT = Math.sin(theta);
    for (let s = 0; s < segmentsPerRing; s++) {
      const p0 = (s / segmentsPerRing) * Math.PI;
      const p1 = ((s + 1) / segmentsPerRing) * Math.PI;
      positions.push(
        Math.sin(p0) * radius * cosT, Math.cos(p0) * radius, Math.sin(p0) * radius * sinT,
        Math.sin(p1) * radius * cosT, Math.cos(p1) * radius, Math.sin(p1) * radius * sinT
      );
    }
  }

  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  return geom;
}

function buildCoronaParticles(radius, count) {
  const positions = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const u = Math.random();
    const v = Math.random();
    const theta = 2 * Math.PI * u;
    const phi = Math.acos(2 * v - 1);
    const r = radius + (Math.random() - 0.5) * 0.14;
    positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.cos(phi);
    positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
  }
  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  return geom;
}

function draw2DFallback(canvas) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const w = canvas.width = canvas.clientWidth || window.innerWidth;
  const h = canvas.height = canvas.clientHeight || window.innerHeight;
  const cx = w / 2;
  const cy = h / 2;
  const rad = Math.min(w, h) * 0.32;
  const grad = ctx.createLinearGradient(cx, cy - rad, cx, cy + rad);
  grad.addColorStop(0, 'rgba(255, 94, 26, 0.72)');
  grad.addColorStop(0.5, 'rgba(139, 92, 246, 0.35)');
  grad.addColorStop(1, 'rgba(6, 182, 212, 0.75)');
  ctx.clearRect(0, 0, w, h);
  ctx.beginPath();
  ctx.arc(cx, cy, rad, 0, Math.PI * 2);
  ctx.strokeStyle = grad;
  ctx.lineWidth = 4;
  ctx.stroke();
}

export function mountPlasmaSphere(canvas, options = {}) {
  if (!canvas) return null;

  const {
    radius = 2.05,
    cameraZ = 5.4,
    latCount = 86,
    lonCount = 34,
    segments = 110,
    particleCount = 2000,
    opacity = 0.85,
    ambient = false,
  } = options;

  if (typeof THREE === 'undefined') {
    draw2DFallback(canvas);
    return {
      setMode() {},
      pulse() {},
      setPaused() {},
      isPaused: () => true,
      togglePause: () => true,
      destroy() {},
    };
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
  } catch (err) {
    draw2DFallback(canvas);
    return {
      setMode() {},
      pulse() {},
      setPaused() {},
      isPaused: () => true,
      togglePause: () => true,
      destroy() {},
    };
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(44, 1, 0.1, 100);
  camera.position.set(0, 0, cameraZ);

  const uniforms = {
    uTime: { value: 0 },
    uAmp: { value: ambient ? 0.24 : 0.32 },
    uFreq: { value: 1.65 },
    uPulse: { value: 0.0 },
    uOpacity: { value: opacity },
    uWarmthShift: { value: 0.0 },
    uPointSize: { value: ambient ? 7.0 : 9.5 },
    uPointer: { value: new THREE.Vector2(0, 0) },
  };

  const sphereGroup = new THREE.Group();
  scene.add(sphereGroup);

  const contourGeom = buildSphereLineContours(radius, latCount, lonCount, segments);
  const contourMat = new THREE.ShaderMaterial({
    vertexShader: LINE_VERTEX_SHADER,
    fragmentShader: LINE_FRAGMENT_SHADER,
    uniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const contourLines = new THREE.LineSegments(contourGeom, contourMat);
  sphereGroup.add(contourLines);

  const particleGeom = buildCoronaParticles(radius * 1.01, particleCount);
  const particleMat = new THREE.ShaderMaterial({
    vertexShader: POINT_VERTEX_SHADER,
    fragmentShader: POINT_FRAGMENT_SHADER,
    uniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const particlePoints = new THREE.Points(particleGeom, particleMat);
  sphereGroup.add(particlePoints);

  // Subtle ambient starfield
  const starCount = ambient ? 350 : 750;
  const starPos = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount; i++) {
    starPos[i * 3] = (Math.random() - 0.5) * 18;
    starPos[i * 3 + 1] = (Math.random() - 0.5) * 14;
    starPos[i * 3 + 2] = -2 - Math.random() * 10;
  }
  const starGeom = new THREE.BufferGeometry();
  starGeom.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  const starMat = new THREE.PointsMaterial({
    color: 0x94a3b8,
    size: 0.032,
    transparent: true,
    opacity: ambient ? 0.28 : 0.55,
  });
  const stars = new THREE.Points(starGeom, starMat);
  scene.add(stars);

  const modes = {
    equilibrium: { amp: 0.32, freq: 1.65, speed: 1.0, warmth: 0.0 },
    forecast: { amp: 0.42, freq: 2.15, speed: 1.45, warmth: 0.14 },
    anomaly: { amp: 0.56, freq: 2.75, speed: 1.9, warmth: 0.26 },
    wealth: { amp: 0.24, freq: 1.35, speed: 0.78, warmth: -0.18 },
  };
  let targetMode = modes.equilibrium;

  const resize = () => {
    const w = canvas.clientWidth || window.innerWidth;
    const h = canvas.clientHeight || window.innerHeight;
    if (w <= 0 || h <= 0) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  window.addEventListener('resize', resize);

  // Pointer & Drag interaction
  const pointerTarget = { x: 0, y: 0 };
  const pointerCurr = { x: 0, y: 0 };
  let isDragging = false;
  let prevX = 0;
  let prevY = 0;
  let userRotX = 0.08;
  let userRotY = 0;

  const onPointerMove = (e) => {
    const nx = (e.clientX / Math.max(window.innerWidth, 1)) * 2 - 1;
    const ny = -(e.clientY / Math.max(window.innerHeight, 1)) * 2 + 1;
    pointerTarget.x = nx;
    pointerTarget.y = ny;
    uniforms.uPointer.value.set(nx, ny);

    if (isDragging) {
      const dx = e.clientX - prevX;
      const dy = e.clientY - prevY;
      userRotY += dx * 0.006;
      userRotX += dy * 0.006;
      prevX = e.clientX;
      prevY = e.clientY;
    }
  };

  const onPointerDown = (e) => {
    if (ambient) return;
    isDragging = true;
    prevX = e.clientX;
    prevY = e.clientY;
    uniforms.uPulse.value = 1.0;
  };

  const onPointerUp = () => {
    isDragging = false;
  };

  window.addEventListener('pointermove', onPointerMove, { passive: true });
  if (!ambient) {
    canvas.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointerup', onPointerUp);
  }

  // Respect prefers-reduced-motion dynamically
  const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = motionQuery.matches;
  let rafId = null;
  let lastTs = performance.now();

  const renderFrame = (now) => {
    const dt = Math.min((now - lastTs) / 1000, 0.05);
    lastTs = now;

    if (!paused) {
      uniforms.uTime.value += dt * targetMode.speed;
      if (!isDragging) userRotY += dt * 0.14 * targetMode.speed;
    }

    uniforms.uAmp.value += (targetMode.amp - uniforms.uAmp.value) * 0.06;
    uniforms.uFreq.value += (targetMode.freq - uniforms.uFreq.value) * 0.06;
    uniforms.uWarmthShift.value += (targetMode.warmth - uniforms.uWarmthShift.value) * 0.06;
    uniforms.uPulse.value *= 0.94;

    pointerCurr.x += (pointerTarget.x - pointerCurr.x) * 0.06;
    pointerCurr.y += (pointerTarget.y - pointerCurr.y) * 0.06;

    sphereGroup.rotation.y = userRotY + pointerCurr.x * 0.25;
    sphereGroup.rotation.x = userRotX - pointerCurr.y * 0.18;
    stars.rotation.y = pointerCurr.x * 0.05;
    stars.rotation.x = -pointerCurr.y * 0.04;

    renderer.render(scene, camera);
    if (!paused) {
      rafId = requestAnimationFrame(renderFrame);
    } else {
      rafId = null;
    }
  };

  const onMotionPrefChange = (e) => {
    paused = e.matches;
    if (!paused && !rafId) {
      lastTs = performance.now();
      rafId = requestAnimationFrame(renderFrame);
    }
  };
  if (typeof motionQuery.addEventListener === 'function') {
    motionQuery.addEventListener('change', onMotionPrefChange);
  }

  // Render initial frame synchronously (stays visible even in reduced-motion mode)
  renderFrame(performance.now());

  return {
    setMode(modeKey) {
      if (modes[modeKey]) {
        targetMode = modes[modeKey];
        uniforms.uPulse.value = 0.85;
        if (paused) renderFrame(performance.now());
      }
    },
    pulse() {
      uniforms.uPulse.value = 1.0;
      if (paused) renderFrame(performance.now());
    },
    setPaused(next) {
      paused = Boolean(next);
      if (paused && rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!paused && !rafId) {
        lastTs = performance.now();
        rafId = requestAnimationFrame(renderFrame);
      }
    },
    isPaused: () => paused,
    togglePause() {
      this.setPaused(!paused);
      return paused;
    },
    destroy() {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
      window.removeEventListener('pointermove', onPointerMove);
      if (!ambient) {
        canvas.removeEventListener('pointerdown', onPointerDown);
        window.removeEventListener('pointerup', onPointerUp);
      }
      if (typeof motionQuery.removeEventListener === 'function') {
        motionQuery.removeEventListener('change', onMotionPrefChange);
      }
      contourGeom.dispose();
      contourMat.dispose();
      particleGeom.dispose();
      particleMat.dispose();
      starGeom.dispose();
      starMat.dispose();
      renderer.dispose();
    },
  };
}
