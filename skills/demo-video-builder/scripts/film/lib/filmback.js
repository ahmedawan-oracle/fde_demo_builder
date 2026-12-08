/* filmback.js — FILMBACK: develops a drawn frame the way a camera records it (v5.3).

   The GL canvas of a 3D world (lib/world3d.js), or any canvas a scene draws itself, is never shown. Each frame is
   developed onto a 2D canvas instead:
     motion blur      several sub-frames inside the shutter time are averaged (fast shots: sub 8, shutter 1/50)
     depth of field   the far rows of the frame, the near rows, or both are blurred (close shots)
     bloom            bright areas bleed into their surroundings
     glare            the brightest areas streak sideways, the way a lens flares on a low sun or a floodlight
     grain            seeded noise laid over the frame, moved by the frame number
   Every temporary canvas is cleared for every frame and the grain is a function of the frame number, so a frame never
   depends on the frame before it: a cold __seek(t) and a stepped render develop the same pixels.

     FILMBACK.create(host, o)      o: { source: canvas, render: fn, fps: 30, seed: 97, stage: [1280, 720] }
                                   source = the canvas to develop (W.canvas); render = draws the posed picture into it (W.render)
     fb.shoot(t, pose, lens)       pose(tt) poses the picture for film time tt; the film back renders and records it.
                                   After the call the picture is posed at t, so labels can be placed from it.
       lens: { sub: 1, shutter: 1/60, dof: { blur: 7, far: [sharpRow, blurredRow], near: [sharpRow, blurredRow] },
               bloom: 1, glare: 1, grain: 0.11 }      rows and blur in stage pixels (0 = top row, 720 = bottom row)
     fb.show(opacity)              show or hide the developed frame
     fb.meter()                    { luma, clipped, black }: mean display luma, share of blown pixels, share of black pixels
     fb.hash()                     a hash of the developed pixels
     fb.audit(times, shootAt)      shoots every time in order, in reverse order and twice: the hashes must agree
     fb.sheet(times, shootAt, o)   look-dev only: several film times in one still, each labelled with its time and meter

   Rules the film back keeps
     - an unknown lens key, an impossible value and a lens that is not an object are errors, not a silent default (a
       mistyped 'shuter' would otherwise render a whole shot without blur);
     - the shutter cannot stay open longer than one frame (1 / fps seconds). A film that is not rendered at 30 frames
       a second passes its rate as o.fps: the shutter limit and the grain's frame number follow it;
     - it develops a 3D world or a drawn canvas, never product footage: a source inside the footage lane is refused.
   Depth of field is by rows, not by distance: it suits a subject that sits wholly below the horizon line of the shot
   (camera above the subject, looking down the ground). A subject that crosses the blurred rows is blurred with them.

   Scene wiring:
     <script src="lib/world3d.js"></script><script src="lib/filmback.js"></script>
     const W = WORLD3D.create(host), fb = FILMBACK.create(host, { source: W.canvas, render: W.render });
     function frame(t) { fb.shoot(t, tt => W.pose(tt, pose), { sub: 8, shutter: 1 / 50 }); }

   Node (no browser): node lib/filmback.js --selftest
   JSON out; exit 0 ok, 1 findings, 2 usage. */
(function (root) {
  'use strict';
  const IS_NODE = typeof window === 'undefined';
  const FB = {}, TILE = 512;
  FB.DEFAULTS = { sub: 1, shutter: 1 / 60, dof: null, bloom: 1, glare: 1, grain: 0.11 };
  const KEYS = Object.keys(FB.DEFAULTS);
  const bad = msg => { throw new Error('filmback.js: ' + msg); };
  const num = (v, name, lo, hi) => { if (typeof v !== 'number' || !isFinite(v) || v < lo || v > hi) bad('lens.' + name + ' must be a number from ' + lo + ' to ' + hi + ' (got ' + JSON.stringify(v) + ')'); return v; };
  const rng = seed => { let s = ((Math.floor(seed) % 2147483646) + 2147483646) % 2147483646 + 1; return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; }; };

  /* ---------- pure parts ---------- */
  /* a checked copy of a lens, defaults filled in */
  FB.lens = (o, fps, stageH) => {
    if (o != null && (typeof o !== 'object' || Array.isArray(o))) bad('a lens is an object such as { sub: 8, shutter: 1 / 50 } (got ' + JSON.stringify(o) + ')');
    o = o || {}; fps = fps == null ? 30 : fps; stageH = stageH || 720;
    if (typeof fps !== 'number' || !(fps > 0) || !isFinite(fps)) bad('the frame rate is a number of frames a second, above 0 (got ' + JSON.stringify(fps) + ')');
    Object.keys(o).forEach(k => { if (KEYS.indexOf(k) < 0) bad('unknown lens key "' + k + '" (a lens has: ' + KEYS.join(', ') + ')'); });
    const L = Object.assign({}, FB.DEFAULTS, o);
    num(L.sub, 'sub', 1, 32); if (L.sub !== Math.floor(L.sub)) bad('lens.sub is a whole number of sub-frames (got ' + L.sub + ')');
    num(L.shutter, 'shutter', 0.0001, 1);
    if (L.shutter > 1 / fps + 1e-9) bad('lens.shutter is ' + L.shutter.toFixed(4) + ' s: at ' + fps + ' frames a second the shutter cannot stay open longer than 1/' + fps + ' s');
    num(L.bloom, 'bloom', 0, 4); num(L.glare, 'glare', 0, 4); num(L.grain, 'grain', 0, 1);
    if (L.dof) { const d = L.dof; Object.keys(d).forEach(k => { if (['blur', 'far', 'near'].indexOf(k) < 0) bad('unknown lens.dof key "' + k + '" (depth of field has: blur, far, near)'); });
      num(d.blur, 'dof.blur', 0.5, 40);
      if (!d.far && !d.near) bad('lens.dof needs far: [sharpRow, blurredRow], near: [sharpRow, blurredRow], or both');
      const pair = (p, name) => { if (!Array.isArray(p) || p.length !== 2) bad('lens.dof.' + name + ' is [sharpRow, blurredRow] in stage pixels'); num(p[0], 'dof.' + name + '[0]', 0, stageH); num(p[1], 'dof.' + name + '[1]', 0, stageH); };
      if (d.far) { pair(d.far, 'far'); if (d.far[1] >= d.far[0]) bad('lens.dof.far is [sharpRow, blurredRow] with the blurred row ABOVE the sharp row (a smaller number): the far part of a shot is the upper part (got ' + d.far.join(', ') + ')'); }
      if (d.near) { pair(d.near, 'near'); if (d.near[1] <= d.near[0]) bad('lens.dof.near is [sharpRow, blurredRow] with the blurred row BELOW the sharp row (a larger number): the near part of a shot is the lower part (got ' + d.near.join(', ') + ')'); }
      if (d.far && d.near && d.near[0] < d.far[0]) bad('lens.dof: the sharp band is empty: far is sharp from row ' + d.far[0] + ' down, near is sharp only down to row ' + d.near[0]); }
    return L;
  };
  /* the film times of the sub-frames: spread evenly inside the shutter time, centred on t; one sub-frame is t itself */
  FB.subTimes = (t, n, shutter) => { const a = []; for (let k = 0; k < n; k++) a.push(n > 1 ? t + ((k + 0.5) / n - 0.5) * shutter : t); return a; };
  FB.frameIndex = (t, fps) => Math.round(t * (fps || 30));
  /* where the grain tile starts for a frame: two steps that share no factor with the tile, so 512 frames pass before a repeat */
  FB.grainOffset = frame => [(((frame * 173) % TILE) + TILE) % TILE, (((frame * 311) % TILE) + TILE) % TILE];
  /* the grain tile: seeded Gaussian noise round mid grey (an overlay of mid grey changes nothing), RGBA bytes */
  FB.grainBytes = seed => { const r = rng(seed), d = new Uint8ClampedArray(TILE * TILE * 4);
    for (let i = 0; i < TILE * TILE; i++) { const a = r(), b = r(), v = 128 + 46 * Math.sqrt(-2 * Math.log(a + 1e-9)) * Math.cos(6.283185307 * b); d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = v; d[i * 4 + 3] = 255; }
    return d; };
  /* the blur mask down the frame as gradient stops [position 0..1, alpha]: 1 = blurred, 0 = sharp */
  FB.dofStops = (dof, stageH) => { const s = [];
    if (dof.far) s.push([0, 1], [dof.far[1] / stageH, 1], [dof.far[0] / stageH, 0]); else s.push([0, 0]);
    if (dof.near) s.push([dof.near[0] / stageH, 0], [dof.near[1] / stageH, 1], [1, 1]); else s.push([1, 0]);
    return s; };
  FB.fnv = bytes => { let h = 2166136261; for (let i = 0; i < bytes.length; i++) { h ^= bytes[i]; h = Math.imul(h, 16777619); } return (h >>> 0).toString(16).padStart(8, '0'); };
  const inFootage = el => !!(el && typeof el.closest === 'function' && el.closest('#clipWrap, #pageView, [data-footage]'));

  /* ========================================================================================================
     FILMBACK.create(host, o) -> fb
     host: the element the developed canvas is appended to. o.source is hidden: only the developed frame is shown.
     ======================================================================================================== */
  FB.create = (host, o) => {
    o = o || {};
    const doc = o.document || root.document, src = o.source;
    if (!src || typeof src.getContext !== 'function') bad('FILMBACK.create needs o.source: the canvas to develop (for a 3D world, W.canvas)');
    if (typeof o.render !== 'function') bad('FILMBACK.create needs o.render: the function that draws the posed picture into the source canvas (for a 3D world, W.render)');
    if (inFootage(src)) bad('the film back develops a 3D world or a drawn canvas, never product footage: grain, bloom and blur do not go on recorded pixels');
    const stage = o.stage || [1280, 720], fps = o.fps == null ? 30 : o.fps, Wf = o.width || src.width, Hf = o.height || src.height;
    if (!Array.isArray(stage) || stage.length !== 2 || !(stage[0] > 0) || !(stage[1] > 0)) bad('o.stage is the size of the stage in CSS pixels, [1280, 720] (got ' + JSON.stringify(stage) + ')');
    if (typeof fps !== 'number' || !(fps > 0) || !isFinite(fps)) bad('o.fps is the frame rate of the film, a number above 0 (got ' + JSON.stringify(fps) + '): the shutter limit and the grain follow it');
    if (!(Wf >= 1) || !(Hf >= 1)) bad('the source canvas has no size yet (' + Wf + ' x ' + Hf + '): size it before FILMBACK.create, or pass o.width and o.height');
    const k = Wf / stage[0], kf = Wf / 1920;
    const mk = (w, h) => { const c = doc.createElement('canvas'); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; };
    const reset = c => { c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over'; c.filter = 'none'; };
    const px = v => v.toFixed(2) + 'px';
    const film = mk(Wf, Hf); film.className = 'fb'; film.setAttribute('data-diegetic', '');
    film.style.cssText = 'position:absolute;left:0;top:0;width:' + stage[0] + 'px;height:' + stage[1] + 'px;display:block;pointer-events:none';
    if (host && host.appendChild) host.appendChild(film);
    if (src.style) src.style.display = 'none';
    const fx = film.getContext('2d'), tmp = mk(Wf, Hf), tx = tmp.getContext('2d'), half = mk(Wf / 2, Hf / 2), hx = half.getContext('2d'), small = mk(Wf / 4, Hf / 4), sx = small.getContext('2d');
    /* the glare strip: the bloom copy squeezed sideways in four exact halvings, so a point of light becomes a streak when it is stretched back */
    const squeeze = [small, mk(Wf / 8, Hf / 4), mk(Wf / 16, Hf / 4), mk(Wf / 32, Hf / 4), mk(Wf / 64, Hf / 4)], strip = squeeze[4];
    const grain = mk(TILE, TILE); { const g = grain.getContext('2d'), id = g.createImageData(TILE, TILE); id.data.set(FB.grainBytes(o.seed == null ? 97 : o.seed)); g.putImageData(id, 0, 0); }
    const meterCv = mk(96, 54), mx = meterCv.getContext('2d', { willReadFrequently: true });
    let probe = null, sheet = null;
    const fb = { canvas: film, source: src, width: Wf, height: Hf, fps, last: null };

    fb.shoot = (t, pose, lens) => {
      if (typeof t !== 'number' || !isFinite(t) || typeof pose !== 'function') bad('fb.shoot(t, pose, lens) takes a film time in seconds and the function that poses the picture for a time (got ' + JSON.stringify(t) + ', ' + typeof pose + ')');
      const L = FB.lens(lens, fps, stage[1]), times = FB.subTimes(t, L.sub, L.shutter);
      /* exposure: the mean of the sub-frames (each new one is blended in at 1 / its number) */
      reset(fx); fx.clearRect(0, 0, Wf, Hf);
      for (let i = 0; i < times.length; i++) { pose(times[i]); o.render(); fx.globalAlpha = 1 / (i + 1); fx.drawImage(src, 0, 0, Wf, Hf); }
      fx.globalAlpha = 1; if (times.length > 1) pose(t);
      if (L.dof) {                                                                  // a blurred copy, kept only where the mask says, laid over the sharp frame
        reset(tx); tx.clearRect(0, 0, Wf, Hf); tx.drawImage(film, 0, 0);
        tx.filter = 'blur(' + px(L.dof.blur * k) + ')'; tx.drawImage(film, 0, 0); tx.drawImage(film, 0, 0); tx.filter = 'none';   // twice: a blur fades to nothing at the frame edge, the second pass fills it
        tx.globalCompositeOperation = 'destination-in';
        const g = tx.createLinearGradient(0, 0, 0, Hf); FB.dofStops(L.dof, stage[1]).forEach(s => g.addColorStop(s[0], 'rgba(0,0,0,' + s[1] + ')'));
        tx.fillStyle = g; tx.fillRect(0, 0, Wf, Hf); tx.globalCompositeOperation = 'source-over';
        fx.drawImage(tmp, 0, 0);
      }
      if (L.bloom > 0 || L.glare > 0) {                                             // what is brighter than about half, at a quarter of the size (two exact halvings: a small lamp is averaged, not skipped)
        reset(hx); hx.clearRect(0, 0, half.width, half.height); hx.drawImage(film, 0, 0, half.width, half.height);
        reset(sx); sx.fillStyle = '#000'; sx.fillRect(0, 0, small.width, small.height);
        sx.filter = 'brightness(0.62) contrast(2.6) blur(' + px(3 * kf) + ')'; sx.drawImage(half, 0, 0, small.width, small.height); sx.filter = 'none';
        if (L.glare > 0) for (let i = 1; i < squeeze.length; i++) { const c = squeeze[i], cx = c.getContext('2d'); reset(cx); cx.fillStyle = '#000'; cx.fillRect(0, 0, c.width, c.height);
          cx.filter = i === 1 ? 'brightness(0.5) contrast(3.2)' : i === squeeze.length - 1 ? 'blur(' + px(1.5 * kf) + ')' : 'none'; cx.drawImage(squeeze[i - 1], 0, 0, c.width, c.height); cx.filter = 'none'; }
        fx.globalCompositeOperation = 'screen';
        if (L.bloom > 0) { fx.globalAlpha = Math.min(1, 0.5 * L.bloom); fx.drawImage(small, 0, 0, Wf, Hf);
          fx.filter = 'blur(' + px(26 * kf) + ')'; fx.globalAlpha = Math.min(1, 0.55 * L.bloom); fx.drawImage(small, 0, 0, Wf, Hf); fx.filter = 'none'; }
        if (L.glare > 0) { fx.globalAlpha = Math.min(1, 0.6 * L.glare); fx.filter = 'blur(' + px(2 * kf) + ')'; fx.drawImage(strip, 0, 0, Wf, Hf); fx.filter = 'none'; }
        fx.globalAlpha = 1; fx.globalCompositeOperation = 'source-over';
      }
      if (L.grain > 0) { const off = FB.grainOffset(FB.frameIndex(t, fps)); fx.globalCompositeOperation = 'overlay'; fx.globalAlpha = L.grain;
        for (let y = -off[1]; y < Hf; y += TILE) for (let x = -off[0]; x < Wf; x += TILE) fx.drawImage(grain, x, y);
        fx.globalAlpha = 1; fx.globalCompositeOperation = 'source-over'; }
      fb.last = { t, frame: FB.frameIndex(t, fps), lens: L };
      return fb;
    };
    fb.show = op => { const on = (op == null ? 1 : op) > 0.002; film.style.display = on ? 'block' : 'none'; if (on) film.style.opacity = Math.min(1, op == null ? 1 : op).toFixed(3); return on; };
    fb.meter = () => { reset(mx); mx.clearRect(0, 0, 96, 54); mx.drawImage(film, 0, 0, 96, 54); const d = mx.getImageData(0, 0, 96, 54).data, n = d.length / 4; let sum = 0, hi = 0, lo = 0;
      for (let i = 0; i < d.length; i += 4) { const l = (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) / 255; sum += l; if (Math.max(d[i], d[i + 1], d[i + 2]) >= 250) hi++; if (l <= 0.03) lo++; }
      return { luma: sum / n, clipped: hi / n, black: lo / n }; };
    /* read through a copy: reading the developed canvas itself can change how the browser rasterises it afterwards */
    fb.hash = () => { if (!probe) probe = mk(Wf, Hf); const p = probe.getContext('2d', { willReadFrequently: true }); reset(p); p.clearRect(0, 0, Wf, Hf); p.drawImage(film, 0, 0); return FB.fnv(p.getImageData(0, 0, Wf, Hf).data); };
    fb.audit = (times, shootAt) => { if (!Array.isArray(times) || !times.length || typeof shootAt !== 'function') bad('fb.audit(times, shootAt) needs at least one film time and the function that shoots a time: an audit of nothing would pass');
      const one = t => { shootAt(t); return fb.hash(); }, first = times.map(one), back = times.slice().reverse().map(one).reverse(), twice = times.map(t => { shootAt(t); return one(t); });
      const differing = times.filter((t, i) => first[i] !== back[i] || first[i] !== twice[i]);
      return { ok: differing.length === 0, times: times.length, shoots: times.length * 4, differing, hashes: first }; };
    /* q: { cols: 3, notes: [lines] | fn(cells) -> [lines] }. shootAt(t) shoots the frame and may return a short label. */
    fb.sheet = (times, shootAt, q) => { q = q || {}; const cols = q.cols || Math.min(3, times.length), rows = Math.ceil(times.length / cols), pad = Math.round(8 * kf), cw = Math.floor((Wf - pad * (cols + 1)) / cols), ch = Math.round(cw * Hf / Wf), fs = Math.max(9, Math.round(20 * kf));
      if (!sheet) { sheet = mk(Wf, Hf); sheet.className = 'fb-sheet'; sheet.style.cssText = film.style.cssText; if (host && host.appendChild) host.appendChild(sheet); }
      const sc = sheet.getContext('2d'); reset(sc); sc.fillStyle = '#05080a'; sc.fillRect(0, 0, Wf, Hf); sc.font = '600 ' + fs + 'px Consolas, "Courier New", monospace'; sc.textBaseline = 'top';
      const cells = times.map((t, i) => { const note = shootAt(t), m = fb.meter(), x = pad + (i % cols) * (cw + pad), y = pad + Math.floor(i / cols) * (ch + pad);
        sc.drawImage(film, x, y, cw, ch);
        const text = 't ' + t.toFixed(2) + ' s   luma ' + m.luma.toFixed(3) + '   blown ' + (m.clipped * 100).toFixed(1) + ' %' + (note ? '   ' + note : '');
        sc.fillStyle = 'rgba(0,0,0,0.62)'; sc.fillRect(x, y, Math.min(cw, sc.measureText(text).width + 2 * pad), fs + pad); sc.fillStyle = '#e9f3f9'; sc.fillText(text, x + pad, y + pad / 2);
        return { t, x, y, w: cw, h: ch, meter: m }; });
      const lines = typeof q.notes === 'function' ? q.notes(cells) : (q.notes || []); let y = 2 * pad + rows * (ch + pad);
      sc.fillStyle = '#9fd6c8'; lines.forEach(s => { sc.fillText(String(s), 2 * pad, y); y += Math.round(fs * 1.35); });
      sheet.style.display = 'block'; return { cells, canvas: sheet }; };
    fb.dispose = () => { [film, sheet].forEach(c => { if (c && c.parentNode) c.parentNode.removeChild(c); }); };
    return fb;
  };

  /* ---------- selftest (node, no browser): canvases that record every call and carry a signature of what was drawn on them ---------- */
  function fakeDocument(log) {
    let ids = 0; const mix = (a, s) => FB.fnv(Buffer.from(String(a) + '|' + s));
    const ctx2d = cv => { const c = { canvas: cv, globalAlpha: 1, globalCompositeOperation: 'source-over', filter: 'none', fillStyle: '#000', font: '', textBaseline: '' };
      const state = () => [c.globalAlpha.toFixed(4), c.globalCompositeOperation, c.filter].join(' ');
      const whole = (x, y, w, h) => x <= 0 && y <= 0 && x + w >= cv.width && y + h >= cv.height;
      const rec = (op, detail) => { log.push([cv.id, op, state(), detail].join(' ')); };
      c.setTransform = () => {};
      c.clearRect = (x, y, w, h) => { rec('clear', [x, y, w, h].join(',')); if (whole(x, y, w, h)) cv.sig = '0'; else cv.sig = mix(cv.sig, 'clear'); };
      c.fillRect = (x, y, w, h) => { const style = typeof c.fillStyle === 'string' ? c.fillStyle : 'gradient[' + c.fillStyle.stops.join(';') + ']'; rec('fill', style + ' ' + [x, y, w, h].join(','));
        if (whole(x, y, w, h) && c.globalAlpha === 1 && c.globalCompositeOperation === 'source-over' && typeof c.fillStyle === 'string' && c.fillStyle.indexOf('rgba') < 0) cv.sig = 'fill:' + style; else cv.sig = mix(cv.sig, 'fill ' + style + state()); };
      c.drawImage = (s, x, y, w, h) => { const d = [x, y, w == null ? s.width : w, h == null ? s.height : h].map(v => Math.round(v)).join(','); rec('draw', 'cv' + s.id + ' ' + d); cv.sig = mix(cv.sig, 'draw ' + s.sig + ' ' + d + ' ' + state()); };
      c.createLinearGradient = () => { const g = { stops: [], addColorStop(p, col) { g.stops.push(p.toFixed(4) + ' ' + col); } }; return g; };
      c.createImageData = (w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) });
      c.putImageData = id => { cv.sig = 'data:' + FB.fnv(id.data); };
      c.getImageData = (x, y, w, h) => { const d = new Uint8ClampedArray(w * h * 4), b = Buffer.from(String(cv.sig)); for (let i = 0; i < d.length; i++) d[i] = b[i % b.length]; return { width: w, height: h, data: d }; };
      c.measureText = s => ({ width: String(s).length * 11 });
      c.fillText = (s, x, y) => { rec('text', String(s) + ' @' + Math.round(x) + ',' + Math.round(y)); cv.sig = mix(cv.sig, 'text ' + s); };
      return c; };
    const el = () => { const kids = [], e = { id: ++ids, width: 300, height: 150, sig: '0', style: {}, className: '', attrs: {}, children: kids, parentNode: null,
        setAttribute(k, v) { e.attrs[k] = String(v); }, appendChild(c) { kids.push(c); c.parentNode = e; return c; }, removeChild(c) { kids.splice(kids.indexOf(c), 1); c.parentNode = null; return c; },
        closest: () => null, getContext(kind) { return kind === '2d' ? (e.ctx || (e.ctx = ctx2d(e))) : null; } }; return e; };
    return { createElement: el };
  }
  /* a check that throws must not hide the findings made before it: the run then ends with what it had and says where it stopped */
  function selftest() {
    const out = { ok: false, checks: 0, fails: [] };
    try { selftestRun(out); } catch (e) { out.fails.push('the selftest stopped at an error after ' + out.checks + ' checks: ' + String(e && e.stack || e).split('\n').slice(0, 3).join(' / ')); }
    out.ok = out.fails.length === 0; return out;
  }
  function selftestRun(out) {
    const fails = out.fails;
    const ok = (c, m) => { out.checks++; if (!c) fails.push(m); }, near = (a, b, e) => Math.abs(a - b) <= (e || 1e-9);
    const throws = fn => { try { fn(); } catch (e) { return String(e.message); } return ''; };
    const fs = require('fs'), vm = require('vm');

    /* 1. backward compatibility: loading the file defines FILMBACK and touches nothing else on the page */
    { const touched = [], page = {}; page.window = page; page.document = new Proxy({}, { get(obj, key) { touched.push(String(key)); return undefined; } });
      vm.runInNewContext(fs.readFileSync(__filename, 'utf8'), page, { filename: 'filmback.js' });
      const added = Object.keys(page).filter(key => ['window', 'document'].indexOf(key) < 0);
      ok(added.length === 1 && added[0] === 'FILMBACK', 'loading the lib must define FILMBACK and nothing else (added: ' + added.join(', ') + ')');
      ok(touched.length === 0, 'loading the lib must not read or write the document (touched: ' + touched.slice(0, 4).join(', ') + ')'); }

    /* 2. the lens: what must be refused and what must pass */
    { const L = FB.lens();
      ok(L.sub === 1 && near(L.shutter, 1 / 60) && L.bloom === 1 && L.glare === 1 && near(L.grain, 0.11) && L.dof === null, 'an empty lens is the default lens');
      ok(/unknown lens key "shuter"/.test(throws(() => FB.lens({ shuter: 1 / 50 }))), 'a mistyped lens key must be an error');
      [[{ sub: 0 }, /lens\.sub/], [{ sub: 2.5 }, /whole number/], [{ sub: 33 }, /lens\.sub/], [{ sub: '8' }, /lens\.sub/], [{ grain: 2 }, /lens\.grain/], [{ bloom: -1 }, /lens\.bloom/], [{ glare: NaN }, /lens\.glare/],
        [{ shutter: 1 / 20 }, /cannot stay open longer than 1\/30/], [{ shutter: 0 }, /lens\.shutter/], [{ dof: { blur: 7 } }, /needs far/], [{ dof: { blur: 7, far: [300, 400] } }, /ABOVE the sharp row/],
        [{ dof: { blur: 7, near: [600, 500] } }, /BELOW the sharp row/], [{ dof: { blur: 7, far: [400, 300], near: [350, 600] } }, /sharp band is empty/], [{ dof: { blur: 0, far: [400, 300] } }, /dof\.blur/],
        [{ dof: { blur: 7, far: [400, 300], amount: 2 } }, /unknown lens\.dof key/], [{ dof: { blur: 7, far: [900, 300] } }, /dof\.far\[0\]/]]
        .forEach(c => ok(c[1].test(throws(() => FB.lens(c[0]))), 'a lens that must be refused: ' + JSON.stringify(c[0]) + ' -> ' + throws(() => FB.lens(c[0])).slice(0, 60)));
      [{ sub: 8, shutter: 1 / 50 }, { shutter: 1 / 30 }, { bloom: 0, glare: 0, grain: 0 }, { dof: { blur: 7, far: [400, 300] } }, { dof: { blur: 5, near: [520, 700] } }, { dof: { blur: 7, far: [400, 300], near: [560, 700] } }]
        .forEach(c => ok(!throws(() => FB.lens(c)), 'a lens that must pass: ' + JSON.stringify(c) + ' -> ' + throws(() => FB.lens(c))));
      ok(!throws(() => FB.lens({ shutter: 1 / 25 }, 24)) && /1\/24/.test(throws(() => FB.lens({ shutter: 1 / 20 }, 24))), 'the shutter limit follows the frame rate');
      [8, 'fast', [8, 1 / 50], true].forEach(c => ok(/a lens is an object/.test(throws(() => FB.lens(c))), 'a lens that is not an object must be refused, not taken as the default lens: ' + JSON.stringify(c)));
      [0, -30, '30', NaN, Infinity].forEach(c => ok(/the frame rate is a number/.test(throws(() => FB.lens({}, c))), 'a frame rate that is not a number above 0 must be refused: ' + JSON.stringify(c)));
      ok(!throws(() => FB.lens(null)) && !throws(() => FB.lens(undefined, 29.97)) && !throws(() => FB.lens({ shutter: 1 / 60 }, 60)), 'no lens is the default lens; 29.97 and 60 frames a second are frame rates'); }

    /* 3. sub-frame times */
    { ok(FB.subTimes(3.2, 1, 1 / 50).join() === '3.2', 'one sub-frame is the frame time itself');
      const a = FB.subTimes(3.2, 8, 1 / 50), mean = a.reduce((s, v) => s + v, 0) / 8;
      ok(a.length === 8 && near(mean, 3.2, 1e-12) && a.every((v, i) => (i === 0 || v > a[i - 1]) && Math.abs(v - 3.2) < 0.01 + 1e-12), 'eight sub-frames lie inside the shutter time, in order, centred on the frame time');
      ok(near(a[7] - a[0], (1 / 50) * 7 / 8, 1e-12), 'the sub-frames are spread evenly across the shutter time'); }

    /* 4. grain */
    { const offs = []; for (let f = 0; f < 60; f++) offs.push(FB.grainOffset(f).join());
      ok(offs.filter((v, i, a) => a.indexOf(v) === i).length === 60 && FB.grainOffset(17).join() === FB.grainOffset(17).join(), 'the grain offset is a function of the frame number, different on each of 60 frames');
      ok(FB.grainOffset(-3).every(v => v >= 0 && v < 512) && FB.frameIndex(2.016, 30) === 60 && FB.frameIndex(2.0, 30) === 60 && FB.frameIndex(2.034, 30) === 61, 'offsets stay inside the tile; a time maps to its nearest frame');
      const g = FB.grainBytes(97), g2 = FB.grainBytes(97), g3 = FB.grainBytes(98); let m = 0, v = 0; for (let i = 0; i < 512 * 512; i++) m += g[i * 4]; m /= 512 * 512; for (let i = 0; i < 512 * 512; i++) v += (g[i * 4] - m) * (g[i * 4] - m);
      const sd = Math.sqrt(v / (512 * 512));
      ok(FB.fnv(g) === FB.fnv(g2) && FB.fnv(g) !== FB.fnv(g3), 'the grain tile is a function of its seed');
      ok(Math.abs(m - 128) < 1.5 && sd > 42 && sd < 48, 'grain is noise round mid grey (mean ' + m.toFixed(1) + ', deviation ' + sd.toFixed(1) + ')'); }

    /* 5. the depth-of-field mask */
    { const s = v => v.map(p => p[0].toFixed(3) + ':' + p[1]).join(' ');
      ok(s(FB.dofStops({ far: [400, 300] }, 720)) === '0.000:1 0.417:1 0.556:0 1.000:0', 'far only: blurred above row 300, sharp from row 400 down');
      ok(s(FB.dofStops({ near: [520, 700] }, 720)) === '0.000:0 0.722:0 0.972:1 1.000:1', 'near only: sharp down to row 520, blurred below row 700');
      ok(s(FB.dofStops({ far: [400, 300], near: [560, 700] }, 720)) === '0.000:1 0.417:1 0.556:0 0.778:0 0.972:1 1.000:1', 'both: a sharp band between two blurred fields'); }

    /* a film back on recording canvases; the source's content is a function of the last posed time */
    const rig = opt => { const log = [], doc = fakeDocument(log), src = doc.createElement('canvas'); src.width = (opt && opt.width) || 1920; src.height = (opt && opt.height) || 1080;
      const st = { posed: [], renders: 0, t: null, log, src, host: doc.createElement('div') };
      st.fb = FB.create(st.host, { document: doc, source: src, fps: 30, render: () => { st.renders++; src.sig = 'world@' + st.t; } });
      st.pose = tt => { st.t = +tt.toFixed(6); st.posed.push(st.t); }; return st; };
    const FULL = { sub: 4, shutter: 1 / 50, dof: { blur: 7, far: [400, 300], near: [560, 700] }, bloom: 1, glare: 1, grain: 0.11 };

    /* 6. create: what it needs, what it refuses */
    { const doc = fakeDocument([]), cv = doc.createElement('canvas');
      ok(/needs o\.source/.test(throws(() => FB.create(null, { document: doc, render() {} }))) && /needs o\.source/.test(throws(() => FB.create(null, { document: doc, source: { width: 10 }, render() {} }))), 'no source canvas (or an image) is an error');
      ok(/needs o\.render/.test(throws(() => FB.create(null, { document: doc, source: cv }))), 'no render function is an error');
      const lane = doc.createElement('canvas'); lane.closest = sel => (/clipWrap/.test(sel) ? {} : null);
      ok(/never product footage/.test(throws(() => FB.create(null, { document: doc, source: lane, render() {} }))), 'a source inside the footage lane must be refused');
      ok(!throws(() => FB.create(null, { document: doc, source: cv, render() {} })), 'a canvas outside the footage lane must be accepted');
      const unsized = doc.createElement('canvas'); unsized.width = 0; unsized.height = 0;
      ok(/has no size yet/.test(throws(() => FB.create(null, { document: doc, source: unsized, render() {} }))) && !throws(() => FB.create(null, { document: doc, source: unsized, render() {}, width: 640, height: 360 })), 'a source canvas with no size is refused unless the size is given');
      [[{ fps: 0 }, /o\.fps is the frame rate/], [{ fps: -5 }, /o\.fps is the frame rate/], [{ fps: '30' }, /o\.fps is the frame rate/], [{ stage: [0, 0] }, /o\.stage is the size/], [{ stage: 'wide' }, /o\.stage is the size/], [{ stage: [1280] }, /o\.stage is the size/]]
        .forEach(c => ok(c[1].test(throws(() => FB.create(null, Object.assign({ document: doc, source: cv, render() {} }, c[0])))), 'a film back that must be refused: ' + JSON.stringify(c[0])));
      const f60 = FB.create(null, { document: doc, source: cv, render() {}, fps: 60 });
      ok(f60.fps === 60 && /cannot stay open longer than 1\/60/.test(throws(() => f60.shoot(1, () => {}, { sub: 4, shutter: 1 / 50 }))) && !throws(() => f60.shoot(1 + 1 / 60, () => {}, { sub: 4, shutter: 1 / 60 })) && f60.last.frame === 61,
        'a film back made for 60 frames a second holds the shutter to 1/60 s and counts frames at that rate');
      const R = rig(); ok(R.src.style.display === 'none' && R.host.children.length === 1 && R.host.children[0] === R.fb.canvas && R.fb.canvas.width === 1920 && /width:1280px;height:720px/.test(R.fb.canvas.style.cssText), 'the source is hidden; the developed canvas is shown at the stage size');
      ok(/takes a film time/.test(throws(() => R.fb.shoot(NaN, R.pose))) && /takes a film time/.test(throws(() => R.fb.shoot('2', R.pose))) && /takes a film time/.test(throws(() => R.fb.shoot(2, { sub: 8 }))) && R.renders === 0, 'a shoot with no film time or no pose function is refused before anything is drawn');
      ok(!throws(() => R.fb.shoot(0, R.pose)) && !throws(() => R.fb.shoot(2, R.pose, {})), 'a shoot at 0 s, and one with an empty lens, pass'); }

    /* 7. exposure: how often the picture is posed and drawn */
    { const A = rig(); A.fb.shoot(2, A.pose, { bloom: 0, glare: 0, grain: 0 });
      ok(A.posed.join() === '2' && A.renders === 1, 'one sub-frame: posed once at t, drawn once');
      ok(A.log.filter(l => / draw /.test(l)).length === 1 && A.log.every(l => !/screen|overlay|destination-in/.test(l)), 'with every part of the lens off the frame is the source and nothing else');
      const B = rig(); B.fb.shoot(2, B.pose, { sub: 8, shutter: 1 / 50, bloom: 0, glare: 0, grain: 0 });
      ok(B.posed.length === 9 && B.renders === 8 && B.posed[8] === 2 && B.posed.slice(0, 8).every(v => Math.abs(v - 2) < 0.0101), 'eight sub-frames: posed eight times inside the shutter, drawn eight times, then posed at t for the labels');
      const alphas = B.log.filter(l => l.indexOf(B.fb.canvas.id + ' draw ') === 0 && l.indexOf(' cv' + B.src.id + ' ') > 0).map(l => parseFloat(l.split(' ')[2]));
      ok(alphas.length === 8 && alphas.every((a, i) => near(a, 1 / (i + 1), 1e-4)), 'each sub-frame is blended in at 1 / its number: the result is their mean'); }

    /* 8. each part of the lens does its work, and only when it is on */
    { const on = lens => { const R = rig(); R.fb.shoot(2, R.pose, lens); return R; };
      const d = on({ dof: { blur: 7, far: [400, 300] }, bloom: 0, glare: 0, grain: 0 }).log;
      ok(d.some(l => /blur\(10\.50px\)/.test(l)) && d.some(l => /destination-in.*gradient\[0\.0000 rgba\(0,0,0,1\);0\.4167 rgba\(0,0,0,1\);0\.5556 rgba\(0,0,0,0\);1\.0000 rgba\(0,0,0,0\)\]/.test(l)), 'depth of field: a 7 stage-pixel blur (10.5 px at 1920), masked by rows');
      const b = on({ glare: 0, grain: 0 }).log; ok(b.filter(l => / screen /.test(l)).length === 2 && b.some(l => /brightness\(0\.62\) contrast\(2\.6\)/.test(l)) && b.some(l => /screen blur\(26\.00px\)/.test(l)), 'bloom: the bright part, laid over the frame twice (tight and wide)');
      const g = on({ bloom: 0, grain: 0 }), gl = g.log; ok(gl.filter(l => / screen /.test(l)).length === 1 && gl.some(l => /brightness\(0\.5\) contrast\(3\.2\)/.test(l)) && g.fb.width / 64 === 30, 'glare: the brightest part squeezed to a strip (1/64 of the width) and stretched back');
      const gr = on({ bloom: 0, glare: 0 }).log.filter(l => / overlay /.test(l)); ok(gr.length >= 12 && gr.length <= 20 && gr.every(l => /^\d+ draw 0\.1100 overlay none/.test(l)), 'grain: the tile laid over the whole frame at the lens amount (' + gr.length + ' tiles)');
      const small = rig({ width: 1280, height: 720 }); small.fb.shoot(2, small.pose, { dof: { blur: 7, far: [400, 300] } });
      ok(small.log.some(l => /blur\(7\.00px\)/.test(l)) && small.log.some(l => /screen blur\(17\.33px\)/.test(l)), 'radii follow the size of the source: a 1280-wide frame gets the same look'); }

    /* 9. no frame depends on the frame before it */
    { const A = rig(); A.fb.shoot(1, A.pose, FULL); const mark = A.log.length; A.fb.shoot(2, A.pose, FULL); const second = A.log.slice(mark).join('\n'), hA = A.fb.hash();
      const B = rig(); B.fb.shoot(2, B.pose, FULL); const cold = B.log.join('\n'), hB = B.fb.hash();
      ok(second === cold, 'the calls that develop frame 2 after frame 1 are the calls that develop frame 2 alone');
      ok(hA === hB, 'what is on the canvas at frame 2 after frame 1 is what a new film back holds at frame 2 (a canvas that was not cleared would differ)');
      const C = rig(); C.fb.shoot(2 + 1 / 30, C.pose, FULL); ok(C.fb.hash() !== hB, 'the next frame is a different picture');
      const still = t => { const R = rig(); R.fb.shoot(t, () => { R.t = 0; }, { bloom: 0, glare: 0 }); return R.fb.hash(); };
      ok(still(2) !== still(2 + 1 / 30) && still(2) === still(2), 'grain alone: the same picture differs from frame to frame and is the same on the same frame');
      /* every temporary canvas starts each frame with a whole-canvas clear or fill */
      const firsts = {}; cold.split('\n').forEach(l => { const p = l.split(' '); if (!(p[0] in firsts)) firsts[p[0]] = p[1]; });
      const used = Object.keys(firsts).filter(id => +id !== B.src.id);
      ok(used.length >= 8 && used.every(id => firsts[id] === 'clear' || firsts[id] === 'fill'), 'every canvas the film back draws on starts the frame cleared or filled (' + used.map(id => id + ':' + firsts[id]).join(' ') + ')'); }

    /* 10. the pixel audit */
    { const A = rig(), shootA = t => A.fb.shoot(t, A.pose, FULL), a = A.fb.audit([0.5, 2, 3.5], shootA);
      ok(a.ok && a.shoots === 12 && a.hashes.length === 3, 'an honest scene passes the pixel audit');
      const B = rig(); let calls = 0; const b = B.fb.audit([0.5, 2, 3.5], t => B.fb.shoot(t, tt => { calls++; B.t = calls; }, FULL));
      ok(!b.ok && b.differing.length === 3, 'a scene whose picture depends on how often it was posed fails the pixel audit');
      ok(/needs at least one film time/.test(throws(() => A.fb.audit([], shootA))) && /needs at least one film time/.test(throws(() => A.fb.audit([1, 2]))), 'a pixel audit of no film times, or with nothing to shoot them, is refused: it would pass without shooting anything'); }

    /* 11. meter, show, sheet */
    { const R = rig(); R.fb.shoot(2, R.pose, {}); const m = R.fb.meter();
      ok(m.luma >= 0 && m.luma <= 1 && m.clipped >= 0 && m.clipped <= 1 && m.black >= 0 && m.black <= 1, 'the meter returns shares between 0 and 1');
      ok(R.fb.show(0) === false && R.fb.canvas.style.display === 'none' && R.fb.show(0.5) === true && R.fb.canvas.style.display === 'block' && R.fb.canvas.style.opacity === '0.500', 'show hides the frame at 0 and sets its opacity otherwise');
      const sh = R.fb.sheet([0.5, 2, 3.5, 5, 6.5, 8], t => { R.fb.shoot(t, R.pose, {}); return 'wide'; }, { notes: cells => ['six times', cells.length + ' cells'] });
      const c = sh.cells, inside = c.every(q => q.x >= 0 && q.y >= 0 && q.x + q.w <= 1920 && q.y + q.h <= 1080), apart = c.every((q, i) => c.every((p, j) => i === j || q.x + q.w <= p.x || p.x + p.w <= q.x || q.y + q.h <= p.y || p.y + p.h <= q.y));
      ok(c.length === 6 && inside && apart && near(c[0].w / c[0].h, 16 / 9, 0.01) && c[3].y > c[0].y, 'the sheet lays six frames in two rows, inside the canvas, not overlapping, at 16:9');
      ok(R.log.some(l => / text .* t 3\.50 s {3}luma .* {3}wide @/.test(l)) && R.log.some(l => / text .* six times @/.test(l)) && R.host.children.length === 2, 'each frame carries its time, its meter and the scene\'s label; the notes are printed under the frames');
      R.fb.dispose(); ok(R.host.children.length === 0, 'dispose removes the canvases'); }
  }
  function cli(argv) {
    if (argv.indexOf('--selftest') >= 0) { const r = selftest(); process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }
    process.stdout.write('filmback.js: FILMBACK, develops a drawn frame the way a camera records it\n  node lib/filmback.js --selftest\n');
    process.exit(argv.indexOf('--help') >= 0 || argv.indexOf('-h') >= 0 ? 0 : 2);
  }
  FB.selftest = selftest;
  root.FILMBACK = FB;
  if (IS_NODE && typeof module !== 'undefined' && module.exports) { module.exports = FB; if (require.main === module) cli(process.argv.slice(2)); }
})(typeof window !== 'undefined' ? window : globalThis);
