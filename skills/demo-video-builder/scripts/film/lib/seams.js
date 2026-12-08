/* seams.js — velocity-matched seams as pure functions of the film clock t (seconds).
   Namespace: window.SEAM (browser) / module.exports (node, for export_timeline.js and tests).

   The law (references/motion-doctrine.md): how a scene leaves decides how the next one arrives —
   same axis, same signed direction, matched speed through mirrored eases (exit power4.in, entry
   power4.out), and the cut lands mid-flight on both sides. Partial travel (~12 % of the frame,
   153.6 px on the 1280 stage), never a full off-screen slide; a vector seam shows one side per frame
   (the dissolve of v5.3, below, is a row kind of its own and moves nothing).

   Every helper returns plain state objects for the two sides of a cut:
       { out: {x, y, s, op, blur, visible}, in: {x, y, s, op, blur, visible}, phase: 'before'|'after'|'idle' }
   x/y in stage px, s = scale, op = opacity, blur in px. `visible` is false for the incoming side
   before the cut and for the outgoing side from the cut frame on (zero overlap: one side per frame).
   The scene applies a state with SEAM.applyLayer(el, st) (idempotent) or composes it into its own
   camera transform via SEAM.offset(t, selector) for a wrapper it already drives (#camera).

   Ledger: SEAM.build(rows, TX) resolves one row per cut (cut = seconds or a cue expression such as
   "wt('ask','question') + 0.1" or "P.close"), SEAM.validate() lints the vector plan, SEAM.state(t)
   evaluates every active seam, SEAM.apply(t) writes them. gates/seam_gate.py reads the same rows.

   v5.3 adds the two joins of a film whose product camera is locked (references/joins-and-page-fades.md):
     { type: 'dissolve', technique: 'dissolve', cut, dur: 0.5 }   the incoming picture fades in over the opaque outgoing
                                                                 one for `dur` seconds that END on the cut; nothing moves
     { type: 'plain', technique: 'cut', cut }                    a plain cut inside a run: no window, nothing written
   and, when film.json says "product_camera": "locked", a lint that refuses every seam that scales or moves the
   footage layer. On a film with that key, whatever its value, a cut keyed to an occurrence its phase does not reach
   (wt('ask','the',3) where the word is said twice) stops the build instead of landing on the phase start. A ledger
   with neither kind, on a film without that key, is read exactly as 5.2.6 read it.

   Nothing here touches the DOM except applyLayer/apply. No wall clock, no randomness.
   Selftest (node, no browser): node lib/seams.js --selftest */
(function (root) {
  'use strict';

  /* ---------- maths ---------- */
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const rmp = (t, a, b) => (b <= a ? (t >= b ? 1 : 0) : clamp((t - a) / (b - a), 0, 1));
  const lerp = (a, b, x) => a + (b - a) * x;

  /* eases (x in 0..1). "in" accelerates, "out" decelerates. Pops use EP3O or BACK_O(1.4–1.7);
     bounce and elastic are not offered on purpose (the most common amateur tell). */
  const EP2I = x => x * x;
  const EP2O = x => 1 - (1 - x) * (1 - x);
  const EP3I = x => x * x * x;
  const EP3O = x => 1 - Math.pow(1 - x, 3);
  const EP4I = x => x * x * x * x;
  const EP4O = x => 1 - Math.pow(1 - x, 4);
  const EXPO_O = x => (x >= 1 ? 1 : x <= 0 ? 0 : 1 - Math.pow(2, -10 * x));
  const BACK_O = (s = 1.5) => x => { const y = x - 1; return 1 + (s + 1) * y * y * y + s * y * y; };
  const EASES = { 'power2.in': EP2I, 'power2.out': EP2O, 'power3.in': EP3I, 'power3.out': EP3O,
    'power4.in': EP4I, 'power4.out': EP4O, 'expo.out': EXPO_O, linear: x => clamp(x, 0, 1) };

  const STAGE = [1280, 720];
  const FPS = 30, F = 1 / FPS;
  const TRAVEL = 0.12 * STAGE[0];                      // 153.6 px — the 230 px of a 1920 frame
  const VIS = 0.04;                                    // below this opacity a side counts as invisible

  const rest = () => ({ x: 0, y: 0, s: 1, op: 1, blur: 0, visible: true });
  const gone = () => ({ x: 0, y: 0, s: 1, op: 0, blur: 0, visible: false });
  const axisXY = (axis, d) => (axis === 'y' ? { x: 0, y: d } : { x: d, y: 0 });

  /* ---------- 1. cut-the-curve: the default boundary, riding the current ----------
     Exit: power4.in over exitDur (0.34 s) across `travel` (12 % of the frame), opacity power3.in to 0
     so the card is still ~27 % present one frame before the cut and gone on it (stamp form). Entry:
     ignites at inOp (0.35) `travel` off-centre and decelerates on power4.out over entryDur (0.42 s,
     entry >= exit). fadeFrac < 1 shortens the fade to that fraction of the exit (hand form, 0.3 =
     "gone by 30 % of the travel") — only for word cascades where the next word already moves. */
  const CUT_CURVE = { axis: 'x', dir: -1, travel: TRAVEL, entryTravel: TRAVEL, exitDur: 0.34, entryDur: 0.42,
    fadeFrac: 1, fadeEase: EP3I, inOp: 0.35, blur: 0 };
  function cutCurve(t, cut, o) {
    const p = Object.assign({}, CUT_CURVE, o || {});
    if (t < cut - p.exitDur || t >= cut + p.entryDur) return { out: t < cut ? rest() : gone(), in: t < cut ? gone() : rest(), phase: 'idle' };
    if (t < cut) {
      const u = rmp(t, cut - p.exitDur, cut), e = EP4I(u), d = p.dir * p.travel * e;
      const fu = rmp(u, 0, p.fadeFrac), op = 1 - p.fadeEase(fu);
      return { out: Object.assign(rest(), axisXY(p.axis, d), { op, blur: p.blur * e, visible: op > VIS }), in: gone(), phase: 'before' };
    }
    const u = rmp(t, cut, cut + p.entryDur), e = EP4O(u), d = -p.dir * p.entryTravel * (1 - e);
    return { out: gone(), in: Object.assign(rest(), axisXY(p.axis, d), { op: lerp(p.inOp, 1, e), blur: p.blur * (1 - e), visible: true }), phase: 'after' };
  }

  /* ---------- 2/3. zoom-through (push, z+1) and inverse zoom-through (pull, z-1) ----------
     Push: exit scale 1 -> 1.2 on power3.in over 0.2 s, blur 0 -> blur px on the same curve, opacity on
     its own LINEAR fade to 0.15; hard swap; entry 0.75 -> 1 on expo.out over 0.5 s from 0.15 opacity.
     Pull (arrival beats only): 1 -> 0.8 then 1.25 -> 1, ~0.7 s split 30/70. blur: 10 px for text,
     18 px for a full-frame surface (never more). d(scale)/dt keeps one sign across the cut. */
  const ZOOM = { exitDur: 0.2, entryDur: 0.5, blur: 10, floor: 0.15, exitTo: 1.2, entryFrom: 0.75 };
  const ZOOM_INV = { exitDur: 0.21, entryDur: 0.49, blur: 10, floor: 0.15, exitTo: 0.8, entryFrom: 1.25 };
  function zoomSeam(t, cut, p) {
    if (t < cut - p.exitDur || t >= cut + p.entryDur) return { out: t < cut ? rest() : gone(), in: t < cut ? gone() : rest(), phase: 'idle' };
    if (t < cut) {
      const u = rmp(t, cut - p.exitDur, cut), e = EP3I(u), op = lerp(1, p.floor, u);
      return { out: Object.assign(rest(), { s: lerp(1, p.exitTo, e), blur: p.blur * e, op, visible: op > VIS }), in: gone(), phase: 'before' };
    }
    const u = rmp(t, cut, cut + p.entryDur), e = EXPO_O(u);
    return { out: gone(), in: Object.assign(rest(), { s: lerp(p.entryFrom, 1, e), blur: p.blur * (1 - e), op: lerp(p.floor, 1, e), visible: true }), phase: 'after' };
  }
  const zoomThrough = (t, cut, o) => zoomSeam(t, cut, Object.assign({}, ZOOM, o || {}));
  const inverseZoom = (t, cut, o) => zoomSeam(t, cut, Object.assign({}, ZOOM_INV, o || {}));

  /* ---------- 2b. combined lateral + pull ("both shrink") ----------
     For a beat that must land on the whole screen (establish rule) after a pushed-in beat: the outgoing
     slides 12 % on the current and pulls 1 -> 0.92, the incoming arrives at 1.08 and retracts to 1.
     Both sides shrink, so the z sign agrees and the x vector rides the current. */
  const COMBINED = Object.assign({}, CUT_CURVE, { exitTo: 0.92, entryFrom: 1.08 });
  function combined(t, cut, o) {
    const p = Object.assign({}, COMBINED, o || {}), st = cutCurve(t, cut, p);
    if (st.phase === 'before') st.out.s = lerp(1, p.exitTo, EP4I(rmp(t, cut - p.exitDur, cut)));
    if (st.phase === 'after') st.in.s = lerp(p.entryFrom, 1, EP4O(rmp(t, cut, cut + p.entryDur)));
    return st;
  }

  /* ---------- 5. rack-focus blur-cut: the one seam meant to be seen ----------
     Same surface, new state. The outgoing stays fully opaque, defocuses to `peak` (8–12 px, never
     > 18) with ~1.06 lens breathing on power2.in; the swap lands at peak blur; the incoming refocuses
     on power2.out (entry >= exit), continuing the scale sign (1/scale -> 1) and the small lateral
     drift `dx` in the same direction. At most once per ~8 s, never mid-caption. */
  const RACK = { peak: 12, scale: 1.06, dx: 80, axis: 'x', dir: -1, exitDur: 0.30, entryDur: 0.36 };
  function rackFocus(t, cut, o) {
    const p = Object.assign({}, RACK, o || {});
    p.peak = Math.min(p.peak, 18);
    if (t < cut - p.exitDur || t >= cut + p.entryDur) return { out: t < cut ? rest() : gone(), in: t < cut ? gone() : rest(), phase: 'idle' };
    if (t < cut) {
      const e = EP2I(rmp(t, cut - p.exitDur, cut));
      return { out: Object.assign(rest(), axisXY(p.axis, p.dir * p.dx * e), { s: lerp(1, p.scale, e), blur: p.peak * e, op: 1, visible: true }), in: gone(), phase: 'before' };
    }
    const e = EP2O(rmp(t, cut, cut + p.entryDur));
    return { out: gone(), in: Object.assign(rest(), axisXY(p.axis, -p.dir * p.dx * (1 - e)), { s: lerp(1 / p.scale, 1, e), blur: p.peak * (1 - e), op: 1, visible: true }), phase: 'after' };
  }

  /* ---------- 4. waterfall cut: cut-the-curve per word (recreated text beats only) ----------
     Outgoing words leave in reading order, each 0.34 s power4.in across 12 % with a 0.18 s linear
     fade, staggered 0.022 s; the LAST word's fade ends 0.02 s before the cut so it still streaks when
     the first incoming word ignites. Incoming words start at the cut with gaps 0.05 s shrinking by
     0.84 per word, each 0.30 s power4.out from 0.35 opacity, pre-set 12 % off on the far side.
     Returns { out: [state…], in: [state…], phase }. */
  const WATERFALL = { axis: 'x', dir: -1, travel: TRAVEL, exitDur: 0.34, exitFade: 0.18, exitStagger: 0.022,
    lastFadeEnd: 0.02, entryDur: 0.30, inOp: 0.35, gap0: 0.05, decay: 0.84 };
  function waterfallCut(t, cut, nOut, nIn, o) {
    const p = Object.assign({}, WATERFALL, o || {});
    const outs = [], ins = [];
    const lastStart = cut - p.lastFadeEnd - p.exitFade;
    for (let i = 0; i < nOut; i++) {
      const st = lastStart - (nOut - 1 - i) * p.exitStagger;
      if (t < st) { outs.push(rest()); continue; }
      const u = rmp(t, st, st + p.exitDur), op = 1 - rmp(t, st, st + p.exitFade);
      const vis = t < cut && op > VIS;
      outs.push(Object.assign(rest(), axisXY(p.axis, p.dir * p.travel * EP4I(u)), { op: vis ? op : 0, visible: vis }));
    }
    let st = cut, gap = p.gap0;
    for (let i = 0; i < nIn; i++) {
      if (t < st) ins.push(Object.assign(gone(), axisXY(p.axis, -p.dir * p.travel)));
      else { const e = EP4O(rmp(t, st, st + p.entryDur)); ins.push(Object.assign(rest(), axisXY(p.axis, -p.dir * p.travel * (1 - e)), { op: lerp(p.inOp, 1, e), visible: true })); }
      st += gap; gap *= p.decay;
    }
    return { out: outs, in: ins, phase: t < cut ? 'before' : 'after', entryEnd: st - gap / p.decay + p.entryDur };
  }

  /* ---------- 6. waterfall entry: arrival cascade (snaps, never fades) ----------
     items = [{w:'heavy'|'word'|'light'|'frag', dy?, dur?}]: each element becomes visible on its start
     frame (opacity 0 -> 1, binary) and whips from `dy` below to rest on power4.out. Weight table
     (30 fps): heavy 70 px / 0.18 s then a 1-frame gap; word 45 px / 0.15 s overlapping 1 frame;
     light 40 px / 0.12 s overlapping 2 frames; frag (a split final word) 70 px / 0.16 s overlapping
     1 frame. nextStart = prevStart + prevDur - overlapFrames/30. The total stagger (first start to
     last start) is capped at `cap` (0.5 s): a longer group has its per-item delays tightened
     proportionally, durations untouched. One direction per cascade; key t0 to wt() so the wave lands
     with the spoken words. Returns [{y, visible, u, t0}] with .end and .stagger. */
  const WEIGHT = { heavy: { dy: 70, dur: 0.18, next: -1 }, word: { dy: 45, dur: 0.15, next: 1 },
    light: { dy: 40, dur: 0.12, next: 2 }, frag: { dy: 70, dur: 0.16, next: 1 } };
  function cascadeSchedule(t0, items, cap = 0.5) {
    let st = t0; const S = [];
    items.forEach(it => {
      const w = WEIGHT[it.w] || WEIGHT.word, dur = it.dur || w.dur;
      S.push({ t0: st, dur, dy: it.dy !== undefined ? it.dy : w.dy });
      st = st + dur - (it.next !== undefined ? it.next : w.next) * F;
    });
    const span = S.length ? S[S.length - 1].t0 - t0 : 0;
    if (cap && span > cap) S.forEach(s => { s.t0 = t0 + (s.t0 - t0) * cap / span; });
    S.end = S.length ? Math.max.apply(null, S.map(s => s.t0 + s.dur)) : t0;
    S.stagger = S.length ? S[S.length - 1].t0 - t0 : 0;
    return S;
  }
  function cascade(t, t0, items, o) {
    const dirSign = (o && o.from === 'above') ? -1 : 1, S = cascadeSchedule(t0, items, o && o.cap !== undefined ? o.cap : 0.5);
    const out = S.map(s => { const u = rmp(t, s.t0, s.t0 + s.dur), on = t >= s.t0;
      return { y: on ? dirSign * s.dy * (1 - EP4O(u)) : dirSign * s.dy, visible: on, u, t0: s.t0 }; });
    out.end = S.end; out.stagger = S.stagger; return out;
  }

  /* ---------- 7. nudge curve: slow-fast-slow group slide (no cut) ----------
     Three segments on one property: power3.in ramp (~10 % of the distance in ~20 % of the time), a
     LINEAR burst (~65 % in ~18 %, about twice the average speed — reveal new content here, the speed
     masks it), a power4.out tail (~25 % in ~62 %, >= 3x the ramp in time). Reference: 270 px in
     0.57 s = -30 @0.12 s, -210 @0.22 s, -270 @0.57 s. Returns the signed offset. */
  const NUDGE = { d: [0.10, 0.65, 0.25], t: [0.20, 0.18, 0.62] };
  function nudge(t, t0, dist, dur = 0.57, ratios = NUDGE) {
    const d = ratios.d, r = ratios.t, t1 = t0 + dur * r[0], t2 = t1 + dur * r[1], t3 = t0 + dur;
    if (t <= t0) return 0;
    if (t < t1) return dist * d[0] * EP3I(rmp(t, t0, t1));
    if (t < t2) return dist * (d[0] + d[1] * rmp(t, t1, t2));
    return dist * (d[0] + d[1] + d[2] * EP4O(rmp(t, t2, t3)));
  }
  /* which segment t falls in: 0 before, 1 ramp, 2 burst (reveal here), 3 tail, 4 settled */
  function nudgePhase(t, t0, dur = 0.57, ratios = NUDGE) {
    const r = ratios.t, t1 = t0 + dur * r[0], t2 = t1 + dur * r[1], t3 = t0 + dur;
    return t < t0 ? 0 : t < t1 ? 1 : t < t2 ? 2 : t < t3 ? 3 : 4;
  }

  /* ---------- carriers: one concrete object handed across the cut ----------
     carrier(t, cut, {from, to, lead, tail}) interpolates a rect {x,y,w,h}: in the `lead` (0.3 s)
     before the cut it covers the first third of the path on power2.in; after the cut it finishes on
     power2.out over `tail` (0.6 s). Speeds match at the cut exactly (2/3 of lead == 2·2/3 / tail at
     the defaults). Both the outgoing card and the incoming scene place the element from this rect;
     the gate tolerance for a carrier is 12 px centre / 5 % size at cut ± 1 frame. */
  function carrier(t, cut, o) {
    const lead = o.lead || 0.3, tail = o.tail || 0.6, split = o.split || 1 / 3, A = o.from, B = o.to;
    const u = t < cut ? split * EP2I(rmp(t, cut - lead, cut)) : split + (1 - split) * EP2O(rmp(t, cut, cut + tail));
    const r = { x: lerp(A.x, B.x, u), y: lerp(A.y, B.y, u), u, side: t < cut ? 'out' : 'in' };
    if (A.w !== undefined) { r.w = lerp(A.w, B.w, u); r.h = lerp(A.h, B.h, u); }
    return r;
  }
  /* cursorHandoff: the cursor as carrier — two waypoint legs for G.cursorAt-style schedules */
  function cursorHandoff(cut, from, to, o) {
    const lead = (o && o.lead) || 0.3, tail = (o && o.tail) || 0.6, split = (o && o.split) || 1 / 3;
    const mid = { x: lerp(from.x, to.x, split), y: lerp(from.y, to.y, split) };
    return { legA: { t0: cut - lead, t1: cut, from, to: mid, ease: 'power2.in' },
      legB: { t0: cut, t1: cut + tail, from: mid, to, ease: 'power2.out' },
      at: t => carrier(t, cut, { from, to, lead, tail, split }) };
  }
  /* morphRect: a container docks into the next layout — uniform scale + radius over 0.6–1.2 s;
     old content gone in the first ~40 %, new content in the last ~40 %, anchor pixel-identical. */
  function morphRect(t, t0, dur, A, B, rA = 0, rB = 0, ease = EP3O) {
    const u = ease(rmp(t, t0, t0 + dur));
    return { x: lerp(A.x, B.x, u), y: lerp(A.y, B.y, u), w: lerp(A.w, B.w, u), h: lerp(A.h, B.h, u), r: lerp(rA, rB, u),
      oldOp: 1 - rmp(u, 0, 0.4), newOp: rmp(u, 0.6, 1), u };
  }

  /* ---------- stillness before climax: the comma between action and result ----------
     comma(t, action, {hold: 0.45, dwell: 1.0}) — the result lands `hold` (0.3–0.75 s) after the
     action and must stay >= `dwell` (1 s, 2 s for a dramatic beat). dwellOK(resultAt, shotEnd). */
  function comma(t, action, o) {
    const hold = (o && o.hold) || 0.45, dwell = (o && o.dwell) || 1.0, resultAt = action + hold;
    return { resultAt, dwellEnd: resultAt + dwell, waiting: t >= action && t < resultAt, landed: t >= resultAt, u: rmp(t, action, resultAt) };
  }
  const dwellOK = (resultAt, shotEnd, dramatic) => shotEnd - resultAt >= (dramatic ? 2.0 : 1.0);

  /* ---------- idle, if unavoidable ----------
     Idle loops are banned as a way to fill time (name a route instead). When one is truly needed:
     amplitude 0.008–0.015 of scale (default 0.012), period 1.5–3 s, phase 0 at t0 (no jump), fades
     out over the last 20 % before t1 (a seam), scaled by 1/sqrt(N) concurrent idles. Returns scale. */
  function idle(t, t0, t1, o) {
    const amp = (o && o.amp) || 0.012, period = (o && o.period) || 2.2, N = (o && o.N) || 1;
    if (t < t0 || t >= t1) return 1;
    const fade = 1 - rmp(t, t1 - 0.2 * (t1 - t0), t1);
    return 1 + amp / Math.sqrt(N) * Math.sin(2 * Math.PI * (t - t0) / period) * fade;
  }

  /* ---------- the vector ledger ---------- */
  const VECTORS = {
    'x-1': 'the current (LEFT): next beat', 'x+1': 'against the current: needs a cause or a chapter',
    'y-1': 'reserved: elevation — a conclusion rises', 'y+1': 'descent: rare, needs a cause',
    'z+1': 'reserved: deeper into the same thought (zoom-through)', 'z-1': 'reserved: arrival — something bigger lands (inverse zoom)'
  };
  const RESERVED = ['y-1', 'z+1', 'z-1'];
  const CAUSES = ['click', 'chapter', 'impact'];
  const TECH = { 'cut-the-curve': cutCurve, 'zoom-through': zoomThrough, 'inverse zoom-through': inverseZoom,
    combined, 'rack-focus': rackFocus };
  /* shader seams (type 'gl'): no DOM transform here — the scene asks GL.cutTransition to draw the window;
     the ledger still owns the time so every gate treats it as a scheduled seam. split = share of dur before the cut. */
  const GL_SEAM = { dur: 0.3, split: 0.5 };
  const glWindow = r => { const d = r.dur === undefined ? GL_SEAM.dur : r.dur, s = r.split === undefined ? GL_SEAM.split : r.split; return { exitDur: d * s, entryDur: d * (1 - s) }; };
  const vkey = v => v.axis + (v.dir > 0 ? '+1' : '-1');

  /* ---------- v5.3: the joins of a film whose product camera is locked ----------
     dissolve  (type 'dissolve') for `dur` seconds (0.5; 0.3 to 0.8) that END on the cut the incoming picture fades in
               over the outgoing one, which stays fully opaque. The frame is then a straight mix of the two pictures:
               its brightness runs from one level to the other and never dips toward the stage ground, which is what two
               part-opaque layers over the ground do. Nothing is scaled, moved or blurred. Of the two layers the UPPER
               one carries the ramp: fading the upper layer in over an opaque lower one, or out over it, gives the same
               mix. A card lies above the footage lane, so a card that leaves fades out over the incoming shot and a card
               that arrives fades in over the outgoing one. A side with no selector, or with one of the lane's own
               (#camera, #camera-in, #clipWrap ...), is the footage lane: lib/footage.js draws that side, state() returns
               nothing for it, and offset() stays null, so a scene never fades its camera wrapper by mistake.
     cut       (type 'plain', technique 'cut') a plain cut inside a run, the same surface continuing. It has no window and
               writes nothing; the row declares the join. */
  const DISSOLVE = { dur: 0.5, min: 0.3, max: 0.8 };
  const JOIN_TOL = 0.05;                               // a ledger cut and a shot boundary this close are the same join
  /* the footage layer by the ids the scene template gives it: the camera wrapper (#camera, #camera-in) and the lane's own
     elements, with the In suffix of the second layer; a card whose id only starts the same way (#cameraCard) is a card */
  const FOOTAGE_SEL = /^#(camera|clipWrap|clipImg|pageView|pageDoc|pageImg)(In)?(?![A-Za-z0-9_])/;
  /* the shaders that scale or move the picture they are handed: the four programs of lib/shaders.js that displace their
     samples (crossWarp travels 18 % and zooms 12 %, slitScan slides its slices, chromaSplit zooms 1.5 % and parts the
     channels, warpDissolve bends both sides), and a scene's own shader named for a whip or a zoom. lightLeak, flashWhite
     and iris add light or mask the picture and leave every pixel of it where it was */
  const SHADER_MOVES = /^(whip|zoom|cinematic|crosswarp|slitscan|chromasplit|warpdissolve)/i;
  const selOf = v => (v && typeof v.selector === 'string' && v.selector ? v.selector : null);
  const namesFootage = sel => typeof sel === 'string' && FOOTAGE_SEL.test(sel);
  /* what a row is: its type, or what its technique says when the type is left out (or left at 'cut') */
  const kindOf = r => { const t = r.type, q = r.technique;
    if (t === 'dissolve' || (q === 'dissolve' && (t === undefined || t === 'cut'))) return 'dissolve';
    if (t === 'plain' || (q === 'cut' && (t === undefined || t === 'cut'))) return 'plain';
    return t || 'cut'; };
  const durOf = r => (r.dur === undefined ? DISSOLVE.dur : r.dur);
  function dissolve(t, cut, o) {
    const dur = o && o.dur !== undefined ? o.dur : DISSOLVE.dur, top = o && o.top === 'exit' ? 'exit' : 'entry';
    if (t < cut - dur || t >= cut) return { out: t < cut ? rest() : gone(), in: t < cut ? gone() : rest(), phase: 'idle', p: t < cut ? 0 : 1, top: top };
    const p = rmp(t, cut - dur, cut);
    return top === 'exit' ? { out: Object.assign(rest(), { op: 1 - p }), in: rest(), phase: 'before', p: p, top: top }
      : { out: rest(), in: Object.assign(rest(), { op: p }), phase: 'before', p: p, top: top };
  }
  const plainCut = (t, cut) => ({ out: t < cut ? rest() : gone(), in: t < cut ? gone() : rest(), phase: 'idle' });
  /* the two sides of a dissolve row: a card's selector, or null for the footage lane; and the side that carries the ramp
     (the one card when there is one; with two cards the row's `top`, the entry by default) */
  function dissolveSides(r) {
    const a = selOf(r.exit), b = selOf(r.entry), from = a && !namesFootage(a) ? a : null, to = b && !namesFootage(b) ? b : null;
    return { from: from, to: to, top: from && !to ? 'exit' : to && !from ? 'entry' : (r.top === 'exit' ? 'exit' : 'entry') };
  }
  /* the two layers of a join, for a reader that knows a hand-over row by its carrier (gates/seam_gate.py) */
  const layersOf = r => ({ out: selOf(r.exit) || '#camera', in: selOf(r.entry) || '#camera' });

  /* resolve a cut: a number, or an expression over P.<phase>, P.<phase>_end, wt('phase','word'[,n]),
     FILM.<key> and arithmetic. Anything else throws (a typo must never fall back silently).
     A cue word the phase does not say throws. An occurrence the phase does not reach (wt('ask','the',3) where "the" is said
     twice) fell back to the phase start in 5.2.6, and still does on a film without a camera policy. v5.3: on a film with
     one (film.json "product_camera", handed to the page as window.FILM_CFG) it throws too, when the timeline can say
     how often the word is spoken (TX.find, lib/timeline.js of 5.3). */
  function resolveCut(expr, TX, FILM) {
    if (typeof expr === 'number') return expr;
    let s = String(expr);
    const pol = root.FILM_CFG ? root.FILM_CFG.product_camera : undefined, strict = pol !== undefined && pol !== null;
    s = s.replace(/wt\(\s*'([^']+)'\s*,\s*'([^']+)'\s*(?:,\s*(\d+))?\s*\)/g, (m, ph, w, n) => {
      if (!TX) throw new Error('seam cut "' + expr + '" needs the timeline (TX)');
      const v = TX.wt(ph, w, n ? +n : 1);
      if (strict && typeof TX.find === 'function') {
        if (TX.find(ph, w, n ? +n : 1) < 0) {
          let said = 0; while (said < 99 && TX.find(ph, w, said + 1) >= 0) said++;
          throw new Error('seam cue wt(' + ph + ', ' + w + (n ? ', ' + n : '') + ') does not resolve' + (said ? ': the phase says the word ' + said + (said === 1 ? ' time' : ' times') : ''));
        }
      } else if (v === TX.P[ph] && !(TX.WORDS[ph] || []).some(x => TX.norm(x.w) === TX.norm(w))) throw new Error('seam cue wt(' + ph + ', ' + w + ') does not resolve');
      return String(v);
    });
    s = s.replace(/\bP\.([A-Za-z0-9_]+)/g, (m, k) => { if (!TX || TX.P[k] === undefined) throw new Error('seam cut "' + expr + '": unknown phase ' + k); return String(TX.P[k]); });
    s = s.replace(/\bFILM\.([A-Za-z0-9_]+)/g, (m, k) => { if (!FILM || typeof FILM[k] !== 'number') throw new Error('seam cut "' + expr + '": FILM.' + k + ' is not a number'); return String(FILM[k]); });
    if (!/^[\d.\s+\-*/()eE]+$/.test(s)) throw new Error('seam cut "' + expr + '" has unresolved tokens: ' + s);
    return Function('"use strict";return (' + s + ')')();
  }

  /* the footage shots a lint may look at: o.shots, else window.SHOTS (shots.js is loaded before the ledger is built, in
     the scene and in export_timeline.js); null when neither is there */
  const shotsOf = o => { const s = o && o.shots !== undefined ? o.shots : root.SHOTS; return Array.isArray(s) ? s.filter(x => x && typeof x.t0 === 'number') : null; };
  const endOf = s => (typeof s.t1 === 'number' ? s.t1 : Infinity);
  /* product_camera "locked": the product screen is shown whole and still, so no seam may scale or move the footage layer.
     A footage join is a plain cut inside a run or a dissolve; the card techniques stay on cards. */
  const MOVES = { 'cut-the-curve': 'slides and fades', 'zoom-through': 'scales and blurs', 'inverse zoom-through': 'scales and blurs',
    combined: 'slides and scales', 'rack-focus': 'blurs, scales and slides', waterfall: 'slides' };
  const LOCKED_HINT = '; with product_camera locked a footage join is a cut inside a run (technique "cut") or a dissolve (type "dissolve")';
  function lintLocked(R, o, errors, warnings) {
    const shots = shotsOf(o);
    R.forEach((r, i) => {
      const id = r.id || ('row ' + i), kind = kindOf(r);
      if (kind === 'cut') {
        const tech = r.technique || 'cut-the-curve', hit = [selOf(r.exit), selOf(r.entry)].filter(namesFootage);
        if (hit.length) errors.push(id + ': ' + tech + ' ' + (MOVES[tech] || 'moves') + ' the product screen (' + hit.join(', ') + ') through the cut' + LOCKED_HINT);
      } else if (kind === 'gl' && SHADER_MOVES.test(r.technique || '') && typeof r.cut === 'number') {
        const w = glWindow(r), t0 = r.cut - w.exitDur, t1 = r.cut + w.entryDur;
        if (!shots) warnings.push(id + ': the ' + r.technique + ' shader must not run over a product screen on a locked film (the shots are not loaded here, so this row was not checked)');
        else { const over = shots.filter(s => s.t0 < t1 && endOf(s) > t0);
          if (over.length) errors.push(id + ': the ' + r.technique + ' shader moves the product screen (' + over.map(s => s.clip).join(', ') + ') through the cut' + LOCKED_HINT); }
      }
    });
  }
  /* a dissolve the lane cannot draw is a plan fault, found here when the shots are known: the shot that fades in starts on
     the cut, and a shot is on screen for the whole window when footage is the side that leaves */
  function lintDissolves(R, o, errors, warnings) {
    const shots = shotsOf(o);
    if (!shots || !shots.length) return;
    R.forEach((r, i) => {
      if (kindOf(r) !== 'dissolve' || typeof r.cut !== 'number' || !isFinite(r.cut)) return;
      const id = r.id || ('row ' + i), sd = dissolveSides(r), d = durOf(r), open = +(r.cut - d).toFixed(3);
      let b = null;
      if (!sd.to) {
        b = shots.filter(s => Math.abs(s.t0 - r.cut) <= JOIN_TOL + 1e-9).sort((p, q) => Math.abs(p.t0 - r.cut) - Math.abs(q.t0 - r.cut))[0] || null;
        if (!b) errors.push(id + ': no footage shot starts within ' + JOIN_TOL + ' s of the cut (' + r.cut + ' s); a dissolve into footage fades in the shot that starts there (key the cut and the shot to one expression, or name the card that arrives in entry.selector)');
        else if (Math.abs(b.t0 - r.cut) > 0.002) warnings.push(id + ': the cut (' + r.cut + ' s) and the start of ' + b.clip + ' (' + (+b.t0.toFixed(3)) + ' s) differ; the picture follows the shot and the guard window follows the cut: key both to one expression');
      }
      const a = sd.from ? null : shots.find(s => s !== b && s.t0 <= open + 1e-6 && endOf(s) >= r.cut - JOIN_TOL - 1e-9) || null;
      if (!sd.from && !a)
        errors.push(id + ': no footage shot is on screen for the whole dissolve (' + open + ' to ' + r.cut + ' s); name the card that leaves in exit.selector, or shorten dur');
      /* the lane draws both shots of a footage-to-footage dissolve inside one frame: the window of a staged shot, or the whole stage */
      if (a && b && !!a.staged !== !!b.staged)
        errors.push(id + ': ' + (a.staged ? a.clip : b.clip) + ' is staged and ' + (a.staged ? b.clip : a.clip) + ' fills the frame; the lane draws both shots of a dissolve in one frame, so it cannot join the two (put a card between them, or stage both)');
    });
  }

  /* validate the plan (no DOM, no frames): returns {ok, errors[], warnings[]}
     o: {policy (film.json product_camera; default window.FILM_CFG.product_camera), shots (default window.SHOTS)} */
  function validate(rows, o) {
    const errors = [], warnings = [], R = rows.slice().sort((a, b) => a.cut - b.cut), seen = {}, techs = new Set(), spent = {};
    R.forEach((r, i) => {
      const id = r.id || ('row ' + i), type = kindOf(r);
      if (typeof r.cut !== 'number' || !isFinite(r.cut)) errors.push(id + ': cut is not resolved to seconds');
      if (seen[r.cut]) errors.push(id + ': duplicate cut time ' + r.cut); seen[r.cut] = 1;
      if (type === 'dissolve') {
        const d = durOf(r);
        if (r.technique !== undefined && r.technique !== 'dissolve') errors.push(id + ': a dissolve row carries technique "dissolve" (got "' + r.technique + '")');
        if (!(typeof d === 'number' && d >= DISSOLVE.min - 1e-9 && d <= DISSOLVE.max + 1e-9)) errors.push(id + ': dissolve dur ' + JSON.stringify(d) + ' is outside ' + DISSOLVE.min + '–' + DISSOLVE.max + ' s (shorter reads as a stumble, longer as a slow fade)');
        if (r.top !== undefined && r.top !== 'exit' && r.top !== 'entry') errors.push(id + ': top is "exit" or "entry", the layer that lies above the other in the scene (got ' + JSON.stringify(r.top) + ')');
        /* a side is a card ({selector}) or the footage lane (the key left out): anything else would be read as the lane */
        ['exit', 'entry'].forEach(function (side) { const v = r[side];
          if (v !== undefined && v !== null && (typeof v !== 'object' || Array.isArray(v) || (v.selector !== undefined && typeof v.selector !== 'string')))
            errors.push(id + ': ' + side + ' names a card as {"selector": "#card"}, or is left out for the footage lane (got ' + JSON.stringify(v) + ')'); });
        techs.add('dissolve');
        return;
      }
      if (type === 'plain') {
        if (r.technique !== undefined && r.technique !== 'cut') errors.push(id + ': a plain row carries technique "cut" (got "' + r.technique + '")');
        return;
      }
      if (type === 'gl') {
        // a shader seam (lib/shaders.js GL.cutTransition): the two sides are textures, the window is the transition
        if (!r.technique) errors.push(id + ': gl rows name the transition in technique (chromaSplit, warpDissolve, lightLeak, flashWhite, iris, slitScan, crossWarp)');
        const d = r.dur === undefined ? GL_SEAM.dur : r.dur;
        if (!(d >= 0.1 && d <= 0.5)) errors.push(id + ': gl seam dur ' + d + ' s is outside 0.1–0.5 s (a transition over footage never exceeds half a second)');
        if (r.technique) techs.add('gl:' + r.technique);
        if (/^(whip|zoom|cinematic)/i.test(r.technique || '') && CAUSES.indexOf(r.cause) < 0) errors.push(id + ': a whip/zoom shader seam needs a cause (click | chapter | impact)');
        return;
      }
      if (type !== 'cut') { if (!r.carrier || !r.carrier.out || !r.carrier.in) errors.push(id + ': ' + type + ' rows need carrier {out, in}'); return; }
      if (!r.exit || !r.entry) { errors.push(id + ': needs exit and entry vectors'); return; }
      for (const side of ['exit', 'entry']) {
        const v = r[side];
        if (!/^[xyz]$/.test(v.axis || '')) errors.push(id + ': ' + side + '.axis must be x, y or z');
        if (v.dir !== 1 && v.dir !== -1) errors.push(id + ': ' + side + '.dir must be +1 or -1');
      }
      if (r.exit.axis !== r.entry.axis) errors.push(id + ': exit/entry axis differ (' + r.exit.axis + ' vs ' + r.entry.axis + ') — fix the plan, not the ease');
      else if (r.exit.dir !== r.entry.dir) errors.push(id + ': exit/entry direction mirrored on ' + r.exit.axis + ' — fix the plan, not the ease');
      if (r.technique) techs.add(r.technique);
      if (r.technique === 'inverse zoom-through' && !(r.entry.axis === 'z' && r.entry.dir === -1)) errors.push(id + ': inverse zoom-through is z-1 (pull) by definition');
      if (r.technique === 'zoom-through' && !(r.entry.axis === 'z' && r.entry.dir === 1)) errors.push(id + ': zoom-through is z+1 (push) by definition');
      const k = vkey(r.entry);
      if (RESERVED.indexOf(k) >= 0) { const act = r.act || 'film'; (spent[act] = spent[act] || []).push(id + ' ' + k); }
      const prev = R.slice(0, i).reverse().find(q => kindOf(q) === 'cut' && q.exit && q.entry);
      if (prev && prev.entry.axis === r.entry.axis && prev.entry.dir === -r.entry.dir && CAUSES.indexOf(r.cause) < 0)
        errors.push(id + ': ping-pong — reverses ' + (prev.id || 'the previous seam') + ' on ' + r.entry.axis + ' without a cause (click | chapter | impact)');
    });
    if (techs.size > 3) warnings.push('transition budget: ' + techs.size + ' seam techniques (' + Array.from(techs).join(', ') + '); a film repeats 2–3');
    Object.keys(spent).forEach(act => { if (spent[act].length > 1) warnings.push('act "' + act + '" spends ' + spent[act].length + ' reserved vectors (' + spent[act].join('; ') + '); one per act'); });
    const policy = o && o.policy !== undefined ? o.policy : (root.FILM_CFG ? root.FILM_CFG.product_camera : undefined);
    if (policy === 'locked') lintLocked(R, o, errors, warnings);
    lintDissolves(R, o, errors, warnings);
    return { ok: !errors.length, errors, warnings };
  }

  /* build: resolve cuts, attach the technique function, keep the rows for state()/apply()/toJSON() */
  let LEDGER = { rows: [], current: 'x-1', fps: FPS };
  function build(ledger, TX, FILM) {
    const rows = (ledger.seams || ledger.rows || ledger).map((r, i) => {
      const row = Object.assign({}, r, { cut: +resolveCut(r.cut, TX, FILM || root.FILM).toFixed(3) });
      const kind = kindOf(row);
      if (kind === 'dissolve' || kind === 'plain') {                    // v5.3 joins: named by type, or by technique alone
        row.type = kind; row.id = row.id || ('seam ' + (i + 1));
        if (row.technique === undefined) row.technique = kind === 'dissolve' ? 'dissolve' : 'cut';
        return row;
      }
      row.type = row.type || 'cut'; row.id = row.id || ('seam ' + (i + 1));
      if (row.type === 'cut' && !row.technique) row.technique = 'cut-the-curve';
      if (row.type === 'cut' && row.technique !== 'waterfall' && !TECH[row.technique]) throw new Error(row.id + ': unknown technique ' + row.technique + ' (' + Object.keys(TECH).join(', ') + ', waterfall; a plain cut is technique "cut", a dissolve is type "dissolve")');
      return row;
    }).sort((a, b) => a.cut - b.cut);
    LEDGER = { rows, current: ledger.current || 'x-1', fps: ledger.fps || FPS, stage: ledger.stage || STAGE };
    return LEDGER;
  }
  /* per-row options passed to the technique function (ledger `opts` plus axis/dir from the entry vector) */
  const rowOpts = r => Object.assign({ axis: r.entry.axis, dir: r.entry.dir }, r.opts || {});
  function rowState(r, t) {
    if (r.type !== 'cut' || r.technique === 'waterfall') return null;
    return TECH[r.technique](t, r.cut, rowOpts(r));
  }
  /* state(t): { selector: layerState } for every layer inside an active seam window at t */
  function state(t) {
    const out = {};
    for (const r of LEDGER.rows) {
      if (r.type === 'dissolve') {                                       // only the card layers: the lane draws its own side
        const sd = dissolveSides(r), d = durOf(r), ds = dissolve(t, r.cut, { dur: d, top: sd.top });
        if (ds.phase === 'idle') {
          /* one frame on each side of the window the ledger still holds a card at its outside value: a card that arrives is
             not there in the frame before the window opens, a card that left is gone in the frame on the cut. A scene shows
             and hides its cards on the cue itself (t < P.ask); the ledger has that time rounded to the millisecond. Where the
             two differ and a frame falls between them, the card would stand at full opacity for that one frame */
          const f = 1 / (LEDGER.fps || FPS);
          if (sd.to && t < r.cut && t >= r.cut - d - f) out[sd.to] = Object.assign({ seam: r.id, side: 'in', opOnly: true }, gone());
          if (sd.from && t >= r.cut && t < r.cut + f) out[sd.from] = Object.assign({ seam: r.id, side: 'out', opOnly: true }, gone());
          continue;
        }
        if (sd.from) out[sd.from] = Object.assign({ seam: r.id, side: 'out', opOnly: true }, ds.out);
        if (sd.to) out[sd.to] = Object.assign({ seam: r.id, side: 'in', opOnly: true }, ds.in);
        continue;
      }
      const st = rowState(r, t); if (!st || st.phase === 'idle') continue;
      if (r.exit && r.exit.selector) out[r.exit.selector] = Object.assign({ seam: r.id, side: 'out' }, st.out);
      if (r.entry && r.entry.selector) out[r.entry.selector] = Object.assign({ seam: r.id, side: 'in' }, st.in);
    }
    return out;
  }
  const offset = (t, selector) => state(t)[selector] || null;
  /* glSeams(): [{id, at, dur, name, cause}] — what a scene hands to GL.cutTransition, straight from the ledger */
  function glSeams() {
    return LEDGER.rows.filter(r => r.type === 'gl').map(r => { const w = glWindow(r); return { id: r.id, at: +(r.cut - w.exitDur).toFixed(3), dur: +(w.exitDur + w.entryDur).toFixed(3), split: r.split === undefined ? GL_SEAM.split : r.split, name: r.technique, cause: r.cause, opts: r.opts || {} }; });
  }
  /* one ledger row as export_timeline.js writes it. A dissolve keeps its window (t0 = cut - dur, t1 = cut) and its dur; a
     plain cut has no window. Both carry `carrier`, the two layers of the join. */
  function rowOut(r) {
    if (r.type === 'plain') return { id: r.id, cut: r.cut, type: r.type, technique: r.technique, exit: r.exit, entry: r.entry, carrier: layersOf(r), cause: r.cause, act: r.act };
    if (r.type === 'dissolve') { const d = durOf(r);
      return { id: r.id, cut: r.cut, t0: +(r.cut - d).toFixed(3), t1: r.cut, type: r.type, technique: r.technique, dur: d,
        exit: r.exit, entry: r.entry, carrier: layersOf(r), cause: r.cause, act: r.act }; }
    const p = r.type === 'gl' ? glWindow(r) : r.type !== 'cut' ? { exitDur: 0, entryDur: 0 } : r.technique === 'waterfall' ? WATERFALL
      : r.technique === 'rack-focus' ? RACK : /zoom/.test(r.technique) ? (r.technique === 'zoom-through' ? ZOOM : ZOOM_INV) : CUT_CURVE;
    const o = Object.assign({}, p, r.opts || {});
    return { id: r.id, cut: r.cut, t0: +(r.cut - o.exitDur).toFixed(3), t1: +(r.cut + o.entryDur).toFixed(3), type: r.type, technique: r.technique,
      exit: r.exit, entry: r.entry, carrier: r.carrier, cause: r.cause, act: r.act };
  }
  /* the windows in which a seam owns the picture (highlights and plates keep out of them); a plain cut has none */
  function windows() { return LEDGER.rows.filter(r => r.type !== 'plain').map(rowOut); }
  /* dissolves(): [{id, cut, t0, t1, dur, from, to, top}] — what lib/footage.js draws; from / to are 'footage' or a card's selector */
  function dissolves() {
    return LEDGER.rows.filter(r => r.type === 'dissolve').map(r => { const sd = dissolveSides(r), d = durOf(r);
      return { id: r.id, cut: r.cut, t0: +(r.cut - d).toFixed(3), t1: r.cut, dur: d, from: sd.from || 'footage', to: sd.to || 'footage', top: sd.top }; });
  }
  const toJSON = () => ({ current: LEDGER.current, fps: LEDGER.fps, seams: LEDGER.rows.map(rowOut) });

  /* ---------- DOM (browser only) ---------- */
  /* applyLayer(el, st): transform/opacity/filter from a state. Blur sits on the element and opacity on
     it too; when a layer has children that fade separately put the blur on the wrapper (headless Chrome
     composites blur + opacity on one element badly in some versions — keep windows short). Idempotent:
     the computed strings are cached on the element. */
  function applyLayer(el, st) {
    if (!el || !st) return;
    /* a dissolve owns the opacity of a card and nothing else, and writes it on every call: the scene writes the card's
       own opacity each frame too, and a cold seek draws one time twice, so a cached string would be skipped there */
    if (st.opOnly) { const o1 = st.visible === false ? '0' : clamp(st.op === undefined ? 1 : st.op, 0, 1).toFixed(3); el.style.opacity = o1; el.__seamOp = o1; return; }
    const tf = (st.x || st.y) || (st.s !== undefined && Math.abs(st.s - 1) > 1e-4)
      ? 'translate(' + (st.x || 0).toFixed(2) + 'px,' + (st.y || 0).toFixed(2) + 'px) scale(' + (st.s === undefined ? 1 : st.s).toFixed(4) + ')' : 'none';
    const op = st.visible === false ? '0' : clamp(st.op === undefined ? 1 : st.op, 0, 1).toFixed(3);
    const fl = st.blur > 0.05 ? 'blur(' + st.blur.toFixed(1) + 'px)' : 'none';
    if (el.__seamTf !== tf) { el.style.transform = tf; el.__seamTf = tf; }
    if (el.__seamOp !== op) { el.style.opacity = op; el.__seamOp = op; }
    if (el.__seamFl !== fl) { el.style.filter = fl; el.__seamFl = fl; }
  }
  /* apply(t, skip): write every active layer; `skip` lists selectors the scene composes itself (#camera) */
  function apply(t, skip) {
    if (typeof document === 'undefined') return {};
    const S = state(t), sk = skip || [];
    Object.keys(S).forEach(sel => { if (sk.indexOf(sel) >= 0) return; const el = document.querySelector(sel); if (el) applyLayer(el, S[sel]); });
    return S;
  }

  const SEAM = { clamp, rmp, lerp, EP2I, EP2O, EP3I, EP3O, EP4I, EP4O, EXPO_O, BACK_O, EASES, STAGE, TRAVEL, VIS, FPS,
    CUT_CURVE, ZOOM, ZOOM_INV, COMBINED, RACK, WATERFALL, WEIGHT, NUDGE, VECTORS, RESERVED, CAUSES,
    cutCurve, zoomThrough, inverseZoom, combined, rackFocus, waterfallCut, cascade, cascadeSchedule, nudge, nudgePhase,
    carrier, cursorHandoff, morphRect, comma, dwellOK, idle,
    GL_SEAM, glSeams, resolveCut, validate, build, state, offset, windows, toJSON, applyLayer, apply, ledger: () => LEDGER,
    DISSOLVE, JOIN_TOL, FOOTAGE_SEL, SHADER_MOVES, dissolve, plainCut, dissolves, dissolveSides, kindOf, namesFootage, selftest };
  root.SEAM = SEAM;

  /* ---------- selftest (node): a 5.2.6 ledger is read exactly as before; the dissolve, the plain cut and the locked lint
     behave as documented ---------- */
  /* every row kind 5.2.6 knew, on a fictional film: build, validate, the windows, the shader rows, the export, the state of
     every layer on every frame, the DOM writes of apply(), and the free helpers. LEGACY_SHA was taken from the 5.2.6 file. */
  const LEGACY_SHA = 'aaafbd783217f803019fa521b932b43b642796c634ac04fc792f57a24307d2b6';
  function legacySweep(SEAM) {
    const crypto = require('crypto'), h = crypto.createHash('sha256');
    const r6 = v => (typeof v === 'number' ? +v.toFixed(6) : v);
    const flat = o => JSON.stringify(o, (k, v) => r6(v));
    const norm = s => String(s).toLowerCase().replace(/[^a-z0-9]/g, '');
    const TXf = { P: { title: 3.2, ask: 14.0, ask_end: 19.6, answer: 20.0, close: 29.5 },
      WORDS: { ask: [{ w: 'Ask', t: 0.1 }, { w: 'the', t: 0.5 }, { w: 'question', t: 1.4 }, { w: 'the', t: 2.2 }] }, norm: norm,
      wt: function (ph, w, n) { let k = 0; for (const x of (TXf.WORDS[ph] || [])) if (norm(x.w) === norm(w) && ++k === (n || 1)) return TXf.P[ph] + x.t; return TXf.P[ph]; } };
    const FILMf = { openEnd: 4.0, dive: 6.5, label: 'x' };
    const X = sel => ({ selector: sel, axis: 'x', dir: -1 }), Z = (sel, d) => ({ selector: sel, axis: 'z', dir: d });
    const ledger = { current: 'x-1', fps: 30, stage: [1280, 720], seams: [
      { id: 'hook->title', cut: 'P.title', technique: 'cut-the-curve', act: 'open', exit: X('#hookCard'), entry: X('#titleCard') },
      { id: 'title->nb', type: 'match-cut', cut: 'FILM.openEnd', act: 'demo', cause: 'chapter', carrier: { out: '#titleCard', in: '#reveals' } },
      { cut: "wt('ask','question') - 0.4", act: 'demo', exit: X('#camera'), entry: X('#camera-in') },
      { id: 'q->detail', cut: 'P.ask_end', technique: 'zoom-through', act: 'demo', cause: 'click', exit: Z('#camera', 1), entry: Z('#camera-in', 1), opts: { blur: 18 } },
      { id: 'detail->card', cut: 'P.answer + 2.2', technique: 'inverse zoom-through', act: 'proof', cause: 'impact', exit: Z('#camera', -1), entry: Z('#r1Card', -1) },
      { id: 'card->recap', cut: 24.0, technique: 'rack-focus', act: 'recap', cause: 'chapter', exit: X('#r1Card'), entry: X('#recapCards'), opts: { peak: 10 } },
      { id: 'recap->words', cut: 26.0, technique: 'waterfall', act: 'recap', exit: X('#recapCards'), entry: X('#wordsCard') },
      { id: 'words->both', cut: "wt('ask','the',2) + 11.3", technique: 'combined', act: 'close', exit: X('#wordsCard'), entry: X('#bothCard') },
      { id: 'answer->close', type: 'gl', technique: 'lightLeak', cut: 'P.close', dur: 0.4, split: 0.15, act: 'close', opts: { intensity: 0.45 } },
      { id: 'plain gl', type: 'gl', technique: 'chromaSplit', cut: 31.0 } ] };
    const L = SEAM.build(ledger, TXf, FILMf);
    h.update(flat(L));
    h.update(flat(SEAM.validate(SEAM.ledger().rows)));
    h.update(flat(SEAM.windows())); h.update(flat(SEAM.glSeams())); h.update(flat(SEAM.toJSON()));
    let frames = 0;
    for (let i = Math.round(2.5 * 30); i <= Math.round(32.0 * 30); i++) {
      const t = i / 30;
      h.update(t.toFixed(4) + '|' + flat(SEAM.state(t)) + '|' + flat(SEAM.offset(t, '#camera')) + '|' + flat(SEAM.offset(t, '#camera-in'))); frames++;
    }
    /* apply(): the strings written to a layer, on a fake DOM */
    const els = {}, mk = sel => (els[sel] = els[sel] || { style: {} });
    const had = Object.prototype.hasOwnProperty.call(global, 'document'), prev = global.document;
    global.document = { querySelector: mk };
    for (let i = Math.round(2.5 * 30); i <= Math.round(28.5 * 30); i += 2) {
      SEAM.apply(i / 30, ['#camera']);
      h.update(JSON.stringify(Object.keys(els).sort().map(k => [k, els[k].style.transform, els[k].style.opacity, els[k].style.filter])));
    }
    if (had) global.document = prev; else delete global.document;
    /* the plan lint on ledgers that must fail or warn */
    const row = (id, cut, more) => Object.assign({ id: id, cut: cut, type: 'cut', technique: 'cut-the-curve', exit: { axis: 'x', dir: -1 }, entry: { axis: 'x', dir: -1 } }, more || {});
    const bad = [
      [row('a', 5, { exit: { axis: 'y', dir: -1 } })],
      [row('a', 5, { exit: { axis: 'x', dir: 1 } })],
      [row('a', 5), row('b', 9, { exit: { axis: 'x', dir: 1 }, entry: { axis: 'x', dir: 1 } })],
      [row('a', 5), row('b', 9, { cause: 'click', exit: { axis: 'x', dir: 1 }, entry: { axis: 'x', dir: 1 } })],
      [row('a', 5), row('b', 5)],
      [row('a', NaN)],
      [row('a', 5, { exit: undefined })],
      [row('a', 5, { exit: { axis: 'q', dir: 2 }, entry: { axis: 'q', dir: 2 } })],
      [{ id: 'm', cut: 5, type: 'match-cut' }, { id: 'n', cut: 6, type: 'morph', carrier: { out: '#a', in: '#b' } }],
      [{ id: 'g', cut: 5, type: 'gl' }, { id: 'g2', cut: 6, type: 'gl', technique: 'iris', dur: 0.8 }, { id: 'g3', cut: 7, type: 'gl', technique: 'whipPan' }, { id: 'g4', cut: 8, type: 'gl', technique: 'zoomBlur', cause: 'impact' }],
      [row('a', 5, { technique: 'zoom-through' }), row('b', 9, { technique: 'inverse zoom-through' })],
      [row('a', 5, { technique: 'inverse zoom-through', exit: { axis: 'z', dir: -1 }, entry: { axis: 'z', dir: -1 } }), row('b', 9, { exit: { axis: 'y', dir: -1 }, entry: { axis: 'y', dir: -1 } })],
      ['cut-the-curve', 'rack-focus', 'combined', 'waterfall'].map((tq, i) => row('t' + i, 5 + 4 * i, { technique: tq, cause: 'chapter' })),
      []
    ];
    bad.forEach(function (rows) { h.update(flat(SEAM.validate(rows))); });
    /* cue expressions that must not resolve, and a technique nobody knows */
    const threw = f => { try { f(); return false; } catch (e) { return true; } };
    h.update(JSON.stringify(["wt('ask','banana')", 'P.nope', 'FILM.label', 'FILM.missing', 'alert(1)', 'P.title + x'].map(ex => threw(() => SEAM.resolveCut(ex, TXf, FILMf)))));
    h.update(JSON.stringify([SEAM.resolveCut(7, null, null), SEAM.resolveCut('P.title * 2 - (1 + 0.5) / 3', TXf, FILMf), SEAM.resolveCut("wt('ask', 'the', 2)", TXf, FILMf), SEAM.resolveCut('FILM.dive - 1e-1', TXf, FILMf)].map(r6)));
    h.update(String(threw(() => SEAM.build({ seams: [row('a', 5, { technique: 'star-wipe' })] }, TXf, FILMf))));
    /* the free helpers */
    const ts = []; for (let i = 0; i <= 60; i++) ts.push(9.2 + i / 30);
    h.update(flat(ts.map(t => [SEAM.cutCurve(t, 10), SEAM.cutCurve(t, 10, { axis: 'y', dir: 1, fadeFrac: 0.3, blur: 6 }), SEAM.zoomThrough(t, 10), SEAM.inverseZoom(t, 10, { blur: 18 }),
      SEAM.combined(t, 10), SEAM.rackFocus(t, 10, { peak: 30 }), SEAM.waterfallCut(t, 10, 4, 3), SEAM.cascade(t, 9.5, [{ w: 'heavy' }, { w: 'word' }, { w: 'light' }, { w: 'frag' }, { w: 'word', dy: 20, dur: 0.3 }]),
      SEAM.nudge(t, 9.6, 270), SEAM.nudgePhase(t, 9.6), SEAM.carrier(t, 10, { from: { x: 100, y: 80, w: 200, h: 60 }, to: { x: 700, y: 420, w: 320, h: 96 } }),
      SEAM.morphRect(t, 9.5, 0.9, { x: 0, y: 0, w: 400, h: 200 }, { x: 600, y: 300, w: 200, h: 100 }, 4, 16), SEAM.comma(t, 9.8), SEAM.idle(t, 9.4, 11.0), SEAM.dwellOK(9.8, 10.9), SEAM.dwellOK(9.8, 10.9, true)])));
    const cs = SEAM.cascadeSchedule(1, [{ w: 'heavy' }, { w: 'word' }, { w: 'word' }, { w: 'word' }, { w: 'word' }, { w: 'word' }, { w: 'light' }]);
    h.update(flat([cs, cs.end, cs.stagger, SEAM.cursorHandoff(10, { x: 10, y: 20 }, { x: 300, y: 400 }).legA, SEAM.cursorHandoff(10, { x: 10, y: 20 }, { x: 300, y: 400 }).at(10.2)]));
    h.update(flat([SEAM.STAGE, SEAM.TRAVEL, SEAM.VIS, SEAM.FPS, SEAM.CUT_CURVE.exitDur, SEAM.ZOOM, SEAM.ZOOM_INV, SEAM.RACK, SEAM.WATERFALL.exitDur, SEAM.WEIGHT, SEAM.NUDGE, SEAM.VECTORS, SEAM.RESERVED, SEAM.CAUSES, SEAM.GL_SEAM,
      Object.keys(SEAM.EASES), [0, 0.25, 0.5, 0.9, 1].map(x => Object.keys(SEAM.EASES).map(k => SEAM.EASES[k](x))), SEAM.BACK_O()(0.7)]));
    return { sha: h.digest('hex'), frames: frames };
  }
  function selftest() {
    const fails = []; let n = 0;
    const ok = (c, m) => { n++; if (!c) fails.push(m); }, near = (a, b, e) => Math.abs(a - b) <= (e || 1e-9);
    const S = SEAM, keep = LEDGER, own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
    const hadCfg = own(root, 'FILM_CFG'), prevCfg = root.FILM_CFG, hadShots = own(root, 'SHOTS'), prevShots = root.SHOTS;
    const setCfg = v => { if (v === undefined) delete root.FILM_CFG; else root.FILM_CFG = v; };
    delete root.SHOTS;
    /* 1. backward compatibility: a 5.2.6 ledger on a film with no product_camera key, with the key absent from the scene
       data, and on an establish-push film */
    setCfg(undefined);
    const sw = legacySweep(S);
    ok(sw.sha === LEGACY_SHA, 'a 5.2.6 ledger is read differently from 5.2.6: ' + sw.sha);
    setCfg({});
    ok(legacySweep(S).sha === LEGACY_SHA, 'a 5.2.6 ledger is read differently when the scene data carries no camera policy (window.FILM_CFG = {})');
    setCfg({ product_camera: 'establish-push' });
    ok(legacySweep(S).sha === LEGACY_SHA, 'a 5.2.6 ledger is read differently on an establish-push film');
    setCfg({ product_camera: 'locked' });
    ok(legacySweep(S).sha !== LEGACY_SHA, 'on a locked film the same ledger must be refused (its seams move the footage layer), so its sweep differs');
    setCfg(undefined);

    /* 2. the dissolve: the window ends on the cut, the outgoing side stays opaque, nothing is scaled, moved or blurred */
    const D = (t, o) => dissolve(t, 20, o);
    let st = D(19.49);
    ok(st.phase === 'idle' && st.out.visible && st.out.op === 1 && !st.in.visible, 'dissolve: before the window only the outgoing side shows');
    st = D(19.5);
    ok(st.phase === 'before' && st.out.op === 1 && st.in.op === 0 && st.in.visible, 'dissolve: the window opens 0.5 s before the cut with the incoming side at 0');
    st = D(19.75);
    ok(near(st.p, 0.5) && st.out.op === 1 && near(st.in.op, 0.5) && st.out.s === 1 && st.in.s === 1 && st.out.x === 0 && st.in.x === 0 && st.out.y === 0 && st.in.y === 0 && st.out.blur === 0 && st.in.blur === 0,
      'dissolve: half way the outgoing side is opaque, the incoming at 0.5, and neither is scaled, moved or blurred: ' + JSON.stringify(st));
    st = D(20);
    ok(st.phase === 'idle' && !st.out.visible && st.in.visible && st.in.op === 1, 'dissolve: on the cut the incoming side is alone');
    ok(near(D(19.9, { dur: 0.3 }).p, 2 / 3, 1e-9) && D(19.69, { dur: 0.3 }).phase === 'idle' && near(D(19.6, { dur: 0.8 }).p, 0.5, 1e-9), 'dissolve: dur sets the length of the window before the cut');
    /* the picture: layers composited over the stage ground G. over(top, bottom): top.op * top + (1 - top.op) * bottom */
    const mixIn = (A, B, G, s) => s.in.op * B + (1 - s.in.op) * (s.out.op * A + (1 - s.out.op) * G);       // the incoming layer lies above
    const mixOut = (A, B, G, s) => s.out.op * A + (1 - s.out.op) * (s.in.op * B + (1 - s.in.op) * G);      // the outgoing layer lies above
    let straight = true, same = true, mono = true;
    [[30, 240], [240, 30], [200, 200], [120, 121]].forEach(function (ab) {
      let prev = null;
      for (let i = 0; i <= 15; i++) {
        const t = 19.5 + i / 30, s1 = D(t), s2 = D(t, { top: 'exit' }), p = Math.min(1, i / 15);
        const v = t >= 20 ? ab[1] : mixIn(ab[0], ab[1], 8, s1), want = ab[0] * (1 - p) + ab[1] * p;
        if (!near(v, want, 1e-6)) straight = false;
        if (t < 20 && !near(mixOut(ab[0], ab[1], 8, s2), v, 1e-6)) same = false;
        if (prev !== null && (ab[1] >= ab[0] ? v < prev - 1e-9 : v > prev + 1e-9)) mono = false;
        prev = v;
      }
    });
    ok(straight && mono, 'dissolve: every frame is the straight mix of the two pictures, so the brightness runs from one level to the other and never dips');
    ok(same, 'dissolve: fading the upper layer out over the opaque incoming one (top: exit) gives the same frames');
    ok(near(mixIn(200, 200, 8, { out: { op: 0.5 }, in: { op: 0.5 } }), 152), 'the fault it replaces: two half-opaque layers over the ground dim a 200-level picture to 152');

    /* 3. ledger rows: how they are named, what they export, what the gates find */
    const TX = { P: { a: 5, b: 10, c: 15, d: 20, e: 25 }, WORDS: {}, norm: s => s, wt: () => 0 };
    const mk = rows => { S.build({ seams: rows }, TX, {}); return S.ledger().rows; };
    let rows = mk([{ id: 'j1', cut: 'P.b', type: 'dissolve', technique: 'dissolve' }, { id: 'j2', cut: 'P.c', technique: 'dissolve', dur: 0.3 }, { id: 'j3', cut: 'P.d', type: 'cut', technique: 'dissolve', dur: 0.8 },
      { id: 'k1', cut: 'P.a', technique: 'cut' }, { id: 'k2', cut: 'P.e', type: 'plain' }]);
    ok(rows.map(r => r.id + ':' + r.type + '/' + r.technique).join(' ') === 'k1:plain/cut j1:dissolve/dissolve j2:dissolve/dissolve j3:dissolve/dissolve k2:plain/cut',
      'build: a dissolve is named by its type or by its technique alone, and so is a plain cut: ' + rows.map(r => r.id + ':' + r.type + '/' + r.technique).join(' '));
    let W = S.windows();
    ok(W.length === 3 && W[0].id === 'j1' && W[0].t0 === 9.5 && W[0].t1 === 10 && W[0].cut === 10 && W[0].dur === 0.5 && W[1].t0 === 14.7 && W[1].t1 === 15 && W[2].t0 === 19.2 && W[2].t1 === 20,
      'windows: a dissolve window runs from cut - dur to the cut; a plain cut has none: ' + JSON.stringify(W.map(w => [w.id, w.t0, w.t1])));
    const NAMED = /dissolve|cross-?fade|xfade|time-?skip/i;
    ok(W.every(w => w.type !== 'gl' && NAMED.test(w.type + ' ' + w.technique) && typeof w.t0 === 'number' && typeof w.t1 === 'number' && w.t0 <= w.cut && w.cut <= w.t1),
      'windows: a dissolve row carries the name, the type and the window the shot-hygiene rows look for');
    let J = S.toJSON().seams;
    ok(J.length === 5 && J[0].id === 'k1' && J[0].type === 'plain' && J[0].technique === 'cut' && J[0].cut === 5 && !('t0' in J[0]) && !('t1' in J[0]) && J[1].t0 === 9.5,
      'export: a plain cut is written without a window, a dissolve with one: ' + JSON.stringify(J[0]));
    ok(J.every(r => r.carrier && r.carrier.out === '#camera' && r.carrier.in === '#camera'), 'export: both kinds carry the two layers of the join as carrier');
    ok(S.glSeams().length === 0 && S.dissolves().length === 3 && S.dissolves()[0].from === 'footage' && S.dissolves()[0].to === 'footage' && S.dissolves()[1].dur === 0.3, 'dissolves(): the rows the footage lane draws');
    let V = S.validate(rows);
    ok(V.ok && !V.errors.length && !V.warnings.length, 'validate: dissolve and plain rows need no vector and no carrier: ' + JSON.stringify(V));
    V = S.validate([{ id: 'raw', cut: 10, technique: 'dissolve' }, { id: 'raw2', cut: 12, technique: 'cut' }]);
    ok(V.ok, 'validate: rows that were not built are recognised the same way: ' + JSON.stringify(V.errors));

    /* 4. state(): the card carries the ramp, the lane's own side is left to the lane */
    mk([{ id: 'card->foot', cut: 10, type: 'dissolve', technique: 'dissolve', exit: { selector: '#titleCard' } },
      { id: 'foot->card', cut: 20, type: 'dissolve', technique: 'dissolve', entry: { selector: '#closeCard' } },
      { id: 'foot->foot', cut: 30, type: 'dissolve', technique: 'dissolve' },
      { id: 'named', cut: 40, type: 'dissolve', technique: 'dissolve', exit: { selector: '#camera' }, entry: { selector: '#camera-in' } },
      { id: 'cards', cut: 50, type: 'dissolve', technique: 'dissolve', exit: { selector: '#aCard' }, entry: { selector: '#bCard' } },
      { id: 'cards-x', cut: 60, type: 'dissolve', technique: 'dissolve', top: 'exit', exit: { selector: '#cCard' }, entry: { selector: '#dCard' } }]);
    const keys = t => Object.keys(S.state(t)).sort().join(',');
    let s = S.state(9.75);
    ok(keys(9.75) === '#titleCard' && near(s['#titleCard'].op, 0.5) && s['#titleCard'].side === 'out' && near(S.state(9.9)['#titleCard'].op, 0.2), 'state: a card that leaves fades out over the incoming shot (the card lies above the lane)');
    s = S.state(19.75);
    ok(keys(19.75) === '#closeCard' && near(s['#closeCard'].op, 0.5) && s['#closeCard'].side === 'in' && near(S.state(19.9)['#closeCard'].op, 0.8), 'state: a card that arrives fades in over the outgoing shot');
    ok(keys(29.75) === '' && keys(39.75) === '' && S.offset(39.75, '#camera') === null && S.offset(39.75, '#camera-in') === null,
      'state: between two footage shots nothing is returned, named or not, so a scene never fades its camera wrapper');
    s = S.state(49.75);
    ok(keys(49.75) === '#aCard,#bCard' && s['#aCard'].op === 1 && near(s['#bCard'].op, 0.5), 'state: between two cards the incoming one fades in over the opaque outgoing one');
    s = S.state(59.75);
    ok(near(s['#cCard'].op, 0.5) && s['#dCard'].op === 1, 'state: top: exit fades the outgoing card out over the opaque incoming one');
    ok(keys(9.49) === '' && keys(19.46) === '' && keys(20) === '' && keys(10 + 1 / 30) === '' && keys(29.49) === '' && keys(30) === '',
      'state: outside the window and its two guard frames the ledger writes nothing, and it never writes a footage side');
    const g1 = S.state(10)['#titleCard'], g2 = S.state(19.48)['#closeCard'], g3 = S.state(49.48), g4 = S.state(50);
    ok(keys(10) === '#titleCard' && g1.opOnly && g1.visible === false && g1.op === 0 && keys(10.02) === '#titleCard' && keys(19.48) === '#closeCard' && g2.opOnly && g2.visible === false && g2.op === 0
      && Object.keys(g3).join() === '#bCard' && g3['#bCard'].visible === false && Object.keys(g4).join() === '#aCard' && g4['#aCard'].visible === false,
      'state: in the frame on the cut a card that left is still held at 0, and in the frame before the window a card that arrives');
    /* a scene shows and hides a card on its cue as it is; the ledger has the cue rounded to the millisecond. A frame that
       falls between the two must not show the card whole: 1.7000000000000002 is rounded to 1.7, the time of frame 51, and
       4.9666 to 4.967, whose window opens 0.0004 s after the card is shown in frame 134 */
    S.build({ seams: [{ id: 'title->nb', cut: 'FILM.openEnd', type: 'dissolve', exit: { selector: '#titleCard' } }, { id: 'answer->close', cut: 'FILM.close', type: 'dissolve', entry: { selector: '#closeCard' } }] },
      TX, { openEnd: 1.7000000000000002, close: 4.9666 });
    const shown = function (sel, own) { const v = []; for (let i = 30; i <= 165; i++) { const t = i / 30, q = S.state(t)[sel]; v.push(q ? (q.visible === false ? 0 : q.op) : own(t)); } return v; };
    const tv = shown('#titleCard', t => (t < 1.7000000000000002 ? 1 : 0)), cv = shown('#closeCard', t => (t >= 4.9666 - 0.5 ? 1 : 0));
    ok(S.ledger().rows[0].cut === 1.7 && tv[51 - 30] === 0 && tv[49 - 30] > 0 && tv.every((v, i) => !i || v <= tv[i - 1] + 1e-9),
      'a card that leaves does not come back for one frame when its cue lies a hair after the rounded cut: ' + JSON.stringify(tv.slice(17, 24)));
    ok(S.ledger().rows[1].cut === 4.967 && cv[134 - 30] === 0 && cv[136 - 30] > 0 && cv.every((v, i) => !i || v >= cv[i - 1] - 1e-9),
      'a card that arrives is not shown whole for one frame before its window opens when its cue lies a hair before the rounded cut: ' + JSON.stringify(cv.slice(101, 108)));
    mk([{ id: 'card->foot', cut: 10, type: 'dissolve', technique: 'dissolve', exit: { selector: '#titleCard' } },
      { id: 'foot->card', cut: 20, type: 'dissolve', technique: 'dissolve', entry: { selector: '#closeCard' } },
      { id: 'foot->foot', cut: 30, type: 'dissolve', technique: 'dissolve' },
      { id: 'named', cut: 40, type: 'dissolve', technique: 'dissolve', exit: { selector: '#camera' }, entry: { selector: '#camera-in' } },
      { id: 'cards', cut: 50, type: 'dissolve', technique: 'dissolve', exit: { selector: '#aCard' }, entry: { selector: '#bCard' } },
      { id: 'cards-x', cut: 60, type: 'dissolve', technique: 'dissolve', top: 'exit', exit: { selector: '#cCard' }, entry: { selector: '#dCard' } }]);
    const DS = S.dissolves();
    ok(DS[0].from === '#titleCard' && DS[0].to === 'footage' && DS[0].top === 'exit' && DS[1].from === 'footage' && DS[1].to === '#closeCard' && DS[1].top === 'entry' && DS[3].from === 'footage' && DS[3].to === 'footage' && DS[5].top === 'exit',
      'dissolves(): which side is footage and which layer carries the ramp: ' + JSON.stringify(DS.map(d => [d.from, d.to, d.top])));
    const els = {}, hadDoc = own(global, 'document'), prevDoc = global.document;
    global.document = { querySelector: sel => (els[sel] = els[sel] || { style: {} }) };
    els['#titleCard'] = { style: { opacity: '1.000', transform: 'scale(1.02)' } };
    S.apply(9.75, ['#camera']);
    ok(els['#titleCard'].style.opacity === '0.500' && els['#titleCard'].style.transform === 'scale(1.02)' && els['#titleCard'].style.filter === undefined && !els['#camera'],
      'apply: a dissolve writes the opacity of the card and leaves its transform and filter alone: ' + JSON.stringify(els['#titleCard'].style));
    els['#titleCard'].style.opacity = '1.000';
    S.apply(9.75, ['#camera']);
    ok(els['#titleCard'].style.opacity === '0.500', 'apply: the opacity is written again when the same time is drawn twice (a cold seek does, after the scene wrote the card itself)');
    if (hadDoc) global.document = prevDoc; else delete global.document;

    /* 5. the plan lint of the two kinds */
    const dv = (row, o) => S.validate(mk([Object.assign({ id: 'x', cut: 10, type: 'dissolve', technique: 'dissolve' }, row)]), o);
    const one = (row, re, msg) => { const v = dv(row); ok(!v.ok && v.errors.length === 1 && re.test(v.errors[0]), msg + ': ' + JSON.stringify(v.errors)); };
    one({ dur: 0.2 }, /^x: dissolve dur 0\.2 is outside 0\.3–0\.8 s/, 'validate: a 0.2 s dissolve is refused');
    one({ dur: 1.0 }, /dur 1 is outside/, 'validate: a 1.0 s dissolve is refused');
    one({ dur: '0.5' }, /dur "0\.5" is outside/, 'validate: a dur that is not a number is refused');
    ok(dv({ dur: 0.3 }).ok && dv({ dur: 0.8 }).ok && dv({}).ok, 'validate: 0.3, 0.5 (the default) and 0.8 s pass');
    one({ top: 'above' }, /top is "exit" or "entry"/, 'validate: an unknown top is refused');
    one({ technique: 'crossfade' }, /carries technique "dissolve"/, 'validate: a dissolve row with another technique is refused');
    one({ exit: '#titleCard' }, /^x: exit names a card as \{"selector": "#card"\}/, 'validate: a side written as a string is refused, not read as the footage lane');
    ok(dv({ exit: { selector: '#titleCard' } }).ok && dv({ exit: null, entry: {} }).ok && !dv({ entry: { selector: 7 } }).ok && !dv({ entry: ['#closeCard'] }).ok, 'validate: a side of a dissolve is {selector}, or is left out');
    V = S.validate(mk([{ id: 'p', cut: 10, type: 'plain', technique: 'jump' }]));
    ok(!V.ok && /carries technique "cut"/.test(V.errors[0]), 'validate: a plain row with another technique is refused');
    V = S.validate(mk([{ id: 'p', cut: 10, technique: 'cut' }, { id: 'q', cut: 10, type: 'dissolve' }]));
    ok(!V.ok && /duplicate cut time 10/.test(V.errors.join(' ')), 'validate: two rows on one cut are still a fault');
    let threw = null;
    try { mk([{ id: 'w', cut: 5, technique: 'star-wipe' }]); } catch (e) { threw = e.message; }
    ok(threw && /unknown technique star-wipe/.test(threw) && /technique "cut"/.test(threw) && /type "dissolve"/.test(threw), 'build: an unknown technique still stops the build, and the message names the two new kinds: ' + threw);
    const vx = (sel, tech) => ({ selector: sel, axis: tech === 'zoom-through' || tech === 'inverse zoom-through' ? 'z' : 'x', dir: tech === 'zoom-through' ? 1 : -1 });
    const vrow = (id, cut, tech, a, b, more) => Object.assign({ id: id, cut: cut, technique: tech, cause: 'chapter', exit: vx(a, tech), entry: vx(b, tech) }, more || {});
    V = S.validate(mk([vrow('c1', 5, 'cut-the-curve', '#aCard', '#bCard'), { id: 'd', cut: 10, type: 'dissolve' }, { id: 'g', cut: 15, type: 'gl', technique: 'flashWhite' }, { id: 'p', cut: 20, technique: 'cut' }]));
    ok(V.ok && !V.warnings.length, 'budget: a card seam, a dissolve, one shader accent and plain cuts are three techniques (a plain cut is not counted): ' + JSON.stringify(V.warnings));
    V = S.validate(mk([vrow('c1', 5, 'cut-the-curve', '#aCard', '#bCard'), { id: 'd', cut: 10, type: 'dissolve' }, { id: 'g', cut: 15, type: 'gl', technique: 'flashWhite' }, vrow('r', 20, 'rack-focus', '#bCard', '#cCard')]));
    ok(V.ok && V.warnings.length === 1 && /transition budget: 4/.test(V.warnings[0]) && /dissolve/.test(V.warnings[0]), 'budget: a dissolve counts as one technique of the film');
    V = S.validate(mk([vrow('l', 5, 'cut-the-curve', '#aCard', '#bCard', { cause: undefined }), { id: 'd', cut: 10, type: 'dissolve', exit: { selector: '#bCard' }, entry: { selector: '#dCard' } },
      { id: 'p', cut: 12, technique: 'cut', exit: { selector: '#camera' }, entry: { selector: '#camera' } },
      Object.assign(vrow('r', 15, 'cut-the-curve', '#bCard', '#cCard', { cause: undefined }), { exit: { selector: '#bCard', axis: 'x', dir: 1 }, entry: { selector: '#cCard', axis: 'x', dir: 1 } })]));
    ok(!V.ok && V.errors.length === 1 && /^r: ping-pong — reverses l on x/.test(V.errors[0]), 'validate: a dissolve and a plain cut between two card seams do not hide a reversal without a cause: ' + JSON.stringify(V.errors));

    /* 6. the locked lint: every technique that scales or moves, on the footage layer and on cards */
    ['cut-the-curve', 'zoom-through', 'inverse zoom-through', 'combined', 'rack-focus', 'waterfall'].forEach(function (tech) {
      const out = mk([vrow('m', 10, tech, '#camera', '#r1Card')]), into = mk([vrow('m', 10, tech, '#aCard', '#camera-in')]), cards = mk([vrow('m', 10, tech, '#aCard', '#bCard')]);
      let v = S.validate(out, { policy: 'locked' });
      ok(!v.ok && v.errors.length === 1 && v.errors[0].indexOf('m: ' + tech + ' ') === 0 && /the product screen \(#camera\) through the cut/.test(v.errors[0]) && /technique "cut"/.test(v.errors[0]) && /type "dissolve"/.test(v.errors[0]),
        'locked: ' + tech + ' out of the footage layer is refused: ' + JSON.stringify(v.errors));
      v = S.validate(into, { policy: 'locked' });
      ok(!v.ok && v.errors.length === 1 && /\(#camera-in\)/.test(v.errors[0]), 'locked: ' + tech + ' into the footage layer is refused: ' + JSON.stringify(v.errors));
      ok(S.validate(cards, { policy: 'locked' }).ok, 'locked: ' + tech + ' between two cards passes');
      ok(S.validate(out, { policy: 'establish-push' }).ok && S.validate(out).ok && S.validate(out, { policy: null }).ok, tech + ' on the footage layer passes on an establish-push film and on a film with no key');
    });
    rows = mk([vrow('m', 10, 'cut-the-curve', '#camera', '#camera-in')]);
    V = S.validate(rows, { policy: 'locked' });
    ok(!V.ok && V.errors.length === 1 && /\(#camera, #camera-in\)/.test(V.errors[0]), 'locked: a seam with footage on both sides is one finding');
    setCfg({ product_camera: 'locked' });
    ok(!S.validate(rows).ok && S.validate(rows, { policy: 'establish-push' }).ok, 'locked: the policy is read from window.FILM_CFG, and an explicit option wins');
    setCfg(undefined);
    ok(S.validate(mk([vrow('m', 10, 'cut-the-curve', '#clipWrap', '#bCard')]), { policy: 'locked' }).ok === false && S.validate(mk([vrow('m', 10, 'cut-the-curve', '#pageView', '#bCard')]), { policy: 'locked' }).ok === false
      && S.validate(mk([vrow('m', 10, 'cut-the-curve', '#cameraCard', '#clipboardCard')]), { policy: 'locked' }).ok, "locked: the lane's own elements are the footage layer too; a card whose id only starts the same way is a card");
    V = S.validate(mk([{ id: 'mc', cut: 4, type: 'match-cut', carrier: { out: '#titleCard', in: '#reveals' } }, { id: 'd', cut: 10, type: 'dissolve' }, { id: 'p', cut: 20, technique: 'cut' },
      { id: 'd2', cut: 30, type: 'dissolve', exit: { selector: '#camera' }, entry: { selector: '#closeCard' } }]), { policy: 'locked' });
    ok(V.ok && !V.warnings.length, 'locked: a match-cut row, dissolves and a plain cut pass: ' + JSON.stringify(V));
    const SH = [{ clip: 'nb', t0: 4, t1: 14 }, { clip: 'q', t0: 14, t1: 20 }, { clip: 'answer', t0: 26, t1: 30 }];
    const gl = (tech, cut) => mk([{ id: 'w', cut: cut, type: 'gl', technique: tech, cause: 'impact', dur: 0.4 }]);
    V = S.validate(gl('whipPan', 14), { policy: 'locked', shots: SH });
    ok(!V.ok && /^w: the whipPan shader moves the product screen \(nb, q\) through the cut/.test(V.errors[0]), 'locked: a whip shader over two product screens is refused: ' + JSON.stringify(V.errors));
    ok(!S.validate(gl('zoomBlur', 20), { policy: 'locked', shots: SH }).ok, 'locked: a zoom shader out of a product screen is refused');
    ok(S.validate(gl('whipPan', 23), { policy: 'locked', shots: SH }).ok, 'locked: the same shader between two cards (no footage shot in its window) passes');
    ok(S.validate(gl('lightLeak', 14), { policy: 'locked', shots: SH }).ok && !S.validate(gl('lightLeak', 14), { policy: 'locked', shots: SH }).warnings.length, 'locked: a shader that neither whips nor zooms is not this rule');
    V = S.validate(gl('whipPan', 14), { policy: 'locked', shots: null });
    ok(V.ok && V.warnings.length === 1 && /not checked/.test(V.warnings[0]), 'locked: with no shots loaded a whip shader is a warning that says it was not checked');
    ok(S.validate(gl('whipPan', 14), { shots: SH }).ok, 'a whip shader over footage passes on a film with no key');
    /* the shipped shaders: the four programs of lib/shaders.js that displace their samples, and the three that do not */
    ['crossWarp', 'slitScan', 'chromaSplit', 'warpDissolve'].forEach(function (tech) {
      const v = S.validate(gl(tech, 14), { policy: 'locked', shots: SH });
      ok(!v.ok && v.errors.length === 1 && v.errors[0].indexOf('w: the ' + tech + ' shader moves the product screen (nb, q) through the cut') === 0
        && S.validate(gl(tech, 23), { policy: 'locked', shots: SH }).ok && S.validate(gl(tech, 14), { shots: SH }).ok && S.validate(gl(tech, 14), { policy: 'establish-push', shots: SH }).ok,
        'locked: ' + tech + ' moves the picture it is handed, so it is refused over a product screen; between two cards, and on a film that is not locked, it passes: ' + JSON.stringify(v.errors));
    });
    ok(['lightLeak', 'flashWhite', 'iris'].every(tech => { const v = S.validate(gl(tech, 14), { policy: 'locked', shots: SH }); return v.ok && !v.warnings.length; }),
      'locked: lightLeak, flashWhite and iris leave the picture where it is and are not this rule');
    /* lib/shaders.js binds to the global object (window.GL); a project's scenes/lib holds it beside this file */
    let shipped = [];
    try { const hadGL = own(root, 'GL'), prevGL = root.GL; delete require.cache[require.resolve('./shaders.js')]; require('./shaders.js'); shipped = (root.GL && root.GL.TRANSITIONS) || [];
      if (hadGL) root.GL = prevGL; else delete root.GL; } catch (e) { shipped = []; }
    if (shipped.length) { const moved = shipped.filter(nm => SHADER_MOVES.test(nm)).sort().join(',');
      ok(shipped.length === 7 && moved === 'chromaSplit,crossWarp,slitScan,warpDissolve', 'locked: of the transitions lib/shaders.js ships, the four that displace the picture are the ones refused: ' + moved + ' of ' + shipped.join(',')); }

    /* 7. a dissolve the lane cannot draw is found when the shots are known */
    const jv = (row, shots) => S.validate(mk([Object.assign({ id: 'j', type: 'dissolve', technique: 'dissolve' }, row)]), { shots: shots });
    V = jv({ cut: 14 }, SH);
    ok(V.ok && !V.warnings.length, 'dissolve plan: footage to footage on the shot boundary passes: ' + JSON.stringify(V));
    V = jv({ cut: 15 }, SH);
    ok(!V.ok && V.errors.length === 1 && /^j: no footage shot starts within 0\.05 s of the cut \(15 s\)/.test(V.errors[0]), 'dissolve plan: a cut that is no shot boundary is refused: ' + JSON.stringify(V.errors));
    V = jv({ cut: 14.02 }, SH);
    ok(V.ok && V.warnings.length === 1 && /the cut \(14\.02 s\) and the start of q \(14 s\) differ/.test(V.warnings[0]), 'dissolve plan: a cut 0.02 s off the shot boundary is a warning: ' + JSON.stringify(V.warnings));
    V = jv({ cut: 4 }, SH);
    ok(!V.ok && V.errors.length === 1 && /no footage shot is on screen for the whole dissolve \(3\.5 to 4 s\)/.test(V.errors[0]), 'dissolve plan: footage to footage with nothing on the lane before the cut is refused: ' + JSON.stringify(V.errors));
    ok(jv({ cut: 4, exit: { selector: '#titleCard' } }, SH).ok && jv({ cut: 26, exit: { selector: '#r1Card' } }, SH).ok, 'dissolve plan: the same cut with the card that leaves named passes');
    ok(jv({ cut: 20, entry: { selector: '#r1Card' } }, SH).ok && !jv({ cut: 23, entry: { selector: '#r1Card' } }, SH).ok, 'dissolve plan: footage to a card needs a shot on screen for the window');
    V = jv({ cut: 14 }, [{ clip: 'a', t0: 13.8, t1: 14 }, { clip: 'q', t0: 14, t1: 20 }]);
    ok(!V.ok && /whole dissolve \(13\.5 to 14 s\)/.test(V.errors[0]) && jv({ cut: 14, dur: 0.3 }, [{ clip: 'a', t0: 13.6, t1: 14 }, { clip: 'q', t0: 14, t1: 20 }]).ok, 'dissolve plan: an outgoing shot shorter than the window is refused; a shorter dur fits');
    ok(jv({ cut: 15 }, undefined).ok && jv({ cut: 15 }, []).ok && jv({ cut: 15 }, null).ok, 'dissolve plan: with no shots loaded nothing is judged');
    const stg = (a, b) => [Object.assign({ clip: 'nb', t0: 4, t1: 14 }, a ? { staged: true } : {}), Object.assign({ clip: 'q', t0: 14, t1: 20 }, b ? { staged: true } : {})];
    V = jv({ cut: 14 }, stg(true, false));
    ok(!V.ok && V.errors.length === 1 && /^j: nb is staged and q fills the frame/.test(V.errors[0]) && /^j: q is staged and nb fills the frame/.test(jv({ cut: 14 }, stg(false, true)).errors[0])
      && jv({ cut: 14 }, stg(true, true)).ok && jv({ cut: 14, exit: { selector: '#aCard' } }, stg(false, true).slice(1)).ok,
      'dissolve plan: a staged shot and one that fills the frame cannot be joined by a dissolve; two staged shots can, and so can a card and a staged shot: ' + JSON.stringify(V.errors));
    root.SHOTS = SH;
    ok(!S.validate(mk([{ id: 'j', cut: 15, type: 'dissolve' }])).ok && S.validate(mk([{ id: 'j', cut: 14, type: 'dissolve' }])).ok, 'dissolve plan: the shots are read from window.SHOTS when none are handed over');
    delete root.SHOTS;

    /* 8. the film templates shipped beside this lib: each ledger builds, passes the locked lint with no warning, and puts
       nothing but a dissolve or a plain cut on the footage layer (a project's scenes/lib has no templates folder) */
    let templates = 0;
    try {
      const fs = require('fs'), path = require('path'), dir = path.resolve(__dirname, '..', 'templates', 'films');
      (fs.existsSync(dir) ? fs.readdirSync(dir).sort() : []).forEach(function (name) {
        const f = path.join(dir, name, 'seams.json');
        if (!fs.existsSync(f)) return;
        const led = JSON.parse(fs.readFileSync(f, 'utf8')), P = {};
        JSON.stringify(led.seams).replace(/\bP\.([A-Za-z0-9_]+)/g, function (m, k) { if (P[k] === undefined) P[k] = 10 * (Object.keys(P).length + 1); return m; });
        S.build(led, { P: P, WORDS: {}, norm: x => x, wt: () => 0 }, {});
        const R = S.ledger().rows, v = S.validate(R, { policy: 'locked', shots: null });
        const lane = R.filter(r => r.type !== 'gl' && (r.type === 'dissolve' || r.type === 'plain' ? !dissolveSides(r).from || !dissolveSides(r).to : [selOf(r.exit), selOf(r.entry)].some(namesFootage)));
        const used = Array.from(new Set(R.map(r => (r.type === 'gl' ? 'gl:' : '') + r.technique))).sort(), allowed = (led.allowed || []).slice().sort();
        ok(v.ok && !v.warnings.length && lane.length > 0 && lane.every(r => r.type === 'dissolve' || r.type === 'plain') && JSON.stringify(used) === JSON.stringify(allowed),
          'template ' + name + ': ' + JSON.stringify({ errors: v.errors, warnings: v.warnings, lane: lane.map(r => r.id + ' ' + r.technique), used: used, allowed: allowed }));
        templates++;
      });
    } catch (e) { ok(false, 'templates: ' + e.message); }

    /* 9. a cut keyed to an occurrence its phase does not reach ("the" is said twice in `ask`): it lands on the phase start on
       a film without a camera policy, as in 5.2.6, and stops the build on a film with one. The timeline is the one beside
       this file when it has find() (5.3), else a stand-in with the same rule. */
    const PHo = { total: 20, phases: [{ name: 'ask', start: 14, dur: 5 }] }, WDo = { ask: [{ w: 'Ask', t: 0.1 }, { w: 'the', t: 0.5 }, { w: 'question', t: 1.4 }, { w: 'the', t: 2.2 }] };
    let TXo = null;
    try { const hadTL = own(root, 'TL'), prevTL = root.TL, hadTX = own(root, 'TX'), prevTX = root.TX; TXo = require('./timeline.js').build(PHo, WDo);
      if (hadTL) root.TL = prevTL; else delete root.TL; if (hadTX) root.TX = prevTX; else delete root.TX; } catch (e) { TXo = null; }
    if (!TXo || typeof TXo.find !== 'function') {
      const nm = x => String(x).toLowerCase().replace(/[^a-z0-9]/g, ''), fnd = function (ph, w, k) { let c = 0; const L = WDo[ph] || []; for (let i = 0; i < L.length; i++) if (nm(L[i].w) === nm(w) && ++c === (k || 1)) return i; return -1; };
      TXo = { P: { ask: 14, ask_end: 19 }, WORDS: WDo, norm: nm, find: fnd, wt: function (ph, w, k) { const i = fnd(ph, w, k); return i < 0 ? 14 : 14 + WDo[ph][i].t; } };
    }
    const TXold = { P: TXo.P, WORDS: TXo.WORDS, norm: TXo.norm, wt: TXo.wt };       // a timeline from before 5.3: no find()
    const cutOf = function (ex, tx) { try { return S.resolveCut(ex, tx || TXo, {}); } catch (e) { return e.message; } };
    setCfg(undefined);
    ok(cutOf("wt('ask','the',3)") === 14 && near(cutOf("wt('ask','the',2)"), 16.2) && /does not resolve/.test(cutOf("wt('ask','banana')")),
      'no camera policy: an occurrence the phase does not reach lands on the phase start, as in 5.2.6, and a word it does not say still stops the build: ' + cutOf("wt('ask','the',3)"));
    setCfg({});
    ok(cutOf("wt('ask','the',3)") === 14, 'scene data that carries no camera policy (window.FILM_CFG = {}) is read the same way');
    ['locked', 'establish-push'].forEach(function (p) {
      setCfg({ product_camera: p });
      const msg = cutOf("wt('ask','the',3)");
      ok(typeof msg === 'string' && /^seam cue wt\(ask, the, 3\) does not resolve: the phase says the word 2 times$/.test(msg), p + ': an occurrence the phase does not reach stops the build, and the message says how often the word is spoken: ' + msg);
      ok(near(cutOf("wt('ask','the',2)"), 16.2) && near(cutOf("wt('ask','Ask')"), 14.1) && near(cutOf("wt('ask', 'question') - 0.4"), 15.0) && /^seam cue wt\(ask, banana\) does not resolve$/.test(cutOf("wt('ask','banana')")),
        p + ': a cue that resolves is read as before, and a word the phase does not say is named as before');
      ok(cutOf("wt('ask','the',3)", TXold) === 14, p + ': with a timeline from before 5.3 (no find) the 5.2.6 test stays in force');
    });
    let stopped = null;
    try { S.build({ seams: [{ id: 'q', cut: "wt('ask','the',3)", technique: 'cut' }] }, TXo, {}); } catch (e) { stopped = e.message; }
    ok(stopped && /does not resolve/.test(stopped), 'under a camera policy SEAM.build stops on such a cut: ' + stopped);
    setCfg(undefined);

    LEDGER = keep;
    if (hadCfg) root.FILM_CFG = prevCfg; else delete root.FILM_CFG;
    if (hadShots) root.SHOTS = prevShots; else delete root.SHOTS;
    return { ok: !fails.length, fails: fails, checks: n, legacy: sw, templates: templates };
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = SEAM;
    if (require.main === module) {
      if (process.argv.indexOf('--selftest') >= 0) { const r = selftest(); process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }
      else { process.stderr.write('usage: node seams.js --selftest\n'); process.exit(2); }
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
