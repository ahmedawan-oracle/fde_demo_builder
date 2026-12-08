/* overlays.js — graphic overlays on the finished frame (window.OVL): lower thirds, data callouts / stat
   cards, pull-quotes, the hairline viewfinder / PiP frame for a real screen inside a recreated scene, and the
   promoted hero word with the yield rule. Pure functions of the film clock t plus a spec object; the DOM for
   each spec is built ONCE (keyed by spec.id) inside the host you pass, then only opacity / transform /
   clip-path change per frame (never letter-spacing, size, weight or blur — those reflow or shimmer).

   Overlay law: overlays live in SCREEN SPACE, outside #camera, so a camera push can never move them out of
   title-safe. Every element carries data-ov="lt|callout|quote|hero|pip|plate" so gates/overlay_gate.py can
   measure it; add data-ov-bleed="1" to a deliberate edge-kiss to opt out of the safe-zone check.
   v5.3: OVL.plate is a quiet capability label that sits on a part of the frame holding no product pixels
   (anchor 'auto' = a rectangle measured by tools/blank_areas.py); references/capability-labels.md.

   Usage (scene):   <div id="ovl"></div>   (absolute, inset 0, z above footage, below #black)
     const lt = OVL.lowerThird($('#ovl'), t, { id:'lt-nb', t0: P.nb, dur: 4.8, label:'THE ANALYST',
                                               text:'Build it where the data is.', variant:'cardless' });
     lane.draw($('#cap'), t, { avoid: lt.visible ? [lt.rect] : [] });          // the lane lifts above a lower third
     OVL.callout($('#ovl'), t, { id:'c1', t0: wt('nb','counts'), dur: 4, zone:'lower-right', kicker:'LATE DELIVERIES',
                                 value:{ from: 0, to: 23, dec: 0 }, detail:'last week · 3 regions', style:'swiss' });
     OVL.hero($('#ovl'), t, { id:'h1', t0: wt('answer','governed') - 0.08, dur: 2.4, text:'governed', style:'keynote' });

   All tokens are measured at 1920x1080 and scaled by stage height (1280x720 stage → ×0.667).
   Eases come from the one table in lib/grammar.js (G.easeFn) — load grammar.js first. A lower third with
   variant:'glass' (or a callout with style:'glass') is built on a frosted GLASS.panel when lib/glass.js is loaded,
   and falls back to the opaque 'dark' / glass-coloured card when it is not.
   Node: node lib/overlays.js --selftest  (eases, hero scarcity, pip geometry, registry, the plate, and a sweep
         that proves the components above draw what 5.2.6 drew; exit 0 ok / 1 fails)
         node lib/overlays.js --plate-size "KICKER|One short line"   (the estimated box of a plate, stage px, as JSON)
   Doctrine + the measured table: references/captions-and-overlays.md. Everything here is fictional (Acme). */
(function (root) {
  'use strict';
  let G = root.G;
  /* node (selftest): grammar.js lives beside this file and binds to `window` */
  if (!G && typeof module !== 'undefined' && typeof require === 'function') { try { if (typeof root.window === 'undefined') root.window = root; require('./grammar.js'); G = root.G; } catch (e) { /* no grammar.js beside us: the check below says so */ } }
  G = G || {};
  if (typeof G.easeFn !== 'function') throw new Error('overlays.js: load lib/grammar.js (v5, G.easeFn) before lib/overlays.js — one ease table serves every lib');
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const rmp = (t, a, b) => (b <= a ? (t >= b ? 1 : 0) : clamp((t - a) / (b - a), 0, 1));
  const lerp = (a, b, x) => a + (b - a) * x;
  /* eases: the local names the measured recipes use, each read from lib/grammar.js EASE_FN */
  const EO2 = G.easeFn('power2.out'), EO3 = G.easeFn('power3.out'), EO4 = G.easeFn('power4.out');
  const EI2 = G.easeFn('power2.in'), EIO = G.easeFn('sine.inOut'), BACK = G.easeFn('back.out(1.6)');   // back-out(1.6): the one sanctioned overshoot
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const SANS = "'Segoe UI','Helvetica Neue',Arial,sans-serif", MONO = "Consolas,'Courier New',monospace", SERIF = "Georgia,'Times New Roman',serif";   // single quotes: safe inside style="…"
  const STAGE = [1280, 720];
  const K = () => STAGE[1] / 1080;                                 // 1080-measured px → stage px
  const px = v => (v * K()).toFixed(2) + 'px';
  const odo = G.odo || function (from, to, t, t0, dur, dec) { const u = EO4(rmp(t, t0, t0 + dur)); return (from + (to - from) * u).toLocaleString('en-US', { minimumFractionDigits: dec || 0, maximumFractionDigits: dec || 0 }); };

  /* ---------- registry: every spec drawn (or declared) is listed for the QA gate: OVL.windows() ---------- */
  const REG = new Map();
  const reg = (kind, s) => { const id = s.id || kind + '-' + (+s.t0).toFixed(2); if (!REG.has(id)) REG.set(id, { kind: kind, id: id, t0: s.t0, t1: s.t0 + (s.dur || 0), text: s.text || s.kicker || '' }); return id; };
  const windows = () => Array.from(REG.values()).sort((a, b) => a.t0 - b.t0);
  const declare = list => list.forEach(s => reg(s.kind || 'lt', s));

  /* ---------- DOM: one child per spec id inside the host; hidden outside its window ---------- */
  /* make() (optional) supplies the root element — a GLASS.panel for the frosted variants; else a plain div */
  function ensure(host, id, kind, build, make) {
    host.__ov = host.__ov || {};
    if (host.__ov[id]) return host.__ov[id];
    if (!host.__ovInit) { host.__ovInit = true; host.style.pointerEvents = 'none'; }
    const el = make ? make() : document.createElement('div');
    el.setAttribute('data-ov', kind); el.setAttribute('data-ovid', id);
    el.style.position = 'absolute'; el.style.visibility = 'hidden'; el.style.opacity = '0';
    build(el); if (el.parentNode !== host) host.appendChild(el); host.__ov[id] = el; return el;
  }
  /* ---------- frosted plates: lib/glass.js owns the material, overlays.js keeps its recipes and timing ---------- */
  const hasGlass = () => !!(root.GLASS && typeof root.GLASS.panel === 'function');
  /* a GLASS.panel as the overlay root. Variant 'light' = the dark frost that reads over footage (s.glass:'dark' for the
     pale frost over a dark card). The rect is a placeholder until glassFit() measures the content; GLASS keeps the same
     rect object in its ledger, so the budget lint sees the real box. */
  function glassRoot(host, s, id, dur) {
    const p = root.GLASS.panel(host, { id: 'ovl-' + id, variant: s.glass === 'dark' ? 'dark' : 'light', x: 0, y: 0, w: 10, h: 10, window: [s.t0, s.t0 + dur], z: 1 });
    p.body.style.padding = '0'; p.body.style.font = 'inherit'; p.body.style.color = 'inherit';
    p.el.__glass = p; return p.el;
  }
  const slot = el => (el.__glass ? el.__glass.body : el);           // where an overlay writes its markup
  /* size the plate to its content and anchor it (stage px: {left|right, top|bottom}); overflow stays hidden by .glass */
  function glassFit(el, anchor) {
    const inner = el.__glass.body.firstElementChild, r = el.__glass.rect;
    const w = Math.ceil(inner ? inner.scrollWidth : 10), h = Math.ceil(inner ? inner.scrollHeight : 10);
    r.w = w; r.h = h; r.x = anchor.left !== undefined ? anchor.left : STAGE[0] - anchor.right - w; r.y = anchor.top !== undefined ? anchor.top : STAGE[1] - anchor.bottom - h;
    el.style.left = r.x.toFixed(2) + 'px'; el.style.top = r.y.toFixed(2) + 'px'; el.style.width = w + 'px'; el.style.height = h + 'px'; el.style.right = ''; el.style.bottom = '';
  }
  const hide = el => { el.style.visibility = 'hidden'; el.style.opacity = '0'; };
  const show = el => { el.style.visibility = 'visible'; };
  const rectOf = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
  function fitPx(text, font, maxW, base, min, step) {              // shrink-to-fit via CAP.fitText (canvas in the browser)
    if (root.CAP && root.CAP.fitText) return root.CAP.fitText(text, { font: font, maxWidth: maxW, base: base, min: min, step: step || 2, mode: typeof document !== 'undefined' ? 'canvas' : 'estimate' }).px;
    return base;
  }

  /* ================================================================== lower third ==================
     spec: { id, t0, dur: 4.8, label: 'THE ANALYST', text: 'Build it where the data is.', variant: 'card'|'cardless'|'dark',
             accent: '#E56B5E', side: 'left'|'right', left: 120, bottom: 116, tab: false, radius: 4, shadow: false }
             (left/bottom in 1080 px; radius in stage px)
     card: clip-path inset(0 100% 0 0) → 0 over 0.55 s power3-out at +0.10; the LINE starts with the wipe (y22 → 0, 0.5 s
           at +0.10) so the plate is never seen empty, the label follows at +0.22; exit y+18 + opacity 0 over 0.35 s
           power2-in, then hidden. Design tokens: radius 4, no drop shadow, no accent stripe — `tab: true` asks for the
           12 px tab (scaleY 0.45 s at +0.28), `shadow: true` for the old soft shadow, `radius` for another corner.
           A 2 s `dur` is the short hand-off when one voice owns the hero line and the lower third must be gone first.
     cardless: line y28 → 0 0.55 s power3-out at +0.10, 6 px rule scaleX 0 → 1 0.5 s power4-out at +0.30, label y16 → 0 at +0.46;
           exit label 0.3 s, rule retracts 0.3 s, line lifts −16 px 0.32 s; text-shadow for legibility over footage.
     dark: the card recipe on charcoal #16181d radius 14 — pick it when the footage under it is bright or busy.
     glass: the card recipe on a frosted GLASS.panel (lib/glass.js: backdrop blur 26 px, dark frost over footage;
           spec.glass:'dark' for the pale frost) — the opaque 'dark' card when glass.js is not loaded.
     Returns { visible, rect:[x,y,w,h] (stage px, for the lane's avoid list), el }. Give it ≥ 4.8 s so the exit plays. */
  /* variant 'auto': charcoal card when the probed lane luma of the phase is bright (> 150), cardless otherwise.
     Reads window.CAPTIONS.luma[spec.phase] (node lib/captions.js … --luma out/caption_luma.json) or spec.luma (a mean 0-255). */
  function autoVariant(s) {
    const L = s.luma !== undefined ? s.luma : (root.CAPTIONS && root.CAPTIONS.luma && s.phase && root.CAPTIONS.luma[s.phase] ? root.CAPTIONS.luma[s.phase].mean : null);
    return L === null ? 'cardless' : (L > 150 ? 'dark' : 'cardless');
  }
  /* card-variant envelopes (local seconds): the line rides the wipe from its first frame — a plate that wipes in for 0.24 s
     before any text is an empty box (the sample's craft review); the label follows a beat later, inside the wipe */
  const LT_CARD = { wipe: [0.10, 0.65], tab: [0.28, 0.73], line: [0.10, 0.60], label: [0.22, 0.72] };
  function lowerThird(host, t, s) {
    const id = reg('lt', s), dur = s.dur || 4.8, accent = s.accent || '#E56B5E', withTab = s.tab === true;
    const vReq = (s.variant || 'cardless') === 'auto' ? autoVariant(s) : (s.variant || 'cardless');
    const v = vReq === 'glass' && !hasGlass() ? 'dark' : vReq, glass = v === 'glass';
    const el = ensure(host, id, 'lt', el => {
      const left = s.left !== undefined ? s.left : (v === 'cardless' ? 130 : 120), bottom = s.bottom !== undefined ? s.bottom : (v === 'cardless' ? 120 : 110);
      if (!glass) { el.style[s.side === 'right' ? 'right' : 'left'] = px(left); el.style.bottom = px(bottom); }
      el.style.fontFamily = SANS;
      const maxW = 0.62 * STAGE[0];
      if (v === 'cardless') {
        const fs = fitPx(s.text, '700 ' + Math.round(60 * K()) + 'px ' + SANS, maxW, Math.round(60 * K()), Math.round(36 * K()));
        el.innerHTML = '<div class="lt-line" style="font:700 ' + fs + 'px/1.02 ' + SANS + ';color:#fff;letter-spacing:-0.01em;white-space:nowrap;text-shadow:0 ' + px(2) + ' ' + px(22) + ' rgba(0,0,0,.45)">' + esc(s.text) + '</div>' +
          '<div class="lt-rule" style="height:' + px(6) + ';width:100%;background:' + esc(accent) + ';border-radius:' + px(3) + ';margin:' + px(14) + ' 0;transform-origin:0 50%"></div>' +
          '<div class="lt-label" style="font:400 ' + px(28) + '/1.2 ' + SANS + ';color:#e7eaf0;letter-spacing:0.04em;text-transform:uppercase;white-space:nowrap;text-shadow:0 ' + px(2) + ' ' + px(16) + ' rgba(0,0,0,.45)">' + esc(s.label || '') + '</div>';
      } else {
        /* card / dark / glass share one recipe: tab + body; glass paints no background of its own (the frost is the plate) */
        const dark = v === 'dark', bg = glass ? 'transparent' : dark ? '#16181d' : '#ffffff', ink = (dark || glass) ? '#f2f3f5' : '#0f1115', sub = (dark || glass) ? '#aeb4c0' : '#5a6170';
        const fs = fitPx(s.text, '700 ' + Math.round(52 * K()) + 'px ' + SANS, maxW, Math.round(52 * K()), Math.round(34 * K()));
        const row = glass ? document.createElement('div') : el;         // the flex row: the element itself, or a child of the glass body
        row.style.display = 'flex'; row.style.alignItems = 'stretch';
        /* design tokens: radius 4 (stage px), no drop shadow, no accent stripe — `tab: true` / `shadow: true` / `radius` opt back in */
        if (!glass) { row.style.borderRadius = (s.radius !== undefined ? s.radius : 4) + 'px'; row.style.overflow = 'hidden'; if (s.shadow === true) row.style.boxShadow = '0 ' + px(14) + ' ' + px(44) + ' rgba(15,17,21,.18)'; }
        row.innerHTML = (withTab ? '<div class="lt-tab" style="width:' + px(12) + ';background:' + esc(accent) + ';flex-shrink:0;transform-origin:50% 0"></div>' : '') +
          '<div class="lt-body" style="background:' + bg + ';padding:' + px(22) + ' ' + px(40) + ' ' + px(24) + ' ' + px(30) + ';display:flex;flex-direction:column;gap:' + px(7) + '">' +
          '<div class="lt-label" style="font:600 ' + px(26) + '/1.2 ' + SANS + ';color:' + esc(accent) + ';letter-spacing:0.16em;text-transform:uppercase;white-space:nowrap">' + esc(s.label || '') + '</div>' +   /* px(26) = 17.3 stage px: above the 16 px label floor */
          '<div class="lt-line" style="font:700 ' + fs + 'px/1.06 ' + SANS + ';color:' + ink + ';letter-spacing:-0.015em;white-space:nowrap">' + esc(s.text) + '</div>' +
          '<div class="lt-sub" style="display:none;color:' + sub + '"></div></div>';
        if (glass) { slot(el).appendChild(row); glassFit(el, { [s.side === 'right' ? 'right' : 'left']: left * K(), bottom: bottom * K() }); }
      }
    }, glass ? () => glassRoot(host, s, id, dur) : null);
    const u = t - s.t0;
    if (u < 0 || u >= dur - 0.05) { hide(el); return { visible: false, rect: null, el: el }; }
    show(el);
    const line = el.querySelector('.lt-line'), label = el.querySelector('.lt-label'), rule = el.querySelector('.lt-rule'), tab = el.querySelector('.lt-tab');
    if (v === 'cardless') {
      const a = EO3(rmp(u, 0.10, 0.65)), b = EO4(rmp(u, 0.30, 0.80)), c = EO3(rmp(u, 0.46, 0.96));
      const xl = EI2(rmp(u, dur - 0.55, dur - 0.25)), xr = EI2(rmp(u, dur - 0.50, dur - 0.20)), xn = EI2(rmp(u, dur - 0.45, dur - 0.13));
      line.style.opacity = (a * (1 - xn)).toFixed(3); line.style.transform = 'translateY(' + ((1 - a) * 28 * K() - xn * 16 * K()).toFixed(2) + 'px)';
      rule.style.transform = 'scaleX(' + (b * (1 - xr)).toFixed(4) + ')';
      label.style.opacity = (c * (1 - xl)).toFixed(3); label.style.transform = 'translateY(' + ((1 - c) * 16 * K()).toFixed(2) + 'px)';
      el.style.opacity = '1'; el.style.transform = 'none';
    } else {
      const C = LT_CARD, wipe = EO3(rmp(u, C.wipe[0], C.wipe[1])), tb = EO2(rmp(u, C.tab[0], C.tab[1])), a = EO3(rmp(u, C.line[0], C.line[1])), b = EO3(rmp(u, C.label[0], C.label[1]));
      const x = EI2(rmp(u, dur - 0.50, dur - 0.15));
      el.style.clipPath = 'inset(0 ' + ((1 - wipe) * 100).toFixed(2) + '% 0 0)';
      if (tab) tab.style.transform = 'scaleY(' + tb.toFixed(4) + ')';
      line.style.opacity = a.toFixed(3); line.style.transform = 'translateY(' + ((1 - a) * 22 * K()).toFixed(2) + 'px)';
      label.style.opacity = b.toFixed(3); label.style.transform = 'translateY(' + ((1 - b) * 22 * K()).toFixed(2) + 'px)';
      el.style.opacity = (1 - x).toFixed(3); el.style.transform = 'translateY(' + (x * 18 * K()).toFixed(2) + 'px)';
    }
    return { visible: true, rect: rectOf(el), el: el };
  }

  /* ================================================================== data callout / stat card ==============
     spec: { id, t0, dur, zone: 'lower-right'|'lower-left'|'side-panel'|'glass', kicker, value: {from, to, dec, prefix, suffix},
             detail, accent, style: 'swiss'|'minimal'|'terminal'|'glass', width (1080 px, default 520) }
     card fade 0.4 s power2-out + y12 rise; kicker +0.05; odometer G.odo(from, to, t, t0+0.3, 0.7, dec); rule grow-x 0.5 s
     power3-out at +0.65; detail at +1.05; exit 0.35 s power2-in from t0+dur−0.35. A callout RESTATES a figure that is
     visible on the real screen (claims.json) — it never introduces one, and never sits on the product's own text.
     style 'glass' (or zone 'glass' with no style) rides a frosted GLASS.panel when lib/glass.js is loaded; otherwise the
     glass-coloured opaque card below. */
  const CARD = {
    swiss:    { bg: '#ffffff', ink: '#111111', sub: '#444444', accent: '#B23A2E', font: SANS, radius: 0, top: 4, bottom: 1, shadow: '0 18px 50px -18px rgba(0,0,0,.35)' },
    minimal:  { bg: '#ffffff', ink: '#000000', sub: '#555555', accent: '#000000', font: SANS, radius: 6, top: 0, bottom: 1, shadow: '0 18px 50px -18px rgba(0,0,0,.30)' },
    terminal: { bg: '#0d1117', ink: '#c9d1d9', sub: '#8b949e', accent: '#3fb950', kicker: '#d29922', font: MONO, radius: 10, top: 0, bottom: 1, shadow: '0 18px 50px -18px rgba(0,0,0,.6)' },
    glass:    { bg: 'rgba(15,16,22,.82)', ink: '#ffffff', sub: '#c9cdd6', accent: '#E8C874', font: SANS, radius: 18, top: 0, bottom: 1, shadow: '0 30px 80px -20px rgba(0,0,0,.45)' }
  };
  function callout(host, t, s) {
    const id = reg('callout', s), dur = s.dur || 4.0, styleName = s.style || (s.zone === 'glass' ? 'glass' : 'swiss'), st = CARD[styleName] || CARD.swiss;
    const glass = styleName === 'glass' && hasGlass();
    const accent = s.accent || st.accent, kcol = st.kicker || accent, w = s.width || (s.zone === 'side-panel' ? 1920 * 0.42 - 2 * 64 : s.zone === 'glass' ? 660 : 520);
    const el = ensure(host, id, 'callout', el => {
      const box = glass ? document.createElement('div') : el;          // glass: the recipe draws into a child of the frosted body
      box.style.width = px(w); box.style.boxSizing = 'border-box'; box.style.fontFamily = st.font; box.style.color = st.ink; box.style.padding = px(34) + ' ' + px(40) + ' ' + px(30);
      if (!glass) { box.style.background = st.bg; box.style.borderRadius = px(st.radius); box.style.boxShadow = st.shadow; }
      if (st.top) box.style.borderTop = px(st.top) + ' solid ' + accent;
      const anchor = s.zone === 'side-panel' ? { right: 64, top: 64 } : s.zone === 'glass' ? { left: 48, top: 460 } : s.zone === 'lower-left' ? { left: 120, bottom: 116 } : { right: 120, bottom: 116 };
      if (!glass) { for (const k in anchor) el.style[k] = px(anchor[k]); if (s.zone === 'side-panel') el.style.minHeight = px(1080 - 128); }
      else if (s.zone === 'side-panel') box.style.minHeight = px(1080 - 128);
      const val = s.value || {}, dec = val.dec || 0;
      box.innerHTML = '<div class="co-k" style="font:600 ' + px(16) + '/1.2 ' + st.font + ';letter-spacing:0.28em;text-transform:uppercase;color:' + esc(kcol) + '">' + esc(s.kicker || '') + '</div>' +
        '<div class="co-v" style="font:800 ' + px(60) + '/1.05 ' + st.font + ';letter-spacing:-0.025em;margin-top:' + px(10) + ';font-variant-numeric:tabular-nums;color:' + (s.style === 'terminal' ? esc(accent) : st.ink) + '">' +
          esc(val.prefix || '') + '<span class="co-n">' + esc(odo(val.from || 0, val.to || 0, 1e9, 0, 1, dec)) + '</span>' + esc(val.suffix || '') + '</div>' +
        '<div class="co-r" style="height:' + px(3) + ';width:100%;background:' + esc(accent) + ';margin:' + px(16) + ' 0 ' + px(14) + ';transform-origin:0 50%"></div>' +
        '<div class="co-d" style="font:400 ' + px(26) + '/1.3 ' + st.font + ';color:' + st.sub + '">' + esc(s.detail || '') + '</div>' +
        (st.bottom ? '<div style="height:' + px(st.bottom) + ';background:' + (s.style === 'terminal' || styleName === 'glass' ? 'rgba(255,255,255,.18)' : st.ink) + ';margin-top:' + px(22) + '"></div>' : '');
      if (glass) { slot(el).appendChild(box); const a = {}; for (const k in anchor) a[k] = anchor[k] * K(); glassFit(el, a); }
    }, glass ? () => glassRoot(host, s, id, dur) : null);
    const u = t - s.t0;
    if (u < 0 || u >= dur) { hide(el); return { visible: false, rect: null, el: el }; }
    show(el);
    const a = EO2(rmp(u, 0, 0.4)), x = EI2(rmp(u, dur - 0.35, dur));
    el.style.opacity = (a * (1 - x)).toFixed(3); el.style.transform = 'translateY(' + ((1 - a) * 12 * K()).toFixed(2) + 'px)';
    el.querySelector('.co-k').style.opacity = EO2(rmp(u, 0.05, 0.45)).toFixed(3);
    const val = s.value || {};
    el.querySelector('.co-n').textContent = odo(val.from || 0, val.to || 0, t, s.t0 + 0.3, 0.7, val.dec || 0);
    el.querySelector('.co-v').style.opacity = EO2(rmp(u, 0.25, 0.55)).toFixed(3);
    el.querySelector('.co-r').style.transform = 'scaleX(' + EO3(rmp(u, 0.65, 1.15)).toFixed(4) + ')';
    el.querySelector('.co-d').style.opacity = EO2(rmp(u, 1.05, 1.45)).toFixed(3);
    return { visible: true, rect: rectOf(el), el: el };
  }

  /* ================================================================== pull-quote card ==================
     spec: { id, t0, dur, kicker, lines: ['…'], attribution, style: 'editorial'|'minimal', zone: 'center'|'lower-left', width }
     reveal: kicker → quote words (step 0.1 s, fade 0.3 s) → rule grow-x → attribution; exit 0.35 s power2-in.
     Italic is allowed here only because it is a literal quotation (verbatim from the narration or the screen). */
  function quote(host, t, s) {
    const id = reg('quote', s), dur = s.dur || 5.0, ed = (s.style || 'editorial') === 'editorial';
    const bg = ed ? '#f1e8d5' : '#ffffff', ink = ed ? '#0e1018' : '#111111', accent = s.accent || (ed ? '#E56B5E' : '#111111');
    const w = s.width || 880, words = (s.lines || []).join(' ').split(/\s+/).filter(Boolean);
    const el = ensure(host, id, 'quote', el => {
      el.style.width = px(w); el.style.boxSizing = 'border-box'; el.style.background = bg; el.style.color = ink; el.style.padding = px(44) + ' ' + px(52) + ' ' + px(40);
      el.style.borderLeft = px(ed ? 10 : 2) + ' solid ' + accent; el.style.boxShadow = '0 24px 60px -24px rgba(0,0,0,.35)';
      if (s.zone === 'lower-left') { el.style.left = px(120); el.style.bottom = px(116); } else { el.style.left = '50%'; el.style.top = '50%'; el.style.transform = 'translate(-50%,-50%)'; }
      el.innerHTML = '<div class="q-k" style="font:600 ' + px(16) + '/1.2 ' + SANS + ';letter-spacing:0.28em;text-transform:uppercase;color:' + esc(accent) + '">' + esc(s.kicker || '') + '</div>' +
        '<div class="q-t" style="font:italic 400 ' + px(44) + '/1.25 ' + SERIF + ';margin-top:' + px(16) + '">' + words.map(x => '<span style="opacity:0">' + esc(x) + '</span>').join(' ') + '</div>' +
        '<div class="q-r" style="height:' + px(2) + ';width:' + px(120) + ';background:' + esc(accent) + ';margin:' + px(20) + ' 0 ' + px(14) + ';transform-origin:0 50%"></div>' +
        '<div class="q-a" style="font:400 ' + px(22) + '/1.3 ' + SANS + ';letter-spacing:0.02em;opacity:.8">' + esc(s.attribution || '') + '</div>';
    });
    const u = t - s.t0;
    if (u < 0 || u >= dur) { hide(el); return { visible: false, rect: null, el: el }; }
    show(el);
    const a = EO2(rmp(u, 0, 0.4)), x = EI2(rmp(u, dur - 0.35, dur));
    el.style.opacity = (a * (1 - x)).toFixed(3);
    el.querySelector('.q-k').style.opacity = EO2(rmp(u, 0.05, 0.45)).toFixed(3);
    el.querySelectorAll('.q-t span').forEach((sp, i) => { sp.style.opacity = rmp(u, 0.3 + i * 0.1, 0.6 + i * 0.1).toFixed(3); });
    const tq = 0.3 + words.length * 0.1 + 0.2;
    el.querySelector('.q-r').style.transform = 'scaleX(' + EO3(rmp(u, tq, tq + 0.5)).toFixed(4) + ')';
    el.querySelector('.q-a').style.opacity = (0.8 * EO2(rmp(u, tq + 0.3, tq + 0.7))).toFixed(3);
    return { visible: true, rect: rectOf(el), el: el };
  }

  /* ================================================================== hairline viewfinder + PiP frame ========
     hairline(host, rect, {id, accent, opacity}) — a static decorative frame around a rect (stage px): inset 2 px accent
     stroke + 6 px stroke at 13 % alpha + 1 px dark outer, four 24 px corner ticks (4 px strokes). Marks "this is the real
     product" around a PiP inside a recreated interlude. Never over full-bleed video.
     pip(t, spec) — the tween of the real-screen rect for a picture-in-picture: {t0, dur: 0.6, from:[0,0,W,H], to:'top-right'|'bottom-right'|[x,y,w,h]}
     → { rect, s, tx, ty, u } (power2-inOut). The scene applies it to #clipWrap as translate/scale (footage.js owns the
     clip; this helper only computes the geometry) and draws the frame with pipFrame(host, t, spec). Pill chrome: radius 14,
     ring 0 0 0 4px rgba(255,255,255,.7) + 0 0 0 5px rgba(0,0,0,.18), shadow 0 24px 60px -20px rgba(0,0,0,.45). */
  const PIP_RECTS = { 'top-right': [1432, 28, 460, 258], 'bottom-right': [1480, 760, 400, 300] };
  function hairline(host, rect, o) {
    o = o || {}; const id = o.id || 'hairline', accent = o.accent || '#E56B5E';
    const el = ensure(host, id, 'pip', el => {
      el.innerHTML = ['tl', 'tr', 'bl', 'br'].map(c => '<span class="hl-tick ' + c + '" style="position:absolute;width:' + px(24) + ';height:' + px(24) + ';' +
        (c[0] === 't' ? 'top:-3px;border-top:' : 'bottom:-3px;border-bottom:') + px(4) + ' solid ' + esc(accent) + ';' +
        (c[1] === 'l' ? 'left:-3px;border-left:' : 'right:-3px;border-right:') + px(4) + ' solid ' + esc(accent) + '"></span>').join('');
      el.style.boxShadow = 'inset 0 0 0 2px ' + accent + ', inset 0 0 0 6px ' + rgba(accent, 0.13) + ', 0 0 0 1px rgba(0,0,0,.1)';
      el.setAttribute('data-ov-bleed', '1');                       // the frame hugs the PiP; the PiP itself is the safe-zone subject
    });
    el.style.left = rect[0].toFixed(2) + 'px'; el.style.top = rect[1].toFixed(2) + 'px'; el.style.width = rect[2].toFixed(2) + 'px'; el.style.height = rect[3].toFixed(2) + 'px';
    const op = o.opacity === undefined ? 1 : o.opacity;
    if (op <= 0) hide(el); else { show(el); el.style.opacity = op.toFixed(3); }
    return el;
  }
  function rgba(hex, a) { const m = /^#([0-9a-f]{6})$/i.exec(hex); if (!m) return hex; return 'rgba(' + parseInt(m[1].slice(0, 2), 16) + ',' + parseInt(m[1].slice(2, 4), 16) + ',' + parseInt(m[1].slice(4, 6), 16) + ',' + a + ')'; }
  function pip(t, s) {
    const from = s.from || [0, 0, STAGE[0], STAGE[1]], to = Array.isArray(s.to) ? s.to : (PIP_RECTS[s.to || 'top-right']).map(v => v * K());
    const u = EIO(rmp(t, s.t0, s.t0 + (s.dur || 0.6))), r = from.map((v, i) => lerp(v, to[i], u));
    const sc = r[2] / STAGE[0];
    return { rect: r, u: u, s: sc, tx: r[0], ty: r[1], transform: 'translate(' + r[0].toFixed(2) + 'px,' + r[1].toFixed(2) + 'px) scale(' + sc.toFixed(4) + ')', active: t >= s.t0 };
  }
  function pipFrame(host, t, s) {
    const p = pip(t, s), id = reg('pip', Object.assign({ id: s.id || 'pip' }, s));
    const el = ensure(host, id, 'pip', el => { el.style.borderRadius = px(14); el.setAttribute('data-ov-bleed', '1'); });
    el.style.left = p.rect[0].toFixed(2) + 'px'; el.style.top = p.rect[1].toFixed(2) + 'px'; el.style.width = p.rect[2].toFixed(2) + 'px'; el.style.height = p.rect[3].toFixed(2) + 'px';
    const ring = p.u;
    el.style.boxShadow = '0 0 0 ' + (4 * ring).toFixed(2) + 'px rgba(255,255,255,.7), 0 0 0 ' + (5 * ring).toFixed(2) + 'px rgba(0,0,0,.18), 0 ' + px(24) + ' ' + px(60) + ' ' + px(-20) + ' rgba(0,0,0,' + (0.45 * ring).toFixed(3) + ')';
    if (p.u <= 0) hide(el); else { show(el); el.style.opacity = '1'; }
    if (s.hairline) hairline(host, p.rect, { id: id + '-hair', accent: s.accent, opacity: p.u });
    return p;
  }

  /* ================================================================== promoted hero word (yield rule) ========
     spec: { id, t0, dur: 2.4, text: 'governed', style: 'keynote'|'ink'|'documentary', accent, apex: false, dim: 0.12, cue: [phase, word] }
     Scarcity (QA-enforced): ≤ 1 per beat, never two co-visible, ≥ 0.6 s air between windows, ≤ qa.json hero_max_per_film (2),
     one apex per film. Size: fit to 0.9·W from 0.22·H down to the 0.18·H floor (never smaller — widen the box). Entrance
     clip wipe-up 0.6 s power4-out (documentary: rise), dwell ≥ 1 s, exit 0.45 s power2-in to opacity 0. The lane yields:
     dims to 0.55 from t0 − 0.2 s to t1 + 0.9 s and hides the promoted word's own group during the window. Over footage the
     word gets a LOCAL 10–15 % dim plate under its own box (never a frame-wide grade); never over readable product text. */
  const HERO = {
    keynote:     { font: SANS, weight: 800, ink: '#ffffff', upper: true, tracking: '-0.045em', wipe: true },
    ink:         { font: SANS, weight: 700, ink: '#111418', upper: false, tracking: '-0.03em', wipe: true },
    documentary: { font: SANS, weight: 700, ink: '#F5EFE6', upper: false, tracking: '-0.015em', wipe: false }
  };
  function hero(host, t, s) {
    const id = reg('hero', s), dur = s.dur || 2.4, st = HERO[s.style] || HERO.keynote, text = st.upper ? String(s.text).toUpperCase() : String(s.text);
    const el = ensure(host, id, 'hero', el => {
      const W = STAGE[0], H = STAGE[1], base = Math.round(0.22 * H), floor = Math.round(0.18 * H);
      const fit = fitPx(text, st.weight + ' ' + base + 'px ' + st.font, 0.9 * W, base, floor);
      let tracking = st.tracking;
      if (s.apex && root.CAP && root.CAP.measure) {                 // apex: a short word fills toward 93 % of the usable width with tracking ≤ +0.32em
        const wpx = root.CAP.measure(text, st.weight + ' ' + fit + 'px ' + st.font, 'canvas'), want = 0.93 * 0.8 * W;
        if (wpx < want && text.length > 1) tracking = Math.min(0.32, (want - wpx) / Math.max(1, text.length - 1) / fit).toFixed(3) + 'em';
      }
      el.style.left = '50%'; el.style.top = '50%'; el.style.transform = 'translate(-50%,-50%)'; el.style.whiteSpace = 'nowrap'; el.style.textAlign = 'center';
      el.innerHTML = '<div class="hero-plate" style="position:absolute;left:-12%;top:-30%;width:124%;height:160%;border-radius:50%;background:radial-gradient(ellipse, rgba(0,0,0,' + (s.dim === undefined ? 0.12 : s.dim) + ') 40%, rgba(0,0,0,0) 72%)"></div>' +
        '<div class="hero-w" style="position:relative;font:' + st.weight + ' ' + fit + 'px/1.05 ' + st.font + ';color:' + esc(s.accent || st.ink) + ';letter-spacing:' + tracking + '">' + esc(text) + '</div>';
    });
    if (root.CAP && root.CAP.lane) root.CAP.lane.yield(s.t0, s.t0 + dur, [s.text]);   // every frame (idempotent): the lane dims from t0 - 0.2 s, before the hero is first drawn
    const u = t - s.t0;
    if (u < 0 || u >= dur) { hide(el); return { visible: false, rect: null, el: el }; }
    show(el);
    const a = EO4(rmp(u, 0, 0.6)), x = EI2(rmp(u, dur - 0.45, dur)), w = el.querySelector('.hero-w'), plate = el.querySelector('.hero-plate');
    if (st.wipe) { w.style.clipPath = 'inset(' + ((1 - a) * 100).toFixed(2) + '% 0 0 0)'; w.style.transform = 'translateY(' + ((1 - a) * 0.12 * STAGE[1] * 0.2).toFixed(2) + 'px)'; }
    else { w.style.clipPath = 'none'; w.style.transform = 'translateY(' + ((1 - a) * 18 * K()).toFixed(2) + 'px)'; w.style.opacity = a.toFixed(3); }
    plate.style.opacity = (EO2(rmp(u, -0.2, 0.35)) * (1 - x)).toFixed(3);
    el.style.opacity = (1 - x).toFixed(3);
    return { visible: true, rect: rectOf(w), el: el };
  }

  /* ================================================================== capability plate (v5.3) ==================
     OVL.plate(host, t, spec): a quiet label for the capability the picture is showing, on a part of the frame that
     holds no product pixels (references/capability-labels.md).
     spec: { id, t0, dur (or t1), kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts',
             anchor: 'auto' | [x, y, w, h] | [x, y]     stage px (1280x720)
                     'auto' (the default): the rectangle tools/blank_areas.py recorded for this id (window.BLANK_AREAS,
                     scenes/blank_areas_data.js; spec.area names another record); [x, y, w, h]: a blank rectangle given
                     by hand; [x, y]: a point that one corner of the plate sits on
             align: 'bl' | 'br' | 'tl' | 'tr'           the corner it is placed against ('bl'; a tag: 'br')
             maxw (stage px; never wider than its rectangle; 0.44 of the stage on a point), style: 'plate' | 'tag',
             accent, guards: [[t0, t1], ...] }
     plate  a dark plate (the darker of the skin's --paper / --ink at .93; #0C1A28 without a skin), a 4 px accent edge on
            the left (--gold, else #E8C874), a kicker in tracked capitals at the label floor (24 px at 1080p = 16 stage
            px) and ONE line (30 px; 27 px, the body floor, when maxw asks for it). Neither ever wraps.
     tag    one short line in tracked capitals in a bordered box: a data label that stays up for a whole beat
            ('Fictional company · synthetic data').
     Timing: opacity only, in over 0.35 s (power2.out) and out over 0.30 s (power2.in). The box never moves, so what
            lies under it is the same question for its whole time on screen. A plate keeps out of every guard window:
            it ends 0.03 s before a seam or a dissolve that opens while it is up and starts after one that covers its
            start; left with under 0.8 s it is not shown at all. The guards are spec.guards, else OVL.setGuards(list),
            else the seam ledger (SEAM.windows()). A tag is not cut back: it rides through a join.
     A plate that cannot be placed is not drawn (anchor 'auto' with no rectangle on record, an anchor that is neither a
     rectangle nor a point, no t0). One that is wider or taller than its rectangle is drawn and reported (fit: false).
     Both are listed by OVL.windows() for gates/overlay_gate.py `overlay on blank`, which also reads the film's own
     pixels under every plate.
     Returns { visible, rect: [x, y, w, h] | null (stage px), el, window: [a, b] | null, fit }. */
  const PLATE = { kicker: 24, text: 30, textMin: 27, edge: 4, padL: 28, padR: 26, padT: 15, padB: 17, gap: 6, track: 0.12,   // 1080 px
    tagText: 24, tagPadX: 16, tagPadY: 9, tagTrack: 0.10, lhK: 1.2, lhT: 1.25,
    radius: 4, inset: 2, maxwFrac: 0.44,                                                                             // stage px / share of the stage
    alpha: 0.93, tagAlpha: 0.82, fadeIn: 0.35, fadeOut: 0.30, minShow: 0.8, guardPad: 0.03, dur: 4.0,
    bg: '#0C1A28', ink: '#FFFFFF', accent: '#E8C874' };
  const isNum = v => typeof v === 'number' && isFinite(v);
  /* guard windows as sorted [t0, t1] pairs; rows may be [t0, t1] or {t0, t1} (the seam ledger's shape) */
  const normWindows = g => (Array.isArray(g) ? g : []).map(w => (Array.isArray(w) ? [+w[0], +w[1]] : [+(w || {}).t0, +(w || {}).t1]))
    .filter(w => isNum(w[0]) && isNum(w[1]) && w[1] >= w[0]).sort((a, b) => a[0] - b[0]);
  let GUARDS = null, GUARD_REV = 0, QUIET = false;                  // QUIET: the selftest draws faulty plates on purpose
  /* OVL.setGuards([[t0, t1], ...]): the windows in which no plate shows; null hands the question back to the seam ledger */
  function setGuards(list) { GUARDS = list === null || list === undefined ? null : normWindows(list); GUARD_REV++; }
  function ledgerGuards() { try { return root.SEAM && typeof root.SEAM.windows === 'function' ? normWindows(root.SEAM.windows()) : []; } catch (e) { return []; } }
  const plateSpan = s => { const t0 = +s.t0, t1 = s.t1 !== undefined ? +s.t1 : t0 + (s.dur === undefined ? PLATE.dur : +s.dur); return isNum(t0) && isNum(t1) && t1 > t0 ? [t0, t1] : null; };
  /* when a plate shows: its own span, cut back clear of every guard window; null when under minShow is left. A tag keeps its span. */
  function plateWindow(s, guards) {
    const span = plateSpan(s); if (!span) return null;
    let a = span[0], b = span[1];
    if (s.style !== 'tag') for (const g of normWindows(guards)) {
      if (a < g[1] + PLATE.guardPad && b > g[0] - PLATE.guardPad) { if (a < g[0]) b = Math.min(b, g[0] - PLATE.guardPad); else a = Math.max(a, g[1] + PLATE.guardPad); }
    }
    return b - a < PLATE.minShow - 1e-9 ? null : { a: a, b: b };
  }
  const plateOpacity = (t, w) => (t < w.a || t >= w.b ? 0 : EO2(rmp(t, w.a, w.a + PLATE.fadeIn)) * (1 - EI2(rmp(t, w.b - PLATE.fadeOut, w.b))));
  /* where a box of size [w, h] goes: inside a blank rectangle against the `align` corner (inset px clear of its sides),
     or with that corner on a point. fit: the box lies inside the rectangle. */
  function platePlace(size, anchor, align, inset) {
    const w = size[0], h = size[1], left = align.indexOf('r') < 0, bottom = align.indexOf('t') < 0, m = inset === undefined ? PLATE.inset : inset;
    if (anchor.length >= 4) return { x: left ? anchor[0] + m : anchor[0] + anchor[2] - m - w, y: bottom ? anchor[1] + anchor[3] - m - h : anchor[1] + m,
      fit: w <= anchor[2] - 2 * m + 0.5 && h <= anchor[3] - 2 * m + 0.5 };
    return { x: left ? anchor[0] : anchor[0] - w, y: bottom ? anchor[1] - h : anchor[1], fit: true };
  }
  /* text width without a browser: the mean advance of each glyph class of a semibold sans, in em (within about 8 % of
     Segoe UI Semibold, Segoe UI Bold and Arial Bold on the Latin labels measured for references/capability-labels.md).
     A full-width glyph (kana, Han, Hangul, full-width forms) is one em; a capital with an accent is a capital. */
  const fullWidth = ch => { const c = ch.codePointAt(0); return (c >= 0x1100 && c <= 0x115F) || (c >= 0x2E80 && c <= 0xA4CF) || (c >= 0xAC00 && c <= 0xD7A3) || (c >= 0xF900 && c <= 0xFAFF) || (c >= 0xFE30 && c <= 0xFE4F) || (c >= 0xFF00 && c <= 0xFF60) || (c >= 0xFFE0 && c <= 0xFFE6) || (c >= 0x20000 && c <= 0x3FFFD); };
  const capital = ch => /[A-Z]/.test(ch) || (ch.charCodeAt(0) > 127 && ch.toLowerCase() !== ch);
  const advance = ch => ("iljI.,:;'|!".indexOf(ch) >= 0 ? 0.27 : 'tfr ()-[]/'.indexOf(ch) >= 0 ? 0.33 : 'mwMW@%'.indexOf(ch) >= 0 ? 0.87 : fullWidth(ch) ? 1.0 : capital(ch) ? 0.66 : /[0-9]/.test(ch) ? 0.55 : 0.53);
  const textWidth = (str, size, track) => Array.from(String(str)).reduce((a, ch) => a + (advance(ch) + (track || 0)) * size, 0);
  /* the box of a plate at a given text size (stage px), estimated: the kicker and the line each take one line */
  function plateBox(s, style, textPx) {
    const k = K();
    if (style === 'tag') return [textWidth(String(s.text || '').toUpperCase(), textPx, PLATE.tagTrack) + 2 * PLATE.tagPadX * k, textPx * PLATE.lhK + 2 * PLATE.tagPadY * k];
    const fk = PLATE.kicker * k, kw = s.kicker ? textWidth(String(s.kicker).toUpperCase(), fk, PLATE.track) : 0;
    return [Math.max(kw, textWidth(s.text || '', textPx, 0)) + (PLATE.padL + PLATE.padR) * k,
      PLATE.padT * k + (s.kicker ? fk * PLATE.lhK + PLATE.gap * k : 0) + textPx * PLATE.lhT + PLATE.padB * k];
  }
  /* the line is set at its base size and stepped down 1 px at a time to its floor while the box is wider than maxw.
     sizeAt(textPx) -> [w, h] is the browser's measurement, or plateBox without one. fit: false = still too wide at the floor. */
  function plateFit(sizeAt, maxw, style) {
    const k = K(), floor = (style === 'tag' ? PLATE.tagText : PLATE.textMin) * k;
    let v = (style === 'tag' ? PLATE.tagText : PLATE.text) * k, size = sizeAt(v);
    while (maxw && size[0] > maxw + 0.5 && v > floor + 1e-6) { v = Math.max(floor, v - 1); size = sizeAt(v); }
    return { size: size, textPx: v, fit: !maxw || size[0] <= maxw + 0.5 };
  }
  /* OVL.plateEstimate({kicker, text, style, maxw}) -> {w, h, textPx, kickerPx, fit, ...} in stage px, for tools that run
     without a browser (tools/blank_areas.py --for). The browser measures the real box. */
  function plateEstimate(s) {
    const style = s.style === 'tag' ? 'tag' : 'plate', r = plateFit(v => plateBox(s, style, v), isNum(s.maxw) && s.maxw > 0 ? s.maxw : 0, style);
    return { w: +r.size[0].toFixed(1), h: +r.size[1].toFixed(1), textPx: +r.textPx.toFixed(2), kickerPx: style === 'tag' || !s.kicker ? 0 : +(PLATE.kicker * K()).toFixed(2),
      fit: r.fit, style: style, unit: 'stage px', estimate: true };
  }
  /* colours: the skin's own tokens when the page has them, so a plate is dark on a light skin too */
  const hex6 = v => { const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(v || '').trim()); if (!m) return null; const h = m[1]; return '#' + (h.length === 3 ? h.split('').map(c => c + c).join('') : h).toUpperCase(); };
  const lum = hex => { const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(v => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
  const contrast = (a, b) => { const la = lum(a), lb = lum(b); return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05); };
  function skinTokens() {
    const out = {};
    try {
      if (typeof getComputedStyle === 'function' && typeof document !== 'undefined' && document.documentElement) {
        const cs = getComputedStyle(document.documentElement), v = n => String(cs.getPropertyValue(n) || '').trim();
        out.paper = v('--paper'); out.ink = v('--ink'); out.gold = v('--gold'); out.font = v('--body-font');
      }
    } catch (e) { /* no tokens on this page: the house plate */ }
    return out;
  }
  function plateColors(s, tokens) {
    const tk = tokens || skinTokens(), paper = hex6(tk.paper), ink = hex6(tk.ink), both = paper && ink;
    const dark = both ? (lum(paper) <= lum(ink) ? paper : ink) : PLATE.bg, light = both ? (dark === paper ? ink : paper) : PLATE.ink;
    const accent = (s && s.accent) || hex6(tk.gold) || PLATE.accent, a6 = hex6(accent);
    return { bg: dark, ink: light, accent: accent, kicker: a6 && contrast(a6, dark) < 4.5 ? light : accent, font: tk.font || SANS };   // a kicker under 4.5:1 on the plate takes the ink
  }
  function plateAnchor(s, id) {
    const a = s.anchor === undefined ? 'auto' : s.anchor, nums = (v, n) => Array.isArray(v) && v.length >= n && v.slice(0, n).every(isNum);
    if (a === 'auto') {
      const key = s.area || id, rec = root.BLANK_AREAS && root.BLANK_AREAS[key], r = rec && (Array.isArray(rec) ? rec : rec.rect);
      if (nums(r, 4)) return { kind: 'auto', rect: r.slice(0, 4) };
      return { kind: 'auto', rect: null, fault: 'no blank area on record for "' + key + '" (python tools/blank_areas.py <film or clip> --t0 .. --t1 .. --id ' + key + ' --write, and load scenes/blank_areas_data.js)' };
    }
    if (nums(a, 4)) return a[2] > 0 && a[3] > 0 ? { kind: 'rect', rect: a.slice(0, 4) } : { kind: 'rect', rect: null, fault: 'its anchor rectangle has no width or no height' };
    if (nums(a, 2)) return { kind: 'point', rect: a.slice(0, 2) };
    return { kind: 'none', rect: null, fault: 'anchor must be \'auto\', [x, y, w, h] or [x, y] in stage px' };
  }
  function plateMarkup(el, s, style, c) {
    const P = PLATE;
    el.style.left = '0px'; el.style.top = '0px'; el.style.boxSizing = 'border-box'; el.style.whiteSpace = 'nowrap'; el.style.overflow = 'hidden';
    el.style.fontFamily = c.font; el.style.borderRadius = P.radius + 'px'; el.setAttribute('data-ov-style', style);
    if (style === 'tag') {
      el.style.padding = px(P.tagPadY) + ' ' + px(P.tagPadX); el.style.background = rgba(c.bg, P.tagAlpha); el.style.boxShadow = 'inset 0 0 0 1px ' + rgba(c.ink, 0.35);
      el.innerHTML = '<div class="pl-t" style="font-size:' + px(P.tagText) + ';line-height:' + P.lhK + ';font-weight:600;letter-spacing:' + P.tagTrack + 'em;text-transform:uppercase;color:' + esc(c.ink) + '">' + esc(s.text || '') + '</div>';
      return;
    }
    el.style.padding = px(P.padT) + ' ' + px(P.padR) + ' ' + px(P.padB) + ' ' + px(P.padL); el.style.background = rgba(c.bg, P.alpha); el.style.boxShadow = 'inset 0 0 0 1px ' + rgba(c.ink, 0.2);
    el.innerHTML = '<div class="pl-edge" style="position:absolute;left:0;top:0;bottom:0;width:' + px(P.edge) + ';background:' + esc(c.accent) + '"></div>' +
      (s.kicker ? '<div class="pl-k" style="font-size:' + px(P.kicker) + ';line-height:' + P.lhK + ';font-weight:600;letter-spacing:' + P.track + 'em;text-transform:uppercase;color:' + esc(c.kicker) + '">' + esc(s.kicker) + '</div>' : '') +
      '<div class="pl-t" style="font-size:' + px(P.text) + ';line-height:' + P.lhT + ';font-weight:600;color:' + esc(c.ink) + (s.kicker ? ';margin-top:' + px(P.gap) : '') + '">' + esc(s.text || '') + '</div>';
  }
  /* once per plate, with the element in the host: measure the box, fit the line, place it */
  function plateLayout(el, s, style, id) {
    const span = plateSpan(s), A = plateAnchor(s, id), line = typeof el.querySelector === 'function' ? el.querySelector('.pl-t') : null;
    const dom = () => { const r = typeof el.getBoundingClientRect === 'function' ? el.getBoundingClientRect() : null; return r && r.width > 0 && r.height > 0 ? [r.width, r.height] : null; };
    const sizeAt = v => { if (line) line.style.fontSize = v.toFixed(2) + 'px'; return dom() || plateBox(s, style, v); };
    const boxed = !!(A.rect && A.rect.length >= 4), room = boxed ? A.rect[2] - 2 * PLATE.inset : PLATE.maxwFrac * STAGE[0];
    const F = plateFit(sizeAt, Math.min(isNum(s.maxw) && s.maxw > 0 ? s.maxw : Infinity, room), style);
    const st = { id: id, style: style, span: span, anchor: A.kind, area: boxed ? A.rect.slice() : null, rect: null, fit: true, textPx: +F.textPx.toFixed(2), win: null, key: null,
      fault: A.fault || (span ? '' : 'needs a t0 and a dur (or a t1 after it)') };
    if (!st.fault) {
      const align = /^(bl|br|tl|tr)$/.test(s.align || '') ? s.align : (style === 'tag' ? 'br' : 'bl'), p = platePlace(F.size, A.rect, align, PLATE.inset);
      st.rect = [p.x, p.y, F.size[0], F.size[1]].map(v => +v.toFixed(2)); st.fit = F.fit && p.fit;
      el.style.left = st.rect[0].toFixed(2) + 'px'; el.style.top = st.rect[1].toFixed(2) + 'px';
    } else if (!QUIET && typeof console !== 'undefined' && console.warn) console.warn('OVL.plate "' + id + '" is not drawn: ' + st.fault);   // said once per plate, in the preview's console
    return st;
  }
  /* the window under the guards in force, and the row OVL.windows() lists; recomputed only when the guards change */
  function plateSync(st, s) {
    const own = Array.isArray(s.guards), g = st.style === 'tag' ? [] : own ? normWindows(s.guards) : GUARDS !== null ? GUARDS : ledgerGuards();
    const key = GUARD_REV + '|' + g.length + '|' + (g.length ? g[0][0] + ',' + g[g.length - 1][1] : '');
    if (key !== st.key) {
      st.key = key; st.win = st.span && !st.fault ? plateWindow({ t0: st.span[0], t1: st.span[1], style: st.style }, g) : null;
      const row = { kind: 'plate', id: st.id, t0: st.win ? st.win.a : (st.span ? st.span[0] : 0), t1: st.win ? st.win.b : (st.span ? st.span[1] : 0), text: s.text || s.kicker || '',
        kicker: s.kicker || '', style: st.style, asked: st.span, anchor: st.anchor, area: st.area, rect: st.rect, textPx: st.textPx, fit: st.fit, shown: !!st.win };
      if (st.fault) row.fault = st.fault;
      else if (!st.win) row.fault = 'it is left with under ' + PLATE.minShow + ' s clear of a guard window (a seam or a dissolve), or is shorter than that itself';
      st.row = row; REG.set(st.id, row);
    } else if (!REG.has(st.id)) REG.set(st.id, st.row);
  }
  function plate(host, t, s) {
    const style = s.style === 'tag' ? 'tag' : 'plate', id = s.id || 'plate-' + (+s.t0).toFixed(2);
    const el = ensure(host, id, 'plate', e => plateMarkup(e, s, style, plateColors(s)));
    const st = el.__plate || (el.__plate = plateLayout(el, s, style, id));
    plateSync(st, s);
    const win = st.win ? [st.win.a, st.win.b] : null;
    if (!st.win || !st.rect || t < st.win.a || t >= st.win.b) { hide(el); return { visible: false, rect: null, el: el, window: win, fit: st.fit }; }
    show(el); el.style.opacity = plateOpacity(t, st.win).toFixed(3);
    return { visible: true, rect: st.rect.slice(), el: el, window: win, fit: st.fit };
  }

  /* ---------- QA helpers: hero scarcity rules evaluated on the registry (also run by overlay_gate.py) ---------- */
  function heroCheck(list, maxPerFilm) {
    const H = (list || windows()).filter(w => w.kind === 'hero').sort((a, b) => a.t0 - b.t0), bad = [];
    if (H.length > (maxPerFilm || 2)) bad.push(H.length + ' hero windows > ' + (maxPerFilm || 2));
    for (let i = 1; i < H.length; i++) {
      if (H[i].t0 < H[i - 1].t1) bad.push(H[i - 1].id + ' and ' + H[i].id + ' co-visible');
      else if (H[i].t0 - H[i - 1].t1 < 0.6) bad.push((H[i].t0 - H[i - 1].t1).toFixed(2) + ' s air between ' + H[i - 1].id + ' and ' + H[i].id + ' (< 0.6)');
    }
    return bad;
  }

  /* ---------- selftest (node, no DOM): eases come from the grammar table, scarcity rules hold, pip geometry lands, registry sorts ---------- */
  function selftest() {
    const fails = [], near = (a, b) => Math.abs(a - b) <= 1e-12;
    if (!near(EO2(0.3), 1 - Math.pow(0.7, 2)) || !near(EO3(0.3), 1 - Math.pow(0.7, 3)) || !near(EO4(0.3), 1 - Math.pow(0.7, 4)) || !near(EI2(0.3), 0.09) || !near(EIO(0.5), 0.5)) fails.push('ease values differ from the measured recipes');
    if (EO2(-1) !== 0 || EO4(2) !== 1 || !near(BACK(1), 1) || BACK(0.6) <= 1 || BACK(0) !== 0) fails.push('ease clamps / back.out(1.6) overshoot');
    const H = [{ kind: 'hero', id: 'a', t0: 1, t1: 3.4 }, { kind: 'hero', id: 'b', t0: 3.0, t1: 5 }];
    if (!heroCheck(H).some(x => /co-visible/.test(x))) fails.push('heroCheck misses co-visible heroes');
    if (!heroCheck([{ kind: 'hero', id: 'a', t0: 1, t1: 3.4 }, { kind: 'hero', id: 'b', t0: 3.6, t1: 5 }]).some(x => /air/.test(x))) fails.push('heroCheck misses the 0.6 s air rule');
    if (heroCheck([{ kind: 'hero', id: 'a', t0: 1, t1: 3.4 }, { kind: 'hero', id: 'b', t0: 4.2, t1: 6 }]).length) fails.push('heroCheck false positive');
    if (!heroCheck([1, 2, 3].map(i => ({ kind: 'hero', id: 'h' + i, t0: i * 4, t1: i * 4 + 2 }))).some(x => /> 2/.test(x))) fails.push('heroCheck misses the per-film cap');
    const p0 = pip(0, { t0: 1, dur: 0.6, to: 'top-right' }), p1 = pip(2, { t0: 1, dur: 0.6, to: 'top-right' }), want = PIP_RECTS['top-right'].map(v => v * K());
    if (p0.rect.some((v, i) => v !== [0, 0, STAGE[0], STAGE[1]][i]) || p0.active) fails.push('pip before t0 is not the full frame');
    if (p1.rect.some((v, i) => !near(v, want[i])) || !near(p1.s, want[2] / STAGE[0])) fails.push('pip does not land on its target rect');
    if (autoVariant({ luma: 200 }) !== 'dark' || autoVariant({ luma: 90 }) !== 'cardless' || autoVariant({}) !== 'cardless') fails.push('autoVariant thresholds');
    if (!(LT_CARD.line[0] <= LT_CARD.wipe[0] && LT_CARD.label[0] > LT_CARD.line[0] && LT_CARD.label[1] <= LT_CARD.wipe[1] + 0.1)) fails.push('lower-third card: the line must start with the wipe and the label follow inside it (no empty plate)');
    REG.clear(); declare([{ kind: 'callout', id: 'c', t0: 5, dur: 2 }, { kind: 'lt', id: 'l', t0: 1, dur: 4.8 }]);
    const W = windows(); if (W.length !== 2 || W[0].id !== 'l' || !near(W[1].t1, 7)) fails.push('registry order / windows'); REG.clear();
    if (hasGlass()) fails.push('glass detected without lib/glass.js');
    const out = { ok: true, fails, eases: 'lib/grammar.js', glass: hasGlass() };
    if (typeof module !== 'undefined' && typeof require === 'function') {     // node: the v5.3 checks need crypto and a stand-in DOM
      REG.clear(); const sw = legacySweep(OVL); REG.clear();
      if (sw.sha !== LEGACY_SHA) fails.push('the 5.2.6 components (lower third, callout, quote, hairline, pip, hero, registry) draw differently: ' + sw.sha);
      if (KEYS_526.split(',').some(k => !(k in OVL))) fails.push('an export of 5.2.6 is gone');
      out.checks = plateChecks(fails); out.legacy = sw;
    }
    out.ok = !fails.length;
    return out;
  }

  /* ---------- v5.3 selftest parts (node) ---------- */
  /* Backward compatibility. Every DOM write of the 5.2.6 components over a fictional 12 s film (seven lower thirds, five
     callouts, three quotes, four hero words, two PiP frames, a hairline; one of each kind with no id, no dur and no
     style, so the defaults are in it; 361 frames on a stand-in DOM), their return values, the registry and the eases,
     hashed. LEGACY_SHA was taken from the 5.2.6 file with this same sweep. */
  const LEGACY_SHA = '1759a668a3861450ca9b2f30491a4d895f8ae6d9b8ec625f28d165e0c1c261fe';
  const KEYS_526 = 'STAGE,CARD,HERO,PIP_RECTS,lowerThird,autoVariant,callout,quote,hairline,pip,pipFrame,hero,windows,declare,heroCheck,hasGlass,selftest,EO2,EO3,EO4,EI2,EIO,BACK,setStage';
  function legacySweep(O) {
    const crypto = require('crypto'), all = [];
    const num = v => { const m = /^(-?[\d.]+)px$/.exec(String(v === undefined ? '' : v)); return m ? +m[1] : 0; };
    const mkEl = function (name) {
      const el = { name: name, style: {}, attrs: {}, html: '', text: '', parentNode: null, kids: {}, lists: {} };
      all.push(el);
      el.setAttribute = (k, v) => { el.attrs[k] = String(v); };
      el.getAttribute = k => (k in el.attrs ? el.attrs[k] : null);
      el.appendChild = c => { c.parentNode = el; return c; };
      el.getBoundingClientRect = () => ({ left: num(el.style.left), top: num(el.style.top), width: num(el.style.width) || 320, height: num(el.style.height) || 64 });
      Object.defineProperty(el, 'innerHTML', { get: () => el.html, set: function (v) { el.html = String(v); el.kids = {}; el.lists = {}; } });
      Object.defineProperty(el, 'textContent', { get: () => el.text, set: function (v) { el.text = String(v); } });
      el.querySelector = function (sel) {
        const cls = sel.replace(/^\./, '');
        if (!new RegExp('class="(?:[^"]* )?' + cls + '(?: [^"]*)?"').test(el.html)) return null;
        return el.kids[cls] || (el.kids[cls] = mkEl(name + ' .' + cls));
      };
      el.querySelectorAll = function (sel) {
        if (el.lists[sel]) return el.lists[sel];
        const n = (el.html.match(/<span /g) || []).length, out = [];
        for (let i = 0; i < n; i++) out.push(mkEl(name + ' ' + sel + '#' + i));
        return (el.lists[sel] = out);
      };
      return el;
    };
    const had = Object.prototype.hasOwnProperty.call(global, 'document'), prev = global.document;
    global.document = { createElement: tag => mkEl(tag) };
    const host = mkEl('host');
    const LT = [{ id: 'lt-a', t0: 0.5, dur: 4.8, label: 'THE ANALYST', text: 'Build it where the data is.', variant: 'cardless' },
      { id: 'lt-b', t0: 1.0, dur: 4.8, label: 'THE LEAD', text: 'Ask it in her own words.', variant: 'card', tab: true, shadow: true, side: 'right' },
      { id: 'lt-c', t0: 6.0, dur: 2.0, label: 'ACME CONSOLE', text: 'One governed answer.', variant: 'dark', left: 96, bottom: 140, radius: 0 },
      { id: 'lt-d', t0: 6.5, dur: 4.8, label: 'AUTO', text: 'Bright page under it.', variant: 'auto', luma: 200 },
      { id: 'lt-e', t0: 7.0, dur: 4.8, label: 'AUTO', text: 'Dark page under it.', variant: 'auto', luma: 40, accent: '#81A9AB' },
      { id: 'lt-f', t0: 7.5, dur: 4.8, label: 'GLASS', text: 'Falls back to the dark card.', variant: 'glass' },
      { t0: 2.25, label: 'DEFAULTS', text: 'No id, no dur, no variant.' }];                 // the defaults are 5.2.6 behaviour too: id from kind and t0, 4.8 s, cardless
    const CO = [{ id: 'co-a', t0: 2.0, dur: 4.0, zone: 'lower-right', kicker: 'LATE DELIVERIES', value: { from: 0, to: 23, dec: 0 }, detail: 'last week, 3 regions', style: 'swiss' },
      { id: 'co-b', t0: 2.5, dur: 3.6, zone: 'lower-left', kicker: 'ON TIME', value: { from: 80, to: 96.4, dec: 1, suffix: ' %' }, detail: 'this week', style: 'terminal' },
      { id: 'co-c', t0: 3.0, dur: 4.0, zone: 'glass', kicker: 'OPEN ORDERS', value: { from: 0, to: 1280, prefix: '#' }, detail: 'synthetic data' },
      { id: 'co-d', t0: 8.0, dur: 3.0, zone: 'side-panel', kicker: 'REGIONS', value: { to: 3 }, detail: 'over target', style: 'minimal', width: 600, accent: '#E8C874' },
      { t0: 5.5, kicker: 'DEFAULTS', value: { to: 7 } }];                                    // default dur 4.0, zone, style and width
    const QU = [{ id: 'q-a', t0: 4.0, dur: 5.0, kicker: 'THE OPERATIONS LEAD', lines: ['I asked on Monday', 'and had it on Monday.'], attribution: 'Acme Freight, fictional' },
      { id: 'q-b', t0: 9.0, dur: 3.0, kicker: 'NOTE', lines: ['Three regions.'], attribution: 'Acme Console', style: 'minimal', zone: 'lower-left', width: 700 },
      { t0: 0.25, lines: ['Defaults.'] }];                                                   // default dur 5.0, style and width
    const HE = [{ id: 'h-a', t0: 1.5, dur: 2.4, text: 'governed', style: 'keynote' }, { id: 'h-b', t0: 5.0, dur: 2.0, text: 'Monday', style: 'ink', accent: '#E56B5E', dim: 0.15 },
      { id: 'h-c', t0: 9.5, dur: 2.4, text: 'answered', style: 'documentary', apex: true }, { t0: 7.75, text: 'defaults' }];   // default dur 2.4 and style
    const PIP = { id: 'pip-a', t0: 3.0, dur: 0.6, to: 'top-right', hairline: true }, PIP2 = { id: 'pip-b', t0: 8.0, dur: 0.8, to: [900, 400, 320, 180], from: [0, 0, 1280, 720], accent: '#81A9AB' };
    const h = crypto.createHash('sha256');
    const snap = () => JSON.stringify(all.map(e => [e.name, Object.keys(e.style).sort().map(k => k + '=' + e.style[k]), Object.keys(e.attrs).sort().map(k => k + '=' + e.attrs[k]), e.html, e.text]));
    let frames = 0;
    for (let i = 0; i <= 12 * 30; i++) {
      const t = i / 30, ret = [];
      LT.forEach(s => { const r = O.lowerThird(host, t, s); ret.push([r.visible, r.rect]); });
      CO.forEach(s => { const r = O.callout(host, t, s); ret.push([r.visible, r.rect]); });
      QU.forEach(s => { const r = O.quote(host, t, s); ret.push([r.visible, r.rect]); });
      HE.forEach(s => { const r = O.hero(host, t, s); ret.push([r.visible, r.rect]); });
      [PIP, PIP2].forEach(s => { const p = O.pipFrame(host, t, s); ret.push([p.rect, p.u, p.s, p.transform, p.active]); });
      O.hairline(host, [100 + i, 80, 400, 225], { id: 'hair-x', opacity: i % 90 < 45 ? 1 : 0 });
      h.update(t.toFixed(4) + '|' + JSON.stringify(ret) + '|' + snap()); frames++;
    }
    h.update(JSON.stringify(O.windows()));
    h.update(JSON.stringify([O.heroCheck(), O.heroCheck(null, 5), O.autoVariant({ luma: 151 }), O.autoVariant({ phase: 'x' }), O.hasGlass(), O.STAGE, O.PIP_RECTS, Object.keys(O.CARD), Object.keys(O.HERO)]));
    h.update(JSON.stringify([0, 0.1, 0.5, 0.9, 1].map(x => [O.EO2(x), O.EO3(x), O.EO4(x), O.EI2(x), O.EIO(x), O.BACK(x)])));
    if (had) global.document = prev; else delete global.document;
    return { sha: h.digest('hex'), frames: frames, elements: all.length };
  }
  /* the plate: its window, envelope, placement, estimate and colours, then the drawing itself on a stand-in DOM. -> checks run */
  function plateChecks(fails) {
    let n = 0;
    const ok = (c, m) => { n++; if (!c) fails.push(m); }, near = (a, b, e) => Math.abs(a - b) <= (e || 1e-9), rowOf = id => windows().filter(x => x.id === id)[0];
    let w = plateWindow({ t0: 10, dur: 6 }, []);
    ok(w && w.a === 10 && w.b === 16 && plateWindow({ t0: 10, t1: 16 }, null).b === 16, 'plate window: t0 + dur, or t0 .. t1');
    w = plateWindow({ t0: 10, dur: 6 }, [[13, 13.4]]);
    ok(w && w.a === 10 && near(w.b, 12.97), 'plate window: it ends 0.03 s before a guard window that opens while it is up');
    w = plateWindow({ t0: 10, dur: 6 }, [{ t0: 9.5, t1: 10.4 }]);
    ok(w && near(w.a, 10.43) && w.b === 16, 'plate window: it starts after a guard window that covers its start (ledger rows {t0, t1} are read too)');
    ok(plateWindow({ t0: 10, dur: 6 }, [[9, 17]]) === null && plateWindow({ t0: 10, dur: 6 }, [[10.5, 15.6]]) === null, 'plate window: left with under 0.8 s it is not shown');
    w = plateWindow({ t0: 10, dur: 6 }, [[14, 14.3], [12, 12.3]]);
    ok(w && near(w.b, 11.97), 'plate window: the first guard window that opens ends it, whatever order they are listed in');
    w = plateWindow({ t0: 10, dur: 6, style: 'tag' }, [[13, 13.4], [9, 17]]);
    ok(w && w.a === 10 && w.b === 16, 'plate window: a tag is not cut back');
    ok(plateWindow({ t0: 10, dur: 0.6 }, []) === null && plateWindow({ t0: 10, t1: 9 }, []) === null && plateWindow({ dur: 3 }, []) === null && plateWindow({ t0: 4 }, []).b === 8,
      'plate window: under 0.8 s, a t1 before t0 or no t0 gives none; dur defaults to 4 s');
    w = { a: 10, b: 16 };
    const o = [9.99, 10, 10.1, 10.35, 13, 15.8, 15.99, 16].map(t => plateOpacity(t, w));
    ok(o[0] === 0 && o[1] === 0 && o[2] > 0 && o[2] < 1 && near(o[3], 1) && o[4] === 1 && o[5] < 1 && o[5] > o[6] && o[6] > 0 && o[7] === 0, 'plate envelope: hidden outside its window, in over 0.35 s, out over 0.30 s: ' + o.map(v => v.toFixed(3)));
    ok(near(plateOpacity(10.175, w), 0.75) && near(plateOpacity(15.85, w), 0.75), 'plate envelope: power2.out in, power2.in out');
    let p = platePlace([300, 70], [100, 500, 600, 150], 'bl', 2);
    ok(p.x === 102 && p.y === 578 && p.fit, 'plate place: bottom-left of its rectangle, 2 px inside');
    p = [['br', 398, 578], ['tl', 102, 502], ['tr', 398, 502]].map(a => { const q = platePlace([300, 70], [100, 500, 600, 150], a[0], 2); return q.x === a[1] && q.y === a[2]; });
    ok(p.every(Boolean), 'plate place: the other three corners');
    ok(!platePlace([700, 70], [100, 500, 600, 150], 'bl', 2).fit && !platePlace([300, 160], [100, 500, 600, 150], 'bl', 2).fit && platePlace([596, 146], [100, 500, 600, 150], 'bl', 2).fit,
      'plate place: a box wider or taller than its rectangle does not fit; one that fills it does');
    p = platePlace([300, 70], [64, 690], 'bl'); const q2 = platePlace([300, 70], [1264, 704], 'br');
    ok(p.x === 64 && p.y === 620 && q2.x === 964 && q2.y === 634, 'plate place: on a point, that corner of the plate sits on it');
    const COPY = { kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts' }, e1 = plateEstimate(COPY);
    ok(e1.kickerPx === 16 && e1.textPx === 20 && near(e1.h, 69.5, 0.11) && e1.fit && e1.w > 400 && e1.w < 480 && e1.unit === 'stage px', 'plate estimate: kicker 16 px, line 20 px, one line each: ' + JSON.stringify(e1));
    const e2 = plateEstimate({ kicker: 'A KICKER THAT RUNS ON AND ON AND ON AND ON AND ON', text: 'Short' });
    ok(e2.h === e1.h && e2.w > e1.w, 'plate estimate: a long kicker makes the plate wider, never taller (it does not wrap)');
    const e3 = plateEstimate(Object.assign({ maxw: e1.w - 20 }, COPY));
    ok(e3.fit && e3.textPx < 20 && e3.textPx >= 18 && e3.w <= e1.w - 20 + 0.5 && e3.h < e1.h, 'plate estimate: under a maxw the line steps down toward 18 px: ' + JSON.stringify(e3));
    const e4 = plateEstimate(Object.assign({ maxw: 200 }, COPY));
    ok(!e4.fit && e4.textPx === 18, 'plate estimate: the line never goes under the 18 px body floor; a plate that is still too wide is reported');
    const e5 = plateEstimate({ text: 'Fictional company · synthetic data', style: 'tag' });
    ok(e5.textPx === 16 && e5.kickerPx === 0 && near(e5.h, 31.2, 0.01) && e5.style === 'tag', 'plate estimate: a tag is one 16 px line: ' + JSON.stringify(e5));
    ok(PLATE.kicker * K() >= 16 - 1e-9 && PLATE.textMin * K() >= 18 - 1e-9 && PLATE.tagText * K() >= 16 - 1e-9, 'plate tokens: the kicker and the tag sit on the 16 stage px label floor, the line on the 18 px body floor');
    const e6 = plateEstimate({ kicker: '管理されたデータ', text: 'チームが信頼するノートブックからの一つの回答' });
    ok(near(e6.w, 22 * 20 + 36, 0.06) && plateEstimate({ kicker: 'DONNÉES', text: 'x' }).w === plateEstimate({ kicker: 'DONNEES', text: 'x' }).w && advance('·') === advance('a'),
      'plate estimate: a full-width glyph is one em (a 22-glyph line at 20 px), a capital with an accent is as wide as the capital: ' + JSON.stringify(e6));
    let c = plateColors({}, {});
    ok(c.bg === '#0C1A28' && c.ink === '#FFFFFF' && c.accent === '#E8C874' && c.kicker === '#E8C874' && c.font === SANS, 'plate colours: the house plate without a skin');
    c = plateColors({}, { paper: '#082A34', ink: '#E9F3F9', gold: '#E8C874', font: 'Arial, sans-serif' });
    ok(c.bg === '#082A34' && c.ink === '#E9F3F9' && c.font === 'Arial, sans-serif', 'plate colours: on a dark skin the paper is the plate');
    c = plateColors({}, { paper: '#F4F1EA', ink: '#1C1815', gold: '#AF8023' });
    ok(c.bg === '#1C1815' && c.ink === '#F4F1EA' && c.accent === '#AF8023' && c.kicker === '#AF8023', 'plate colours: on a light skin the ink is the plate, so the plate stays dark');
    c = plateColors({ accent: '#2A3A44' }, { paper: '#082A34', ink: '#E9F3F9' });
    ok(c.accent === '#2A3A44' && c.kicker === '#E9F3F9', 'plate colours: a kicker under 4.5:1 on the plate takes the ink; the edge keeps the accent');
    c = plateColors({}, { paper: '#EAF4F1', ink: '#0F2E2A', gold: '#9A6B00' });
    ok(c.bg === '#0F2E2A' && c.accent === '#9A6B00' && c.kicker === '#EAF4F1', 'plate colours: a gold that reads at 3.1:1 on the plate (a light skin) leaves the kicker to the ink');
    /* paper, ink and gold of the ten shipped skins (skins/*.json) */
    const SKINS = [['#0B1F5C', '#EEF2FF', '#EFC771'], ['#1A0F0D', '#F6E8DC', '#FFC46B'], ['#082A34', '#E9F3F9', '#E8C874'], ['#0F1416', '#E9F2F7', '#F2C14E'], ['#EAF4F1', '#0F2E2A', '#9A6B00'],
      ['#0E0E10', '#F2F2EE', '#D8C9A3'], ['#F4F1EA', '#1C1815', '#AF8023'], ['#F7F7F5', '#121417', '#AF8023'], ['#1F2933', '#ECF1F8', '#F6C177'], ['#FFF6EA', '#2A1B12', '#C77800']];
    const tone = SKINS.map(s => { const k = plateColors({}, { paper: s[0], ink: s[1], gold: s[2] }); return [lum(k.bg), contrast(k.ink, k.bg), contrast(hex6(k.kicker), k.bg)]; });
    ok(tone.every(v => v[0] < 0.05 && v[1] >= 7 && v[2] >= 4.5), 'plate colours: on each of the ten shipped skins the plate is dark, its line reads at 7:1 or better and its kicker at 4.5:1 or better: ' + JSON.stringify(tone.map(v => v.map(x => +x.toFixed(2)))));
    ok(plateColors({}, { paper: 'rgb(1, 2, 3)', ink: '#fff' }).bg === '#0C1A28' && plateColors({}, { paper: '#abc', ink: '#123' }).bg === '#112233', 'plate colours: tokens that are not hex colours give the house plate; #rgb is read');

    /* the drawing, on a stand-in DOM with no layout engine (the box is then the estimate) */
    const mk = function (tag) {
      const el = { tag: tag, style: {}, attrs: {}, html: '', kids: {}, parentNode: null };
      el.setAttribute = (k, v) => { el.attrs[k] = String(v); }; el.getAttribute = k => (k in el.attrs ? el.attrs[k] : null);
      el.appendChild = ch => { ch.parentNode = el; return ch; };
      el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 0, height: 0 });
      Object.defineProperty(el, 'innerHTML', { get: () => el.html, set: function (v) { el.html = String(v); el.kids = {}; } });
      el.querySelector = sel => { const cls = sel.replace(/^\./, ''); return new RegExp('class="' + cls + '"').test(el.html) ? (el.kids[cls] || (el.kids[cls] = mk('div'))) : null; };
      return el;
    };
    const keep = {}; ['document', 'BLANK_AREAS', 'SEAM'].forEach(k => { keep[k] = [Object.prototype.hasOwnProperty.call(root, k), root[k]]; });
    root.document = { createElement: mk }; delete root.BLANK_AREAS; delete root.SEAM;
    REG.clear(); setGuards(null); QUIET = true;
    const host = mk('host'), A = Object.assign({ id: 'cap-a', t0: 10, dur: 6, anchor: [232, 448, 1032, 256] }, COPY);
    let r = plate(host, 9, A); const el = r.el;
    ok(!r.visible && r.rect === null && el.attrs['data-ov'] === 'plate' && el.attrs['data-ovid'] === 'cap-a' && el.attrs['data-ov-style'] === 'plate' && el.style.visibility === 'hidden' && el.parentNode === host,
      'plate: before its window it is in the host, hidden, and carries data-ov="plate"');
    ok(el.style.whiteSpace === 'nowrap' && /class="pl-edge"/.test(el.html) && /class="pl-k" style="font-size:16\.00px;[^"]*text-transform:uppercase/.test(el.html) && /class="pl-t" style="font-size:20\.00px/.test(el.html) && />GOVERNED DATA</.test(el.html),
      'plate: an accent edge, a kicker in capitals at 16 px, one line at 20 px, nothing wraps: ' + el.html.slice(0, 160));
    r = plate(host, 12, A);
    ok(r.visible && r.fit && near(r.rect[0], 234) && near(r.rect[1] + r.rect[3], 702, 0.02) && near(r.rect[2], e1.w, 0.06) && el.style.left === '234.00px' && el.style.opacity === '1.000' && el.style.visibility === 'visible' && JSON.stringify(r.window) === '[10,16]',
      'plate: inside its window it sits in the bottom-left corner of its rectangle at full opacity: ' + JSON.stringify(r.rect));
    r = plate(host, 10.1, A);
    ok(r.visible && +el.style.opacity > 0 && +el.style.opacity < 1, 'plate: it fades in');
    r = plate(host, 16, A);
    ok(!r.visible && el.style.visibility === 'hidden', 'plate: it is hidden again at the end of its window');
    let row = rowOf('cap-a');
    ok(row && row.kind === 'plate' && row.t0 === 10 && row.t1 === 16 && row.style === 'plate' && row.anchor === 'rect' && row.fit === true && row.shown === true && row.kicker === 'GOVERNED DATA' && row.text === COPY.text
      && JSON.stringify(row.area) === '[232,448,1032,256]' && row.rect.length === 4 && row.fault === undefined && JSON.stringify(row.asked) === '[10,16]', 'plate: OVL.windows() lists it with its window, rectangle and fit: ' + JSON.stringify(row));
    ok(heroCheck().length === 0 && JSON.parse(JSON.stringify(windows())).length === 1, 'plate: its registry row is plain data and no hero rule reads it');
    r = plate(host, 12, { id: 'cap-b', t0: 10, dur: 6, kicker: 'ASKED IN HER OWN WORDS', text: 'The question as she typed it' });
    row = rowOf('cap-b');
    ok(!r.visible && row && row.shown === false && row.rect === null && /no blank area on record for "cap-b"/.test(row.fault) && /blank_areas\.py/.test(row.fault), 'plate: anchor auto with no rectangle on record is not drawn, and the row says what to run');
    root.BLANK_AREAS = { 'cap-c': { rect: [40, 600, 500, 100] }, band: [700, 600, 540, 100] };
    r = plate(host, 12, { id: 'cap-c', t0: 10, dur: 6, kicker: 'ASKED IN HER OWN WORDS', text: 'The question as she typed it' });
    ok(r.visible && near(r.rect[0], 42) && near(r.rect[1] + r.rect[3], 698, 0.02) && rowOf('cap-c').anchor === 'auto' && JSON.stringify(rowOf('cap-c').area) === '[40,600,500,100]', 'plate: anchor auto takes the rectangle recorded for its id (window.BLANK_AREAS)');
    r = plate(host, 12, { id: 'cap-d', t0: 10, dur: 6, text: 'A second label in the same place', area: 'band', align: 'br' });
    ok(r.visible && near(r.rect[0] + r.rect[2], 1238, 0.02) && !/pl-k/.test(r.el.html), 'plate: `area` names another record, `align` another corner; without a kicker there is no kicker line');
    const TAG = { id: 'tag-a', t0: 0, dur: 30, text: 'Fictional company · synthetic data', style: 'tag', anchor: [1264, 704] };
    r = plate(host, 12, TAG);
    ok(r.visible && near(r.rect[0] + r.rect[2], 1264, 0.02) && near(r.rect[1] + r.rect[3], 704, 0.02) && r.el.attrs['data-ov-style'] === 'tag' && !/pl-edge|pl-k/.test(r.el.html) && rowOf('tag-a').style === 'tag',
      'tag: one line in a bordered box, its bottom-right corner on the point');
    r = plate(host, 12, { id: 'cap-e', t0: 10, dur: 6, kicker: 'A KICKER WIDER THAN ITS BLANK MARGIN', text: 'Short line', anchor: [100, 100, 200, 90] });
    ok(r.visible && r.fit === false && rowOf('cap-e').fit === false && rowOf('cap-e').textPx === 18, 'plate: one wider than its rectangle is drawn and reported (fit false), its line at the floor');
    r = plate(host, 12, Object.assign({}, A, { id: 'cap-m', maxw: e1.w - 20 }));
    ok(r.visible && r.fit && rowOf('cap-m').textPx < 20 && /font-size/.test(JSON.stringify(Object.keys(r.el.kids['pl-t'].style).map(k => k.replace('fontSize', 'font-size')))), 'plate: maxw steps the line down and writes its size');
    r = plate(host, 12, { id: 'cap-f', t0: 10, dur: 6, text: 'x', anchor: 'left' }); const r2 = plate(host, 12, { id: 'cap-g', text: 'x', anchor: [10, 10, 400, 100] }), r3 = plate(host, 12, { id: 'cap-z', t0: 10, dur: 6, text: 'x', anchor: [10, 10, 0, 100] });
    ok(!r.visible && /anchor must be/.test(rowOf('cap-f').fault) && !r2.visible && /needs a t0/.test(rowOf('cap-g').fault) && !r3.visible && /no width/.test(rowOf('cap-z').fault), 'plate: an anchor that is neither, a rectangle with no width, or no t0 is not drawn and says why');
    setGuards([[13, 13.4]]);
    r = plate(host, 12.99, A); const rt = plate(host, 13.2, TAG);
    ok(!r.visible && near(r.window[1], 12.97) && near(rowOf('cap-a').t1, 12.97) && rt.visible, 'guards: OVL.setGuards cuts a plate back and its row follows; a tag rides through the window');
    setGuards([[9, 17]]);
    r = plate(host, 12, A); row = rowOf('cap-a');
    ok(!r.visible && r.window === null && row.shown === false && /under 0\.8 s/.test(row.fault), 'guards: a plate with no clear time is not drawn, and the row says so');
    setGuards(null); root.SEAM = { windows: () => [{ id: 'nb->ask', t0: 14, t1: 14.5 }] };
    r = plate(host, 12, A);
    ok(r.visible && near(r.window[1], 13.97), 'guards: handed no windows, a plate reads the seam ledger (SEAM.windows())');
    r = plate(host, 12, Object.assign({}, A, { id: 'cap-h', guards: [] }));
    ok(r.visible && r.window[1] === 16, 'guards: spec.guards wins over the ledger');
    delete root.SEAM;
    r = plate(host, 12, A);
    ok(r.visible && r.window[1] === 16 && rowOf('cap-a').shown === true && rowOf('cap-a').fault === undefined, 'guards: with no ledger and no list a plate keeps its own span');
    REG.clear(); plate(host, 12, A);
    ok(rowOf('cap-a') && rowOf('cap-a').t1 === 16, 'registry: a cleared registry is filled again on the next draw');
    REG.clear(); setGuards(null); QUIET = false;
    Object.keys(keep).forEach(k => { if (keep[k][0]) root[k] = keep[k][1]; else delete root[k]; });
    return n;
  }

  const OVL = { STAGE, CARD, HERO, PIP_RECTS, lowerThird, autoVariant, callout, quote, hairline, pip, pipFrame, hero, windows, declare, heroCheck, hasGlass, selftest, EO2, EO3, EO4, EI2, EIO, BACK,
    setStage: (w, h) => { STAGE[0] = w; STAGE[1] = h; },
    PLATE, plate, plateWindow, plateOpacity, platePlace, plateEstimate, plateColors, setGuards };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = OVL;
    if (require.main === module) {
      const argv = process.argv.slice(2), ip = argv.indexOf('--plate-size');
      if (argv.indexOf('--selftest') >= 0) { const r = selftest(); process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }
      if (ip >= 0) {                                               // the estimated box of a plate: JSON, or "KICKER|line"
        const raw = argv[ip + 1] || ''; let spec = null;
        try { spec = JSON.parse(raw); } catch (e) { const i = raw.indexOf('|'); spec = raw.trim() ? (i >= 0 ? { kicker: raw.slice(0, i).trim(), text: raw.slice(i + 1).trim() } : { text: raw.trim() }) : null; }
        if (!spec || typeof spec !== 'object' || !(spec.text || spec.kicker)) { process.stderr.write('usage: node overlays.js --plate-size \'{"kicker": "...", "text": "...", "style": "plate|tag", "maxw": 420}\' | "KICKER|One short line"\n'); process.exit(2); }
        process.stdout.write(JSON.stringify(plateEstimate(spec)) + '\n'); process.exit(0);
      }
      process.stderr.write('usage: node overlays.js --selftest | --plate-size "KICKER|One short line"\n'); process.exit(2);
    }
  }
  if (typeof window !== 'undefined') root.OVL = OVL;
})(typeof window !== 'undefined' ? window : globalThis);
