(function () {
  'use strict';
  const DATA = window.__WB_DATA__;
  if (!DATA || !Array.isArray(DATA.designs)) { document.body.innerHTML = '<p style="padding:24px">素材数据未载入。</p>'; return; }
  const W = DATA.canvas[0], H = DATA.canvas[1];
  const $ = id => document.getElementById(id);
  const stage = $('stage'), ctx = stage.getContext('2d');
  const layerList = $('layerList'), tabsEl = $('designTabs');
  const imgCache = new Map(), loading = new Map();
  const state = {}, baseState = {};
  const embedded = window.parent && window.parent !== window;
  let cur = null, selectedId = null, compareMode = false, busy = false, drag = null;

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const fmt = n => (Math.round(n * 10) / 10).toString();
  const normRot = r => { r = ((r + 180) % 360 + 360) % 360 - 180; return r === -180 ? 180 : r; };
  const designById = id => DATA.designs.find(d => d.id === id) || null;
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
  ));

  function setStatus(text, err) {
    const el = $('status');
    el.textContent = text;
    el.classList.toggle('err', !!err);
  }
  function loadImg(src) {
    if (imgCache.has(src)) return Promise.resolve(imgCache.get(src));
    if (loading.has(src)) return loading.get(src);
    const p = new Promise((resolve, reject) => {
      const im = new Image();
      im.decoding = 'async';
      im.onload = () => { imgCache.set(src, im); resolve(im); };
      im.onerror = () => reject(new Error('图像载入失败'));
      im.src = src;
    });
    loading.set(src, p);
    return p;
  }
  function ensureDesign(d) {
    return Promise.all([d.baseSrc, d.origSrc, ...d.layers.map(l => l.src)].map(loadImg));
  }
  function initState() {
    for (const d of DATA.designs) {
      for (const l of d.layers) {
        const def = { x: l.default.x, y: l.default.y, scale: l.default.scale, rot: l.default.rot, visible: l.default.visible !== false };
        baseState[l.id] = Object.assign({}, def);
        state[l.id] = Object.assign({}, def);
      }
    }
  }
  function buildTabs() {
    tabsEl.innerHTML = '<span class="tabLabel">方案</span>' + DATA.designs.map(d =>
      `<button type="button" class="tab" data-style="${esc(d.id)}" role="tab" aria-selected="false"><span class="num">${esc(d.id)}</span><span class="nm">${esc(d.name)}</span></button>`
    ).join('');
    tabsEl.addEventListener('click', e => {
      const b = e.target.closest('.tab');
      if (!b || !cur || b.dataset.style === cur.id || busy) return;
      switchDesign(b.dataset.style, {});
    });
  }
  function syncTabs() {
    tabsEl.querySelectorAll('.tab').forEach(b => {
      const on = !!cur && b.dataset.style === cur.id;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }
  function eyeSvg() {
    return '<svg class="eyeOn" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M2.5 12S6 5.6 12 5.6 21.5 12 21.5 12 18 18.4 12 18.4 2.5 12 2.5 12Z" stroke="currentColor" stroke-width="1.8"/><circle cx="12" cy="12" r="3.1" fill="currentColor"/></svg>' +
      '<svg class="eyeOff" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3.2 3.2l17.6 17.6M9.9 5.9A9.8 9.8 0 0 1 12 5.6c6 0 9.5 6.4 9.5 6.4a16.8 16.8 0 0 1-3.2 4.1M6.2 7.6A17.2 17.2 0 0 0 2.5 12S6 18.4 12 18.4c1.1 0 2.2-.2 3.1-.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  }
  function renderLayerList() {
    if (!cur) return;
    const topDown = cur.layers.slice().sort((a, b) => b.z - a.z);
    layerList.innerHTML = topDown.map((l, i) => {
      const st = state[l.id];
      const role = i === 0 ? '上层' : (i === topDown.length - 1 ? '下层' : '中层');
      const title = l.title.replace(/^\d+_/, '');
      const safeId = esc(l.id), safeTitle = esc(title), safeSrc = esc(l.thumb || l.src);
      return `<div class="layerRow${st.visible ? '' : ' off'}${l.id === selectedId ? ' selected' : ''}" data-layer-id="${safeId}" role="button" tabindex="0" aria-pressed="${l.id === selectedId}">
        <button type="button" class="eye" data-eye="${safeId}" aria-label="${st.visible ? '隐藏' : '显示'}${safeTitle}" aria-pressed="${st.visible}">${eyeSvg()}</button>
        <div class="thumb"><img src="${safeSrc}" alt=""></div>
        <div class="layerText"><div class="layerTitle">${safeTitle}</div><div class="layerSub">${esc(l.size_px[0])}×${esc(l.size_px[1])} · 透明 PNG</div></div>
        <span class="zBadge">${role} · ${esc(l.z + 1)}</span>
      </div>`;
    }).join('');
  }
  function refreshRows() {
    if (!cur) return;
    layerList.querySelectorAll('.layerRow').forEach(row => {
      const id = row.dataset.layerId, st = state[id];
      row.classList.toggle('off', !st.visible);
      row.classList.toggle('selected', id === selectedId);
      row.setAttribute('aria-pressed', id === selectedId ? 'true' : 'false');
      const eye = row.querySelector('.eye');
      if (eye) {
        eye.setAttribute('aria-pressed', st.visible ? 'true' : 'false');
        const title = (cur.layers.find(l => l.id === id) || {}).title || '';
        eye.setAttribute('aria-label', (st.visible ? '隐藏' : '显示') + title.replace(/^\d+_/, ''));
      }
    });
  }
  function updateBadge() {
    if (!cur) return;
    const vis = cur.layers.filter(l => state[l.id].visible).length;
    $('badge').textContent = `${cur.id} ${cur.name} · 底图 + ${vis}/${cur.layers.length} 图层` + (compareMode ? ' · 原图对照' : '');
    $('layerCount').textContent = `${cur.layers.length} 个 · 可见 ${vis}`;
    $('origBadge').hidden = !compareMode;
    stage.classList.toggle('comparing', compareMode);
    const allVis = vis === cur.layers.length;
    $('btnToggleAll').textContent = (vis === 0) ? '显示全部元素' : '隐藏全部元素';
  }
  function drawStage() {
    if (!cur) return;
    ctx.clearRect(0, 0, W, H);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    if (compareMode) {
      const oi = imgCache.get(cur.origSrc);
      if (oi) ctx.drawImage(oi, 0, 0, W, H);
      return;
    }
    const bi = imgCache.get(cur.baseSrc);
    if (!bi) return;
    ctx.drawImage(bi, 0, 0, W, H);
    for (const l of cur.layers.slice().sort((a, b) => a.z - b.z)) {
      const st = state[l.id]; if (!st.visible) continue;
      const im = imgCache.get(l.src); if (!im) continue;
      ctx.save();
      ctx.translate(st.x * W, st.y * H);
      ctx.rotate(st.rot * Math.PI / 180);
      ctx.scale(st.scale, st.scale);
      ctx.drawImage(im, -l.size_px[0] / 2, -l.size_px[1] / 2, l.size_px[0], l.size_px[1]);
      ctx.restore();
    }
    // 仅屏幕预览的选中框；导出合成图不包含
    const sl = cur.layers.find(l => l.id === selectedId);
    const st = sl && state[sl.id];
    if (sl && st && st.visible) {
      const w = sl.size_px[0], h = sl.size_px[1];
      ctx.save();
      ctx.translate(st.x * W, st.y * H);
      ctx.rotate(st.rot * Math.PI / 180);
      ctx.scale(st.scale, st.scale);
      ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(11,122,115,.95)'; ctx.setLineDash([14, 9]);
      ctx.strokeRect(-w / 2 - 4, -h / 2 - 4, w + 8, h + 8);
      ctx.setLineDash([]); ctx.fillStyle = '#0b7a73'; ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 2;
      for (const [hx, hy] of [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]) {
        ctx.beginPath(); ctx.rect(hx - 6, hy - 6, 12, 12); ctx.fill(); ctx.stroke();
      }
      ctx.restore();
    }
  }
  function updateControls() {
    if (!cur) return;
    const l = cur.layers.find(x => x.id === selectedId) || cur.layers[0];
    if (!l) return;
    const st = state[l.id];
    $('scaleRange').value = st.scale;
    $('rotRange').value = st.rot;
    $('scaleOut').textContent = Math.round(st.scale * 100) + '%';
    $('rotOut').textContent = Math.round(st.rot) + '°';
    $('selMeta').textContent = l.title.replace(/^\d+_/, '') + ' · ' + l.size_px[0] + '×' + l.size_px[1];
    $('coords').textContent = `中心坐标：${(st.x * 100).toFixed(1)}% , ${(st.y * 100).toFixed(1)}%　·　缩放 ${Math.round(st.scale * 100)}%　·　旋转 ${Math.round(st.rot)}°`;
  }
  function selectLayer(id) {
    if (!cur || !cur.layers.some(l => l.id === id)) return;
    selectedId = id; refreshRows(); updateControls(); drawStage();
  }
  function toggleVisible(id) {
    if (!cur) return;
    const l = cur.layers.find(x => x.id === id); if (!l) return;
    state[id].visible = !state[id].visible;
    refreshRows(); updateBadge(); drawStage();
    const vis = cur.layers.filter(x => state[x.id].visible).length;
    setStatus(`${state[id].visible ? '显示' : '隐藏'}“${l.title.replace(/^\d+_/, '')}” · 可见 ${vis}/${cur.layers.length}`);
  }
  let switchToken = 0;
  function switchDesign(id, options) {
    const d = designById(id); if (!d) return Promise.resolve(false);
    const token = ++switchToken;
    cur = d;
    compareMode = false;
    $('btnCompare').setAttribute('aria-pressed', 'false');
    const top = d.layers.slice().sort((a, b) => b.z - a.z)[0];
    selectedId = top ? top.id : null;
    renderLayerList(); syncTabs(); updateBadge(); updateControls();
    $('btnToggleAll').disabled = true;
    setStatus('正在载入 ' + d.id + ' ' + d.name + ' …');
    drawStage();
    return ensureDesign(d).then(() => {
      if (token !== switchToken) return false;
      $('btnToggleAll').disabled = false;
      drawStage(); updateBadge(); updateControls();
      setStatus(options && options.status ? options.status : `已载入 ${d.id} ${d.name} · 可直接拖动元素`);
      return true;
    }).catch(err => {
      if (token === switchToken) setStatus('载入失败：' + err.message, true);
      console.error(err);
      return false;
    });
  }
  function resetCurrent() {
    if (!cur) return;
    for (const l of cur.layers) state[l.id] = Object.assign({}, baseState[l.id]);
    if (!cur.layers.some(l => l.id === selectedId)) selectedId = cur.layers[cur.layers.length - 1].id;
    refreshRows(); updateControls(); updateBadge(); drawStage();
    setStatus('已重置当前款布局');
  }
  function resetAll() {
    for (const d of DATA.designs) for (const l of d.layers) state[l.id] = Object.assign({}, baseState[l.id]);
    if (cur) selectedId = cur.layers[cur.layers.length - 1].id;
    refreshRows(); updateControls(); updateBadge(); drawStage();
    setStatus('已重置全部方案的布局与显隐');
  }

  // ---------- 画布交互 ----------
  function logicalFromEvent(e) {
    const r = stage.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width * W, (e.clientY - r.top) / r.height * H];
  }
  function hitLayer(px, py) {
    if (!cur) return null;
    for (const l of cur.layers.slice().sort((a, b) => b.z - a.z)) {
      const st = state[l.id]; if (!st.visible) continue;
      const dx = px - st.x * W, dy = py - st.y * H;
      const ang = -st.rot * Math.PI / 180;
      const lx = (dx * Math.cos(ang) - dy * Math.sin(ang)) / st.scale;
      const ly = (dx * Math.sin(ang) + dy * Math.cos(ang)) / st.scale;
      if (Math.abs(lx) <= l.size_px[0] / 2 + 4 && Math.abs(ly) <= l.size_px[1] / 2 + 4) return l;
    }
    return null;
  }
  stage.addEventListener('pointerdown', e => {
    if (!cur || compareMode || busy || e.button > 0) return;
    e.preventDefault();
    const [px, py] = logicalFromEvent(e);
    const hit = hitLayer(px, py);
    if (!hit) { setStatus('点在底图区域不会移动元素；请点中一个可见元素，或点“显示全部元素”。'); return; }
    selectLayer(hit.id);
    const st = state[hit.id];
    drag = { id: hit.id, sx: px, sy: py, ox: st.x * W, oy: st.y * H, moved: false };
    try { stage.setPointerCapture(e.pointerId); } catch (err) {}
    stage.classList.add('dragging');
  });
  stage.addEventListener('pointermove', e => {
    if (!drag) return;
    const [px, py] = logicalFromEvent(e);
    const st = state[drag.id];
    st.x = clamp((drag.ox + px - drag.sx) / W, 0, 1);
    st.y = clamp((drag.oy + py - drag.sy) / H, 0, 1);
    if (Math.hypot(px - drag.sx, py - drag.sy) > 2.5) drag.moved = true;
    drawStage(); updateControls();
  });
  function endDrag(e) {
    if (!drag) return;
    const id = drag.id, moved = drag.moved;
    drag = null;
    stage.classList.remove('dragging');
    if (e && e.pointerId !== undefined) { try { stage.releasePointerCapture(e.pointerId); } catch (err) {} }
    const l = cur.layers.find(x => x.id === id);
    if (moved) setStatus(`已移动“${l.title.replace(/^\d+_/, '')}” · 中心 ${(state[id].x * 100).toFixed(1)}%, ${(state[id].y * 100).toFixed(1)}%`);
    else setStatus(`已选中“${l.title.replace(/^\d+_/, '')}”，拖动即可自由移动`);
  }
  stage.addEventListener('pointerup', endDrag);
  stage.addEventListener('pointercancel', endDrag);

  // ---------- 侧栏/按钮 ----------
  layerList.addEventListener('click', e => {
    const eye = e.target.closest('.eye');
    if (eye) { toggleVisible(eye.dataset.eye); return; }
    const row = e.target.closest('.layerRow');
    if (row) { selectLayer(row.dataset.layerId); setStatus('已选中“' + (cur.layers.find(l => l.id === row.dataset.layerId).title.replace(/^\d+_/, '')) + '”'); }
  });
  layerList.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const row = e.target.closest('.layerRow'); if (!row) return;
    e.preventDefault(); selectLayer(row.dataset.layerId);
  });
  $('scaleRange').addEventListener('input', e => {
    if (!cur) return; const st = state[selectedId]; if (!st) return;
    st.scale = clamp(+e.target.value, 0.25, 3); updateControls(); drawStage();
  });
  $('rotRange').addEventListener('input', e => {
    if (!cur) return; const st = state[selectedId]; if (!st) return;
    st.rot = normRot(+e.target.value); updateControls(); drawStage();
  });
  $('btnRotL').addEventListener('click', () => { if (!cur) return; const st = state[selectedId]; if (!st) return; st.rot = normRot(st.rot - 15); updateControls(); drawStage(); setStatus('已旋转 -15°'); });
  $('btnRotR').addEventListener('click', () => { if (!cur) return; const st = state[selectedId]; if (!st) return; st.rot = normRot(st.rot + 15); updateControls(); drawStage(); setStatus('已旋转 +15°'); });
  $('btnResetSel').addEventListener('click', () => {
    if (!cur || !selectedId) return; state[selectedId] = Object.assign({}, baseState[selectedId]);
    refreshRows(); updateControls(); updateBadge(); drawStage(); setStatus('已把所选元素复原到初始位置与大小');
  });
  $('btnResetDesign').addEventListener('click', resetCurrent);
  $('btnResetAll').addEventListener('click', resetAll);
  $('btnToggleAll').addEventListener('click', () => {
    if (!cur) return;
    const vis = cur.layers.filter(l => state[l.id].visible).length;
    const target = vis !== 0; // 有可见元素时先全部隐藏；全部隐藏时再全部显示
    cur.layers.forEach(l => { state[l.id].visible = !target ? true : false; });
    if (target) {
      // 隐藏全部时把可见显示按钮文案变为“显示全部元素”
      cur.layers.forEach(l => { state[l.id].visible = false; });
      setStatus('已隐藏全部元素：现在只看到补全底图，可检查原遮挡区。');
    } else {
      cur.layers.forEach(l => { state[l.id].visible = true; });
      setStatus('已显示全部元素：恢复默认构图。');
    }
    refreshRows(); updateBadge(); updateControls(); drawStage();
  });
  $('btnCompare').addEventListener('click', () => {
    if (!cur) return;
    compareMode = !compareMode;
    $('btnCompare').setAttribute('aria-pressed', compareMode ? 'true' : 'false');
    updateBadge(); drawStage();
    setStatus(compareMode ? '正在显示原图对照；再次点击返回可动构图' : '已返回可动构图');
  });
  $('btnHelp').addEventListener('click', () => $('helpDlg').showModal());
  $('btnHelpClose').addEventListener('click', () => $('helpDlg').close());
  $('helpDlg').addEventListener('click', e => { if (e.target === $('helpDlg')) $('helpDlg').close(); });

  // ---------- 导出/布局 ----------
  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  function exportComposite() {
    if (!cur || busy) return;
    busy = true; setStatus('正在生成当前款合成 PNG …');
    ensureDesign(cur).then(() => new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)))).then(() => {
      const c = document.createElement('canvas'); c.width = W; c.height = H;
      const g = c.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
      g.drawImage(imgCache.get(cur.baseSrc), 0, 0, W, H);
      for (const l of cur.layers.slice().sort((a, b) => a.z - b.z)) {
        const st = state[l.id]; if (!st.visible) continue;
        g.save(); g.translate(st.x * W, st.y * H); g.rotate(st.rot * Math.PI / 180); g.scale(st.scale, st.scale);
        g.drawImage(imgCache.get(l.src), -l.size_px[0] / 2, -l.size_px[1] / 2, l.size_px[0], l.size_px[1]); g.restore();
      }
      return new Promise((resolve, reject) => c.toBlob(b => b ? resolve(b) : reject(new Error('浏览器未返回图像')), 'image/png'));
    }).then(blob => {
      const name = `${cur.id}_${cur.name}_可动合成_${W}x${H}.png`;
      downloadBlob(blob, name);
      setStatus('已导出 ' + name + `（${W}×${H} 预览成图，不含选框）`);
    }).catch(err => { console.error(err); setStatus('导出失败：' + err.message, true); }).finally(() => { busy = false; });
  }
  function snapshot() {
    const layouts = {};
    for (const d of DATA.designs) {
      layouts[d.id] = d.layers.map(l => ({ id: l.id, title: l.title, x: +state[l.id].x.toFixed(5), y: +state[l.id].y.toFixed(5), scale: +state[l.id].scale.toFixed(4), rot: +state[l.id].rot.toFixed(2), visible: !!state[l.id].visible }));
    }
    return { app: DATA.app || '可动要素工作台', version: DATA.version || 1, savedAt: new Date().toISOString(), canvas: [W, H], currentDesign: cur ? cur.id : null, layouts };
  }
  $('btnExportPng').addEventListener('click', exportComposite);
  $('btnSaveLayout').addEventListener('click', () => {
    if (!cur) return;
    const payload = snapshot();
    const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
    const name = `可动要素布局_${stamp}.json`;
    downloadBlob(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }), name);
    setStatus('已保存布局 JSON：' + name + '（含全部方案图层）');
  });
  $('btnLoadLayout').addEventListener('click', () => $('fileLayout').click());
  $('fileLayout').addEventListener('change', e => {
    const f = e.target.files && e.target.files[0]; e.target.value = '';
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const raw = JSON.parse(String(reader.result));
        if (!raw || typeof raw !== 'object' || !raw.layouts || typeof raw.layouts !== 'object') throw new Error('缺少 layouts');
        let count = 0;
        const num = (v, lo, hi, fb) => { const n = Number(v); return Number.isFinite(n) ? clamp(n, lo, hi) : fb; };
        for (const d of DATA.designs) {
          const arr = raw.layouts[d.id]; if (!Array.isArray(arr)) continue;
          for (const item of arr) {
            if (!item || typeof item.id !== 'string') continue;
            const l = d.layers.find(x => x.id === item.id); if (!l) continue;
            const st = state[l.id];
            st.x = num(item.x, 0, 1, st.x); st.y = num(item.y, 0, 1, st.y);
            st.scale = num(item.scale, 0.25, 3, st.scale);
            const r = Number(item.rot); st.rot = Number.isFinite(r) ? normRot(r) : st.rot;
            if (typeof item.visible === 'boolean') st.visible = item.visible;
            count++;
          }
        }
        if (!count) throw new Error('没有匹配到任何图层 id');
        let next = raw.currentDesign && designById(raw.currentDesign) ? raw.currentDesign : cur.id;
        switchDesign(next, { status: `已载入布局：${count} 个图层 · 当前 ${next} ${designById(next).name}` });
      } catch (err) { setStatus('载入布局失败：' + err.message, true); }
    };
    reader.onerror = () => setStatus('读取布局文件失败', true);
    reader.readAsText(f, 'utf-8');
  });
  $('btnViewer').addEventListener('click', () => {
    if (!cur) return;
    if (embedded) {
      window.parent.postMessage({ type: 'movable-workbench:switch-design', style: cur.id }, '*');
      setStatus(`已通知三维查看器切换到 ${cur.id} ${cur.name}`);
      setTimeout(() => { try { window.parent.postMessage({ type: 'movable-workbench:close' }, '*'); } catch (err) {} }, 120);
    } else if (DATA.viewerHref) {
      const sep = String(DATA.viewerHref).includes('?') ? '&' : '?';
      const target = DATA.viewerHref + sep + 'design=' + encodeURIComponent(cur.id);
      setStatus('正在打开三维查看器…');
      window.location.href = target;
    } else {
      setStatus('此示例未配置三维查看器；请使用可动要素工作台与导出资产。');
    }
  });
  window.addEventListener('message', e => {
    const m = e.data;
    if (!m || typeof m !== 'object') return;
    if (m.type === 'movable-workbench:set-design') {
      const id = String(m.style || '');
      if (designById(id) && (!cur || id !== cur.id)) switchDesign(id, { status: `已随三维查看器定位到 ${id} ${designById(id).name}` });
    } else if (m.type === 'movable-workbench:request-return') {
      // 查看器外层“返回三维查看器”：把工作台里当前选中的款带回三维视图
      if (embedded && cur) window.parent.postMessage({ type: 'movable-workbench:switch-design', style: cur.id }, '*');
    }
  });
  // When embedded in the viewer overlay, Esc inside this iframe is not visible
  // to the parent (file:// frames are opaque origins). Ask the host to close
  // the overlay unless the local help dialog is open first.
  window.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !embedded) return;
    if (document.querySelector('dialog[open]')) return;
    try { window.parent.postMessage({ type: 'movable-workbench:close' }, '*'); } catch (err) {}
  });

  // 初始化与对外测试接口
  function init() {
    initState(); buildTabs();
    stage.width = W; stage.height = H;
    $('canvasFoot').textContent = `画布 ${W}×${H} · 图层保持原始分辨率 · 底图只在被元素遮挡的局部编辑区补全`;
    if (!embedded) $('btnViewer').hidden = !DATA.viewerHref;
    if (DATA.demo) $('demoNote').textContent = DATA.demoNote || '合成示例 · 程序化绘制';
    $('demoNote').hidden = !DATA.demo;
    const q = new URLSearchParams(location.search || '');
    const start = designById(q.get('design')) || DATA.designs[0];
    if (embedded) document.body.classList.add('embedded');
    switchDesign(start.id, { status: '就绪 · 拖动元素自由构图；点“隐藏全部元素”可检查补全底图' });
  }
  window.__WB__ = {
    version: DATA.version,
    getDesign: () => cur ? cur.id : null,
    getState: () => cur ? {
      current: cur.id, selectedId, compareMode, busy,
      layers: cur.layers.map(l => ({ id: l.id, title: l.title, z: l.z, ...state[l.id] }))
    } : null,
    switchDesign: (id) => switchDesign(id, {}),
    defaults: () => DATA.designs.map(d => ({ id: d.id, name: d.name, layers: d.layers.map(l => ({ id: l.id, title: l.title, ...l.default })) })),
    allState: () => JSON.parse(JSON.stringify(state)),
    bounds: () => { const r = stage.getBoundingClientRect(); return { left: r.left, top: r.top, width: r.width, height: r.height }; }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
