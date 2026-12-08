/* footage.js — the real-footage lane of a clock-driven film. Every pixel shown comes from the recording
   (extracted by extract_clips.py); this module only places, scrolls, uncovers and frames it.

   Clip kinds (window.CLIPS, written by extract_clips.py):
     still  one frame (or the per-pixel median of a window, which erases a wandering pointer)
     seq    real 30 fps motion: f_001.jpg … played on the film clock (play.at / from / rate / loop)
     page   a tall document stitched from the recording's parked scroll positions, scrolled for real;
            with `chrome`, drawn inside the app's own full screen (one chrome frame per parked position)

   Shot fields (window.SHOTS, see shots.example.js):
     t0 / t1 / clip        when, and which clip
     s0 / c0 / moves       camera: scale + centre on the 1280x720 stage; moves [{t0,dur,s,c,ease:'io'}]
     establish             {hold, dur}: open on the ORIGINAL full screen, hold, then push into s0/c0
     moves[].abs           true = coordinates already on the full screen (pull back: {s:1, c:[640,360], abs:true})
     y0 / scroll           page scroll (doc px): [{t0,dur,y}] eased like a browser (1-(1-u)^3)
     play                  seq timing {at, from, to, rate, loop:[a,b], reverse}
                           from/to bound the source window (1-based frame indices); past `to` the last frame of the window
                           is held (the end state is cloned, never trimmed); reverse:true plays the window backwards and
                           holds its first frame at the end. tools/cutlist.py writes these from a text cut list.
     hold                  fraction of the shot after which only the declared background may move (gates/hold_gate.py);
                           required on recreated beats, forbidden on footage match-cuts (references/hold-doctrine.md)
     reveal                typed text uncovered word by word on the narration clock (see REVEAL)
     stream                a curtain that streams an answer in top-down {t0,dur,from,to,bg}
     seam                  a seamless hand-off (not counted as a cut by QA)
     allow_push / run / time_lapse   camera-policy keys (film.json "product_camera"; lib/camera.js CAM.lint reads them):
                           allow_push: '<reason>' an owner-requested push on a locked film; run: '<surface id>' consecutive
                           shots on one surface; time_lapse: true a wait shown faster than it ran
     fade                  (v5.3, page clips) {top, bottom, bg}: stage px at camera scale 1 over which the band's top or bottom
                           edge fades from the page's ground colour to clear, so a line the edge would slice fades out instead.
                           Drawn only as far as the page continues beyond that edge (a page parked at its top has no top
                           fade). FOOT.withScroll sets it by itself; `fade: false` on the shot switches it off

   Joins (v5.3, references/joins-and-page-fades.md). A dissolve row of the seam ledger (lib/seams.js SEAM.dissolves()) whose
   two sides are footage is drawn here: for the window that ends where the incoming shot starts, lane.draw() also draws that
   shot, as it stands at the film time, in a second layer above the first, and raises its opacity from 0 to 1. The outgoing
   shot stays fully opaque under it, so the frame is a straight mix and never dims. Neither shot is scaled or moved; no
   highlight is drawn in the second layer. Outside a window the lane writes what it wrote before. When a card dissolves
   into footage the scene draws the incoming shot under the card: lane.lead(SHOTS, t) names it.

   Highlights (window.HL[clip] = [{id, kind, r | rs, cue: [phase, word, n], dt, until, udt, draw, tone}]): rects in DOC px
   on pages and SOURCE px on stills, drawn inside the lane, so they move with the page scroll.
     box / row / tag       an outline, a row band, a small label: fade in over 0.32 s on the cue, fade out from `until`
                           (the first time that word is spoken; on a film with a camera policy the occurrence n of
                           until: [phase, word, n] counts, as it always does for a mark or a line)
     mark                 a marker over the product's own text (multiply blend, alpha 0.62, never above 0.65), drawn left to
                           right from the cue over 0.4-1.2 s; rs: [[x,y,w,h], ...] gives one rect per text line, drawn in order
     line                  an underline drawn the same way, for text on a dark surface where a marker cannot show
   A mark or a line belongs to the shot its cue falls in and ends with `until` or that shot. A lead (dt < 0) starts it
   before its word but never in the shot before: the word decides the shot, and the mark starts with that shot at the
   earliest. No highlight shows inside a guard window (a dissolve or a seam; FOOT.create({guards}) or lane.setGuards),
   and a mark with under 0.2 s of clear time is not shown at all. Handed no windows, a mark or a line reads the seam
   ledger itself (SEAM.windows()); a box, row or tag is then drawn as before. A highlight whose `until` word is spoken
   before it starts ends before it starts and never shows: FOOT.hlSchedule lists it as reversed, and on a film with a
   camera policy the camera lint fails it under a rule of its own (highlight reversed).

   FOOT.fullscreen(SHOTS, VIEW) maps an edit written in cropped views to full-screen coordinates, so a
   beat can open on the real screen and push into exactly the framing you designed.
   FOOT.withScroll(shot, stops, opts) writes a page shot's `scroll` from anchors (a document y, a highlight id, a word
   cue) under a pixels-per-second cap, with a dwell at every stop and an end before the shot ends.
   Selftest (node, no browser): node lib/footage.js --selftest  (references/product-camera.md) */
(function (root) {
  'use strict';
  let G = root.G;
  /* node (selftest): grammar.js lives beside this file and binds to `window` */
  if (!G && typeof module !== 'undefined' && typeof require === 'function') { try { if (typeof root.window === 'undefined') root.window = root; require('./grammar.js'); G = root.G; } catch (e) { /* no grammar.js beside us: the destructuring below says so */ } }
  const clamp = G.clamp, rmp = G.rmp, lerp = G.lerp, EZ = G.EZ, EIO = G.EIO;

  /* ---------- uncover already-typed glyphs word by word as they are spoken ---------- */
  const REVEAL = {
    points(r, T) {
      const L = r.lines[0], W = T.WORDS[r.sync], base = T.P[r.sync], pts = [];
      let prev = L[0];
      r.ends.forEach(function (e, i) {
        const wi = W[Math.min(i, W.length - 1)], ti = base + wi.t, nx = W[i + 1] ? base + W[i + 1].t : ti + 0.4;   // tolerate token-count drift
        pts.push([ti - (r.lead || 0.05), prev], [ti + Math.min(0.30, nx - ti), e]);
        prev = e;
      });
      const last = pts[pts.length - 1];
      pts.push([last[0] + (L[2] - prev) / (r.tailPxs || 300), L[2]]);
      return pts;
    },
    total(r) { return r.lines.reduce((a, L) => a + (L[2] - L[0]), 0); },
    progress(r, T, t) {
      const pts = REVEAL.points(r, T);
      if (t <= pts[0][0]) return 0;
      for (let i = 1; i < pts.length; i++) {
        if (t <= pts[i][0]) { const a = pts[i - 1], b = pts[i], u = (t - a[0]) / Math.max(1e-6, b[0] - a[0]); return (a[1] + (b[1] - a[1]) * u) - r.lines[0][0]; }
      }
      return REVEAL.total(r);
    },
    end(r, T) { const p = REVEAL.points(r, T); return p[p.length - 1][0]; },
    first(r, T) { return REVEAL.points(r, T)[0][0]; }
  };

  /* ---------- cropped-view edit → full-screen coordinates (+ establishing push) ---------- */
  // VIEW[clip] = [x, y, w] of the source rect the edit was designed in (page band, or old crop).
  function fullscreen(SHOTS, VIEW, frameW) {
    const W = frameW || 1920, K = 1280 / W;
    const clampC = (s, c) => { const hw = 640 / s, hh = 360 / s;
      return s < 1.0005 ? [640, 360] : [clamp(c[0], hw, 1280 - hw), clamp(c[1], hh, 720 - hh)]; };
    SHOTS.forEach(function (sh) {
      const R = VIEW[sh.clip] || [0, 0, W], f = R[2] / W;
      const conv = (s, c) => { const cc = clampC(s, c); return { s: s / f, c: [R[0] * K + cc[0] * f, R[1] * K + cc[1] * f] }; };
      const a = conv(sh.s0 || 1, sh.c0 || [640, 360]);
      // a move with abs:true is already in full-screen stage coords (e.g. pull back to the whole screen: s 1, c [640,360])
      sh.moves = (sh.moves || []).map(m => { if (m.abs) return m; const b = conv(m.s, m.c); return Object.assign({}, m, { s: b.s, c: b.c }); });
      if (sh.establish) {                                 // the original screen first, then the zoom
        sh.moves.unshift({ t0: sh.t0 + sh.establish.hold, dur: sh.establish.dur, s: a.s, c: a.c, ease: 'io' });
        sh.s0 = 1; sh.c0 = [640, 360];
      } else { sh.s0 = a.s; sh.c0 = a.c; }
    });
    return SHOTS;
  }

  /* ---------- which source frame a seq clip shows at film time t (pure; node-testable) ---------- */
  // c = {frames, fps}; sh.play = {at, from, to, rate, loop, reverse, map}. 1-based frame index into f_NNN.jpg.
  function seqFrameIndex(sh, c, t) {
    const n = c.frames, p = sh.play || {}, from = p.from || 1, to = Math.min(n, p.to || n);
    if (p.map) return 1 + Math.floor(clamp(p.map(t), 0, 1) * (n - 1) + 1e-6);   // speed ramp: map(t) → 0..1 of the clip
    const at = sh.play ? p.at : sh.t0, rate = p.rate || 1, dt = Math.max(0, t - at);
    // rate may be a number or a speed-ramp lane [[t, rate], …] (lib/vfx.js VFX.ramp — trapezoid integral of the lane)
    let f = (Array.isArray(rate) && root.VFX && root.VFX.ramp) ? root.VFX.ramp.frameAt(rate, dt, c.fps, n, from) : from + Math.floor(dt * c.fps * (Array.isArray(rate) ? 1 : rate) + 1e-6);
    if (f > to) {
      if (p.loop) { const a = p.loop[0] + 1, b = p.loop[1] + 1; f = a + ((f - to - 1) % (b - a + 1)); }
      else f = to;                                                    // the end state is held (cloned), never trimmed
    }
    if (p.reverse) f = to - (f - from);                                // backwards through the window; its first frame holds at the end
    return Math.max(1, Math.min(n, f));
  }

  /* ---------- geometry shared by the lane, the camera report and the gates (pure; node-testable) ---------- */
  /* stage px per clip px: a page drawn inside its chrome spans the 1920 recording, a bare page its band, a still its crop */
  const kOfClip = c => 1280 / (c.kind === 'page' ? (c.chrome ? 1920 : c.band[2]) : c.crop[2]);
  /* page scroll position (doc px) of a shot at film time t: every step eases like a browser, 1 - (1 - u)^3 */
  function scrollAt(sh, t) {
    let y = sh.y0 || 0;
    for (const k of (sh.scroll || [])) { const u = 1 - Math.pow(1 - clamp((t - k.t0) / k.dur, 0, 1), 3); y = lerp(y, k.y, u); }
    return y;
  }
  /* a clip-space rect (source px on stills and seqs; doc px on a page scrolled to y) -> stage px before the camera */
  function laneRect(c, r, y) {
    const k = kOfClip(c);
    if (c.kind !== 'page') return [(r[0] - c.crop[0]) * k, (r[1] - c.crop[1]) * k, r[2] * k, r[3] * k];
    const ox = c.chrome ? c.band[0] * k : 0, oy = c.chrome ? c.band[1] * k : 0;
    return [ox + r[0] * k, oy + (r[1] - (y || 0)) * k, r[2] * k, r[3] * k];
  }

  /* ---------- highlights: markup, timing and the guard (pure; node-testable) ---------- */
  const HLK = { markAlpha: 0.62, alphaMax: 0.65, drawMin: 0.4, drawMax: 1.2, drawPxs: 1000, fadeOut: 0.25, minShow: 0.2, guardPad: 0.03 };
  const drawn = h => h.kind === 'mark' || h.kind === 'line';            // the kinds that draw on, left to right
  const hlRects = h => h.rs || [h.r];
  const hlId = (h, i, n) => 'hl_' + h.id + (n > 1 ? '_' + i : '');
  const normGuards = g => (g || []).map(w => [+w[0], +w[1]]).sort((a, b) => a[0] - b[0]);
  /* the look of the two drawn kinds. FOOT.create puts it FIRST in <head>, so a rule in the scene template wins. */
  const HL_CSS = '.hl.mark,.hl.line{position:absolute;pointer-events:none}' +
    '.hl.mark{background:var(--hl-mark,#FFCD46);mix-blend-mode:multiply;border-radius:3px;' +
    'clip-path:inset(-2px calc((1 - var(--p,0)) * 100%) -2px -2px round 3px)}' +
    '.hl.line::after{content:"";position:absolute;left:0;bottom:-3px;height:3px;border-radius:2px;' +
    'background:var(--hl-line,#F2D894);width:calc(var(--p,0) * 100%)}';
  /* the elements of one clip's highlights; k = stage px per clip px, docMode = page (rects already in doc px) */
  function hlMarkup(list, c, k, docMode) {
    return (list || []).map(function (h) {
      const R = hlRects(h), cls = 'hl ' + h.kind + (h.tone ? ' tone-' + h.tone : '');
      return R.map(function (r, i) {
        const x = (docMode ? r[0] : r[0] - c.crop[0]) * k, y = (docMode ? r[1] : r[1] - c.crop[1]) * k;
        const st = 'left:' + x.toFixed(1) + 'px;top:' + y.toFixed(1) + 'px;' + (h.kind === 'tag' ? '' : 'width:' + (r[2] * k).toFixed(1) + 'px;height:' + (r[3] * k).toFixed(1) + 'px;');
        return '<div class="' + cls + '" id="' + hlId(h, i, R.length) + '" style="' + st + '">' + (h.kind === 'tag' ? h.label : '') + '</div>';
      }).join('');
    }).join('');
  }
  /* a drawn highlight's start (a = cue + dt) and the time that decides its shot (m): the start itself, or the spoken word
     when dt leads it (dt < 0), so a lead never moves a mark into the shot before the one its word is spoken in */
  const hlCue = function (h, T) { const w = T.wt(h.cue[0], h.cue[1], h.cue[2]), dt = h.dt || 0; return { a: w + dt, m: dt < 0 ? w : w + dt }; };
  /* when a box, row or tag starts to fade out: the moment its `until` word is spoken. 5.2.6 took the first time the word
     is spoken, whatever the entry said, and a film without a camera policy (film.json "product_camera", handed to the page
     as window.FILM_CFG) is still drawn that way. Under a policy the occurrence n of until: [phase, word, n] counts, as it
     always does for a mark or a line, and as check_cues.js checks it on such a film. */
  const hasPolicy = p => p !== undefined && p !== null;
  const filmPolicy = () => (root.FILM_CFG ? root.FILM_CFG.product_camera : undefined);
  const untilAt = (h, T, nth) => T.wt(h.until[0], h.until[1], nth ? h.until[2] : undefined);
  /* what is wrong with a highlight's rects, or '' (a tag needs [x, y]; every other kind [x, y, w, h] with a size) */
  function hlRectFault(h) {
    const R = hlRects(h), n = h.kind === 'tag' ? 2 : 4;
    const num = v => typeof v === 'number' && isFinite(v);
    if (!Array.isArray(R) || !R.length || R.some(r => !Array.isArray(r) || r.length < n || !r.slice(0, n).every(num))) return 'it has no rect: r: [x, y, w, h] (a tag: [x, y]) or rs: [[x, y, w, h], ...]';
    if (n === 4 && R.some(r => !(r[2] > 0 && r[3] > 0))) return 'a rect has no width or no height';
    return '';
  }
  /* why the lane cannot draw a highlight entry, or '' */
  const hlFault = h => (!h || typeof h !== 'object' ? 'it is not an object' : !Array.isArray(h.cue) ? 'it has no cue: [phase, word]' : hlRectFault(h));
  /* when a drawn highlight shows inside shot sh: {a, b} in film seconds, or null. It starts on its cue (+ dt) and not
     before its shot, ends with `until` (+ udt) or the shot, is cut back off every guard window, and is dropped when under
     minShow remains. */
  function hlWindow(h, T, sh, guards) {
    if (!Array.isArray(h.cue)) return null;                             // nothing to key it to: it never shows (the lint says so)
    const c = hlCue(h, T), t1 = sh && sh.t1 !== undefined ? sh.t1 : 1e9;
    if (sh && (c.m < sh.t0 - 1e-6 || c.m >= t1)) return null;           // the cue is spoken in another shot
    let a = sh ? Math.max(c.a, sh.t0) : c.a;
    let b = h.until ? Math.min(t1, T.wt(h.until[0], h.until[1], h.until[2]) + (h.udt || 0)) : t1;
    for (const g of (guards || [])) {
      if (a < g[1] + HLK.guardPad && b > g[0] - HLK.guardPad) { if (a < g[0]) b = Math.min(b, g[0] - HLK.guardPad); else a = Math.max(a, g[1] + HLK.guardPad); }
    }
    return b - a < HLK.minShow ? null : { a: a, b: b };
  }
  /* a drawn highlight at film time t: {op (element opacity), p (draw progress 0..1 per rect), win, draw (s)}.
     guards must be sorted (normGuards); k = stage px per clip px. The marker's alpha is capped at HLK.alphaMax here. */
  function hlState(h, t, T, sh, guards, k) {
    const w = hlWindow(h, T, sh, guards), R = hlRects(h);
    if (!w) return { op: 0, p: R.map(() => 0), win: null, draw: 0 };
    const tot = R.reduce((s, r) => s + r[2], 0);
    const dur = Math.min(h.draw || clamp(tot * k / HLK.drawPxs, HLK.drawMin, HLK.drawMax), Math.max(0.1, w.b - w.a - HLK.fadeOut));
    if (t < w.a || t >= w.b) return { op: 0, p: R.map(() => 0), win: w, draw: dur };
    const u = EIO(rmp(t, w.a, w.a + dur)) * tot; let acc = 0;
    const p = R.map(function (r) { const v = clamp((u - acc) / Math.max(1e-6, r[2]), 0, 1); acc += r[2]; return v; });
    const top = h.kind === 'mark' ? Math.min(HLK.alphaMax, h.alpha === undefined ? HLK.markAlpha : h.alpha) : 1;
    return { op: top * (1 - rmp(t, w.b - HLK.fadeOut, w.b)), p: p, win: w, draw: dur };
  }
  /* a highlight that ends before it starts: its `until` word (+ udt for a mark or a line; for a box, row or tag the
     occurrence the lane fades it on) comes before its start (cue + dt). Such a highlight never shows. A mark or a line is
     not drawn at all. A box, row or tag is not drawn either, except as a flash of under a quarter of its opacity when
     its `until` word comes less than 0.3 s before its start (the lane draws it as 5.2.6 did). A word that is not spoken
     in its phase is read at the start of the phase, which is how a mistyped `until` word gets here.
     -> null, or {u (when `until` ends it), why (the finding, in words)} */
  function hlReversed(h, T, nth, a0) {
    if (!Array.isArray(h.until)) return null;
    const n = drawn(h) || nth ? h.until[2] : undefined;
    const u = T.wt(h.until[0], h.until[1], n) + (drawn(h) ? (h.udt || 0) : 0);
    if (!(u < a0)) return null;
    const lost = typeof T.find === 'function' && T.find(h.until[0], h.until[1], n) < 0;
    return { u: u, why: 'it ends before it starts: its `until` word (' + h.until[0] + ', ' + h.until[1] + (n > 1 ? ', ' + n : '') + ') ends it at ' + u.toFixed(2) + ' s and its cue starts it at ' + a0.toFixed(2) + ' s'
      + (lost ? '; that word is not spoken ' + (n > 1 ? n + ' times ' : '') + 'in phase ' + h.until[0] + ', so the start of the phase is taken' : '') };
  }
  /* every highlight against every shot that shows its clip: when it is on screen, or why it is not.
     -> [{clip, id, kind, rects, shot (index, -1 = none), a, b, draw?, dropped?, invalid?, reversed?}]  (CAM.lint, the camera
     report, gates/highlight_gate.py). invalid: the entry itself is at fault: the lane cannot draw it (no cue, no rect, an
     id used twice), or it is reversed. reversed: it ends before it starts (hlReversed) and never shows; it is listed once,
     with the shot its cue falls in, a = its start and b = the earlier moment its `until` word ends it, and no window.
     policy: the film's camera policy (default window.FILM_CFG.product_camera); with one, a box, row or tag ends on the
     occurrence its `until` names, as the lane then draws it. */
  function hlSchedule(HL, T, SHOTS, guards, CL, policy) {
    const out = [], GW = normGuards(guards), nth = hasPolicy(policy !== undefined ? policy : filmPolicy());
    Object.keys(HL || {}).forEach(function (clip) {
      const ids = {};
      (Array.isArray(HL[clip]) ? HL[clip] : []).forEach(function (h) {
        if (!h || typeof h !== 'object') return;
        const R0 = hlRects(h), base = { clip: clip, id: h.id, kind: h.kind, rects: (Array.isArray(R0) ? R0 : []).filter(Array.isArray).map(r => r.slice(0, 4)) };
        const broken = why => out.push(Object.assign({ shot: -1, a: 0, b: 0, dropped: why, invalid: true }, base));
        if (ids[h.id]) { broken('its id is used twice on clip ' + clip + ' (the lane finds an element by its id)'); return; }
        ids[h.id] = 1;
        const fault = hlFault(h);
        if (fault) { broken(fault); return; }
        const cue = hlCue(h, T), a0 = cue.a; let seen = 0;
        const rev = hlReversed(h, T, nth, a0);
        if (rev) {                                                      // one row, whatever the shots: it shows in none of them
          let at = -1;
          SHOTS.forEach(function (sh, i) { if (at < 0 && sh.clip === clip && cue.m >= sh.t0 - 1e-6 && cue.m < (sh.t1 === undefined ? 1e9 : sh.t1)) at = i; });
          out.push(Object.assign({ shot: at, a: a0, b: rev.u, dropped: rev.why, invalid: true, reversed: true }, base));
          return;
        }
        SHOTS.forEach(function (sh, i) {
          if (sh.clip !== clip) return;
          const t1 = sh.t1 === undefined ? 1e9 : sh.t1;
          if (drawn(h)) {
            if (cue.m < sh.t0 - 1e-6 || cue.m >= t1) return;
            seen++;
            const w = hlWindow(h, T, sh, GW);
            if (!w) { out.push(Object.assign({ shot: i, a: a0, b: a0, dropped: 'under ' + HLK.minShow + ' s clear of a guard window or the end of its shot' }, base)); return; }
            out.push(Object.assign({ shot: i, a: w.a, b: w.b, draw: hlState(h, w.a, T, sh, GW, CL && CL[clip] ? kOfClip(CL[clip]) : 1280 / 1920).draw }, base));
          } else {                                                      // box / row / tag stay up from the cue until `until` or the clip changes
            const b = h.until ? Math.min(t1, untilAt(h, T, nth) + 0.3) : t1;
            if (a0 >= t1 || b <= sh.t0) return;
            seen++; out.push(Object.assign({ shot: i, a: Math.max(a0, sh.t0), b: b }, base));
          }
        });
        if (!seen) out.push(Object.assign({ shot: -1, a: a0, b: a0, dropped: 'its cue is spoken while no shot shows clip ' + clip }, base));
      });
    });
    return out;
  }

  /* ---------- page scroll from anchors ---------- */
  const SCROLL = { pxs: 800, dwell: 1.0, lead: 0.3, endBy: 0.5, minDur: 0.6, lift: 0.3, liftPx: 120 };
  /* the clip geometry a plan needs: the option, else window.CLIPS (a scene loads broll/clips.js before shots.js). A tool
     that reads shots.js through node (export_timeline.js, tools/timeline.py, gates/snapshot.py) does not load it, so there
     the project's own broll/clips.js is read once: the plan is then the one the film plays, whoever asks for it. */
  let nodeClips;
  function clipsFor(o) {
    if (o && o.CL) return o.CL;
    if (root.CLIPS) return root.CLIPS;
    if (nodeClips === undefined) {
      nodeClips = null;
      if (typeof module !== 'undefined' && module.exports && typeof require === 'function' && typeof __dirname === 'string') {
        try {
          const p = require('path').resolve(__dirname, '..', '..', 'broll', 'clips.js');     // <project>/scenes/lib -> <project>/broll
          if (require('fs').existsSync(p)) { if (typeof root.window === 'undefined') root.window = root; require(p); nodeClips = root.CLIPS || null; }
        } catch (e) { nodeClips = null; }                              // an unreadable clips.js: plan without it, as before
      }
    }
    return nodeClips || {};
  }
  /* doc px of a page that are in view at once: its band inside the chrome, or what a bare page shows on the 720 px stage */
  const viewHeight = c => (c && c.kind === 'page' && c.band ? (c.chrome ? c.band[3] : 720 / kOfClip(c)) : null);
  /* scrollPlan(sh, stops, o) -> {steps: [{t0, dur, y}], stops: [{t, y, label}], issues: [text]}
       sh     {t0, t1, clip, y0}
       stops  [{y: <doc px> | hl: '<highlight id>', cue: [phase, word, n] | at: <s>, dt, lead, lift}]
              where the page must be parked, and by when: a highlight id gives both (its first rect, lifted to `lift` of the
              band height, and its own cue); `cue` or `at` overrides the time, `y` gives the scroll position itself
       o      {T, HL, CL, pxs 800 (doc px per second, mean over a step), dwell 1.0 (s parked before the next step may start,
              the opening position included), lead 0.3 (s the page lands before its cue), endBy 0.5 (s the last step ends
              before the shot does), minDur 0.6}
     Each step lasts max(minDur, distance / pxs) and ends `lead` before its cue. A step that cannot keep the cap and the
     dwell keeps its arrival time, takes the time that is free, and is listed in `issues` (CAM.lint fails on them). */
  function scrollPlan(sh, stops, o) {
    o = o || {}; const T = o.T || root.TX, HLs = (o.HL || root.HL || {})[sh.clip] || [], c = clipsFor(o)[sh.clip];
    /* an option counts only when it is a number: `dwell: undefined` handed on from a caller must not switch the dwell off */
    const R = Object.assign({}, SCROLL); Object.keys(SCROLL).forEach(k => { if (typeof o[k] === 'number' && isFinite(o[k]) && (k !== 'pxs' || o[k] > 0)) R[k] = o[k]; });
    const issues = [], bandH = viewHeight(c);
    const maxY = c && bandH && c.h ? Math.max(0, c.h - bandH) : Infinity, r3 = x => +x.toFixed(3);
    const pts = (stops || []).map(function (s, i) {
      const h = s.hl !== undefined ? HLs.find(x => x.id === s.hl) : null, label = s.hl !== undefined ? "'" + s.hl + "'" : 'stop ' + (i + 1);
      if (s.hl !== undefined && !h) { issues.push(label + ': no highlight with that id on clip ' + sh.clip); return null; }
      if (h && s.y === undefined && hlRectFault(h)) { issues.push(label + ': ' + hlRectFault(h)); return null; }
      const lift = s.lift !== undefined ? s.lift : R.lift;
      const y = clamp(s.y !== undefined ? s.y : hlRects(h)[0][1] - (bandH ? lift * bandH : R.liftPx), 0, maxY);
      const cue = s.cue || (h && h.cue), dt = s.dt !== undefined ? s.dt : (h && !s.cue ? (h.dt || 0) : 0);
      if (s.at === undefined && !cue) { issues.push(label + ': needs a cue, an at time or a highlight id'); return null; }
      if (s.at === undefined && !(T && T.wt)) { issues.push(label + ': a cue needs the timeline (pass {T} or load timeline.js first)'); return null; }
      const t = (s.at !== undefined ? s.at : T.wt(cue[0], cue[1], cue[2]) + dt) - (s.lead !== undefined ? s.lead : R.lead);
      return { t: t, y: y, label: label };
    }).filter(Boolean).sort((a, b) => a.t - b.t);
    const steps = []; let y = sh.y0 || 0, parked = sh.t0;
    pts.forEach(function (p) {
      const d = Math.abs(p.y - y);
      if (d < 1) return;                                              // already there: the dwell continues
      let dur = Math.max(R.minDur, d / R.pxs); const free = p.t - (parked + R.dwell);
      if (free < dur - 1e-6) {
        issues.push(p.label + ': ' + Math.round(d) + ' px needs ' + dur.toFixed(2) + ' s at ' + R.pxs + ' px/s, but only ' + Math.max(0, free).toFixed(2) + ' s is free after the ' + R.dwell + ' s dwell (move the cue, split the line, or bring the anchors closer)');
        dur = Math.max(0.2, Math.min(dur, free));
      }
      if (sh.t1 !== undefined && p.t > sh.t1 - R.endBy + 1e-6) issues.push(p.label + ': the scroll ends ' + (sh.t1 - p.t).toFixed(2) + ' s before the shot does (at least ' + R.endBy + ' s)');
      steps.push({ t0: r3(p.t - dur), dur: r3(dur), y: Math.round(p.y) }); y = Math.round(p.y); parked = p.t;
    });
    return { steps: steps, stops: pts.map(p => ({ t: r3(p.t), y: Math.round(p.y), label: p.label })), issues: issues };
  }
  /* the shot itself with `scroll` written from the plan; the plan rides along as sh.scrollPlan for the lint. A page that
     continues beyond its band also gets a `fade` on that edge (below), unless the shot carries its own or says false. */
  function withScroll(sh, stops, o) {
    const p = scrollPlan(sh, stops, o), num = k => (o && typeof o[k] === 'number' && isFinite(o[k]) && (k !== 'pxs' || o[k] > 0) ? o[k] : SCROLL[k]); sh.scroll = p.steps;
    sh.scrollPlan = { stops: p.stops, issues: p.issues, pxs: num('pxs'), dwell: num('dwell') };
    if (sh.fade === undefined) { const a = autoFade(sh, o); if (a && a.issue) sh.scrollPlan.issues.push(a.issue); else if (a) sh.fade = a.fade; }
    return sh;
  }

  /* ---------- page fade: where the band of a page would slice a line, the line fades out instead (pure; node-testable) ---------- */
  const FADE = { px: 32, min: 0.05 };
  const fadePx = v => (typeof v === 'number' && isFinite(v) && v > 0 ? v : 0);
  /* the fade a page shot asks for: {top, bottom (stage px at camera scale 1), bg (the ground colour it fades from)} or null.
     sh.fade = {top, bottom, bg}; absent or false = none. bg is the shot's own, else the clip's, else white. */
  function fadeOf(sh, c) {
    const f = sh && sh.fade;
    if (!f || typeof f !== 'object' || !c || c.kind !== 'page') return null;
    const top = fadePx(f.top), bottom = fadePx(f.bottom);
    return top || bottom ? { top: top, bottom: bottom, bg: (typeof f.bg === 'string' && f.bg) || c.bg || '#fff' } : null;
  }
  /* how tall each fade is drawn with the page scrolled to y: never taller than the page continues beyond that edge. A page
     parked at its top has no top fade, the fade grows with the first pixels scrolled, and it is whole from its own height on. */
  function fadeAt(sh, c, y) {
    const f = fadeOf(sh, c);
    if (!f) return null;
    const k = kOfClip(c), vh = viewHeight(c), yy = Math.max(0, y || 0);
    return { top: Math.min(f.top, yy * k), bottom: c.h && vh ? Math.min(f.bottom, Math.max(0, c.h - (yy + vh)) * k) : f.bottom, bg: f.bg };
  }
  /* a colour with no alpha, so the gradient runs to clear without passing through another hue; a colour that is not a hex
     value falls back to `transparent` */
  function clearOf(col) {
    const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(col).trim());
    if (!m) return 'transparent';
    const h = m[1].length === 3 ? m[1].split('').map(ch => ch + ch).join('') : m[1];
    return 'rgba(' + parseInt(h.slice(0, 2), 16) + ',' + parseInt(h.slice(2, 4), 16) + ',' + parseInt(h.slice(4, 6), 16) + ',0)';
  }
  /* the fade withScroll gives a page shot: FADE.px on each edge the page continues beyond at one of the positions the shot
     parks it on. o.fade: false = none, a number = that many px on both edges. -> {fade} | {issue} | null */
  function autoFade(sh, o) {
    const want = o ? o.fade : undefined, c = clipsFor(o)[sh.clip];
    if (want === false || (c && c.kind !== 'page')) return null;
    const px = want === undefined || want === true ? FADE.px : want;
    if (!(typeof px === 'number' && isFinite(px) && px >= 0)) return { issue: 'fade: ' + JSON.stringify(want) + ' is not a number of stage px (false switches the page fade off)' };
    const vh = viewHeight(c), maxY = c && vh && c.h ? Math.max(0, c.h - vh) : Infinity;
    const ys = [sh.y0 || 0].concat((sh.scroll || []).map(k => k.y));
    const top = ys.some(y => y > 0.5) ? px : 0, bottom = ys.some(y => y < maxY - 0.5) ? px : 0;
    return top || bottom ? { fade: { top: top, bottom: bottom } } : null;
  }

  /* ---------- dissolve joins (pure; node-testable) ---------- */
  const JOIN_TOL = 0.05;                                                // a ledger cut and a shot start this close are one join
  /* joinPlan(dissolves, SHOTS) -> [{id, t0, t1, next, kind}] for the dissolve rows of the seam ledger (SEAM.dissolves())
     whose incoming side is footage. `next` is the shot that starts on the cut; the window ends where that shot starts and
     opens `dur` before it. kind 'join': footage on both sides, the lane draws `next` over the current shot. kind 'lead': a
     card leaves, and the scene draws `next` under it (lane.lead). A row with no shot on its cut is left out: lib/seams.js
     SEAM.validate() reports it. */
  function joinPlan(dissolves, SHOTS) {
    const out = [];
    (dissolves || []).forEach(function (d) {
      if (!d || d.to !== 'footage' || typeof d.cut !== 'number') return;
      const dur = typeof d.dur === 'number' && d.dur > 0 ? d.dur : (d.t1 - d.t0 > 0 ? d.t1 - d.t0 : 0.5);
      let next = null;
      (SHOTS || []).forEach(function (s) {
        if (s && typeof s.t0 === 'number' && Math.abs(s.t0 - d.cut) <= JOIN_TOL + 1e-9 && (!next || Math.abs(s.t0 - d.cut) < Math.abs(next.t0 - d.cut))) next = s;
      });
      if (next) out.push({ id: d.id, t0: next.t0 - dur, t1: next.t0, next: next, kind: d.from === 'footage' ? 'join' : 'lead' });
    });
    return out.sort((a, b) => a.t0 - b.t0);
  }
  /* the window of that kind t lies in: {id, next, p} with p the opacity of the incoming shot (0 as the window opens, 1 on
     the cut), or null. `cur` is the shot on screen: a window never joins a shot to itself. */
  function joinAt(plan, kind, t, cur) {
    for (const e of (plan || [])) if (e.kind === kind && t >= e.t0 && t < e.t1 && e.next !== cur) return { id: e.id, next: e.next, p: clamp((t - e.t0) / (e.t1 - e.t0), 0, 1) };
    return null;
  }
  /* the transform that shows the incoming layer at its own framing inside the wrapper that carries the outgoing shot's
     camera: a lane point x is drawn at s (x - c) + home, so the layer needs (sB / sA) (x - cB) + cA. Two shots on the same
     framing (every pair on a locked film) need none. */
  function relPose(a, b) {
    const r = b.s / a.s, tx = a.cx - r * b.cx, ty = a.cy - r * b.cy;
    return Math.abs(r - 1) < 1e-4 && Math.abs(tx) < 0.05 && Math.abs(ty) < 0.05 ? 'none' : 'translate(' + tx.toFixed(2) + 'px,' + ty.toFixed(2) + 'px) scale(' + r.toFixed(4) + ')';
  }
  /* the second layer: the ids of its elements and the markup the lane puts into its host. No highlight hosts: nothing is
     marked inside a dissolve. */
  const JOIN_IDS = { wrap: 'clipWrapIn', img: 'clipImgIn', reveal: 'revealHostIn', stillCurtain: 'stillCurtainIn', pageView: 'pageViewIn', pageDoc: 'pageDocIn',
    pageImg: 'pageImgIn', pageCurtain: 'pageCurtainIn', pageFadeTop: 'pageFadeTopIn', pageFadeBottom: 'pageFadeBottomIn' };
  const FADE_CSS = 'position:absolute;left:0;width:100%;height:0;pointer-events:none;display:none;';
  const JOIN_HTML = '<img id="clipImgIn" alt="" style="position:absolute;left:0;top:0;width:1280px;height:720px;display:block">' +
    '<div id="revealHostIn"></div><div id="stillCurtainIn" style="position:absolute;left:0;width:100%;display:none"></div>' +
    '<div id="pageViewIn" style="position:absolute;overflow:hidden;display:none"><div id="pageDocIn" style="position:absolute;left:0;top:0">' +
    '<img id="pageImgIn" alt="" style="position:absolute;left:0;top:0;display:block"><div id="pageCurtainIn" style="position:absolute;left:0;width:100%;display:none"></div></div>' +
    '<div id="pageFadeTopIn" style="' + FADE_CSS + 'top:0"></div><div id="pageFadeBottomIn" style="' + FADE_CSS + 'bottom:0"></div></div>';

  /* ---------- the lane ---------- */
  function create(o) {
    // o: {T (timeline: P, WORDS, wt), CL (clips), HL (highlights), base ('../broll/'), els: {wrap, img, reveal,
    //     stillHl, stillCurtain, pageView, pageDoc, pageImg, pageHl, pageCurtain},
    //     guards ([[t0, t1], ...] or a function returning them: windows in which no highlight shows)}
    // v5.3, all optional: els.pageFadeTop / els.pageFadeBottom (two empty elements inside pageView, after pageDoc) and
    //     els.join (one empty element, the last child of wrap, or a whole element set) are the scene's own elements for the
    //     page fade and for the second layer of a dissolve; without them the lane makes them the first time one is drawn.
    //     joins (the dissolve rows; default SEAM.dissolves()) and shots (default the list handed to shotAt, else window.SHOTS).
    //     policy (the film's camera policy; default window.FILM_CFG.product_camera): with one, a box, row or tag fades out on
    //     the occurrence its `until` names; without one on the first, as 5.2.6 drew it.
    const T = o.T, CL = o.CL, HL = o.HL || {}, base = o.base || '../broll/', E = o.els;
    const nthUntil = () => hasPolicy(o.policy !== undefined ? o.policy : filmPolicy());   // read at draw time: the scene data may load after the lane is made
    let pending = [], guardSrc = o.guards || null, guardWin = null, seamWin = null;
    /* a layer is one set of lane elements and what it shows: the lane's own, and the second one a dissolve fades in */
    const MAIN = { E: E, pre: '', clip: null, rkey: null, hl: true };
    let JOIN = null, joinSrc = o.joins === undefined ? null : o.joins, shotSrc = o.shots || null, plan = null;
    const id = s => document.getElementById(s);
    const op = (e, v) => { if (e) e.style.opacity = clamp(v, 0, 1).toFixed(3); };
    const kOf = n => kOfClip(CL[n]);
    function setSrc(img, src) { if (img.getAttribute('src') === src) return; img.setAttribute('src', src); pending.push(img.decode().catch(() => {})); }
    /* guard windows, resolved on first use (a scene builds its seam ledger after the lane) and kept sorted.
       box / row / tag are guarded only by windows the scene hands over (a film that hands none draws them as 5.2.6 did);
       mark / line fall back to the seam ledger itself (lib/seams.js SEAM.windows()), so they never ride through a seam. */
    const guardList = () => guardWin || (guardWin = normGuards(typeof guardSrc === 'function' ? guardSrc() : guardSrc));
    const drawnGuards = () => (guardSrc ? guardList() : (seamWin || (seamWin = normGuards(root.SEAM && root.SEAM.windows ? root.SEAM.windows().map(w => [w.t0, w.t1]) : []))));
    const guardFactor = t => { for (const g of guardList()) if (t > g[0] - HLK.guardPad && t < g[1] + HLK.guardPad) return 0; return 1; };
    function setGuards(g) { guardSrc = g || null; guardWin = null; seamWin = null; }
    if (typeof document !== 'undefined' && document.head && !document.getElementById('footHlCss') && Object.keys(HL).some(n => (HL[n] || []).some(drawn))) {
      const st = document.createElement('style'); st.id = 'footHlCss'; st.textContent = HL_CSS;
      document.head.insertBefore(st, document.head.firstChild);
    }

    const hlHTML = (name, docMode) => hlMarkup(HL[name], CL[name], kOf(name), docMode);
    function useClip(L, name) {
      if (L.clip === name) return;
      const E = L.E, c = CL[name], k = kOf(name);
      if (L.hl) { E.stillHl.innerHTML = ''; E.pageHl.innerHTML = ''; }
      E.wrap.style.background = c.bg || '#fff';
      if (c.kind === 'page') {
        E.img.style.display = c.chrome ? 'block' : 'none';
        const pv = E.pageView.style; pv.display = 'block';
        if (c.chrome) { const b = c.band; pv.left = (b[0] * k) + 'px'; pv.top = (b[1] * k) + 'px'; pv.width = (b[2] * k) + 'px'; pv.height = (b[3] * k) + 'px'; pv.background = c.bg || '#fff'; }
        else { pv.left = '0px'; pv.top = '0px'; pv.width = '1280px'; pv.height = '720px'; pv.background = 'transparent'; }
        E.pageDoc.style.width = (c.w * k) + 'px'; E.pageImg.style.width = (c.w * k) + 'px';
        E.pageDoc.style.height = (c.h * k) + 'px'; E.pageImg.style.height = (c.h * k) + 'px';
        setSrc(E.pageImg, base + name + '/page.jpg');
        if (L.hl) E.pageHl.innerHTML = hlHTML(name, true);
      } else {
        E.pageView.style.display = 'none'; E.img.style.display = 'block';
        if (L.hl) E.stillHl.innerHTML = hlHTML(name, false);
      }
      L.clip = name;
    }
    function seqFrame(sh, t) { return seqFrameIndex(sh, CL[sh.clip], t); }
    const scrollY = scrollAt;
    function curtain(el, sh, t, k) {
      const s = sh.stream;
      if (!s) { el.style.display = 'none'; return; }
      const u = EZ(rmp(t, s.t0, s.t0 + s.dur)), line = lerp(s.from, s.to, u), gone = rmp(t, s.t0 + s.dur, s.t0 + s.dur + 0.25);
      if (gone >= 1) { el.style.display = 'none'; return; }
      el.style.display = 'block';
      el.style.background = 'linear-gradient(to bottom,rgba(255,255,255,0) 0,' + (s.bg || '#fff') + ' 26px,' + (s.bg || '#fff') + ' 100%)';
      el.style.top = (line * k - 26).toFixed(1) + 'px'; el.style.height = '2600px'; el.style.opacity = (1 - gone).toFixed(3);
    }
    /* the plates and the caret of a typed reveal; the second layer's carry the suffix `In`, so the two never share an id */
    function drawReveal(LY, sh, t) {
      const E = LY.E, r = sh && sh.reveal;
      if (!r) { if (LY.rkey) { E.reveal.innerHTML = ''; LY.rkey = null; } return; }
      const c = CL[sh.clip], k = kOf(sh.clip), ox = c.crop[0], oy = c.crop[1], key = sh.clip + '@' + sh.t0;
      if (LY.rkey !== key) {
        E.reveal.innerHTML = r.lines.map((L, i) => '<div class="rv-plate" id="rvp' + LY.pre + i + '" style="background:' + (r.bg || '#fff') + '"></div>').join('') + '<div class="rv-caret" id="rvc' + LY.pre + '"></div>';
        LY.rkey = key;
      }
      const done = REVEAL.end(r, T), first = REVEAL.first(r, T);
      let left = REVEAL.progress(r, T, t), cur = -1, cx = 0, cyTop = 0, cyH = 0;
      r.lines.forEach(function (L, i) {
        const w = L[2] - L[0], e = id('rvp' + LY.pre + i); let x0 = L[0];
        if (left >= w) { left -= w; e.style.display = 'none'; return; }
        if (cur < 0) { cur = i; x0 = L[0] + left; cx = x0; cyTop = L[1]; cyH = L[3] - L[1]; left = 0; }
        e.style.display = 'block';
        e.style.left = ((x0 - ox) * k).toFixed(1) + 'px'; e.style.top = ((L[1] - oy) * k).toFixed(1) + 'px';
        e.style.width = ((L[2] - x0 + 2) * k).toFixed(1) + 'px'; e.style.height = ((L[3] - L[1]) * k).toFixed(1) + 'px';
      });
      const caret = id('rvc' + LY.pre);
      if (t >= done || cur < 0) { caret.style.display = 'none'; return; }
      caret.style.display = (t < first ? (Math.floor((t - sh.t0) * 2) % 2 === 0) : true) ? 'block' : 'none';
      caret.style.left = ((cx - ox) * k).toFixed(1) + 'px'; caret.style.top = ((cyTop + 3 - oy) * k).toFixed(1) + 'px';
      caret.style.height = ((cyH - 5) * k).toFixed(1) + 'px'; caret.style.background = r.caret || '#1C1815';
    }
    function drawHighlights(t, name, sh) {
      (HL[name] || []).forEach(function (h) {
        if (drawn(h)) {                                                // mark / line: progress and opacity from the shot's own window
          const R = hlRects(h), st = hlState(h, t, T, sh, drawnGuards(), kOf(name));
          R.forEach(function (r, i) { const e = id(hlId(h, i, R.length)); if (!e) return; e.style.setProperty('--p', st.p[i].toFixed(4)); op(e, st.op); });
          return;
        }
        const R = hlRects(h), a = T.wt(h.cue[0], h.cue[1], h.cue[2]) + (h.dt || 0);
        const ut = h.until ? untilAt(h, T, nthUntil()) : 0, out = h.until ? 1 - rmp(t, ut, ut + 0.3) : 1;
        const v = rmp(t, a, a + 0.32) * out * guardFactor(t);
        R.forEach(function (r, i) { const e = id(hlId(h, i, R.length)); if (e) op(e, v); });
      });
    }
    function camFor(sh, t) {
      let s = sh.s0 || 1, cx = (sh.c0 || [640, 360])[0], cy = (sh.c0 || [640, 360])[1];
      for (const m of (sh.moves || [])) { const u = (m.ease === 'io' ? EIO : EZ)(rmp(t, m.t0, m.t0 + m.dur)); s = lerp(s, m.s, u); cx = lerp(cx, m.c[0], u); cy = lerp(cy, m.c[1], u); }
      if (sh.drift) s += (t - sh.t0) * sh.drift;
      return { s: s, cx: cx, cy: cy };
    }

    /* the page fade of one layer: two strips inside the band, above the page, from the ground colour at the edge to clear.
       A pure function of the shot and its scroll position; the strips are the scene's own or made the first time one shows. */
    function fadeStrip(LY, side) {
      const E = LY.E, key = 'pageFade' + side;
      if (E[key]) return E[key];                                       // the scene's own strip, or the one made before
      /* none yet, or the scene handed over an element it does not have (null): make one, so a fade the shot carries is drawn */
      if (typeof document === 'undefined' || !document.createElement || !E.pageView || !E.pageView.appendChild) return null;
      const el = document.createElement('div'); el.id = key + LY.pre; E.pageView.appendChild(el);
      return (E[key] = el);
    }
    function drawFade(LY, sh, c, y) {
      const f = fadeAt(sh, c, y);
      [['Top', 'to bottom', f ? f.top : 0], ['Bottom', 'to top', f ? f.bottom : 0]].forEach(function (s) {
        const on = s[2] > FADE.min, el = on ? fadeStrip(LY, s[0]) : LY.E['pageFade' + s[0]];
        if (!el) return;
        if (!on) { el.style.display = 'none'; return; }
        const st = el.style;
        st.position = 'absolute'; st.left = '0px'; st.width = '100%'; st.pointerEvents = 'none';
        if (s[0] === 'Top') st.top = '0px'; else st.bottom = '0px';
        st.display = 'block'; st.height = s[2].toFixed(1) + 'px';
        st.background = 'linear-gradient(' + s[1] + ',' + f.bg + ',' + clearOf(f.bg) + ')';
      });
    }
    /* everything one layer shows of a shot at film time t, but its highlights */
    function drawShot(LY, sh, t) {
      const E = LY.E;
      useClip(LY, sh.clip);
      const c = CL[sh.clip], k = kOf(sh.clip);
      if (c.kind === 'seq') setSrc(E.img, base + sh.clip + '/f_' + String(seqFrame(sh, t)).padStart(3, '0') + '.jpg');
      else if (c.kind === 'still') setSrc(E.img, base + sh.clip + '/f_001.jpg');
      if (c.kind === 'page') {
        const y = scrollY(sh, t);
        if (c.chrome) { let i = 0; c.offsets.forEach((o2, j) => { if (o2 <= y + 40) i = j; }); setSrc(E.img, base + sh.clip + '/chrome_' + i + '.jpg'); }
        E.pageDoc.style.transform = 'translateY(' + (-y * k).toFixed(2) + 'px)';
        curtain(E.pageCurtain, sh, t, k); E.stillCurtain.style.display = 'none';
        drawFade(LY, sh, c, y);
      } else { curtain(E.stillCurtain, sh, t, k); E.pageCurtain.style.display = 'none'; }
      drawReveal(LY, sh, t);
    }

    /* ---- the second layer: the incoming shot of a dissolve between two footage shots ---- */
    const joinSource = () => (joinSrc !== null ? (typeof joinSrc === 'function' ? joinSrc() : joinSrc) : (root.SEAM && root.SEAM.dissolves ? root.SEAM.dissolves() : []));
    /* resolved on first use (a scene builds its seam ledger after the lane) and again after reset() */
    const joins = () => plan || (plan = joinPlan(joinSource(), shotSrc || root.SHOTS || []));
    function setJoins(list, shots) { joinSrc = list === undefined ? null : list; if (shots) shotSrc = shots; plan = null; }
    function fillJoin(host) {
      const st = host.style;
      st.position = 'absolute'; st.left = '0px'; st.top = '0px'; st.width = '1280px'; st.height = '720px'; st.overflow = 'hidden';
      st.transformOrigin = '0 0'; st.display = 'none'; st.opacity = '0.000';
      host.innerHTML = JOIN_HTML;
      const set = { wrap: host };
      Object.keys(JOIN_IDS).forEach(function (k) { if (k !== 'wrap') set[k] = host.querySelector ? host.querySelector('#' + JOIN_IDS[k]) : id(JOIN_IDS[k]); });
      return set;
    }
    function joinLayer() {
      if (JOIN) return JOIN;
      let set = E.join || null;
      if (set && !set.wrap) set = fillJoin(set);                       // one empty host element of the scene
      if (!set && typeof document !== 'undefined' && document.createElement && E.wrap && E.wrap.appendChild) {
        const host = document.createElement('div'); host.id = JOIN_IDS.wrap; E.wrap.appendChild(host); set = fillJoin(host);
      }
      return set ? (JOIN = { E: set, pre: 'In', clip: null, rkey: null, hl: false }) : null;
    }
    /* the framing a shot is shown at: lib/camera.js when it is loaded (the pose a v5 scene applies), else the lane's own
       camera; clamped to the stage the way a scene clamps it */
    function poseOf(sh, t) {
      const q = root.CAM && root.CAM.resolve ? root.CAM.resolve(sh, t) : camFor(sh, t), s = q.s || 1;
      return s < 1.0005 ? { s: s, cx: 640, cy: 360 } : { s: s, cx: clamp(q.cx, 640 / s, 1280 - 640 / s), cy: clamp(q.cy, 360 / s, 720 - 360 / s) };
    }
    function hideJoin() { if (JOIN) { JOIN.E.wrap.style.display = 'none'; op(JOIN.E.wrap, 0); } }
    function drawJoin(sh, t) {
      const j = joinAt(joins(), 'join', t, sh);
      if (!j) { hideJoin(); return; }
      const LY = joinLayer();
      if (!LY) throw new Error('footage.js: the dissolve "' + j.id + '" joins two footage shots, and the lane has no second layer for the incoming one (pass els.join: an empty <div id="clipWrapIn"> as the last child of #clipWrap)');
      LY.E.wrap.style.display = 'block';
      drawShot(LY, j.next, t);
      LY.E.wrap.style.transform = relPose(poseOf(sh, t), poseOf(j.next, t));
      op(LY.E.wrap, j.p);
    }

    /* draw one shot at film time t → camera state {s,cx,cy}; returns decode promises in .pending */
    function draw(sh, t) {
      pending = [];
      useClip(MAIN, sh.clip); op(E.wrap, 1);
      drawShot(MAIN, sh, t);
      drawHighlights(t, sh.clip, sh);
      drawJoin(sh, t);
      const cam = camFor(sh, t); cam.pending = pending; return cam;
    }
    function hide() { op(E.wrap, 0); drawReveal(MAIN, null, 0); hideJoin(); }
    function reset() { MAIN.clip = null; MAIN.rkey = null; E.reveal.innerHTML = ''; if (JOIN) { JOIN.clip = null; JOIN.rkey = null; JOIN.E.reveal.innerHTML = ''; } plan = null; }
    function shotAt(SH, t) { if (SH !== shotSrc && Array.isArray(SH)) { shotSrc = SH; plan = null; } let cur = null; for (const s of SH) { if (t >= s.t0 && t < (s.t1 === undefined ? 1e9 : s.t1)) cur = s; else if (t < s.t0) break; } return cur; }
    /* lead(SHOTS, t): the footage shot a card is dissolving into at t, or null. The scene draws it under the card
       (lane.draw(shot, t)): its first frame stands until the shot's own time starts. */
    function lead(SH, t) { if (SH !== shotSrc && Array.isArray(SH)) { shotSrc = SH; plan = null; } const j = joinAt(joins(), 'lead', t, null); return j ? j.next : null; }

    /* imageFor(shot|clipName, t): a decoded <img> of the real pixels a GL transition needs on one side of a cut
       (lib/shaders.js GL.cutTransition from/to thunks). The image is created once per src and kept off-DOM;
       its decode Promise joins `pending` so the renderer waits for it. Call preload() for both sides at least
       one frame before the window opens. still → f_001; seq → the frame the shot shows at t; page → the chrome
       frame nearest the scroll position (the scrolled document itself is composed in the DOM, so a page clip
       should be transitioned through a canvas snapshot the scene draws, not through imageFor). */
    const imgCache = {};
    function srcFor(sh, t) {
      const name = typeof sh === 'string' ? sh : sh.clip, c = CL[name];
      if (c.kind === 'seq' && typeof sh !== 'string') return base + name + '/f_' + String(seqFrame(sh, t)).padStart(3, '0') + '.jpg';
      if (c.kind === 'seq') return base + name + '/f_001.jpg';
      if (c.kind === 'page') { if (!c.chrome) return base + name + '/page.jpg'; const y = typeof sh === 'string' ? 0 : scrollY(sh, t); let i = 0; (c.offsets || [0]).forEach((o2, j) => { if (o2 <= y + 40) i = j; }); return base + name + '/chrome_' + i + '.jpg'; }
      return base + name + '/f_001.jpg';
    }
    function imageFor(sh, t) {
      const src = srcFor(sh, t || 0);
      let im = imgCache[src];
      if (!im) { im = new Image(); im.decoding = 'sync'; im.src = src; im.__decode = im.decode().catch(() => {}); imgCache[src] = im; }
      pending.push(im.__decode);
      return im;
    }
    function preload(sh, t) { return imageFor(sh, t).__decode; }
    return { draw, hide, reset, shotAt, scrollY, imageFor, preload, srcFor, setGuards, lead, setJoins };
  }

  /* ---------- selftest (node): a film with none of the v5.3 keys draws exactly what 5.2.6 drew; the new kinds, the guard
     and the scroll plan behave as documented ---------- */
  /* every DOM write of the lane over a fictional legacy edit (page with chrome, bare page, still with a typed reveal, seq,
     still with a curtain; box / row / tag highlights), 796 frames, hashed. LEGACY_SHA was taken from the 5.2.6 file. */
  const LEGACY_SHA = '28ef667ec88369ac111f705897f5821726bda5cf8b5deab14d000f9f39a96ea4';
  function legacySweep(FOOT) {
    const crypto = require('crypto'), reg = {}, order = [];
    const mkEl = function (name) {
      const el = { name: name, style: {}, attrs: {}, html: '' };
      Object.defineProperty(el.style, 'setProperty', { enumerable: false, value: function (k, v) { el.style[k] = v; } });
      el.getAttribute = k => (k in el.attrs ? el.attrs[k] : null);
      el.setAttribute = (k, v) => { el.attrs[k] = String(v); };
      el.decode = () => Promise.resolve();
      Object.defineProperty(el, 'innerHTML', { get: () => el.html, set: function (v) { el.html = String(v); el.html.replace(/id="([^"]+)"/g, function (m, id) { reg[id] = mkEl('#' + id); return m; }); } });
      order.push(el); return el;
    };
    const had = Object.prototype.hasOwnProperty.call(global, 'document'), prev = global.document;
    global.document = { getElementById: id => reg[id] || null, head: null };
    const PH = { nb: [4.0, 9.6], ask: [14.0, 5.6], answer: [20.0, 9.5] };
    const WORDS = { nb: [{ w: 'The', t: 0.2 }, { w: 'notebook', t: 0.5 }, { w: 'filters', t: 2.3 }, { w: 'counts', t: 5.2 }, { w: 'region', t: 7.2 }, { w: 'Three', t: 8.0 }],
      ask: [{ w: 'Ask', t: 0.1 }, { w: 'question', t: 1.4 }], answer: [{ w: 'The', t: 0.2 }, { w: 'answer', t: 0.6 }, { w: 'back', t: 3.1 }, { w: 'governed', t: 5.0 }] };
    const norm = s => String(s).toLowerCase().replace(/[^a-z0-9]/g, ''), P = {};
    Object.keys(PH).forEach(k => { P[k] = PH[k][0]; P[k + '_end'] = PH[k][0] + PH[k][1]; });
    const T = { P: P, WORDS: WORDS, wt: function (ph, w, n) { let k = 0; for (const x of (WORDS[ph] || [])) if (norm(x.w) === norm(w) && ++k === (n || 1)) return P[ph] + x.t; return P[ph]; } };
    const CL = { nb: { kind: 'page', frames: 1, fps: 30, w: 1400, h: 2420, band: [480, 150, 1400, 900], offsets: [0, 760, 1520], bg: '#fff', chrome: 3 },
      doc: { kind: 'page', frames: 1, fps: 30, w: 1200, h: 2000, band: [360, 100, 1200, 900], offsets: [0, 700] },
      q: { kind: 'still', frames: 1, fps: 30, w: 1600, h: 900, crop: [160, 90, 1600, 900] },
      send: { kind: 'seq', frames: 52, fps: 30, dur: 1.733, w: 1920, h: 1080, crop: [0, 0, 1920, 1080], t0: 15.05 },
      answer: { kind: 'still', frames: 1, fps: 30, w: 1920, h: 1080, crop: [0, 0, 1920, 1080], bg: '#f4f4f4' } };
    const HL = { nb: [{ id: 'late', kind: 'box', r: [16, 1612, 520, 30], cue: ['nb', 'Three'], dt: 0 },
                      { id: 'flt', kind: 'row', r: [16, 912, 900, 28], cue: ['nb', 'filters'], dt: 0.1, until: ['nb', 'counts'] },
                      { id: 'tg', kind: 'tag', r: [560, 1612], label: 'regions over target', cue: ['nb', 'Three'], dt: 0.2 }],
      q: [{ id: 'cmp', kind: 'box', r: [500, 960, 1360, 80], cue: ['ask', 'question'] }],
      answer: [{ id: 'fig', kind: 'box', r: [548, 460, 36, 47], cue: ['answer', 'back'], until: ['answer', 'governed'] }] };
    const SH = FOOT.fullscreen([
      { t0: 4.0, t1: 13.0, clip: 'nb', seam: true, y0: 0, s0: 0.875, c0: [640, 360], establish: { hold: 0.9, dur: 1.2 },
        scroll: [{ t0: T.wt('nb', 'filters') - 0.3, dur: 1.1, y: 760 }, { t0: T.wt('nb', 'counts') - 0.3, dur: 1.1, y: 1380 }],
        moves: [{ t0: T.wt('nb', 'region') - 0.2, dur: 1.0, s: 1.15, c: [600, 330], ease: 'io' }] },
      { t0: 13.0, t1: 14.0, clip: 'doc', y0: 100, scroll: [{ t0: 13.2, dur: 0.6, y: 640 }], stream: { t0: 13.1, dur: 0.7, from: 200, to: 900, bg: '#fafafa' }, drift: 0.01 },
      { t0: 14.0, t1: 20.0, clip: 'q', s0: 1.0, c0: [640, 360], reveal: { lines: [[522, 982, 991, 1012], [522, 1016, 760, 1046]], sync: 'ask', tailPxs: 260, bg: '#ffffff', ends: [640, 900] },
        moves: [{ t0: 14.5, dur: 1.0, s: 1.15, c: [720, 400], ease: 'out' }] },
      { t0: 20.0, t1: 22.2, clip: 'send', play: { at: 20.45, rate: 1.5, loop: [40, 51] }, s0: 1.15, c0: [720, 400], seam: true,
        moves: [{ t0: 20.5, dur: 0.8, s: 1.0, c: [640, 360], ease: 'io', abs: true }] },
      { t0: 22.2, t1: 29.5, clip: 'answer', s0: 1.0, c0: [640, 360], seam: true, stream: { t0: 22.4, dur: 1.2, from: 380, to: 620 } }
    ], { nb: [480, 150, 1400], doc: [360, 100, 1200], q: [160, 90, 1600], send: [0, 0, 1920], answer: [0, 0, 1920] });
    const E = {}; ['wrap', 'img', 'reveal', 'stillHl', 'stillCurtain', 'pageView', 'pageDoc', 'pageImg', 'pageHl', 'pageCurtain'].forEach(n => { E[n] = mkEl(n); });
    const lane = FOOT.create({ T: T, CL: CL, HL: HL, base: '../broll/', els: E });
    const h = crypto.createHash('sha256');
    const snap = function () {
      const ids = Object.keys(reg).sort();
      return JSON.stringify(order.filter(e => e.name[0] !== '#').concat(ids.map(i => reg[i])).map(e =>
        [e.name, Object.keys(e.style).sort().map(k => k + '=' + e.style[k]), Object.keys(e.attrs).sort().map(k => k + '=' + e.attrs[k]), e.html]));
    };
    h.update(JSON.stringify(SH));
    let frames = 0;
    for (let i = Math.round(3.5 * 30); i <= Math.round(30.0 * 30); i++) {
      const t = i / 30, sh = lane.shotAt(SH, t);
      let cam = null;
      if (sh) { cam = lane.draw(sh, t); cam = [cam.s, cam.cx, cam.cy, cam.pending.length, lane.scrollY(sh, t), lane.srcFor(sh, t)]; } else lane.hide();
      if (i === 500) lane.reset();
      h.update(t.toFixed(4) + '|' + JSON.stringify(cam) + '|' + snap()); frames++;
    }
    h.update(JSON.stringify([1, 20, 21.0, 21.9, 22.19].map(t => FOOT.seqFrameIndex(SH[3], CL.send, t))));
    h.update(JSON.stringify([FOOT.REVEAL.first(SH[2].reveal, T), FOOT.REVEAL.end(SH[2].reveal, T), FOOT.REVEAL.total(SH[2].reveal), FOOT.REVEAL.progress(SH[2].reveal, T, 15.2)]));
    if (had) global.document = prev; else delete global.document;
    return { sha: h.digest('hex'), frames: frames };
  }
  function selftest() {
    const fails = []; let n = 0;
    const ok = (c, m) => { n++; if (!c) fails.push(m); }, near = (a, b, e) => Math.abs(a - b) <= (e || 1e-9);
    const FOOT = root.FOOT;
    /* 1. backward compatibility: the legacy edit draws what 5.2.6 drew, write for write */
    const sw = legacySweep(FOOT);
    ok(sw.sha === LEGACY_SHA, 'legacy lane sweep differs from 5.2.6: ' + sw.sha);
    const hadSeam = Object.prototype.hasOwnProperty.call(root, 'SEAM'), prevSeam = root.SEAM;
    root.SEAM = { windows: () => [{ t0: 6.0, t1: 12.5 }, { t0: 15.0, t1: 16.0 }, { t0: 23.0, t1: 24.0 }] };       // a film with a seam ledger loaded
    ok(legacySweep(FOOT).sha === LEGACY_SHA, 'legacy lane sweep differs from 5.2.6 when a seam ledger is loaded');
    if (hadSeam) root.SEAM = prevSeam; else delete root.SEAM;
    const hadCfg = Object.prototype.hasOwnProperty.call(root, 'FILM_CFG'), prevCfg = root.FILM_CFG, setCfg = v => { if (v === undefined) delete root.FILM_CFG; else root.FILM_CFG = v; };
    setCfg({ product_camera: 'locked' });
    ok(legacySweep(FOOT).sha === LEGACY_SHA, 'legacy lane sweep differs from 5.2.6 on a film with a camera policy (an `until` that names no occurrence still ends on the first one)');
    setCfg(undefined);
    const box = { id: 'late', kind: 'box', r: [16, 1612, 520, 30], cue: ['nb', 'Three'] }, tag = { id: 't1', kind: 'tag', r: [300, 250], label: 'Label', cue: ['nb', 'Three'] };
    const page = { kind: 'page', w: 1400, h: 2420, band: [480, 150, 1400, 900], offsets: [0, 760, 1520], chrome: 3 }, bare = { kind: 'page', w: 1200, h: 2000, band: [360, 100, 1200, 900] }, still = { kind: 'still', crop: [100, 50, 1600, 900] };
    ok(hlMarkup([box], page, kOfClip(page), true) === '<div class="hl box" id="hl_late" style="left:10.7px;top:1074.7px;width:346.7px;height:20.0px;"></div>', 'box markup changed: ' + hlMarkup([box], page, kOfClip(page), true));
    ok(hlMarkup([tag], still, kOfClip(still), false) === '<div class="hl tag" id="hl_t1" style="left:160.0px;top:160.0px;">Label</div>', 'tag markup changed: ' + hlMarkup([tag], still, kOfClip(still), false));
    /* 2. the drawn kinds: markup, window, guard, progress, alpha */
    const T = { wt: (ph, w) => ({ a: 10, b: 12, c: 14.9, d: 30 }[w]) };
    const sh = { t0: 9, t1: 15, clip: 'nb' }, mk = { id: 'm', kind: 'mark', r: [100, 200, 600, 24], cue: ['p', 'a'] };
    const two = { id: 'q', kind: 'mark', rs: [[100, 200, 600, 24], [100, 228, 300, 24]], cue: ['p', 'a'], until: ['p', 'b'], tone: 'accent' };
    ok(hlMarkup([two], page, 1, true) === '<div class="hl mark tone-accent" id="hl_q_0" style="left:100.0px;top:200.0px;width:600.0px;height:24.0px;"></div><div class="hl mark tone-accent" id="hl_q_1" style="left:100.0px;top:228.0px;width:300.0px;height:24.0px;"></div>', 'mark markup (one element per text line): ' + hlMarkup([two], page, 1, true));
    let w = hlWindow(mk, T, sh, []);
    ok(w && w.a === 10 && w.b === 15, 'a mark runs from its cue to the end of its shot');
    ok(hlWindow(two, T, sh, []).b === 12, '`until` ends a mark');
    ok(hlWindow(mk, T, { t0: 11, t1: 15, clip: 'nb' }, []) === null && hlWindow(mk, T, { t0: 2, t1: 9.5, clip: 'nb' }, []) === null, 'a mark is not carried into a shot its cue is not spoken in');
    w = hlWindow(mk, T, sh, [[13.0, 13.3]]);
    ok(w && w.a === 10 && near(w.b, 12.97), 'a mark ends before a guard window that opens during it');
    w = hlWindow(mk, T, sh, [[9.8, 10.2]]);
    ok(w && near(w.a, 10.23) && w.b === 15, 'a mark whose cue falls inside a guard window starts after it');
    const lead = { id: 'ld', kind: 'mark', r: [100, 200, 600, 24], cue: ['p', 'a'], dt: -0.15 }, onWord = { t0: 10, t1: 15, clip: 'nb' }, before = { t0: 5, t1: 10, clip: 'nb' };
    w = hlWindow(lead, T, onWord, []);
    ok(w && w.a === 10 && w.b === 15 && hlWindow(lead, T, before, []) === null, 'a lead (dt < 0) on the first word of a shot starts with the shot, and is not moved into the shot before');
    ok(near(hlWindow(lead, T, sh, []).a, 9.85) && hlWindow(Object.assign({}, lead, { dt: 5.2 }), T, sh, []) === null, 'inside a shot a lead starts before its word; a delay past the end of the shot is not carried on');
    ok(hlWindow({ id: 'x', kind: 'mark', r: [0, 0, 100, 20], cue: ['p', 'c'] }, T, sh, []) === null, 'a mark with under 0.2 s before its shot ends is dropped');
    ok(hlWindow(mk, T, sh, [[10.1, 14.95]]) === null, 'a mark left with under 0.2 s by a guard window is dropped');
    const k = 1280 / 1920, st0 = hlState(mk, 10.0, T, sh, [], k), stm = hlState(mk, 10.2, T, sh, [], k), st1 = hlState(mk, 10.5, T, sh, [], k);
    ok(near(st0.draw, 0.4) && st0.p[0] === 0 && stm.p[0] > 0.3 && stm.p[0] < 0.7 && st1.p[0] === 1, 'a 400 stage px mark draws on in 0.4 s: ' + [st0.draw, st0.p[0], stm.p[0], st1.p[0]]);
    ok(near(hlState({ id: 'w', kind: 'mark', r: [0, 0, 1800, 24], cue: ['p', 'a'] }, 10, T, sh, [], k).draw, 1.2) && near(hlState({ id: 'n', kind: 'mark', r: [0, 0, 90, 24], cue: ['p', 'a'] }, 10, T, sh, [], k).draw, 0.4), 'draw time is clamped to 0.4-1.2 s');
    const s2 = [10.05, 10.2, 10.35, 10.6].map(t => hlState(two, t, T, sh, [], k).p);
    ok(s2[0][1] === 0 && s2[1][0] < 1 && s2[1][1] === 0 && s2[3][0] === 1 && s2[3][1] === 1 && s2.every((p, i) => !i || (p[0] >= s2[i - 1][0] && p[1] >= s2[i - 1][1])), 'the second text line starts when the first is drawn: ' + JSON.stringify(s2));
    ok(near(stm.op, 0.62) && hlState(Object.assign({ alpha: 0.9 }, mk), 10.2, T, sh, [], k).op === 0.65 && hlState(Object.assign({}, mk, { kind: 'line' }), 10.2, T, sh, [], k).op === 1, 'marker alpha is 0.62 and never above 0.65; a line is opaque');
    ok(HLK.markAlpha <= HLK.alphaMax && HLK.alphaMax <= 0.65 && /mix-blend-mode:multiply/.test(HL_CSS), 'the marker rule multiplies and its alpha cap is 0.65');
    ok(hlState(mk, 9.99, T, sh, [], k).op === 0 && near(hlState(mk, 14.875, T, sh, [], k).op, 0.31) && hlState(mk, 15, T, sh, [], k).op === 0, 'a mark is hidden before its cue, fades over its last 0.25 s and is gone at the cut');
    /* 3. the lane itself, on a fake DOM: progress and opacity are written, nothing shows inside a guard window */
    const reg = {}, mkEl = function () { const el = { style: {}, attrs: {}, html: '' };
      el.style.setProperty = (kk, v) => { el.style[kk] = v; }; el.getAttribute = kk => (kk in el.attrs ? el.attrs[kk] : null); el.setAttribute = (kk, v) => { el.attrs[kk] = String(v); };
      el.decode = () => Promise.resolve();
      Object.defineProperty(el, 'innerHTML', { get: () => el.html, set: function (v) { el.html = String(v); el.html.replace(/id="([^"]+)"/g, function (m, i) { reg[i] = mkEl(); return m; }); } });
      return el; };
    const head = { kids: [], firstChild: null, insertBefore: function (e) { this.kids.unshift(e); this.firstChild = e; } };
    const had = Object.prototype.hasOwnProperty.call(global, 'document'), prev = global.document;
    global.document = { getElementById: i => reg[i] || head.kids.find(e => e.id === i) || null, head: head, createElement: () => ({}) };
    const E = {}; ['wrap', 'img', 'reveal', 'stillHl', 'stillCurtain', 'pageView', 'pageDoc', 'pageImg', 'pageHl', 'pageCurtain'].forEach(x => { E[x] = mkEl(); });
    const CL = { nb: page, q: { kind: 'still', crop: [0, 0, 1920, 1080] } };
    FOOT.create({ T: T, CL: CL, HL: { nb: [box] }, els: E });
    ok(head.kids.length === 0, 'a film without marks gets no extra style element');
    const lane = FOOT.create({ T: T, CL: CL, HL: { nb: [mk, Object.assign({}, box, { cue: ['p', 'a'] })] }, els: E, guards: () => [[12.0, 12.4]] });
    ok(head.kids.length === 1 && head.kids[0].id === 'footHlCss' && head.firstChild === head.kids[0], 'the marker rule is inserted first in <head>, once');
    FOOT.create({ T: T, CL: CL, HL: { nb: [mk] }, els: E });
    ok(head.kids.length === 1, 'the marker rule is not inserted twice');
    lane.draw(sh, 10.2);
    ok(reg.hl_m && reg.hl_m.style['--p'] === stm.p[0].toFixed(4) && reg.hl_m.style.opacity === '0.620', 'the lane writes --p and the opacity of a mark: ' + JSON.stringify(reg.hl_m && reg.hl_m.style));
    lane.draw(sh, 11.5);
    ok(reg.hl_m.style.opacity === '0.620' && reg.hl_late.style.opacity === '1.000', 'mark and box are up before the guard window');
    lane.draw(sh, 12.2);
    ok(reg.hl_m.style.opacity === '0.000' && reg.hl_late.style.opacity === '0.000', 'no highlight shows inside a guard window');
    lane.draw(sh, 12.6);
    ok(reg.hl_m.style.opacity === '0.000' && reg.hl_late.style.opacity === '1.000', 'after the window the mark stays ended; a box (no window of its own) returns');
    lane.setGuards([]); lane.draw(sh, 12.2);
    ok(reg.hl_m.style.opacity === '0.620' && reg.hl_late.style.opacity === '1.000', 'setGuards replaces the windows');
    const hadS = Object.prototype.hasOwnProperty.call(root, 'SEAM'), prevS = root.SEAM;
    root.SEAM = { windows: () => [{ t0: 12.0, t1: 12.4 }] };
    const lane2 = FOOT.create({ T: T, CL: CL, HL: { nb: [mk, Object.assign({}, box, { cue: ['p', 'a'] })] }, els: E });
    lane2.draw(sh, 12.2);
    ok(reg.hl_m.style.opacity === '0.000' && reg.hl_late.style.opacity === '1.000', 'handed no windows, a mark still keeps out of the seam ledger\'s own windows, and a box is drawn as 5.2.6 drew it');
    lane2.draw(sh, 11.5);
    ok(reg.hl_m.style.opacity === '0.620', 'before the seam window the mark is up');
    const lane3 = FOOT.create({ T: T, CL: CL, HL: { nb: [two] }, els: E, guards: [] });
    lane3.draw(sh, 10.35);
    ok(reg.hl_q_0 && reg.hl_q_1 && +reg.hl_q_0.style['--p'] > 0.9 && reg.hl_q_1.style['--p'] === '0.0000' && reg.hl_q_0.style.opacity === '0.620' && /tone-accent/.test(E.pageHl.innerHTML),
      'a mark of two text lines is one element per line, drawn in order: ' + JSON.stringify([reg.hl_q_0 && reg.hl_q_0.style, reg.hl_q_1 && reg.hl_q_1.style]));
    if (hadS) root.SEAM = prevS; else delete root.SEAM;
    /* the occurrence of an `until` word on a box (the word 'x' is spoken at 11.0 and again at 13.0): the first one on a film
       without a camera policy, as 5.2.6 drew it; the one the entry names under a policy, the film's own or the lane's option */
    const TU = { wt: (ph, wd, nn) => (wd === 'x' ? (nn === 2 ? 13.0 : 11.0) : 10) };
    const ub = { id: 'ub', kind: 'box', r: [16, 1612, 520, 30], cue: ['p', 'a'], until: ['p', 'x', 2] };
    const boxAt = function (opt, cfg, t) { setCfg(cfg); FOOT.create(Object.assign({ T: TU, CL: CL, HL: { nb: [ub] }, els: E }, opt)).draw(sh, t); return reg.hl_ub.style.opacity; };
    ok(boxAt({}, undefined, 12.0) === '0.000' && boxAt({}, {}, 12.0) === '0.000' && boxAt({}, { product_camera: null }, 12.0) === '0.000' && boxAt({}, undefined, 11.15) === '0.500',
      'a box on a film without a camera policy fades out on the first occurrence of its `until` word, whatever number the entry gives (the 5.2.6 behaviour)');
    ok(boxAt({}, { product_camera: 'locked' }, 12.0) === '1.000' && boxAt({}, { product_camera: 'establish-push' }, 13.15) === '0.500' && boxAt({ policy: 'locked' }, undefined, 12.0) === '1.000' && boxAt({ policy: 'locked' }, undefined, 13.4) === '0.000',
      'under a camera policy a box fades out on the occurrence its `until` names');
    ok(boxAt({ policy: null }, { product_camera: 'locked' }, 12.0) === '0.000', "the lane's own policy option wins over the film's");
    setCfg(undefined);
    if (had) global.document = prev; else delete global.document;
    /* 4. the schedule the lint and the gates read */
    const SC = hlSchedule({ nb: [mk, two, Object.assign({}, box, { cue: ['p', 'b'] }), { id: 'late2', kind: 'mark', r: [0, 0, 50, 20], cue: ['p', 'd'] }, { id: 'tail', kind: 'mark', r: [0, 0, 50, 20], cue: ['p', 'c'] }] }, T, [sh, { t0: 15, t1: 20, clip: 'nb' }], [], { nb: page });
    const by = i => SC.filter(e => e.id === i);
    ok(by('m').length === 1 && by('m')[0].shot === 0 && by('m')[0].a === 10 && by('m')[0].b === 15 && near(by('m')[0].draw, 0.4), 'schedule: a mark is listed once, in its own shot');
    ok(by('late').length === 2 && by('late')[0].shot === 0 && by('late')[0].a === 12 && by('late')[1].shot === 1 && by('late')[1].a === 15 && !by('late')[0].dropped, 'schedule: a box with no `until` is listed in every shot of its clip it stays up in (the 5.2.6 behaviour)');
    ok(by('late2').length === 1 && by('late2')[0].shot === -1 && /no shot/.test(by('late2')[0].dropped), 'schedule: a cue spoken in no shot of the clip is reported');
    ok(by('tail').length === 1 && by('tail')[0].shot === 0 && /under 0.2 s/.test(by('tail')[0].dropped), 'schedule: a mark with no clear time is reported as dropped');
    const SL = hlSchedule({ nb: [lead] }, T, [before, onWord], [], { nb: page });
    ok(SL.length === 1 && SL[0].shot === 1 && SL[0].a === 10 && !SL[0].dropped, 'schedule: a lead on the first word of a shot is listed in that shot, once');
    const untilEnd = function (pol, cfg) { setCfg(cfg); return hlSchedule({ nb: [ub] }, TU, [sh], [], { nb: page }, pol)[0].b; };
    ok(near(untilEnd(undefined, undefined), 11.3) && near(untilEnd(null, { product_camera: 'locked' }), 11.3) && near(untilEnd('locked', undefined), 13.3) && near(untilEnd(undefined, { product_camera: 'locked' }), 13.3),
      'schedule: a box ends 0.3 s after the occurrence of its `until` word the lane fades it on (the first without a camera policy, the named one with)');
    setCfg(undefined);
    /* a highlight whose `until` word comes before its start ends before it starts: one reversed row, never a window */
    const rv = (h, shots, pol, tx) => hlSchedule({ nb: [h] }, tx || T, shots || [sh], [], { nb: page }, pol);
    const rm = rv({ id: 'rm', kind: 'mark', r: [0, 0, 300, 20], cue: ['p', 'b'], until: ['p', 'a'] });
    ok(rm.length === 1 && rm[0].reversed === true && rm[0].invalid === true && rm[0].shot === 0 && rm[0].a === 12 && rm[0].b === 10
      && rm[0].dropped === 'it ends before it starts: its `until` word (p, a) ends it at 10.00 s and its cue starts it at 12.00 s',
      'schedule: a mark whose `until` word is spoken before its cue is one reversed row that gives both moments: ' + JSON.stringify(rm));
    const rb = rv({ id: 'rb', kind: 'box', r: [0, 0, 300, 20], cue: ['p', 'b'], until: ['p', 'a'] }, [sh, { t0: 15, t1: 20, clip: 'nb' }]);
    ok(rb.length === 1 && rb[0].reversed === true && rb[0].shot === 0 && rb[0].a === 12 && rb[0].b === 10 && !rb.some(e => !e.dropped),
      'schedule: a box whose `until` word is spoken before its cue is one reversed row, not a row that ends before it starts in every shot of its clip: ' + JSON.stringify(rb));
    const rf = rv({ id: 'rf', kind: 'row', r: [0, 0, 300, 20], cue: ['p', 'a'], dt: 0.1, until: ['p', 'a'] });
    ok(rf.length === 1 && rf[0].reversed === true && near(rf[0].a, 10.1) && rf[0].b === 10, 'schedule: a row whose `until` word is spoken 0.1 s before it starts is reversed too (the lane would only flash it)');
    const rs = rv({ id: 'rs', kind: 'box', r: [0, 0, 300, 20], cue: ['p', 'a'], until: ['p', 'a'] });
    ok(rs.length === 1 && !rs[0].dropped && !rs[0].reversed && rs[0].a === 10 && near(rs[0].b, 10.3), 'schedule: a box that ends on its own cue word is not reversed (it starts and fades at once)');
    const ru = rv({ id: 'ru', kind: 'mark', r: [0, 0, 300, 20], cue: ['p', 'b'], until: ['p', 'a'], udt: 3 });
    ok(ru.length === 1 && !ru[0].dropped && ru[0].a === 12 && ru[0].b === 13, 'schedule: `udt` counts: a mark whose `until` word plus udt comes after its cue shows');
    const ro = rv({ id: 'ro', kind: 'tag', r: [5, 5], label: 'x', cue: ['p', 'd'], until: ['p', 'a'] });
    ok(ro.length === 1 && ro[0].reversed === true && ro[0].shot === -1 && /ends before it starts/.test(ro[0].dropped), 'schedule: a reversed tag whose cue is spoken in no shot of its clip is reported as reversed, not as off its shot');
    /* 'x' is spoken at 9.6 and again at 13.0, the cue at 10: the first occurrence is before the cue, the second after it */
    const TX2 = { wt: (ph, wd, nn) => (wd === 'x' ? (nn === 2 ? 13.0 : 9.6) : wd === 'typo' ? 9.5 : 10), find: (ph, wd) => (wd === 'typo' ? -1 : 0) };
    const occ = { id: 'oc', kind: 'box', r: [0, 0, 300, 20], cue: ['p', 'a'], until: ['p', 'x', 2] };
    ok(rv(occ, null, undefined, TX2)[0].reversed === true && !rv(occ, null, 'locked', TX2)[0].dropped && near(rv(occ, null, 'locked', TX2)[0].b, 13.3)
      && rv(Object.assign({}, occ, { kind: 'mark' }), null, undefined, TX2)[0].b === 13,
      'schedule: reversed is judged on the occurrence the lane ends the highlight on (a box: the first with no camera policy, the named one with; a mark: always the named one)');
    const rt = rv({ id: 'rt', kind: 'box', r: [0, 0, 300, 20], cue: ['p', 'a'], until: ['p', 'typo'] }, null, 'locked', TX2);
    ok(rt[0].reversed === true && /; that word is not spoken in phase p, so the start of the phase is taken$/.test(rt[0].dropped), 'schedule: a mistyped `until` word is named as the cause: ' + rt[0].dropped);
    let SB = null;
    try { SB = hlSchedule({ nb: [{ id: 'nr', kind: 'mark', cue: ['p', 'a'] }, { id: 'e', kind: 'mark', rs: [], cue: ['p', 'a'] }, { id: 'z', kind: 'box', r: [0, 0, 0, 20], cue: ['p', 'a'] }, { id: 'nc', kind: 'box', r: [0, 0, 9, 9] },
      { id: 'tg', kind: 'tag', r: [5, 5], label: 'x', cue: ['p', 'a'] }, mk, Object.assign({}, mk, { r: [0, 0, 50, 20] })] }, T, [sh], [], { nb: page }); } catch (e) { SB = null; }
    const why = i => (SB || []).filter(e => e.id === i).map(e => (e.invalid ? 'invalid: ' : '') + (e.dropped || 'shown'));
    ok(SB && /^invalid: it has no rect/.test(why('nr')[0]) && /^invalid: it has no rect/.test(why('e')[0]) && /^invalid: a rect has no width/.test(why('z')[0]) && /^invalid: it has no cue/.test(why('nc')[0])
      && why('tg')[0] === 'shown' && why('m')[0] === 'shown' && /^invalid: its id is used twice/.test(why('m')[1]),
      'schedule: an entry with no rect, no size, no cue or a repeated id is reported as invalid, and nothing throws: ' + JSON.stringify(SB && SB.map(e => [e.id, e.dropped])));
    /* 5. geometry */
    ok(JSON.stringify(laneRect(still, [300, 250, 160, 40], 0)) === '[160,160,128,32]', 'laneRect: still through its crop');
    const lr = laneRect(page, [16, 1612, 520, 30], 1380);
    ok(near(lr[0], (480 + 16) * k) && near(lr[1], (150 + 1612 - 1380) * k) && near(lr[2], 520 * k), 'laneRect: page inside its chrome, scrolled: ' + lr);
    ok(near(laneRect(bare, [0, 900, 600, 30], 640)[1], 260 * 1280 / 1200), 'laneRect: bare page');
    ok(scrollAt({ y0: 100, scroll: [{ t0: 2, dur: 1, y: 500 }] }, 2.5) === 100 + 400 * (1 - Math.pow(0.5, 3)), 'scrollAt eases 1 - (1 - u)^3');
    /* 6. scroll plan from anchors */
    const TW = { wt: (ph, wd) => ({ filters: 8.0, counts: 12.0, region: 13.0, far: 9.0, late: 19.7 }[wd]) };
    const HL2 = { nb: [{ id: 'flt', kind: 'mark', r: [16, 1030, 400, 26], cue: ['nb', 'filters'] }, { id: 'out', kind: 'mark', r: [16, 1650, 520, 30], cue: ['nb', 'counts'], dt: 0.2 }] };
    const base = { t0: 4, t1: 20, clip: 'nb', y0: 0 }, O = { T: TW, HL: HL2, CL: { nb: page } };
    let p = scrollPlan(base, [{ hl: 'flt' }, { hl: 'out' }], O);
    ok(p.issues.length === 0 && p.steps.length === 2 && p.steps[0].y === 760 && near(p.steps[0].t0 + p.steps[0].dur, 7.7, 1e-6) && near(p.steps[0].dur, 0.95, 1e-6), 'a highlight anchor is lifted to 30 % of the band and lands 0.3 s before its cue under the cap: ' + JSON.stringify(p));
    ok(p.steps[1].y === 1380 && near(p.steps[1].t0 + p.steps[1].dur, 11.9, 1e-6) && near(p.steps[1].dur, 0.775, 1e-6) && p.steps.every(s => Math.abs(s.y - (s === p.steps[0] ? 0 : 760)) / s.dur <= 800 + 1e-6), 'the second stop honours its dt and the 800 px/s cap');
    ok(p.steps[1].t0 - (p.steps[0].t0 + p.steps[0].dur) >= 1.0 && p.steps[0].t0 - base.t0 >= 1.0, 'every stop, the opening position included, dwells at least 1 s');
    p = scrollPlan(base, [{ y: 2000, cue: ['nb', 'filters'] }], O);
    ok(p.steps[0].y === 1520, 'an anchor is clamped to the last scroll position of the page');
    p = scrollPlan(base, [{ hl: 'out', cue: ['nb', 'region'], lead: 0 }], O);
    ok(near(p.steps[0].t0 + p.steps[0].dur, 13.0, 1e-6) && p.steps[0].y === 1380, 'a cue on a highlight stop overrides the time, lead 0 lands on the word');
    p = scrollPlan(base, [{ y: 400, at: 7 }, { y: 400, at: 9 }, { y: 400.4, at: 11 }], O);
    ok(p.steps.length === 1 && p.stops.length === 3, 'a stop the page is already parked on adds no step');
    p = scrollPlan(base, [{ hl: 'flt' }, { y: 1500, cue: ['nb', 'far'] }], O);
    ok(p.issues.length === 1 && /dwell/.test(p.issues[0]) && near(p.steps[1].t0 + p.steps[1].dur, 8.7, 1e-6), 'a stop that cannot keep the cap and the dwell is reported and keeps its arrival time: ' + p.issues);
    p = scrollPlan(base, [{ y: 600, cue: ['nb', 'late'], lead: 0 }], O);
    ok(p.issues.length === 1 && /before the shot does/.test(p.issues[0]), 'a scroll that ends under 0.5 s before the shot does is reported: ' + p.issues);
    p = scrollPlan(base, [{ hl: 'nope' }, { y: 300 }], O);
    ok(p.issues.length === 2 && p.steps.length === 0, 'an unknown highlight id and a stop with no time are reported');
    p = scrollPlan(base, [{ hl: 'bad' }], { T: TW, HL: { nb: [{ id: 'bad', kind: 'mark', cue: ['nb', 'filters'] }] }, CL: { nb: page } });
    ok(p.issues.length === 1 && /no rect/.test(p.issues[0]) && p.steps.length === 0, 'a highlight anchor with no rect is reported, not thrown: ' + p.issues);
    /* a bare page fills the 1280 x 720 stage: 1200 doc px across, so 675 doc px are in view (its band is 900 high) */
    p = scrollPlan({ t0: 4, t1: 20, clip: 'doc', y0: 0 }, [{ hl: 'row' }, { y: 5000, at: 15 }], { T: TW, HL: { doc: [{ id: 'row', kind: 'mark', r: [16, 1000, 400, 26], cue: ['nb', 'filters'] }] }, CL: { doc: bare } });
    ok(p.steps.length === 2 && p.steps[0].y === Math.round(1000 - 0.3 * 675) && p.steps[1].y === 2000 - 675, 'a bare page is lifted and clamped by the 675 doc px it shows, not by its band height: ' + JSON.stringify(p.steps));
    p = scrollPlan(base, [{ y: 1500, at: 10 }], { T: TW, HL: HL2, CL: { nb: page }, pxs: 1500, dwell: 0.5 });
    ok(p.issues.length === 0 && near(p.steps[0].dur, 1.0, 1e-6), 'pxs and dwell are options');
    const plain = JSON.stringify(scrollPlan(base, [{ hl: 'flt' }, { y: 1500, cue: ['nb', 'far'] }], O));
    ok(JSON.stringify(scrollPlan(base, [{ hl: 'flt' }, { y: 1500, cue: ['nb', 'far'] }], { T: TW, HL: HL2, CL: { nb: page }, dwell: undefined, pxs: 0, lead: null })) === plain && /dwell/.test(plain),
      'an option that is not a number (dwell: undefined handed on, pxs: 0) leaves the default in force, and the dwell is still checked');
    const shot = withScroll({ t0: 4, t1: 20, clip: 'nb', y0: 0 }, [{ hl: 'flt' }], O);
    ok(shot.scroll.length === 1 && shot.scrollPlan.issues.length === 0 && shot.scrollPlan.pxs === 800 && scrollAt(shot, 7.7) === 760 && scrollAt(shot, 5) === 0, 'withScroll writes the steps the lane plays');

    /* 7. the page fade: how tall, where, and what the lane writes */
    const pg = { kind: 'page', w: 1400, h: 2420, band: [480, 150, 1400, 900], offsets: [0, 760, 1520], chrome: 3, bg: '#f7f7f5' };   // 900 doc px in view, last scroll position 1520
    const both = { fade: { top: 32, bottom: 32 } };
    ok(fadeOf({ fade: { top: 32, bottom: 24 } }, pg).top === 32 && fadeOf({ fade: { top: 32, bottom: 24 } }, pg).bottom === 24 && fadeOf({ fade: { top: 32 } }, pg).bg === '#f7f7f5'
      && fadeOf({ fade: { top: 32, bg: '#101418' } }, pg).bg === '#101418' && fadeOf({ fade: { top: 32 } }, bare).bg === '#fff', 'fadeOf: a height per edge, and the ground colour of the shot, else of the clip, else white');
    ok(fadeOf({}, pg) === null && fadeOf({ fade: false }, pg) === null && fadeOf({ fade: { top: 0, bottom: -4 } }, pg) === null && fadeOf({ fade: { top: 'x' } }, pg) === null && fadeOf({ fade: 32 }, pg) === null
      && fadeOf(both, still) === null && fadeOf(both, undefined) === null, 'fadeOf: none without the key, with false, with no usable height, and on a clip that is not a page');
    let fa = fadeAt(both, pg, 0);
    ok(fa.top === 0 && fa.bottom === 32, 'fadeAt: a page parked at its top has no top fade: ' + JSON.stringify(fa));
    fa = fadeAt(both, pg, 12);
    ok(near(fa.top, 8) && fa.bottom === 32, 'fadeAt: the top fade grows with the first pixels scrolled (12 doc px are 8 stage px): ' + JSON.stringify(fa));
    ok(fadeAt(both, pg, 760).top === 32 && fadeAt(both, pg, 760).bottom === 32, 'fadeAt: both fades are whole in the middle of the page');
    fa = fadeAt(both, pg, 1505);
    ok(fa.top === 32 && near(fa.bottom, 10) && fadeAt(both, pg, 1520).bottom === 0, 'fadeAt: the bottom fade shrinks to nothing as the page reaches its end: ' + JSON.stringify(fa));
    ok(fadeAt(both, bare, 1325).bottom === 0 && near(fadeAt(both, bare, 1300).bottom, 25 * 1280 / 1200) && fadeAt({}, pg, 760) === null, 'fadeAt: a bare page counts the 675 doc px it shows; no fade, no result');
    ok(clearOf('#fff') === 'rgba(255,255,255,0)' && clearOf('#101418') === 'rgba(16,20,24,0)' && clearOf('rgb(1,2,3)') === 'transparent', 'the clear end of the gradient is the ground colour with no alpha');
    const fopt = more => Object.assign({ T: TW, HL: HL2, CL: { nb: pg } }, more || {}), fsh = more => Object.assign({ t0: 4, t1: 20, clip: 'nb', y0: 0 }, more || {});
    ok(JSON.stringify(withScroll(fsh(), [{ hl: 'flt' }], fopt()).fade) === '{"top":32,"bottom":32}', 'withScroll: a page that is scrolled away from its top and continues below gets both fades');
    ok(JSON.stringify(withScroll(fsh(), [], fopt()).fade) === '{"top":0,"bottom":32}' && JSON.stringify(withScroll(fsh({ y0: 1520 }), [], fopt()).fade) === '{"top":32,"bottom":0}',
      'withScroll: only the edge the page continues beyond is faded (parked at the top: the bottom; parked at the end: the top)');
    ok(withScroll(fsh(), [], fopt({ CL: { nb: Object.assign({}, pg, { h: 880 }) } })).fade === undefined, 'withScroll: a page that fits its band gets no fade');
    ok(withScroll(fsh(), [{ hl: 'flt' }], fopt({ fade: false })).fade === undefined && JSON.stringify(withScroll(fsh(), [{ hl: 'flt' }], fopt({ fade: 20 })).fade) === '{"top":20,"bottom":20}',
      'withScroll: fade: false switches it off, a number sets the height');
    ok(JSON.stringify(withScroll(fsh({ fade: { top: 12 } }), [{ hl: 'flt' }], fopt()).fade) === '{"top":12}' && withScroll(fsh({ fade: false }), [{ hl: 'flt' }], fopt()).fade === false, "withScroll: the shot's own fade is kept, and so is its false");
    const fbad = withScroll(fsh(), [{ hl: 'flt' }], fopt({ fade: 'soft' }));
    ok(fbad.fade === undefined && fbad.scrollPlan.issues.length === 1 && /fade: "soft" is not a number/.test(fbad.scrollPlan.issues[0]), 'withScroll: a fade option that is not a number is an issue of the plan: ' + fbad.scrollPlan.issues);
    /* a small DOM: elements keep their style, attributes and children; the document finds the newest element of an id */
    const own = (o2, k2) => Object.prototype.hasOwnProperty.call(o2, k2);
    const fakeDom = function (bare2) {
      const all = [];
      const mk = function () {
        const el = { style: {}, attrs: {}, kids: [], html: '' };
        Object.defineProperty(el.style, 'setProperty', { enumerable: false, value: function (k2, v) { el.style[k2] = v; } });
        el.getAttribute = k2 => (k2 in el.attrs ? el.attrs[k2] : null); el.setAttribute = (k2, v) => { el.attrs[k2] = String(v); };
        el.decode = () => Promise.resolve();
        el.appendChild = function (c2) { el.kids.push(c2); return c2; };
        Object.defineProperty(el, 'innerHTML', { get: () => el.html, set: function (v) { el.html = String(v); el.kids = []; el.html.replace(/id="([^"]+)"/g, function (m, i) { const c2 = mk(); c2.id = i; el.kids.push(c2); return m; }); } });
        all.push(el); return el;
      };
      const doc = { head: null, getElementById: i => all.filter(e => e.id === i).pop() || null };
      if (!bare2) doc.createElement = mk;
      return { mk: mk, doc: doc, all: all };
    };
    const withDoc = function (dom, fn) { const had2 = own(global, 'document'), prev2 = global.document; global.document = dom.doc; try { return fn(); } finally { if (had2) global.document = prev2; else delete global.document; } };
    const NAMES = ['wrap', 'img', 'reveal', 'stillHl', 'stillCurtain', 'pageView', 'pageDoc', 'pageImg', 'pageHl', 'pageCurtain'];
    const mkLane = function (opt) {
      const dom = fakeDom(opt.bare), E2 = {};
      NAMES.forEach(function (x) { E2[x] = dom.mk(); E2[x].id = x; });
      if (opt.els) Object.assign(E2, opt.els(dom));
      const lane4 = withDoc(dom, () => FOOT.create(Object.assign({ T: opt.T || T, CL: opt.CL, HL: opt.HL || {}, els: E2 }, opt.more || {})));
      const styleOf = e => Object.keys(e.style).sort().map(k2 => k2 + '=' + e.style[k2]);
      return { dom: dom, E: E2, lane: lane4, draw: (s2, t2) => withDoc(dom, () => lane4.draw(s2, t2)), hide: () => withDoc(dom, () => lane4.hide()), reset: () => withDoc(dom, () => lane4.reset()),
        first: () => JSON.stringify(NAMES.concat(['pageFadeTop', 'pageFadeBottom']).map(x => (E2[x] ? [x, styleOf(E2[x]), Object.keys(E2[x].attrs).sort().map(k2 => k2 + '=' + E2[x].attrs[k2]), E2[x].html] : [x]))),
        get: i => dom.doc.getElementById(i) };
    };
    const CLF = { nb: pg, doc: bare, q: { kind: 'still', crop: [0, 0, 1920, 1080], bg: '#fafafa' }, send: { kind: 'seq', frames: 60, fps: 30, crop: [0, 0, 1920, 1080] }, wide: { kind: 'still', crop: [0, 0, 1920, 1080] } };
    let LN = mkLane({ CL: CLF });
    const fshot = { t0: 0, t1: 10, clip: 'nb', y0: 0, scroll: [{ t0: 2, dur: 1, y: 760 }], fade: { top: 32, bottom: 32 } };
    LN.draw(fshot, 1);
    let fb = LN.E.pageFadeBottom;
    ok(fb && fb.id === 'pageFadeBottom' && LN.E.pageView.kids.indexOf(fb) >= 0 && fb.style.display === 'block' && fb.style.height === '32.0px' && fb.style.bottom === '0px' && fb.style.position === 'absolute'
      && fb.style.background === 'linear-gradient(to top,#f7f7f5,rgba(247,247,245,0))' && LN.E.pageFadeTop === undefined,
      'lane: at the top of the page only the bottom strip is made, inside the band, in the ground colour of the page: ' + JSON.stringify(fb && fb.style));
    LN.draw(fshot, 2.01);
    let ft = LN.E.pageFadeTop;
    ok(ft && ft.style.display === 'block' && ft.style.height === '15.0px' && ft.style.top === '0px' && ft.style.background === 'linear-gradient(to bottom,#f7f7f5,rgba(247,247,245,0))', 'lane: as the page leaves its top the top strip grows with it: ' + JSON.stringify(ft && ft.style));
    LN.draw(fshot, 5);
    ok(ft.style.height === '32.0px' && fb.style.height === '32.0px' && LN.E.pageDoc.style.transform === 'translateY(-506.67px)', 'lane: parked in the middle of the page both strips are whole');
    LN.draw({ t0: 10, t1: 12, clip: 'nb', y0: 760 }, 11);
    ok(ft.style.display === 'none' && fb.style.display === 'none', 'lane: a shot with no fade hides both strips (nothing is carried over from the shot before)');
    LN.draw({ t0: 12, t1: 14, clip: 'nb', y0: 1520, fade: { top: 20, bottom: 20 } }, 13);
    ok(ft.style.display === 'block' && ft.style.height === '20.0px' && fb.style.display === 'none', 'lane: at the end of the page only the top strip shows');
    LN = mkLane({ CL: CLF, els: function (dom) { const a2 = dom.mk(), b2 = dom.mk(); a2.id = 'myTop'; b2.id = 'myBottom'; return { pageFadeTop: a2, pageFadeBottom: b2 }; } });
    LN.draw(fshot, 5);
    ok(LN.E.pageFadeTop.id === 'myTop' && LN.E.pageFadeTop.style.height === '32.0px' && LN.E.pageFadeBottom.style.display === 'block' && LN.E.pageView.kids.length === 0, "lane: the scene's own strips are used, and none is made");
    LN = mkLane({ CL: CLF, els: function () { return { pageFadeTop: null, pageFadeBottom: null }; } });   // a scene that names two elements its markup does not have
    LN.draw(fshot, 5);
    ok(LN.E.pageFadeTop && LN.E.pageFadeTop.id === 'pageFadeTop' && LN.E.pageFadeTop.style.height === '32.0px' && LN.E.pageFadeBottom && LN.E.pageFadeBottom.style.display === 'block'
      && LN.E.pageView.kids.length === 2, 'lane: a scene that hands over a missing strip (null) still gets the fade drawn: the lane makes the strip');
    LN = mkLane({ CL: CLF });
    LN.draw({ t0: 0, t1: 10, clip: 'nb', y0: 760 }, 5); LN.draw({ t0: 10, t1: 12, clip: 'q', fade: { top: 32, bottom: 32 } }, 11);
    ok(LN.E.pageFadeTop === undefined && LN.E.pageFadeBottom === undefined && LN.E.pageView.kids.length === 0 && LN.E.wrap.kids.length === 0 && LN.dom.all.length === NAMES.length,
      'lane: a page shot with no fade, and a still that carries the key, make no element');

    /* 8. the dissolve between two footage shots */
    const JA = { t0: 4, t1: 14, clip: 'nb', y0: 0, scroll: [{ t0: 6, dur: 1, y: 760 }], fade: { top: 32, bottom: 32 } }, JB = { t0: 14, t1: 20, clip: 'q' };
    const JC = { t0: 20, t1: 24, clip: 'send', play: { at: 19.7 } }, JD = { t0: 24, t1: 30, clip: 'nb', y0: 1520, fade: { top: 32, bottom: 32 } }, JW = { t0: 40, t1: 45, clip: 'wide' };
    const SHJ = [JA, JB, JC, JD, JW];
    const DSV = [{ id: 'nb->q', cut: 14, t0: 13.5, t1: 14, dur: 0.5, from: 'footage', to: 'footage' }, { id: 'q->send', cut: 20.02, t0: 19.72, t1: 20.02, dur: 0.3, from: 'footage', to: 'footage' },
      { id: 'send->nb', cut: 24, t0: 23.5, t1: 24, dur: 0.5, from: 'footage', to: 'footage' }, { id: 'card->wide', cut: 40, t0: 39.5, t1: 40, dur: 0.5, from: '#titleCard', to: 'footage' },
      { id: 'wide->card', cut: 45, t0: 44.5, t1: 45, dur: 0.5, from: 'footage', to: '#closeCard' }, { id: 'nowhere', cut: 17, t0: 16.5, t1: 17, dur: 0.5, from: 'footage', to: 'footage' }];
    const PL = joinPlan(DSV, SHJ);
    ok(PL.length === 4 && PL[0].kind === 'join' && PL[0].next === JB && PL[0].t0 === 13.5 && PL[0].t1 === 14 && PL[1].next === JC && near(PL[1].t0, 19.7) && PL[1].t1 === 20 && PL[2].next === JD && PL[3].kind === 'lead' && PL[3].next === JW,
      'joinPlan: the window ends where the incoming shot starts (a cut 0.02 s off follows the shot); a row with no shot on its cut and a row that ends on a card are not drawn by the lane: ' + JSON.stringify(PL.map(e => [e.id, e.kind, e.t0, e.t1])));
    ok(joinAt(PL, 'join', 13.49, JA) === null && joinAt(PL, 'join', 13.5, JA).p === 0 && near(joinAt(PL, 'join', 13.75, JA).p, 0.5) && joinAt(PL, 'join', 13.75, JA).next === JB && joinAt(PL, 'join', 14, JB) === null,
      'joinAt: the incoming shot goes from 0 as the window opens to 1 on the cut, and the window ends there');
    ok(joinAt(PL, 'join', 13.75, JB) === null && joinAt(PL, 'join', 39.75, JA) === null && joinAt(PL, 'lead', 39.75, null).next === JW && joinAt(PL, 'lead', 13.75, null) === null && joinAt(PL, 'lead', 40, null) === null,
      'joinAt: a shot is never joined to itself, and a card that dissolves into footage is a lead, not a join');
    ok(relPose({ s: 1, cx: 640, cy: 360 }, { s: 1, cx: 640, cy: 360 }) === 'none' && relPose({ s: 1.6, cx: 800, cy: 300 }, { s: 1, cx: 640, cy: 360 }) === 'translate(400.00px,75.00px) scale(0.6250)'
      && relPose({ s: 1, cx: 640, cy: 360 }, { s: 1.6, cx: 800, cy: 300 }) === 'translate(-640.00px,-120.00px) scale(1.6000)', 'relPose: two shots on one framing need no transform; a pushed one keeps its own framing');
    const plainL = mkLane({ CL: CLF, HL: { nb: [mk] }, more: { joins: [], shots: SHJ, guards: [] } }), joinL = mkLane({ CL: CLF, HL: { nb: [mk] }, more: { joins: DSV, shots: SHJ, guards: [] } });
    let sameFirst = true, hiddenOutside = true, shownInside = true, firstDiff = '', inside = 0;
    for (let i = Math.round(3.5 * 30); i <= Math.round(31 * 30); i++) {
      const t2 = i / 30, sa = plainL.lane.shotAt(SHJ, t2), sb = joinL.lane.shotAt(SHJ, t2);
      if (sa) { plainL.draw(sa, t2); joinL.draw(sb, t2); } else { plainL.hide(); joinL.hide(); }
      if (plainL.first() !== joinL.first()) { sameFirst = false; firstDiff = firstDiff || t2.toFixed(3); }
      const h2 = joinL.get('clipWrapIn'), due = sa ? joinAt(PL, 'join', t2, sa) : null;
      if (due) { inside++; if (!(h2 && h2.style.display === 'block' && h2.style.opacity === due.p.toFixed(3))) shownInside = false; }
      else if (h2 && !(h2.style.display === 'none' && h2.style.opacity === '0.000')) hiddenOutside = false;
    }
    ok(sameFirst, 'join: the first layer is written exactly as without the dissolve, inside every window and outside it (first difference at ' + firstDiff + ' s)');
    ok(hiddenOutside && shownInside && inside === 15 + 9 + 15 && plainL.get('clipWrapIn') === null && plainL.E.wrap.kids.length === 0,
      'join: the second layer shows on the ' + inside + ' frames inside the three windows, at the opacity of the plan, and a film with no dissolve never gets one');
    joinL.reset();
    let cam = joinL.draw(JA, 13.75), host = joinL.get('clipWrapIn');
    ok(joinL.E.wrap.kids.indexOf(host) >= 0 && host.style.display === 'block' && host.style.opacity === '0.500' && host.style.transform === 'none' && host.style.background === '#fafafa' && host.style.overflow === 'hidden'
      && joinL.get('clipImgIn').attrs.src === '../broll/q/f_001.jpg' && joinL.get('pageViewIn').style.display === 'none' && joinL.E.wrap.style.opacity === '1.000' && joinL.E.img.attrs.src === '../broll/nb/chrome_1.jpg',
      'join: half way the incoming still is at 0.5 over the outgoing page, which stays at 1: ' + JSON.stringify(host.style));
    plainL.reset();
    ok(cam.pending.length === plainL.draw(JA, 13.75).pending.length + 1 && cam.s === 1, "join: the incoming picture's decode joins the frame's pending list, so the renderer waits for it");
    ok(joinL.get('hl_m') && plainL.get('hl_m') && joinL.get('stillHlIn') === null && joinL.get('pageHlIn') === null && host.kids.every(e => !/Hl/.test(e.id)), 'join: the second layer has no highlight host');
    joinL.draw(JA, 14 - 1 / 30);
    const lastIn = [joinL.get('clipImgIn').attrs.src, host.style.background, host.style.opacity];
    joinL.draw(JB, 14);
    ok(lastIn[0] === joinL.E.img.attrs.src && lastIn[1] === joinL.E.wrap.style.background && lastIn[2] === '0.933' && host.style.display === 'none' && host.style.opacity === '0.000',
      'join: on the cut the first layer shows what the second one showed, and the second is hidden: ' + JSON.stringify(lastIn));
    joinL.draw(JB, 19.85);
    ok(near(+host.style.opacity, 0.5, 1e-3) && joinL.get('clipImgIn').attrs.src === '../broll/send/f_005.jpg' && joinL.E.img.attrs.src === '../broll/q/f_001.jpg', 'join: an incoming clip whose play.at lies before its shot plays while it fades in: ' + joinL.get('clipImgIn').attrs.src);
    joinL.draw(JC, 23.75);
    ok(joinL.get('pageViewIn').style.display === 'block' && joinL.get('pageDocIn').style.transform === 'translateY(-1013.33px)' && joinL.get('clipImgIn').attrs.src === '../broll/nb/chrome_2.jpg' && joinL.get('pageImgIn').attrs.src === '../broll/nb/page.jpg'
      && joinL.get('pageFadeTopIn').style.display === 'block' && joinL.get('pageFadeTopIn').style.height === '32.0px' && joinL.get('pageFadeBottomIn').style.display === 'none' && /send\/f_/.test(joinL.E.img.attrs.src),
      'join: an incoming page is drawn at its own scroll position, inside its chrome, with its own fade');
    joinL.hide();
    ok(host.style.display === 'none' && joinL.E.wrap.style.opacity === '0.000', 'join: hide() hides both layers');
    const P1 = { t0: 0, t1: 5, clip: 'nb', y0: 0 }, P2 = { t0: 5, t1: 10, clip: 'nb', y0: 760 }, skip = mkLane({ CL: CLF, more: { joins: [{ id: 'skip', cut: 5, dur: 0.5, from: 'footage', to: 'footage' }], shots: [P1, P2] } });
    skip.draw(P1, 4.75);
    ok(skip.E.pageDoc.style.transform === 'translateY(0.00px)' && skip.get('pageDocIn').style.transform === 'translateY(-506.67px)' && skip.get('clipWrapIn').style.opacity === '0.500' && skip.E.img.attrs.src === '../broll/nb/chrome_0.jpg' && skip.get('clipImgIn').attrs.src === '../broll/nb/chrome_1.jpg',
      'join: a time skip on one clip shows the two states of the page at once, each in its own layer');
    const hold = mkLane({ CL: CLF, more: { joins: [{ id: 'h', cut: 5, dur: 0.5, from: 'footage', to: 'footage' }], shots: [{ t0: 0, t1: 5, clip: 'q' }, { t0: 5, t1: 9, clip: 'send' }] } });
    hold.draw(hold.lane.shotAt([{ t0: 0, t1: 5, clip: 'q' }], 4.9) || { t0: 0, t1: 5, clip: 'q' }, 4.9);
    ok(hold.get('clipImgIn') === null, 'join: the shots the lane was last handed decide the plan (a list without the incoming shot draws no join)');
    const HS = [{ t0: 0, t1: 5, clip: 'q' }, { t0: 5, t1: 9, clip: 'send' }];
    hold.draw(hold.lane.shotAt(HS, 4.9), 4.9);
    ok(hold.get('clipImgIn').attrs.src === '../broll/send/f_001.jpg', 'join: an incoming clip with no early play.at holds its first frame while it fades in');
    const TR = { P: { ask: 14 }, WORDS: { ask: [{ w: 'Ask', t: 0.6 }, { w: 'now', t: 1.2 }] }, wt: (ph, w) => 14 + (w === 'now' ? 1.2 : 0.6) };
    const RV = { t0: 14, t1: 20, clip: 'q', reveal: { lines: [[522, 982, 991, 1012]], sync: 'ask', ends: [640, 900], bg: '#fff' } }, rev = mkLane({ CL: CLF, T: TR, more: { joins: [DSV[0]], shots: [JA, RV] } });
    rev.draw(JA, 13.75);
    const plateIn = rev.get('rvpIn0'), plateInStyle = plateIn && JSON.stringify([plateIn.style.display, plateIn.style.left, plateIn.style.top, plateIn.style.width, plateIn.style.height]);
    ok(plateIn && rev.get('rvcIn') && rev.get('rvp0') === null && plateIn.style.display === 'block' && plateIn.style.left === '348.0px', 'join: a typed line is still covered in the second layer, on elements of its own: ' + plateInStyle);
    rev.draw(RV, 14);
    const plate = rev.get('rvp0');
    ok(plate && JSON.stringify([plate.style.display, plate.style.left, plate.style.top, plate.style.width, plate.style.height]) === plateInStyle, 'join: on the cut the first layer covers the line the same way');
    const SH2 = SHJ.slice();
    ok(joinL.lane.lead(SH2, 39.75) === JW && joinL.lane.lead(SH2, 39.4) === null && joinL.lane.lead(SH2, 40) === null && joinL.lane.lead(SH2, 13.75) === null && plainL.lane.lead(SHJ, 39.75) === null,
      'lead: the shot a card dissolves into is named for the window before its start; a dissolve between two footage shots is not a lead');
    const PU = [{ t0: 0, t1: 5, clip: 'q', s0: 1.6, c0: [800, 300] }, { t0: 5, t1: 10, clip: 'wide' }], pushed = mkLane({ CL: CLF, more: { joins: [{ id: 'p', cut: 5, dur: 0.5, from: 'footage', to: 'footage' }], shots: PU } });
    pushed.draw(PU[0], 4.75);
    ok(pushed.get('clipWrapIn').style.transform === 'translate(400.00px,75.00px) scale(0.6250)' && pushed.get('clipWrapIn').style.transformOrigin === '0 0', 'join: under a pushed-in shot the incoming one is drawn at its own framing: ' + pushed.get('clipWrapIn').style.transform);
    const mine = mkLane({ CL: CLF, els: function (dom) { const h2 = dom.mk(); h2.id = 'clipWrapIn'; return { join: h2 }; }, more: { joins: [DSV[0]], shots: [JA, JB] } });
    mine.draw(JA, 13.75);
    ok(mine.E.join.kids.length === 9 && mine.E.join.style.opacity === '0.500' && mine.E.wrap.kids.length === 0 && mine.get('clipImgIn').attrs.src === '../broll/q/f_001.jpg', "join: the scene's own host element is filled and used, and none is made");
    const none2 = mkLane({ CL: CLF, bare: true, more: { joins: [DSV[0]], shots: [JA, JB] } });
    let jthrew = null;
    none2.draw(JA, 13.4);
    try { none2.draw(JA, 13.75); } catch (e) { jthrew = e.message; }
    ok(jthrew && /no second layer/.test(jthrew) && /nb->q/.test(jthrew) && /els\.join/.test(jthrew), 'join: where no second layer can be made the lane says so instead of cutting: ' + jthrew);
    const hadS2 = own(root, 'SEAM'), prevS2 = root.SEAM, hadSh = own(root, 'SHOTS'), prevSh = root.SHOTS;
    root.SEAM = { windows: () => [{ t0: 13.5, t1: 14 }], dissolves: () => [DSV[0]] }; root.SHOTS = [JA, JB];
    const led = mkLane({ CL: CLF, HL: { nb: [Object.assign({}, mk, { cue: ['p', 'b'] })] } });
    led.draw(JA, 13.0);
    const beforeWin = led.get('hl_m').style.opacity;
    led.draw(JA, 13.75);
    ok(beforeWin === '0.620' && led.get('hl_m').style.opacity === '0.000' && led.get('clipWrapIn').style.opacity === '0.500', 'join: handed nothing, the lane reads the dissolves and the shots of the film itself, and a mark is gone before the window opens');
    root.SEAM = { windows: () => [{ t0: 6.0, t1: 12.5 }], dissolves: () => [] };
    ok(legacySweep(FOOT).sha === LEGACY_SHA, 'legacy lane sweep differs from 5.2.6 when the seam ledger of v5.3 is loaded and holds no dissolve');
    if (hadS2) root.SEAM = prevS2; else delete root.SEAM;
    if (hadSh) root.SHOTS = prevSh; else delete root.SHOTS;
    if (hadCfg) root.FILM_CFG = prevCfg; else delete root.FILM_CFG;
    return { ok: !fails.length, fails: fails, checks: n, legacy: sw };
  }

  root.FOOT = { create, fullscreen, REVEAL, seqFrameIndex, kOfClip, scrollAt, laneRect, HLK, HL_CSS, hlRects, hlFault, hlMarkup, hlWindow, hlState, hlSchedule,
    SCROLL, scrollPlan, withScroll, FADE, fadeOf, fadeAt, JOIN_TOL, JOIN_IDS, JOIN_HTML, joinPlan, joinAt, relPose, selftest };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = root.FOOT;
    if (require.main === module) {
      if (process.argv.indexOf('--selftest') >= 0) { const r = selftest(); process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }
      else { process.stderr.write('usage: node footage.js --selftest\n'); process.exit(2); }
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
