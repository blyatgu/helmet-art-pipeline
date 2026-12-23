(function () {
  'use strict';

  // ---------------------------------------------------------------------------
  // Data & state
  // ---------------------------------------------------------------------------
  const DATA = window.__VIEWER_DATA__;
  const $ = id => document.getElementById(id);

  function degraded(reason) {
    // The builder always supplies valid data; this only protects hand-edited pages.
    document.body.innerHTML = '<p style="padding:24px;font:14px/1.7 sans-serif">查看器数据未载入：请用 build_viewer 重新生成页面。</p>';
    window.__VIEWER__ = {
      isReady: () => true,
      getState: () => ({ current: null, mode: '2d', overlayOpen: false, designIds: [], ready: true, fallbackReason: reason || 'no-data' }),
      switchDesign: () => Promise.resolve(false),
      openWorkbench: () => {},
      closeWorkbench: () => {},
      resetView: () => {},
      designs: []
    };
  }
  if (!DATA || !Array.isArray(DATA.designs) || !DATA.designs.length) { degraded('no-data'); return; }

  const designs = DATA.designs.map(d => ({
    id: String(d.id),
    name: String(d.name == null ? '' : d.name),
    texture: String(d.texture || ''),
    width: Number(d.width) || 0,
    height: Number(d.height) || 0
  }));
  const WORKBENCH = typeof DATA.workbenchHref === 'string' ? DATA.workbenchHref : 'workbench.html';
  const LIMITS = { yaw: 75, pitch: 40, zoomMin: 0.6, zoomMax: 2.4 };
  const RADII = [1.10, 1.16, 1.06];
  const CAM_DIST = 5.0;
  const FOCAL = 3.49;

  const state = {
    current: null,
    mode: '2d',
    ready: false,
    overlayOpen: false,
    yaw: 0,
    pitch: 0,
    zoom: 1,
    fallbackReason: '',
    error: null,
    frames: 0
  };
  let switchSeq = 0;
  let pending = null;

  const glCanvas = $('gl');
  const overlay = $('wbOverlay');
  const wbFrame = $('wbFrame');
  const wbLoading = $('wbLoading');
  const overlaySub = $('overlaySub');
  const btnOpen = $('btnOpenWorkbench');
  const btnReturn = $('btnReturnViewer');
  const btnClose = $('btnCloseOverlay');
  const viewport = $('viewportWrap');
  const FALLBACK_TEXT = 'WebGL 不可用，已回退为 2D 展开图（仍可切换方案与打开工作台）';

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const designById = id => designs.find(d => d.id === id) || null;
  const designLabel = d => d ? (d.id + ' ' + d.name) : '—';
  const cssEscape = value => String(value).replace(/[^A-Za-z0-9_-]/g, '_');

  // ---------------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------------
  const imgCache = new Map();
  function loadImage(src) {
    if (imgCache.has(src)) return imgCache.get(src);
    const p = new Promise((resolve, reject) => {
      const im = new Image();
      im.decoding = 'async';
      im.onload = () => resolve(im);
      im.onerror = () => reject(new Error('纹理图像载入失败'));
      im.src = src;
    });
    imgCache.set(src, p);
    p.catch(() => { imgCache.delete(src); });
    return p;
  }

  function setStatus(text, isErr) {
    const el = $('status');
    if (!el) return;
    el.textContent = text;
    el.classList.toggle('err', !!isErr);
  }

  function updateViewUI() {
    const zoomEl = $('zoomOut');
    const readout = $('viewReadout');
    if (state.mode === 'webgl') {
      zoomEl.textContent = Math.round(state.zoom * 100) + '%';
      readout.textContent = '视角 yaw ' + Math.round(state.yaw) + '° · pitch ' + Math.round(state.pitch) + '° · 缩放 ' + Math.round(state.zoom * 100) + '%';
    } else {
      zoomEl.textContent = '100%';
      readout.textContent = '2D 回退 · 展开纹理（非三维）';
    }
  }

  // ---------------------------------------------------------------------------
  // WebGL: a neutral ellipsoid shell, equirectangular texture sampling
  // ---------------------------------------------------------------------------
  const VERT = [
    'attribute vec3 aDir;',
    'uniform float uYaw;',
    'uniform float uPitch;',
    'uniform vec3 uRadii;',
    'uniform float uZoom;',
    'uniform float uFocal;',
    'uniform float uCam;',
    'uniform float uAspect;',
    'varying vec2 vUv;',
    'varying vec3 vN;',
    'varying vec3 vP;',
    'const float PI = 3.141592653589793;',
    'mat3 rotY(float a){ float c = cos(a); float s = sin(a); return mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c); }',
    'mat3 rotX(float a){ float c = cos(a); float s = sin(a); return mat3(1.0, 0.0, 0.0, 0.0, c, s, 0.0, -s, c); }',
    'void main(){',
    '  vec3 dir = normalize(aDir);',
    '  // Equirectangular lookup: u=0.5 is the +Z (front) meridian, i.e. the centre seam.',
    '  vUv = vec2(atan(dir.x, dir.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(dir.y, -1.0, 1.0)) / PI);',
    '  // Normal of the ellipsoid at the unit-sphere direction: normalize(dir / r^2).',
    '  vec3 objN = normalize(dir / (uRadii * uRadii));',
    '  mat3 R = rotY(uYaw) * rotX(uPitch);',
    '  vec3 pv = R * (dir * uRadii);',
    '  float camDist = uCam / uZoom;',
    '  vec3 viewP = pv - vec3(0.0, 0.0, camDist);',
    '  vN = R * objN;',
    '  vP = viewP;',
    '  float zNear = 0.5;',
    '  float zFar = 30.0;',
    '  float za = -(zFar + zNear) / (zFar - zNear);',
    '  float zb = -(2.0 * zFar * zNear) / (zFar - zNear);',
    '  gl_Position = vec4(viewP.x * uFocal / uAspect, viewP.y * uFocal, za * viewP.z + zb, -viewP.z);',
    '}'
  ].join('\n');

  const FRAG = [
    'precision highp float;',
    'varying vec2 vUv;',
    'varying vec3 vN;',
    'varying vec3 vP;',
    'uniform sampler2D uTex;',
    'void main(){',
    '  vec3 tex = texture2D(uTex, vUv).rgb;',
    '  vec3 n = normalize(vN);',
    '  vec3 V = normalize(-vP);',
    '  vec3 Lkey = normalize(vec3(-0.55, 0.64, 0.54));',
    '  vec3 Lfill = normalize(vec3(0.74, 0.12, 0.64));',
    '  vec3 Llow = normalize(vec3(0.20, -0.66, 0.72));',
    '  float ndv = clamp(dot(n, V), 0.0, 1.0);',
    '  float key = clamp(dot(n, Lkey), 0.0, 1.0);',
    '  float wrap = clamp((dot(n, Lkey) + 0.38) / 1.38, 0.0, 1.0);',
    '  float fill = clamp(dot(n, Lfill) * 0.5 + 0.5, 0.0, 1.0);',
    '  float low = clamp(dot(n, Llow) * 0.5 + 0.5, 0.0, 1.0);',
    '  // Neutral matte shell shading; the artwork hue is kept and only lit/toned.',
    '  vec3 lit = tex * (0.34 + 0.70 * wrap + 0.12 * fill + 0.06 * low);',
    '  lit += vec3(1.0, 0.88, 0.72) * (0.10 * key) * (0.35 + 0.65 * tex);',
    '  lit += vec3(0.08, 0.16, 0.20) * (0.20 * (1.0 - wrap));',
    '  vec3 H = normalize(Lkey + V);',
    '  float spec = pow(clamp(dot(n, H), 0.0, 1.0), 30.0);',
    '  lit += vec3(1.0, 0.94, 0.82) * spec * 0.22;',
    '  float rim = pow(1.0 - ndv, 2.4);',
    '  lit += vec3(0.94, 0.72, 0.44) * rim * (0.20 + 0.28 * clamp(n.x * 0.7 - n.y * 0.25, 0.0, 1.0));',
    '  lit += vec3(0.28, 0.54, 0.56) * rim * 0.24 * clamp(-n.x * 0.8 + n.y * 0.5, 0.0, 1.0);',
    '  lit *= 0.84 + 0.16 * smoothstep(-0.95, 0.35, n.y);',
    '  lit = lit / (1.0 + lit * 0.10) * 1.08;',
    '  lit = pow(clamp(lit, 0.0, 1.0), vec3(0.95));',
    '  gl_FragColor = vec4(clamp(lit, 0.0, 1.0), 1.0);',
    '}'
  ].join('\n');

  let gl = null;
  let glProgram = null;
  let glPosBuf = null;
  let glIdxBuf = null;
  let glTex = null;
  let glIndexCount = 0;
  let glLoc = {};
  let rafId = 0;

  function compileShader(ctx, type, source) {
    const sh = ctx.createShader(type);
    if (!sh) throw new Error('createShader failed');
    ctx.shaderSource(sh, source);
    ctx.compileShader(sh);
    if (!ctx.getShaderParameter(sh, ctx.COMPILE_STATUS)) {
      const log = ctx.getShaderInfoLog(sh) || '';
      ctx.deleteShader(sh);
      throw new Error('shader compile failed: ' + log);
    }
    return sh;
  }

  function buildGeometry(ctx) {
    const lonSeg = 72;
    const latSeg = 48;
    const dirs = new Float32Array((lonSeg + 1) * (latSeg + 1) * 3);
    for (let i = 0; i <= latSeg; i++) {
      const theta = Math.PI * i / latSeg;
      const sy = Math.cos(theta);
      const sr = Math.sin(theta);
      for (let j = 0; j <= lonSeg; j++) {
        const phi = Math.PI * 2 * j / lonSeg - Math.PI;
        const k = (i * (lonSeg + 1) + j) * 3;
        dirs[k] = sr * Math.sin(phi);
        dirs[k + 1] = sy;
        dirs[k + 2] = sr * Math.cos(phi);
      }
    }
    const indices = new Uint16Array(lonSeg * latSeg * 6);
    let t = 0;
    for (let i = 0; i < latSeg; i++) {
      for (let j = 0; j < lonSeg; j++) {
        const a = i * (lonSeg + 1) + j;
        const b = (i + 1) * (lonSeg + 1) + j;
        const c = a + 1;
        const d = b + 1;
        indices[t++] = a; indices[t++] = b; indices[t++] = c;
        indices[t++] = b; indices[t++] = d; indices[t++] = c;
      }
    }
    glPosBuf = ctx.createBuffer();
    ctx.bindBuffer(ctx.ARRAY_BUFFER, glPosBuf);
    ctx.bufferData(ctx.ARRAY_BUFFER, dirs, ctx.STATIC_DRAW);
    glIdxBuf = ctx.createBuffer();
    ctx.bindBuffer(ctx.ELEMENT_ARRAY_BUFFER, glIdxBuf);
    ctx.bufferData(ctx.ELEMENT_ARRAY_BUFFER, indices, ctx.STATIC_DRAW);
    glIndexCount = indices.length;
  }

  function initWebGL() {
    let ctx = null;
    try {
      const attrs = {
        alpha: true,
        antialias: true,
        depth: true,
        stencil: false,
        premultipliedAlpha: true,
        preserveDrawingBuffer: true,
        powerPreference: 'default'
      };
      ctx = glCanvas.getContext('webgl', attrs) || glCanvas.getContext('experimental-webgl', attrs);
    } catch (err) {
      state.fallbackReason = 'context-exception';
      return false;
    }
    if (!ctx) { state.fallbackReason = 'unavailable'; return false; }
    try {
      if (ctx.isContextLost && ctx.isContextLost()) { state.fallbackReason = 'context-lost'; return false; }
      const vs = compileShader(ctx, ctx.VERTEX_SHADER, VERT);
      const fs = compileShader(ctx, ctx.FRAGMENT_SHADER, FRAG);
      const prog = ctx.createProgram();
      if (!prog) throw new Error('createProgram failed');
      ctx.attachShader(prog, vs);
      ctx.attachShader(prog, fs);
      ctx.linkProgram(prog);
      if (!ctx.getProgramParameter(prog, ctx.LINK_STATUS)) {
        throw new Error('program link failed: ' + (ctx.getProgramInfoLog(prog) || ''));
      }
      ctx.deleteShader(vs);
      ctx.deleteShader(fs);
      glProgram = prog;
      glLoc = {
        aDir: ctx.getAttribLocation(prog, 'aDir'),
        uYaw: ctx.getUniformLocation(prog, 'uYaw'),
        uPitch: ctx.getUniformLocation(prog, 'uPitch'),
        uRadii: ctx.getUniformLocation(prog, 'uRadii'),
        uZoom: ctx.getUniformLocation(prog, 'uZoom'),
        uFocal: ctx.getUniformLocation(prog, 'uFocal'),
        uCam: ctx.getUniformLocation(prog, 'uCam'),
        uAspect: ctx.getUniformLocation(prog, 'uAspect'),
        uTex: ctx.getUniformLocation(prog, 'uTex')
      };
      if (glLoc.aDir < 0) throw new Error('attribute aDir missing');
      buildGeometry(ctx);
      ctx.enable(ctx.DEPTH_TEST);
      ctx.depthFunc(ctx.LEQUAL);
      ctx.enable(ctx.CULL_FACE);
      ctx.cullFace(ctx.BACK);
      ctx.frontFace(ctx.CCW);
      ctx.clearColor(0, 0, 0, 0);
      gl = ctx;
      return true;
    } catch (err) {
      state.fallbackReason = 'shader';
      gl = null;
      glProgram = null;
      return false;
    }
  }

  function uploadTexture(img) {
    if (!gl || !img) return false;
    try {
      let potW = 1024;
      if (img.naturalWidth > 1024) potW = 2048;
      const maxTex = gl.getParameter(gl.MAX_TEXTURE_SIZE) || 1024;
      if (potW > maxTex) potW = 1024;
      if (potW > maxTex) potW = 512;
      const potH = Math.max(1, Math.round(potW / 2));
      const c = document.createElement('canvas');
      c.width = potW;
      c.height = potH;
      const g = c.getContext('2d');
      if (!g) return false;
      g.imageSmoothingEnabled = true;
      g.imageSmoothingQuality = 'high';
      // Power-of-two resample keeps WebGL1 mipmaps + REPEAT wrapping at the back seam.
      g.drawImage(img, 0, 0, potW, potH);
      if (!glTex) {
        glTex = gl.createTexture();
        if (!glTex) return false;
      }
      gl.bindTexture(gl.TEXTURE_2D, glTex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, c);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.generateMipmap(gl.TEXTURE_2D);
      const ext = gl.getExtension('EXT_texture_filter_anisotropic') || gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
      if (ext) {
        const maxAniso = gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 1;
        gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(4, maxAniso));
      }
      gl.bindTexture(gl.TEXTURE_2D, null);
      return true;
    } catch (err) {
      return false;
    }
  }

  function drawScene() {
    if (state.mode !== 'webgl' || !gl || !glProgram || !glTex) return;
    if (gl.isContextLost && gl.isContextLost()) return;
    const w = glCanvas.width | 0;
    const h = glCanvas.height | 0;
    if (w < 1 || h < 1) return;
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.useProgram(glProgram);
    gl.bindBuffer(gl.ARRAY_BUFFER, glPosBuf);
    gl.enableVertexAttribArray(glLoc.aDir);
    gl.vertexAttribPointer(glLoc.aDir, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, glIdxBuf);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, glTex);
    gl.uniform1i(glLoc.uTex, 0);
    gl.uniform1f(glLoc.uYaw, state.yaw * Math.PI / 180);
    gl.uniform1f(glLoc.uPitch, state.pitch * Math.PI / 180);
    gl.uniform3f(glLoc.uRadii, RADII[0], RADII[1], RADII[2]);
    gl.uniform1f(glLoc.uZoom, state.zoom);
    gl.uniform1f(glLoc.uFocal, FOCAL);
    gl.uniform1f(glLoc.uCam, CAM_DIST);
    gl.uniform1f(glLoc.uAspect, w / h);
    gl.drawElements(gl.TRIANGLES, glIndexCount, gl.UNSIGNED_SHORT, 0);
    state.frames += 1;
  }

  function requestRender() {
    if (state.mode !== 'webgl') return;
    if (rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      try { drawScene(); } catch (err) { /* keep the page alive; the 2D path remains usable */ }
    });
  }

  function resizeCanvas() {
    if (state.mode !== 'webgl') return;
    const rect = viewport.getBoundingClientRect();
    const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 2));
    const w = Math.max(1, Math.round((rect.width || 640) * dpr));
    const h = Math.max(1, Math.round((rect.height || 480) * dpr));
    if (glCanvas.width !== w || glCanvas.height !== h) {
      glCanvas.width = w;
      glCanvas.height = h;
    }
    drawScene();
  }

  function setWebGLMode() {
    state.mode = 'webgl';
    state.fallbackReason = '';
    document.body.dataset.mode = 'webgl';
    glCanvas.hidden = false;
    $('fallbackWrap').hidden = true;
    $('hintPill').hidden = false;
    $('fallbackNote').hidden = true;
    $('modeBadge').dataset.mode = 'webgl';
    $('modeText').textContent = 'WebGL · 中性壳面';
    ['btnZoomIn', 'btnZoomOut', 'btnResetView'].forEach(id => { $(id).disabled = false; });
    updateViewUI();
  }

  function showFallbackImage(d) {
    return new Promise(resolve => {
      const img = $('fallbackImg');
      img.alt = '方案 ' + d.id + ' ' + d.name + ' 的 2D 展开纹理（WebGL 回退）';
      const done = () => {
        img.removeEventListener('load', done);
        img.removeEventListener('error', done);
        resolve(img.naturalWidth > 0);
      };
      if (img.getAttribute('src') === d.texture && img.complete && img.naturalWidth > 0) { resolve(true); return; }
      img.addEventListener('load', done);
      img.addEventListener('error', done);
      img.src = d.texture;
    });
  }

  function enterFallback(reason) {
    state.mode = '2d';
    state.fallbackReason = reason || state.fallbackReason || 'unavailable';
    document.body.dataset.mode = '2d';
    glCanvas.hidden = true;
    $('fallbackWrap').hidden = false;
    $('hintPill').hidden = true;
    const note = $('fallbackNote');
    note.hidden = false;
    note.textContent = FALLBACK_TEXT;
    $('modeBadge').dataset.mode = '2d';
    $('modeText').textContent = '2D 回退 · 展开图';
    ['btnZoomIn', 'btnZoomOut', 'btnResetView'].forEach(id => { $(id).disabled = true; });
    updateViewUI();
    const d = designById(state.current);
    if (d && state.ready) {
      // Runtime context loss after a texture was already on screen: show the
      // same texture as a 2D image and keep the page usable.
      const seq = switchSeq;
      showFallbackImage(d).then(() => {
        if (seq !== switchSeq) return;
        setStatus('WebGL 中断，已回退为 2D 展开图 · ' + d.id + ' ' + d.name);
      });
    }
  }

  // ---------------------------------------------------------------------------
  // Texture / design switching
  // ---------------------------------------------------------------------------
  function applyTexture(d, img) {
    if (state.mode === 'webgl') {
      if (!uploadTexture(img)) throw new Error('纹理上传到 WebGL 失败');
      drawScene();
      return Promise.resolve();
    }
    return showFallbackImage(d).then(ok => {
      if (!ok) throw new Error('2D 回退图像载入失败');
    });
  }

  function handleTextureError(d, err) {
    state.ready = true;
    state.error = String(err && err.message ? err.message : err);
    setStatus('纹理载入失败：' + state.error, true);
    if (state.mode === 'webgl') enterFallback('texture-upload');
  }

  function switchDesign(id, opts) {
    opts = opts || {};
    const d = designById(id);
    if (!d) return Promise.resolve(false);
    if (state.current === d.id && state.ready && !opts.force) {
      if (opts.notifyWorkbench !== false && state.overlayOpen) postSetDesign(d.id);
      return Promise.resolve(true);
    }
    const seq = ++switchSeq;
    state.current = d.id;
    state.ready = false;
    state.error = null;
    if (opts.notifyWorkbench !== false && state.overlayOpen) postSetDesign(d.id);
    syncDesignUI(d);
    updateViewUI();
    setStatus('正在载入 ' + d.id + ' ' + d.name + ' 的展开纹理…');
    if (state.overlayOpen) { clearOverlayHintTimer(); overlaySub.textContent = '嵌入模式 · 当前 ' + designLabel(d); }
    const job = loadImage(d.texture).then(img => {
      if (seq !== switchSeq) return false;
      return applyTexture(d, img).then(() => {
        if (seq !== switchSeq) return false;
        state.ready = true;
        state.error = null;
        if (state.mode === 'webgl') {
          drawScene();
          setStatus('就绪 · ' + d.id + ' ' + d.name + ' · 拖动旋转查看中缝与两侧');
        } else {
          const why = state.fallbackReason === 'shader'
            ? '（WebGL 着色器不可用）'
            : state.fallbackReason === 'context-lost'
              ? '（WebGL 上下文丢失）'
              : state.fallbackReason === 'context-exception'
                ? '（WebGL 初始化异常）'
                : '（WebGL 不可用）';
          setStatus('就绪 · 2D 回退 · ' + d.id + ' ' + d.name + why);
        }
        return true;
      });
    }).catch(err => {
      if (seq !== switchSeq) return false;
      handleTextureError(d, err);
      return false;
    });
    pending = job;
    return job;
  }

  // ---------------------------------------------------------------------------
  // Tabs & design UI (all dynamic text goes through textContent)
  // ---------------------------------------------------------------------------
  function buildTabs() {
    const tabsEl = $('designTabs');
    tabsEl.textContent = '';
    const label = document.createElement('span');
    label.className = 'tabLabel';
    label.textContent = '方案';
    tabsEl.appendChild(label);
    designs.forEach(d => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'tab';
      b.dataset.style = d.id;
      b.id = 'tab-' + cssEscape(d.id);
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-selected', 'false');
      b.title = d.name;
      const num = document.createElement('span');
      num.className = 'num';
      num.textContent = d.id;
      const nm = document.createElement('span');
      nm.className = 'nm';
      nm.textContent = d.name;
      b.appendChild(num);
      b.appendChild(nm);
      tabsEl.appendChild(b);
    });
    tabsEl.addEventListener('click', e => {
      const btn = e.target && e.target.closest ? e.target.closest('.tab') : null;
      if (!btn || !btn.dataset.style) return;
      const id = btn.dataset.style;
      if (id === state.current && state.ready) return;
      switchDesign(id);
    });
    tabsEl.addEventListener('keydown', e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      const tabs = Array.from(tabsEl.querySelectorAll('.tab'));
      const idx = tabs.indexOf(document.activeElement);
      if (idx < 0) return;
      e.preventDefault();
      const next = tabs[(idx + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
      next.focus();
      if (next.dataset.style !== state.current) switchDesign(next.dataset.style);
    });
  }

  function syncTabs() {
    const tabsEl = $('designTabs');
    tabsEl.querySelectorAll('.tab').forEach(b => {
      const on = b.dataset.style === state.current;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }

  function syncDesignUI(d) {
    syncTabs();
    $('stageName').textContent = d.name;
    $('stageSub').textContent = d.id + ' · 2:1 展开纹理';
    $('curId').textContent = d.id;
    $('curName').textContent = d.name;
    $('curDesc').textContent = '当前正在预览此方案的展开纹理：纹理中心 u=0.5 对正前中缝，左右拖拽查看两侧，滚轮缩放观察中缝过渡。';
    $('texMeta').textContent = (d.width && d.height ? d.width + '×' + d.height + ' · JPEG' : '内嵌 JPEG') + ' · 2:1';
    const thumb = $('texThumb');
    thumb.src = d.texture;
    thumb.alt = '方案 ' + d.id + ' ' + d.name + ' 的 2:1 展开纹理';
    thumb.hidden = false;
    $('texThumbEmpty').hidden = true;
    glCanvas.setAttribute('aria-label', d.id + ' ' + d.name + ' · 中性壳面三维预览；拖动旋转，滚轮缩放');
    const stage = $('stagePanel');
    if (stage) stage.setAttribute('aria-label', d.id + ' ' + d.name + ' 中性壳面三维预览');
  }

  // ---------------------------------------------------------------------------
  // Pointer / wheel / keyboard interaction
  // ---------------------------------------------------------------------------
  let drag = null;
  glCanvas.addEventListener('pointerdown', e => {
    if (state.mode !== 'webgl' || e.button > 0) return;
    e.preventDefault();
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, yaw: state.yaw, pitch: state.pitch };
    try { glCanvas.setPointerCapture(e.pointerId); } catch (err) {}
    glCanvas.classList.add('dragging');
    try { glCanvas.focus({ preventScroll: true }); } catch (err) {}
  });
  glCanvas.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    state.yaw = clamp(drag.yaw + dx * 0.36, -LIMITS.yaw, LIMITS.yaw);
    state.pitch = clamp(drag.pitch + dy * 0.28, -LIMITS.pitch, LIMITS.pitch);
    updateViewUI();
    requestRender();
  });
  function endDrag(e) {
    if (!drag) return;
    if (e && e.pointerId !== undefined && e.pointerId !== drag.id) return;
    const id = drag.id;
    drag = null;
    glCanvas.classList.remove('dragging');
    try { glCanvas.releasePointerCapture(id); } catch (err) {}
  }
  glCanvas.addEventListener('pointerup', endDrag);
  glCanvas.addEventListener('pointercancel', endDrag);
  glCanvas.addEventListener('lostpointercapture', () => { if (drag) { drag = null; glCanvas.classList.remove('dragging'); } });

  viewport.addEventListener('wheel', e => {
    if (state.mode !== 'webgl') return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : (e.deltaMode === 2 ? 240 : 1);
    const dy = e.deltaY * unit;
    if (!dy) return;
    state.zoom = clamp(state.zoom * Math.exp(-dy * 0.0012), LIMITS.zoomMin, LIMITS.zoomMax);
    updateViewUI();
    requestRender();
  }, { passive: false });

  function zoomBy(factor) {
    if (state.mode !== 'webgl') return;
    state.zoom = clamp(state.zoom * factor, LIMITS.zoomMin, LIMITS.zoomMax);
    updateViewUI();
    requestRender();
  }
  function resetView(announce) {
    if (state.mode !== 'webgl') return false;
    state.yaw = 0;
    state.pitch = 0;
    state.zoom = 1;
    updateViewUI();
    requestRender();
    if (announce !== false) setStatus('已重置视角 · 正前中缝 · 缩放 100%');
    return true;
  }
  $('btnZoomIn').addEventListener('click', () => zoomBy(1.16));
  $('btnZoomOut').addEventListener('click', () => zoomBy(1 / 1.16));
  $('btnResetView').addEventListener('click', () => resetView(true));

  glCanvas.addEventListener('keydown', e => {
    if (state.mode !== 'webgl') return;
    const key = e.key;
    let handled = true;
    if (key === 'ArrowLeft') state.yaw = clamp(state.yaw - 6, -LIMITS.yaw, LIMITS.yaw);
    else if (key === 'ArrowRight') state.yaw = clamp(state.yaw + 6, -LIMITS.yaw, LIMITS.yaw);
    else if (key === 'ArrowUp') state.pitch = clamp(state.pitch + 6, -LIMITS.pitch, LIMITS.pitch);
    else if (key === 'ArrowDown') state.pitch = clamp(state.pitch - 6, -LIMITS.pitch, LIMITS.pitch);
    else if (key === '+' || key === '=') state.zoom = clamp(state.zoom * 1.12, LIMITS.zoomMin, LIMITS.zoomMax);
    else if (key === '-' || key === '_') state.zoom = clamp(state.zoom / 1.12, LIMITS.zoomMin, LIMITS.zoomMax);
    else if (key === 'Home' || key === '0') { state.yaw = 0; state.pitch = 0; state.zoom = 1; }
    else handled = false;
    if (handled) {
      e.preventDefault();
      updateViewUI();
      requestRender();
    }
  });

  // ---------------------------------------------------------------------------
  // Workbench iframe overlay + postMessage protocol
  // ---------------------------------------------------------------------------
  let overlayHintTimer = 0;
  let loadingHideTimer = 0;
  function clearOverlayHintTimer() {
    if (overlayHintTimer) { clearTimeout(overlayHintTimer); overlayHintTimer = 0; }
  }
  function overlayDefaultSub() {
    return '嵌入模式 · 当前 ' + designLabel(designById(state.current));
  }
  function workbenchUrl() {
    const sep = WORKBENCH.indexOf('?') >= 0 ? '&' : '?';
    return WORKBENCH + sep + 'embed=1&design=' + encodeURIComponent(state.current || '');
  }
  function postSetDesign(id) {
    try {
      const win = wbFrame.contentWindow;
      if (win) win.postMessage({ type: 'movable-workbench:set-design', style: id }, '*');
    } catch (err) { /* the iframe may not be ready yet; load handler re-sends */ }
  }
  function postRequestReturn() {
    try {
      const win = wbFrame.contentWindow;
      if (!win) return false;
      win.postMessage({ type: 'movable-workbench:request-return' }, '*');
      return true;
    } catch (err) {
      return false;
    }
  }

  // Best-effort Esc bridge when the embedded workbench is same-origin (e.g. served
  // over http).  Under file:// Chrome treats each file as an opaque origin, so the
  // parent cannot listen inside the iframe; focusing the return button on open
  // keeps Esc working in the parent until the user clicks into the iframe.
  let escWin = null;
  let escHandler = null;
  function unhookFrameEsc() {
    if (escWin && escHandler) {
      try { escWin.removeEventListener('keydown', escHandler, true); } catch (err) {}
    }
    escWin = null;
    escHandler = null;
  }
  function hookFrameEsc() {
    try {
      const win = wbFrame.contentWindow;
      if (!win || win === window) return;
      if (escWin === win) return;
      unhookFrameEsc();
      void win.document; // throws for opaque-origin (file://) iframes
      escWin = win;
      escHandler = e => {
        if ((e.key === 'Escape' || e.key === 'Esc') && state.overlayOpen) {
          e.preventDefault();
          closeWorkbench();
        }
      };
      win.addEventListener('keydown', escHandler, true);
    } catch (err) {
      escWin = null;
      escHandler = null;
    }
  }

  function openWorkbench() {
    if (state.overlayOpen) return;
    if (!WORKBENCH) { setStatus('未配置可动要素工作台地址，无法打开', true); return; }
    if (!state.current) return;
    clearOverlayHintTimer();
    state.overlayOpen = true;
    overlay.hidden = false;
    overlay.setAttribute('aria-hidden', 'false');
    document.body.classList.add('overlay-open');
    wbLoading.classList.remove('done');
    wbLoading.hidden = false;
    overlaySub.textContent = '嵌入模式 · 正在载入可动要素工作台…';
    wbFrame.src = workbenchUrl();
    try { btnReturn.focus({ preventScroll: true }); } catch (err) { try { btnReturn.focus(); } catch (e2) {} }
    setStatus('已打开可动要素工作台（嵌入模式） · 当前 ' + designLabel(designById(state.current)));
  }

  function closeWorkbench() {
    if (!state.overlayOpen) return false;
    state.overlayOpen = false;
    clearOverlayHintTimer();
    unhookFrameEsc();
    overlay.hidden = true;
    overlay.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('overlay-open');
    wbLoading.classList.remove('done');
    wbLoading.hidden = false;
    overlaySub.textContent = overlayDefaultSub();
    try { btnOpen.focus({ preventScroll: true }); } catch (err) { try { btnOpen.focus(); } catch (e2) {} }
    return true;
  }

  wbFrame.addEventListener('load', () => {
    if (!state.overlayOpen) return;
    // Per protocol: every iframe load re-sends the current design.
    postSetDesign(state.current);
    wbLoading.classList.add('done');
    if (loadingHideTimer) clearTimeout(loadingHideTimer);
    loadingHideTimer = setTimeout(() => {
      loadingHideTimer = 0;
      if (wbLoading.classList.contains('done')) wbLoading.hidden = true;
    }, 260);
    clearOverlayHintTimer();
    overlaySub.textContent = '嵌入模式 · 当前 ' + designLabel(designById(state.current)) + ' · 若画面未载入，请确认工作台 HTML 与查看器同目录';
    hookFrameEsc();
  });

  btnOpen.addEventListener('click', openWorkbench);
  btnClose.addEventListener('click', () => closeWorkbench());
  btnReturn.addEventListener('click', () => {
    if (!state.overlayOpen) return;
    clearOverlayHintTimer();
    if (!postRequestReturn()) {
      overlaySub.textContent = '工作台尚未载入；请稍候重试，或点“关闭”返回查看器';
      return;
    }
    overlaySub.textContent = '已请求工作台带回当前款…';
    overlayHintTimer = setTimeout(() => {
      overlayHintTimer = 0;
      if (!state.overlayOpen) return;
      overlaySub.textContent = '未收到工作台回应；可再点“返回三维查看器”，或点“关闭”直接返回查看器';
    }, 1600);
  });

  window.addEventListener('message', e => {
    const m = e && e.data;
    if (!m || typeof m !== 'object') return;
    const type = m.type;
    if (type === 'movable-workbench:switch-design') {
      const id = m.style == null ? '' : String(m.style);
      const d = designById(id);
      if (!d) return;
      // The workbench already shows this design (it sent it back): close first so
      // switchDesign does NOT echo another set-design to the closing overlay.
      if (state.overlayOpen) closeWorkbench();
      switchDesign(d.id, { notifyWorkbench: false });
    } else if (type === 'movable-workbench:close') {
      if (state.overlayOpen) closeWorkbench();
    }
  });

  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' && e.key !== 'Esc') return;
    if (e.defaultPrevented) return;
    if (state.overlayOpen) {
      e.preventDefault();
      closeWorkbench();
    }
  }, true);

  // ---------------------------------------------------------------------------
  // Boot
  // ---------------------------------------------------------------------------
  function resolveStart() {
    let wanted = '';
    try { wanted = new URLSearchParams(window.location.search || '').get('design') || ''; } catch (err) {}
    return designById(wanted) || designs[0];
  }

  function init() {
    buildTabs();
    glCanvas.addEventListener('webglcontextlost', e => {
      e.preventDefault();
      if (state.mode === 'webgl') enterFallback('context-lost');
    }, false);

    let ok = false;
    try { ok = initWebGL(); } catch (err) { ok = false; state.fallbackReason = 'init-error'; }
    if (ok) {
      setWebGLMode();
    } else {
      enterFallback(state.fallbackReason || 'unavailable');
    }

    if (state.mode === 'webgl') {
      try {
        const ro = new ResizeObserver(() => { if (state.mode === 'webgl') resizeCanvas(); });
        ro.observe(viewport);
      } catch (err) {}
      window.addEventListener('resize', () => { if (state.mode === 'webgl') resizeCanvas(); });
      resizeCanvas();
    }
    updateViewUI();

    window.__VIEWER__ = {
      version: String(DATA.version || '1'),
      get mode() { return state.mode; },
      get current() { return state.current; },
      get overlayOpen() { return state.overlayOpen; },
      get ready() { return !!state.ready; },
      isReady: () => !!state.ready,
      getState: () => ({
        current: state.current,
        mode: state.mode,
        overlayOpen: state.overlayOpen,
        designIds: designs.map(d => d.id),
        ready: !!state.ready,
        yaw: Math.round(state.yaw * 100) / 100,
        pitch: Math.round(state.pitch * 100) / 100,
        zoom: Math.round(state.zoom * 1000) / 1000,
        fallbackReason: state.fallbackReason || null,
        error: state.error || null,
        frames: state.frames,
        overlayUrl: state.overlayOpen ? workbenchUrl() : null
      }),
      switchDesign: id => switchDesign(String(id == null ? '' : id), {}),
      openWorkbench,
      closeWorkbench,
      resetView: () => resetView(false),
      designs: Object.freeze(designs.map(d => Object.freeze({
        id: d.id, name: d.name, texture: d.texture, width: d.width, height: d.height
      })))
    };
    overlay.setAttribute('aria-hidden', 'true');
    overlaySub.textContent = overlayDefaultSub();
    const start = resolveStart();
    switchDesign(start.id, { notifyWorkbench: false });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
