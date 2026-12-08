/* camera.js — CAM: camera moves beyond the sine push, as pure functions of the film clock t (seconds).

   Additive to lib/grammar.js (G.camState / G.applyCam stay untouched) and to lib/footage.js (its shot fields
   keep their meaning; CAM only understands MORE of them). Nothing here reads the wall clock, nothing is
   random, and the only DOM writes are the documented apply* setters, each of which writes every property it
   owns on every call (seek-safe: a frame never depends on the frame before it).

   What it adds (numbers are the measured rules in references/camera-moves.md):
     eases       power2/3/4 out ('p2','p3','p4'), 'expo', in-eases for exits ('p2in','p3in','p4in'), inOut
                 ('p2io','p3io'), plus footage.js's 'io' (sine in-out) and 'out' (sine out, the default) — every
                 curve is read from the ONE ease table in lib/grammar.js (G.easeFn); GSAP names ('power3.inOut') work too
     pose        CAM.resolve(sh, t, ctx): s0/c0 + moves with named eases + revealOut + punches + caret follow
                 + idle drift + the stage clamp — a superset of footage.js camFor
     punch       CAM.punchTo / CAM.punchOut: 0.14–0.25 s power4.out hard reframe, <= +25 % scale, hold >= 0.8 s
     whip        CAM.whip: lateral smear hand-off between two real screens (nudge curve 10/65/25 over
                 20/18/62, blur 0 -> 18 -> 0 on 'X 0'); CAM.zoomThrough and CAM.connector are the other accents
     match cut   CAM.matchCut solves the incoming s0/c0 so a shared element lands on the same stage rect;
                 CAM.velocityMatch continues an in-progress move across the cut with a power2.out entry
     focus pull  CAM.focus / CAM.rack: blur + dim everything except a rect (blur 16, dim 0.55, never < 0.35)
     dolly zoom  CAM.dolly: perspective P(t) = subjectScale * d(t), rig translateZ(P - d); recreated cards only
     reveal out  sh.revealOut = {s0, c0, at, dur, ease:'expo'}: open tight, one outward pull, lock
     caret       CAM.followCaret / CAM.caretX: pin the typed caret at ~60 % of the frame, min()-continuous
     ladder      CAM.ladder / CAM.lint: pose ladder per shot + dwell / ease-law / verb-variety lint
     budget      CAM.fitScale / CAM.pushToFit / CAM.upsample / CAM.budget: 88 % headroom, upsample warn 1.6 fail 2.0
     idle        CAM.idle (Lissajous, ratio 1.3) and CAM.pushLong (ease window longer than the shot); on the footage
                 lane (#clipWrap) the idle is only a scale breath <= RULES.idle.footageMax — "footage never wobbles;
                 recreated layers never freeze" (a card may use the full amplitude)
     hit         CAM.hit: flash 0.55 -> 0 over 0.28 s, dressing settles to 0.75, +2 % snap
     streak      CAM.speed / CAM.streak / CAM.travelBlur: directional blur that rides the camera speed
     trace       CAM.trace: 30 fps camera curves + scheduled-motion windows for gates/motion_diag.py
     frames      CAM.frameIdx / CAM.stepHold: quantize stepped effects on the integer frame index
     policy      (v5.3) film.json "product_camera" decides what CAM.lint asks of a footage shot (numbers in CAM.POLICY):
                 locked           the whole recorded screen at scale 1: no establish, move (however slow), drift, idle,
                                  framed start, staging or entry accent, and no clip that is itself a part of the
                                  screen (a still or seq cut to a narrower crop, a page drawn without its chrome; a clip
                                  clips.json marks "broll": true is camera footage and may be cropped). A shot with
                                  allow_push: '<reason>' is exempt, is listed, and follows the establish-push rules; at
                                  most two per film.
                 establish-push   one establish plus at most one move per shot, no scale reversal inside a shot, no move
                                  on a shot under 3 s, and only the first shot of a run establishes (run = consecutive
                                  shots with the same `run` id, or with no id the same clip, less than 0.5 s apart).
                                  The establish is the leg `establish` wrote, or a first push-in written by hand on a
                                  shot that opens on the whole screen.
                 either           a scroll ends before its shot does, at most two highlights at once, no highlight that
                                  a guard window (a seam or dissolve) leaves under 0.2 s, none with no cue, no rect or
                                  an id used twice, none whose `until` word is spoken before it starts (it ends
                                  before it starts: the rule `highlight reversed`; such a highlight is not counted
                                  among those on screen at once and gets no window in the trace); a box, row or tag
                                  ends on the occurrence its `until` names (until: [phase, word, n]), in the trace
                                  and in the lane (lib/footage.js); the trace of a shot holds the two fades of a box,
                                  row or tag only when it is on screen in that shot, so one whose cue is spoken while
                                  no shot shows its clip (the warning `highlight off shot`) has no window either
                 key absent       none of the above: the film is linted and traced exactly as 5.2.6 did it (an `until`
                                  word is read at its first occurrence)

   Node CLI (same require() chain as export_timeline.js; run after gen_vo_multivoice.py every time):
     node scenes/lib/camera.js --curves scenes/timing_<name>_data.js scenes/shots.js broll/clips.js [--out out] [--fps 30]
                               [--policy locked|establish-push] [--film film.json]
       -> out/camera_curves.json  per-shot samples {t,s,cx,cy}, speed px/frame, windows of scheduled motion
       -> out/camera_report.json  pose ladder, lint items (WARN/FAIL), zoom budget per shot, seq schedules
       exit 1 when any lint item is a FAIL or any shot exceeds the zoom budget.
       The policy is --policy, else "product_camera" of film.json (--film, beside out/, beside scenes/, or the working
       folder). With a policy both files also carry it, each shot its staged / allow_push / run / time_lapse / scroll
       stops / page fade, and the report a `highlights` list (clip rects, windows, stage rects) for gates/highlight_gate.py.
     node scenes/lib/camera.js --selftest   -> JSON {ok, fails}; exit 0 ok / 1 fails (ease table parity, idle scoping, lint) */
(function (root) {
  'use strict';
  let G = root.G;
  /* node (CLI / selftest / export_timeline): grammar.js lives beside this file and binds to `window` */
  if (!G && typeof module !== 'undefined' && typeof require === 'function') { try { if (typeof root.window === 'undefined') root.window = root; require('./grammar.js'); G = root.G; } catch (e) { /* no grammar.js beside us: the check below says so */ } }
  G = G || {};
  if (typeof G.easeFn !== 'function') throw new Error('camera.js: load lib/grammar.js (v5, G.easeFn) before lib/camera.js — one ease table serves every lib');
  const clamp = G.clamp || ((x, a, b) => Math.max(a, Math.min(b, x)));
  const rmp = G.rmp || ((t, a, b) => clamp((t - a) / (b - a), 0, 1));
  const lerp = G.lerp || ((a, b, x) => a + (b - a) * x);
  const STAGE = [1280, 720];

  /* ---------- eases (u in 0..1): the short camera names are aliases into lib/grammar.js EASE_FN, read via G.easeFn ---------- */
  const EASE_GSAP = { out: 'sine.out',        // sine-out  (footage default)
                      io: 'sine.inOut',       // sine-in-out (footage 'io')
                      p2: 'power2.out', p3: 'power3.out', p4: 'power4.out',   // power3 = browser scroll; power4 = punch, dive, landing
                      expo: 'expo.out',       // reveal pull
                      p2in: 'power2.in', p3in: 'power3.in', p4in: 'power4.in', p2io: 'power2.inOut', p3io: 'power3.inOut', lin: 'linear' };
  const EASE = {}; Object.keys(EASE_GSAP).forEach(k => { EASE[k] = G.easeFn(EASE_GSAP[k]); });
  const EZ = EASE.out, EIO = EASE.io, P2 = EASE.p2, P3 = EASE.p3, P4 = EASE.p4, EXPO = EASE.expo, P2IN = EASE.p2in, P3IN = EASE.p3in, P4IN = EASE.p4in, P2IO = EASE.p2io, P3IO = EASE.p3io, LIN = EASE.lin;
  /* a GSAP ease string the grammar table knows ('power3.inOut', 'back.out(1.6)') -> function, else null */
  const gsapEase = e => { if (typeof e !== 'string' || e.indexOf('.') < 0) return null; try { return G.easeFn(e); } catch (err) { return null; } };
  const knownEase = e => typeof e === 'function' || !!EASE[e] || !!gsapEase(e);
  /* ease name or function -> function; unknown names fall back to the footage default (sine-out) */
  const easeOf = e => typeof e === 'function' ? e : (EASE[e] || gsapEase(e) || EZ);

  /* ---------- measured rules (defaults for every helper and for the lint) ---------- */
  const RULES = {
    punch: { dur: 0.22, durMin: 0.14, durMax: 0.25, maxGain: 0.25, hold: 0.8, gap: 1.0 },
    zoom: { durMin: 0.5, teleport: 0.8, durMax: 2.5, dwell: 1.0, heroDwell: 1.5, startAfter: 0.5 },
    headroom: 0.88,
    budget: { warn: 1.6, fail: 2.0, outW: 1920 },
    whip: { dur: 0.45, peak: 18, cap: 24, dist: [0.10, 0.65, 0.25], time: [0.20, 0.18, 0.62] },
    zoomThrough: { dur: 0.4, outScale: 2.2, inScale: 0.6, blur: 8, offset: 0.15 },
    connector: { stretch: 0.12, sx: 1.35, sy: 0.92, blur: 14, switchAt: 0.14, recover: 0.18 },
    focus: { blur: 16, soft: 8, heavy: 24, dim: 0.55, dimMin: 0.35, dur: 0.8, release: 0.3 },
    dolly: { d0: 1400, d0Min: 600, d0Max: 3000, ratio: 2, ratioMin: 1.1, ratioMax: 4, dur: 4 },
    idle: { ax: 5, ay: 2.5, ratio: 1.3, cycles: 1, ds: 0.01, footageMax: 0.01, footage: '#clipWrap, [data-footage]' },
    hit: { flash: 0.55, flashDur: 0.28, settle: 0.75, settleAt: 0.35, settleDur: 0.35, snap: 1.02, snapDur: 0.14 },
    streak: { peak: 18, cap: 20, min: 24 },
    seams: { maxKinds: 2, accentShare: 0.25 },
    onion: { samples: 9, maxSamples: 60, alphaLo: 0.14 }
  };
  /* ---------- camera policy (film.json "product_camera"): the numbers behind the policy rules of CAM.lint ----------
     Kept out of RULES on purpose: the camera report of a film with no policy stays byte-identical to 5.2.6. */
  const POLICY = {
    names: ['locked', 'establish-push'],
    locked: { scaleTol: 0.003, shiftPx: 0.5, maxAllowed: 2, reasonMin: 8 },
    pump: { moves: 1, minShot: 3.0, runGap: 0.5 },
    scroll: { pxs: 800 },
    hl: { maxAtOnce: 2 },
    lapse: { rate: 2.0 }
  };
  /* the active policy: an explicit option wins, else what the scene data says (window.FILM_CFG.product_camera, written from
     film.json). undefined = a film from before the key existed. */
  const policyOf = o => { const p = o && o.policy !== undefined ? o.policy : (root.FILM_CFG ? root.FILM_CFG.product_camera : undefined); return p === null ? undefined : p; };
  /* is a pose off the whole screen? (scale outside 1 +/- scaleTol, or the picture shifted by shiftPx or more) */
  const offWhole = p => Math.abs(p.s - 1) > POLICY.locked.scaleTol || Math.hypot(p.cx - STAGE[0] / 2, p.cy - STAGE[1] / 2) * p.s >= POLICY.locked.shiftPx;
  /* allow_push as a reason: a string of at least reasonMin characters that holds a letter, else '' */
  const reasonOf = v => { const s = typeof v === 'string' ? v.trim() : ''; return s.length >= POLICY.locked.reasonMin && /\p{L}/u.test(s) ? s : ''; };

  /* ---------- pose: {s, cx, cy} on the 1280x720 stage ---------- */
  /* the stage clamp applyCam performs (so budgets, curves and seams see the camera that is really rendered) */
  function clampPose(p, stage) {
    const W = (stage || STAGE)[0], H = (stage || STAGE)[1];
    if (p.s < 1.0005) return { s: 1, cx: W / 2, cy: H / 2 };
    const hw = W / 2 / p.s, hh = H / 2 / p.s;
    return { s: p.s, cx: clamp(p.cx, hw, W - hw), cy: clamp(p.cy, hh, H - hh) };
  }
  /* the moves a shot really runs: authored moves + the single revealOut pull (appended, abs) */
  function movesOf(sh) {
    const M = (sh.moves || []).slice();
    if (sh.revealOut) { const r = sh.revealOut; M.push({ t0: r.at, dur: r.dur, s: 1, c: [640, 360], ease: r.ease || 'expo', abs: true, reveal: true }); }
    return M;
  }
  function startPose(sh) {
    if (sh.revealOut) return { s: sh.revealOut.s0, cx: sh.revealOut.c0[0], cy: sh.revealOut.c0[1] };
    return { s: sh.s0 || 1, cx: (sh.c0 || [640, 360])[0], cy: (sh.c0 || [640, 360])[1] };
  }
  /* raw camera of a shot at t: same sequential-lerp semantics as footage.js camFor, plus named eases, revealOut,
     punches (moves with ease 'p4' / punch:true), drift. No clamp, no idle, no caret follow. */
  function pose(sh, t) {
    const p = startPose(sh); let s = p.s, cx = p.cx, cy = p.cy;
    for (const m of movesOf(sh)) { const u = easeOf(m.ease)(rmp(t, m.t0, m.t0 + m.dur)); s = lerp(s, m.s, u); cx = lerp(cx, m.c[0], u); cy = lerp(cy, m.c[1], u); }
    if (sh.drift) s += (t - sh.t0) * sh.drift;
    return { s, cx, cy };
  }
  /* the camera to render: pose + caret follow (ctx.caretX, stage px before the camera) + idle + clamp.
     ctx: {caretX, stage, footage, el}. sh.idle = {ax, ay, ratio, cycles, ds}. The camera frames the footage lane unless
     ctx.footage is false (or ctx.el is a recreated layer): on footage the idle keeps only a breath <= footageMax. */
  function resolve(sh, t, ctx) {
    ctx = ctx || {};
    let p = pose(sh, t);
    if (sh.followCaret && typeof ctx.caretX === 'number') p = followCaret(p, ctx.caretX, sh.followCaret, ctx.stage);
    if (sh.idle) {
      const footage = ctx.footage !== undefined ? !!ctx.footage : (ctx.el ? isFootage(ctx.el) : true);
      p = withIdle(p, idle(t, sh.t0, Object.assign({ dur: (sh.t1 || sh.t0 + 6) - sh.t0 }, sh.idle, { footage })));
    }
    return clampPose(p, ctx.stage);
  }
  /* is this element the footage lane (or inside it)? the selector is RULES.idle.footage */
  const isFootage = el => !!(el && typeof el === 'object' && el.matches && (el.matches(RULES.idle.footage) || (el.closest && el.closest(RULES.idle.footage))));
  /* write a pose onto the camera wrapper (same transform form as G.applyCam: translate then scale, origin 0 0).
     opts.streakNode: an <feGaussianBlur> to receive opts.streak ('X 0' string) — '0 0' when absent. */
  function applyPose(el, p, opts) {
    opts = opts || {}; const W = (opts.stage || STAGE)[0], H = (opts.stage || STAGE)[1], q = clampPose(p, opts.stage);
    el.style.transform = q.s < 1.0005 ? 'none' : `translate(${(W / 2 - q.s * q.cx).toFixed(2)}px,${(H / 2 - q.s * q.cy).toFixed(2)}px) scale(${q.s.toFixed(4)})`;
    if (opts.streakNode) opts.streakNode.setAttribute('stdDeviation', opts.streak || '0 0');
    return q;
  }

  /* ---------- punch: near-instant reframe on the same subject (0.14–0.25 s power4.out, then hold >= 0.8 s) ---------- */
  /* rect [x,y,w,h] in stage px of the FULL screen (abs) — or of the shot's VIEW when abs=false (FOOT.fullscreen converts) */
  const punchTo = (t0, s, rect, dur, abs) => ({ t0, dur: dur || RULES.punch.dur, s, c: [rect[0] + rect[2] / 2, rect[1] + rect[3] / 2], ease: 'p4', punch: true, abs: abs !== false });
  const punchOut = (t0, dur) => ({ t0, dur: dur || RULES.punch.dur, s: 1, c: [640, 360], ease: 'p4', punch: true, abs: true });
  const isPunch = m => !!(m.punch || ((m.ease === 'p4' || m.ease === 'expo') && m.dur <= 0.3));

  /* ---------- zoom budget: headroom (88 %) and source-resolution cap ---------- */
  const fitScale = (rect, fill, stage) => { const W = (stage || STAGE)[0], H = (stage || STAGE)[1], f = fill || RULES.headroom; return Math.min(f * W / rect[2], f * H / rect[3]); };
  /* a push whose scale is derived from the rect (never larger than the headroom allows); rect in stage px (abs) */
  const pushToFit = (t0, dur, rect, fill, ease) => ({ t0, dur, s: fitScale(rect, fill), c: [rect[0] + rect[2] / 2, rect[1] + rect[3] / 2], ease: ease || 'io', abs: true, fit: rect.slice() });
  /* source pixels that span the 1280 stage for a clip (page bands can be narrower than the recording) */
  const sourceWidth = c => !c ? RULES.budget.outW : (c.kind === 'page' ? (c.chrome ? (c.frameW || 1920) : c.band[2]) : c.crop[2]);
  /* effective upsample of the recording's pixels on the output: s * outW / sourceWidth (1920-px recording at s=1 -> 1.0) */
  const upsample = (s, clip, outW) => s * (outW || RULES.budget.outW) / sourceWidth(clip);
  /* how much larger than recorded a clip is drawn at camera scale 1: 1 for the whole 1920 px screen, more for a still or
     seq cut to a narrower crop and for a page drawn without its chrome (1 when the clip is unknown) */
  const shownScale = function (c) { try { const w = c ? sourceWidth(c) : 0; return w > 0 ? RULES.budget.outW / w : 1; } catch (e) { return 1; } };
  /* the camera scale at which the upsample reaches the cap (2.0 by default) */
  const maxScale = (clip, cap, outW) => (cap || RULES.budget.fail) * sourceWidth(clip) / (outW || RULES.budget.outW);
  /* per-shot budget: peak scale over the ladder, its upsample, level ok/warn/fail, headroom offenders (fit rects > 88 %) */
  function budget(sh, clip, opts) {
    opts = opts || {}; const warn = opts.warn || RULES.budget.warn, fail = opts.fail || RULES.budget.fail;
    let peak = startPose(sh).s, at = sh.t0;
    for (const m of movesOf(sh)) if (m.s > peak) { peak = m.s; at = m.t0 + m.dur; }
    if (sh.drift && sh.t1) { const sd = pose(sh, sh.t1 - 1 / 30).s; if (sd > peak) { peak = sd; at = sh.t1; } }
    const up = upsample(peak, clip, opts.outW);
    const head = movesOf(sh).filter(m => m.fit && Math.max(m.s * m.fit[2] / STAGE[0], m.s * m.fit[3] / STAGE[1]) > RULES.headroom + 1e-6).map(m => +m.t0.toFixed(2));
    return { peak: +peak.toFixed(4), at: +at.toFixed(3), upsample: +up.toFixed(3), maxScale: +maxScale(clip, fail, opts.outW).toFixed(3),
      level: up > fail ? 'fail' : up > warn ? 'warn' : 'ok', headroomFails: head };
  }

  /* ---------- whip-pan seam: lateral smear hand-off between two real screens ---------- */
  /* nudge curve: distance fraction as a function of time fraction x — ramp (power3.in, 10 % over 20 %),
     burst (linear, 65 % over 18 %), tail (power4.out, 25 % over 62 %); the tail is >= 3x the ramp in time */
  function nudge(x, o) {
    const D = (o && o.dist) || RULES.whip.dist, T = (o && o.time) || RULES.whip.time; x = clamp(x, 0, 1);
    if (x < T[0]) return D[0] * P3IN(x / T[0]);
    if (x < T[0] + T[1]) return D[0] + D[1] * (x - T[0]) / T[1];
    return D[0] + D[1] + D[2] * P4(( x - T[0] - T[1]) / T[2]);
  }
  /* blur envelope for the same x: 0 -> peak over the ramp (power3.in), peak through the burst, -> 0 over the tail (power4.out) */
  function whipBlur(x, peak, o) {
    const T = (o && o.time) || RULES.whip.time; x = clamp(x, 0, 1);
    if (x < T[0]) return peak * P3IN(x / T[0]);
    if (x < T[0] + T[1]) return peak;
    return peak * (1 - P4((x - T[0] - T[1]) / T[2]));
  }
  /* o: {t0, dur:0.45, dir:'left'|'right' (where the OUTGOING picture travels), peak:18, W:1280}
     -> {active, x (time fraction), u (distance), phase, xPrev, xNext (px), blur (px), swap (burst window: reveal here)} */
  function whip(t, o) {
    const dur = o.dur || RULES.whip.dur, W = o.W || STAGE[0], sign = o.dir === 'right' ? 1 : -1, peak = Math.min(o.peak || RULES.whip.peak, RULES.whip.cap);
    const x = rmp(t, o.t0, o.t0 + dur), T = RULES.whip.time;
    if (t < o.t0 || t >= o.t0 + dur) return { active: false, x: t < o.t0 ? 0 : 1, u: t < o.t0 ? 0 : 1, phase: t < o.t0 ? 'before' : 'done', xPrev: 0, xNext: 0, blur: 0, swap: false };
    const u = nudge(x, o);
    return { active: true, x, u, phase: x < T[0] ? 'ramp' : x < T[0] + T[1] ? 'burst' : 'tail', xPrev: sign * W * u, xNext: -sign * W * (1 - u),
      blur: whipBlur(x, peak, o), swap: x >= T[0] && x < T[0] + T[1] };
  }
  /* ---------- zoom-through accent: outgoing frame zooms out of focus while the incoming settles in ---------- */
  /* o: {t0, dur:0.4} -> {active, prev:{scale, blur, opacity}, next:{scale, blur}} */
  function zoomThrough(t, o) {
    const R = RULES.zoomThrough, dur = o.dur || R.dur, a = rmp(t, o.t0, o.t0 + dur), b = rmp(t, o.t0 + R.offset * dur, o.t0 + dur * (1 + R.offset));
    if (t < o.t0 || t >= o.t0 + dur * (1 + R.offset)) return { active: false, prev: { scale: 1, blur: 0, opacity: t < o.t0 ? 1 : 0 }, next: { scale: 1, blur: 0 } };
    const ua = P3IN(a), ub = P3(b);
    return { active: true, prev: { scale: lerp(1, R.outScale, ua), blur: R.blur * ua, opacity: 1 - ua }, next: { scale: lerp(R.inScale, 1, ub), blur: R.blur * (1 - ub) } };
  }
  /* ---------- hard-cut connector (freeze-hit's exit): 0.12 s stretch power3.in, switch at +0.14, recover 0.18 s power3.out ---------- */
  function connector(t, t0) {
    const R = RULES.connector, a = P3IN(rmp(t, t0, t0 + R.stretch)), r = P3(rmp(t, t0 + R.switchAt, t0 + R.switchAt + R.recover));
    const active = t >= t0 && t < t0 + R.switchAt + R.recover, k = t < t0 + R.switchAt ? a : 1 - r;
    return { active, switched: t >= t0 + R.switchAt, sx: lerp(1, R.sx, k), sy: lerp(1, R.sy, k), blur: R.blur * k };
  }
  /* sh.enter = {kind:'whip'|'zoomthrough'|'stretch', dir, dur, peak} evaluated at t */
  function seam(t, sh) {
    const e = sh && sh.enter; if (!e) return null;
    if (e.kind === 'whip') return Object.assign({ kind: 'whip' }, whip(t, Object.assign({ t0: sh.t0 }, e)));
    if (e.kind === 'zoomthrough') return Object.assign({ kind: 'zoomthrough' }, zoomThrough(t, Object.assign({ t0: sh.t0 }, e)));
    if (e.kind === 'stretch') return Object.assign({ kind: 'stretch' }, connector(t, sh.t0));
    return null;
  }
  /* when export_timeline should place the cut for QA sampling: whip at the burst, zoom-through at the midpoint, stretch at the switch */
  const seamCutAt = sh => !sh.enter ? sh.t0 : sh.enter.kind === 'whip' ? sh.t0 + 0.4 * (sh.enter.dur || RULES.whip.dur)
    : sh.enter.kind === 'zoomthrough' ? sh.t0 + 0.5 * (sh.enter.dur || RULES.zoomThrough.dur) : sh.t0 + RULES.connector.switchAt;
  /* seam duration (how long after t0 the picture is still in motion) */
  const seamDur = sh => !sh.enter ? 0 : sh.enter.kind === 'whip' ? (sh.enter.dur || RULES.whip.dur) : sh.enter.kind === 'zoomthrough'
    ? (sh.enter.dur || RULES.zoomThrough.dur) * (1 + RULES.zoomThrough.offset) : RULES.connector.switchAt + RULES.connector.recover;
  /* DOM setter for seams. els: {prev (img/wrapper holding the previous shot's last frame), next (the incoming clip wrapper),
     blurNode (<feGaussianBlur> of the filter on the element that wraps both)}. Writes every property every call. */
  function applySeam(els, st) {
    const P = els.prev && els.prev.style, N = els.next && els.next.style;
    if (!st || !st.active) {
      if (P) { P.display = 'none'; P.transform = 'none'; P.opacity = '1'; P.filter = 'none'; }
      if (N) { N.transform = 'none'; N.filter = 'none'; }
      if (els.blurNode) els.blurNode.setAttribute('stdDeviation', '0 0');
      return;
    }
    if (st.kind === 'whip') {
      if (P) { P.display = 'block'; P.transform = `translateX(${st.xPrev.toFixed(2)}px)`; P.opacity = '1'; P.filter = 'none'; }
      if (N) { N.transform = `translateX(${st.xNext.toFixed(2)}px)`; N.filter = 'none'; }
      if (els.blurNode) els.blurNode.setAttribute('stdDeviation', `${st.blur.toFixed(2)} 0`);
    } else if (st.kind === 'zoomthrough') {
      if (P) { P.display = st.prev.opacity > 0.002 ? 'block' : 'none'; P.transform = `scale(${st.prev.scale.toFixed(4)})`; P.opacity = st.prev.opacity.toFixed(3); P.filter = `blur(${st.prev.blur.toFixed(2)}px)`; }
      if (N) { N.transform = `scale(${st.next.scale.toFixed(4)})`; N.filter = st.next.blur > 0.05 ? `blur(${st.next.blur.toFixed(2)}px)` : 'none'; }
      if (els.blurNode) els.blurNode.setAttribute('stdDeviation', '0 0');
    } else if (st.kind === 'stretch') {
      if (P) { P.display = st.switched ? 'none' : 'block'; P.transform = 'none'; P.opacity = '1'; P.filter = 'none'; }
      if (N) { N.transform = 'none'; N.filter = 'none'; }
      if (els.blurNode) els.blurNode.setAttribute('stdDeviation', `${st.blur.toFixed(2)} ${(st.blur * 0.3).toFixed(2)}`);
      if (els.stage) els.stage.style.transform = `scale(${st.sx.toFixed(4)},${st.sy.toFixed(4)})`;
    }
    if (els.stage && st.kind !== 'stretch') els.stage.style.transform = 'none';
  }
  /* create (once) the SVG filter the seam/travel blur writes to; returns the <feGaussianBlur>. target gets filter:url(#id). */
  function ensureStreakFilter(doc, id, target) {
    id = id || 'camStreak'; let fe = doc.getElementById(id + 'Blur');
    if (!fe) {
      const svg = doc.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('width', '0'); svg.setAttribute('height', '0'); svg.setAttribute('aria-hidden', 'true'); svg.style.position = 'absolute';
      const f = doc.createElementNS('http://www.w3.org/2000/svg', 'filter'); f.setAttribute('id', id);
      f.setAttribute('x', '-50%'); f.setAttribute('y', '-50%'); f.setAttribute('width', '200%'); f.setAttribute('height', '200%');
      fe = doc.createElementNS('http://www.w3.org/2000/svg', 'feGaussianBlur'); fe.setAttribute('id', id + 'Blur'); fe.setAttribute('in', 'SourceGraphic'); fe.setAttribute('stdDeviation', '0 0');
      f.appendChild(fe); svg.appendChild(f); doc.body.appendChild(svg);
    }
    if (target) target.style.filter = `url(#${id})`;
    return fe;
  }

  /* ---------- match cut: land the incoming shot so a shared element keeps its stage rect ---------- */
  /* out: {pose:{s,cx,cy} at t1, rect:[x,y,w,h]} ; inn: {rect} — rects in each clip's own stage px (see toStage) */
  function matchCut(out, inn, stage) {
    const W = (stage || STAGE)[0], H = (stage || STAGE)[1], q = clampPose(out.pose, stage);
    const s = q.s * out.rect[2] / inn.rect[2];                                       // same on-screen width
    const X = W / 2 + q.s * (out.rect[0] + out.rect[2] / 2 - q.cx), Y = H / 2 + q.s * (out.rect[1] + out.rect[3] / 2 - q.cy);   // where it sits now
    return { s: +s.toFixed(4), c: [+(inn.rect[0] + inn.rect[2] / 2 - (X - W / 2) / s).toFixed(2), +(inn.rect[1] + inn.rect[3] / 2 - (Y - H / 2) / s).toFixed(2)] };
  }
  /* source px rect -> stage px rect of a clip (k = 1280 / source width spanning the stage; crop = clip.crop or band) */
  const toStage = (r, k, crop) => [(r[0] - (crop ? crop[0] : 0)) * k, (r[1] - (crop ? crop[1] : 0)) * k, r[2] * k, r[3] * k];
  /* camera velocity (per second) of a shot at t by central difference of the clamped pose */
  function velocityAt(sh, t, dt) {
    dt = dt || 1 / 60; const a = clampPose(pose(sh, t - dt)), b = clampPose(pose(sh, t + dt));
    return { ds: (b.s - a.s) / (2 * dt), dcx: (b.cx - a.cx) / (2 * dt), dcy: (b.cy - a.cy) / (2 * dt) };
  }
  /* if the outgoing shot still moves at t1, a power2.out entry move for the incoming shot with the same initial velocity
     (power2.out has u'(0) = 2, so the travel is v * dur / 2). start = the incoming shot's first pose. null when at rest. */
  function velocityMatch(outSh, t1, start, o) {
    o = o || {}; const dur = o.dur || 1.0, v = velocityAt(outSh, t1 - 1 / 60);
    const speed = Math.abs(v.ds) * STAGE[0] / 2 + start.s * Math.hypot(v.dcx, v.dcy);
    if (speed < (o.minSpeed || 20)) return null;                                     // < 20 px/s: nothing to match
    return { t0: t1, dur, s: +(start.s + v.ds * dur / 2).toFixed(4), c: [+(start.cx + v.dcx * dur / 2).toFixed(2), +(start.cy + v.dcy * dur / 2).toFixed(2)], ease: 'p2', abs: true, matched: true };
  }

  /* ---------- focus pull: blur + dim everything except a rect ---------- */
  /* f: {t0, dur:0.8, blur:16, dim:0.55, end (release starts end-0.3), release:0.3} -> {u, blur (px), veil (overlay opacity), active}
     dim = how visible the rest stays (0.55 default, never below 0.35); veil = (1 - dim) * u for a dark overlay. */
  function focus(t, f) {
    const R = RULES.focus, dur = f.dur || R.dur, blur = f.blur === undefined ? R.blur : f.blur, dim = Math.max(R.dimMin, f.dim === undefined ? R.dim : f.dim);
    let u = P2IO(rmp(t, f.t0, f.t0 + dur));
    if (f.end !== undefined) u *= 1 - P2IO(rmp(t, f.end - (f.release || R.release), f.end));
    return { u, blur: blur * u, veil: (1 - dim) * u, active: u > 0.002 };
  }
  /* rack focus between planes a and b over one window: a blurs as b sharpens, crossing at the midpoint; b is pre-blurred */
  function rack(t, o) {
    const R = RULES.focus, u = P2IO(rmp(t, o.t0, o.t0 + (o.dur || R.dur))), blur = o.blur || R.blur, dim = Math.max(R.dimMin, o.dim || R.dim);
    return { a: { blur: blur * u, veil: (1 - dim) * u }, b: { blur: blur * (1 - u), veil: (1 - dim) * (1 - u) }, u };
  }
  /* clip-path with a rectangular hole (evenodd) over rect [x,y,w,h] in the element's own px */
  const holePath = (rect, W, H) => `polygon(evenodd, 0 0, ${W}px 0, ${W}px ${H}px, 0 ${H}px, 0 0, ${rect[0]}px ${rect[1]}px, ${rect[0]}px ${rect[1] + rect[3]}px, ${rect[0] + rect[2]}px ${rect[1] + rect[3]}px, ${rect[0] + rect[2]}px ${rect[1]}px, ${rect[0]}px ${rect[1]}px)`;
  /* DOM setter. els: {src (the sharp clip <img>), blurImg (a second <img> above it), veil (a dark div above both)}.
     rect in stage px (for pages, pass rect already shifted by -scrollY*k). Returns a decode Promise when blurImg changed. */
  function applyFocus(els, st, rect, stage) {
    const W = (stage || STAGE)[0], H = (stage || STAGE)[1]; let pending = null;
    if (!st || !st.active) { els.blurImg.style.display = 'none'; els.veil.style.display = 'none'; return pending; }
    const src = els.src && els.src.getAttribute ? els.src.getAttribute('src') : null;   // mirror the sharp clip image
    if (src && els.blurImg.getAttribute('src') !== src) { els.blurImg.setAttribute('src', src); pending = els.blurImg.decode().catch(() => {}); }
    const cp = holePath(rect, W, H);
    els.blurImg.style.display = 'block'; els.blurImg.style.filter = `blur(${st.blur.toFixed(2)}px)`; els.blurImg.style.clipPath = cp;
    els.veil.style.display = 'block'; els.veil.style.opacity = st.veil.toFixed(3); els.veil.style.clipPath = cp;
    return pending;
  }

  /* ---------- dolly zoom (recreated cards only): subject keeps its size while depth planes rush ---------- */
  /* o: {t0, dur:4, d0:1400, ratio:2, dir:'out'|'in', ease:'p2io', subjectScale:1} -> {u, d, perspective, rigZ, active}
     'out' = dolly back + zoom in (background rushes in); 'in' = push forward + zoom out (background falls away).
     Planes sit at translateZ(-N) with at least two distinct N (560 … 3200 px) and must keep d + N > 0. */
  function dolly(t, o) {
    const R = RULES.dolly, d0 = clamp(o.d0 || R.d0, R.d0Min, R.d0Max), ratio = clamp(o.ratio || R.ratio, R.ratioMin, R.ratioMax);
    const d1 = o.dir === 'in' ? d0 / ratio : d0 * ratio, u = easeOf(o.ease || 'p2io')(rmp(t, o.t0, o.t0 + (o.dur || R.dur)));
    const d = lerp(d0, d1, u), k = o.subjectScale || 1, P = k * d;
    return { u, d, perspective: P, rigZ: P - d, active: t >= o.t0 && t < o.t0 + (o.dur || R.dur) };
  }
  /* DOM setter: lens gets the perspective (no overflow:hidden, filter or opacity < 1 between it and the planes), rig the z */
  function applyDolly(lensEl, rigEl, st) {
    lensEl.style.perspective = st.perspective.toFixed(1) + 'px'; lensEl.style.perspectiveOrigin = '50% 50%';
    rigEl.style.transform = `translateZ(${st.rigZ.toFixed(2)}px)`; rigEl.style.transformStyle = 'preserve-3d';
  }

  /* ---------- zoom-out reveal: open tight on a detail, one outward pull, lock ---------- */
  /* sets sh.revealOut; the opening pose is honest only within the zoom budget (1920 px source -> s0 <= 2.0) */
  function revealOut(sh, o) { sh.revealOut = { s0: o.s0, c0: o.c0, at: o.at, dur: o.dur, ease: o.ease || 'expo' }; return sh; }

  /* ---------- caret follow: keep the last typed glyph in frame, min()-continuous ---------- */
  /* p = pose, caretX in stage px before the camera, o:{frac:0.6}: cx = max(cx, caretX - (frac - 0.5) * W / s) */
  function followCaret(p, caretX, o, stage) {
    const W = (stage || STAGE)[0], frac = clamp((o && o.frac) || 0.6, 0.5, 0.75);
    return { s: p.s, cx: Math.max(p.cx, caretX - (frac - 0.5) * W / p.s), cy: p.cy };
  }
  /* caret x (stage px, before the camera) of a reveal shot at t, from FOOT.REVEAL's progress (the same walk
     footage.js drawReveal performs). k = 1280 / crop width, ox = crop x of the clip (source px). */
  function caretX(sh, T, t, k, ox) {
    const R = root.FOOT && root.FOOT.REVEAL, r = sh.reveal; if (!R || !r) return null;
    let left = R.progress(r, T, t), x = null;
    for (const L of r.lines) { const w = L[2] - L[0]; if (left >= w) { left -= w; continue; } x = L[0] + left; break; }
    if (x === null) x = r.lines[r.lines.length - 1][2];
    return (x - (ox || 0)) * k;
  }

  /* ---------- idle: Lissajous drift + breathing, so a hold never dies ---------- */
  /* o: {ax:5, ay:2.5 (px), ratio:1.3, cycles:1, dur, ds:0.01, footage:false} -> {dx, dy, ds (multiplier), footage}
     footage never wobbles; recreated layers never freeze: with footage:true (CAM.resolve sets it for the lane, #clipWrap)
     the travel is zero and the breath is capped at RULES.idle.footageMax — product pixels may breathe 1 %, never drift. */
  function idle(t, t0, o) {
    const R = RULES.idle, onFootage = !!o.footage, ratio = o.ratio || R.ratio;
    const ax = onFootage ? 0 : (o.ax === undefined ? R.ax : o.ax), ay = onFootage ? 0 : (o.ay === undefined ? R.ay : o.ay);
    let ds = o.ds === undefined ? R.ds : o.ds; if (onFootage) ds = Math.min(ds, R.footageMax);
    const ph = 2 * Math.PI * (o.cycles || R.cycles) * (t - t0) / Math.max(0.1, o.dur || 6);
    return { dx: ax * Math.sin(ph), dy: ay * Math.sin(ratio * ph), ds: 1 + ds * Math.sin(0.7 * ph), footage: onFootage };
  }
  const withIdle = (p, d) => ({ s: p.s * d.ds, cx: p.cx - d.dx / p.s, cy: p.cy - d.dy / p.s });
  /* a push whose ease window runs 0.5 s past the move, so velocity never reaches zero on screen */
  const pushLong = (t0, dur, s, c, ease) => ({ t0, dur: dur + 0.5, s, c, ease: ease || 'out', abs: true, long: true });

  /* ---------- freeze-hit beat: snap-on dressing + 60 ms exposure flash + settle ---------- */
  function hit(t, t0, o) {
    const R = Object.assign({}, RULES.hit, o || {}), on = t >= t0;
    return { on, flash: on ? R.flash * (1 - P2(rmp(t, t0, t0 + R.flashDur))) : 0, settle: on ? lerp(1, R.settle, rmp(t, t0 + R.settleAt, t0 + R.settleAt + R.settleDur)) : 0,
      scale: on ? lerp(1, R.snap, P4(rmp(t, t0, t0 + R.snapDur))) : 1 };
  }

  /* ---------- travel blur: directional streak that rides the camera speed ---------- */
  /* picture speed in stage px per frame between two poses: scale change moves the frame edge by ds*W/2, a pan moves by s*dc */
  const speed = (a, b, W) => Math.abs(b.s - a.s) * (W || STAGE[0]) / 2 + ((a.s + b.s) / 2) * Math.hypot(b.cx - a.cx, b.cy - a.cy);
  /* stdDeviation string: '0 0' under one element-width per frame (min 24 px), ramps to peak (18) by 4x min, capped at 20 */
  function streak(v, o) {
    o = o || {}; const R = RULES.streak, min = o.min || R.min, peak = Math.min(o.peak || R.peak, o.cap || R.cap);
    if (v < min) return '0 0';
    const sd = (peak * clamp((v - min) / (3 * min), 0, 1)).toFixed(2);
    return o.axis === 'y' ? `0 ${sd}` : o.axis === 'b' ? `${sd} ${sd}` : `${sd} 0`;
  }
  /* the streak for a shot at t (pure: compares the pose at t and t - 1/fps). Never blurs a reveal (text must land sharp). */
  function travelBlur(sh, t, o) {
    o = o || {}; if (sh.reveal || sh.noBlur) return '0 0';
    const a = clampPose(pose(sh, t - 1 / (o.fps || 30))), b = clampPose(pose(sh, t));
    const axis = o.axis || (Math.abs(b.s - a.s) * STAGE[0] / 2 > b.s * Math.hypot(b.cx - a.cx, b.cy - a.cy) ? 'b' : Math.abs(b.cx - a.cx) >= Math.abs(b.cy - a.cy) ? 'x' : 'y');
    return streak(speed(a, b), Object.assign({ axis }, o));
  }

  /* ---------- frame-index quantization for stepped effects ---------- */
  const frameIdx = (t, fps) => Math.round(t * (fps || 30));
  /* stepped hold: which n-frame step frame t belongs to (never divide seconds — seek times are not exact 1/fps doubles) */
  const stepHold = (t, n, fps) => Math.floor(frameIdx(t, fps) / Math.max(1, n || 2));
  /* the output frames each source frame of a seq is shown for, under footage.js's schedule (diagnostic for the gate) */
  function seqSchedule(sh, clip, fps) {
    const FPS = fps || 30, n = clip.frames, from = (sh.play && sh.play.from) || 1, at = sh.play ? sh.play.at : sh.t0, rate = (sh.play && sh.play.rate) || 1;
    const i0 = Math.ceil(sh.t0 * FPS - 1e-6), i1 = Math.floor((sh.t1 || sh.t0 + n / clip.fps) * FPS - 1e-6), seq = [];
    for (let i = i0; i <= i1; i++) {
      const t = i / FPS; let f = from + Math.floor(Math.max(0, t - at) * clip.fps * rate + 1e-6);
      if (f > n) { if (sh.play && sh.play.loop) { const a = sh.play.loop[0] + 1, b = sh.play.loop[1] + 1; f = a + ((f - n - 1) % (b - a + 1)); } else f = n; }
      seq.push(f);
    }
    return { i0, i1, at, rate, from, frames: n, fps: clip.fps, seq, end: at + (n - from + 1) / (clip.fps * rate) };
  }

  /* ---------- pose ladder + lint ---------- */
  const verbOf = (a, b, m) => {
    if (m && (m.reveal)) return 'reveal';
    if (m && isPunch(m)) return b.s > a.s ? 'punch-in' : 'punch-out';
    const ds = b.s / Math.max(1e-6, a.s) - 1, pan = ((a.s + b.s) / 2) * Math.hypot(b.cx - a.cx, b.cy - a.cy);
    if (ds > 0.02) return 'push-in'; if (ds < -0.02) return 'pull-out'; if (pan > 8) return 'pan'; return 'hold';
  };
  /* flatten a shot into legs (moves) and holds (dwell between them) */
  function ladder(sh) {
    const legs = [], M = movesOf(sh).slice().sort((a, b) => a.t0 - b.t0); let cur = clampPose(startPose(sh));
    for (const m of M) {
      const to = clampPose({ s: m.s, cx: m.c[0], cy: m.c[1] });
      legs.push({ t0: +m.t0.toFixed(3), t1: +(m.t0 + m.dur).toFixed(3), dur: +m.dur.toFixed(3), from: cur, to, verb: verbOf(cur, to, m), ease: typeof m.ease === 'string' ? m.ease : (m.ease ? 'fn' : 'out'), punch: isPunch(m), fit: m.fit || null, long: !!m.long, matched: !!m.matched });
      cur = to;
    }
    const holds = []; let prev = sh.t0;
    for (const l of legs) { if (l.t0 - prev > 1e-3) holds.push({ t0: +prev.toFixed(3), t1: l.t0, dur: +(l.t0 - prev).toFixed(3) }); prev = l.t1; }
    if (sh.t1 && sh.t1 - prev > 1e-3) holds.push({ t0: +prev.toFixed(3), t1: +sh.t1.toFixed(3), dur: +(sh.t1 - prev).toFixed(3) });
    return { legs, holds, shape: legs.filter(l => l.verb !== 'hold').length ? 'ladder' : 'flat', open: clampPose(startPose(sh)), end: cur };
  }
  /* rules: {dwell:1.0, durMin:0.5, teleport:0.8, durMax:2.5, sameVerb:3, punchGap:1.0, punchGain:0.25, punchHold:0.8}
     cuts: hard-cut times (a move still running into a hard cut fails). Returns {items:[{shot, level, rule, detail}], fails, warns}. */
  function lint(SHOTS, o) {
    o = o || {}; const R = Object.assign({ dwell: RULES.zoom.dwell, durMin: RULES.zoom.durMin, teleport: RULES.zoom.teleport, durMax: RULES.zoom.durMax, sameVerb: 3,
      punchGap: RULES.punch.gap, punchGain: RULES.punch.maxGain, punchHold: RULES.punch.hold, punchDurMax: RULES.punch.durMax }, o.rules || {});
    const cuts = (o.cuts || []).map(x => +x), items = [], name = (sh, i) => sh.name || (sh.clip + '@' + (+sh.t0).toFixed(2)) + '#' + i;
    SHOTS.forEach(function (sh, i) {
      const L = ladder(sh), id = name(sh, i), add = (level, rule, detail) => items.push({ shot: id, level, rule, detail });
      let run = 1;
      L.legs.forEach(function (l, j) {
        if (l.punch) {
          if (l.dur > R.punchDurMax + 1e-6 || l.dur < RULES.punch.durMin - 1e-6) add('WARN', 'punch dur', `${l.dur} s (0.14–0.25 s)`);
          if (l.to.s / l.from.s - 1 > R.punchGain + 1e-6) add('FAIL', 'punch gain', `+${Math.round((l.to.s / l.from.s - 1) * 100)} % (<= +25 %)`);
          const nxt = L.legs[j + 1]; if (nxt && nxt.t0 - l.t1 < R.punchHold - 1e-6) add('WARN', 'punch hold', `${(nxt.t0 - l.t1).toFixed(2)} s before the next move (>= 0.8 s)`);
          if (nxt && nxt.punch && nxt.t0 - l.t0 < R.punchGap - 1e-6) add('FAIL', 'punch gap', `two punches ${(nxt.t0 - l.t0).toFixed(2)} s apart (>= 1.0 s)`);
        } else if (l.verb !== 'hold') {
          if (l.dur < R.durMin - 1e-6) add('FAIL', 'move too short', `${l.verb} ${l.dur} s (< 0.5 s and not a punch)`);
          else if (l.dur < R.teleport - 1e-6) add('WARN', 'teleport', `${l.verb} ${l.dur} s (under 0.8 s teleports)`);
          if (l.dur > R.durMax + 1e-6 && !l.long && l.verb !== 'reveal') add('FAIL', 'move too long', `${l.verb} ${l.dur} s (> 2.5 s drags)`);
        }
        if (['out', 'io', 'fn'].indexOf(l.ease) < 0 && !knownEase(l.ease)) add('FAIL', 'unknown ease', `'${l.ease}'`);
        if (j > 0) {
          const gap = l.t0 - L.legs[j - 1].t1;
          if (gap < R.dwell - 1e-6 && !(l.punch && gap >= R.punchHold - 1e-6) && !L.legs[j - 1].punch) add('WARN', 'no dwell', `${gap.toFixed(2)} s between ${L.legs[j - 1].verb} and ${l.verb} (>= ${R.dwell} s)`);
          run = l.verb === L.legs[j - 1].verb && l.verb !== 'hold' ? run + 1 : 1;
          if (run === R.sameVerb) add('WARN', 'same verb', `${run} consecutive ${l.verb} legs read as a slideshow`);
        }
        if (sh.t1 && l.t1 > sh.t1 + 1e-3 && !l.long && cuts.some(c => Math.abs(c - sh.t1) < 1e-3)) add('FAIL', 'move across cut', `${l.verb} still running at the hard cut ${sh.t1}`);
        if (sh.revealOut && !l.verb.startsWith('reveal') && l.t0 >= sh.revealOut.at && l.to.s > 1.0005) add('FAIL', 'zoom-in after reveal', `${l.verb} at ${l.t0} (one outward move, then lock)`);
      });
      if (sh.revealOut && sh.t1 && sh.revealOut.at + sh.revealOut.dur > sh.t1 + 1e-3) add('FAIL', 'reveal ends late', 'the pull must end before the shot does');
      if (sh.establish && sh.establish.hold < RULES.zoom.startAfter - 1e-6) add('WARN', 'early push', `establish hold ${sh.establish.hold} s (start 0.5–1.5 s after the layout lands)`);
      if (sh.idle && (o.footage === undefined || o.footage)) {        // shots frame the footage lane: the idle there is a breath, never a wobble
        const ds = sh.idle.ds === undefined ? RULES.idle.ds : sh.idle.ds, travel = (sh.idle.ax !== undefined && sh.idle.ax !== 0) || (sh.idle.ay !== undefined && sh.idle.ay !== 0);
        if (ds > RULES.idle.footageMax + 1e-9) add('WARN', 'idle on footage', `ds ${ds} > ${RULES.idle.footageMax} (footage never wobbles; the lane clamps the breath)`);
        if (travel) add('WARN', 'idle on footage', `ax/ay travel is ignored on the footage lane (recreated layers may drift; product pixels may only breathe)`);
      }
    });
    const kinds = {}; let accents = 0;
    SHOTS.forEach(sh => { if (sh.enter) { kinds[sh.enter.kind] = 1; accents++; } });
    const hard = SHOTS.filter(s => !s.seam).length;
    if (Object.keys(kinds).length > RULES.seams.maxKinds) items.push({ shot: '*', level: 'WARN', rule: 'seam kinds', detail: `${Object.keys(kinds).join(', ')} (one primary + <= 2 accents)` });
    if (hard && accents / hard > RULES.seams.accentShare) items.push({ shot: '*', level: 'WARN', rule: 'accent share', detail: `${accents}/${hard} cuts are accent seams (<= 25 %)` });
    /* a scroll plan's own findings are reported whatever the policy (FOOT.withScroll is itself v5.3) */
    SHOTS.forEach((sh, i) => ((sh.scrollPlan && sh.scrollPlan.issues) || []).forEach(x => items.push({ shot: name(sh, i), level: 'FAIL', rule: 'scroll plan', detail: x })));
    const policy = policyOf(o), allowed = [];
    if (policy !== undefined) lintPolicy(SHOTS, policy, o, items, allowed, name);
    const res = { items, fails: items.filter(x => x.level === 'FAIL').length, warns: items.filter(x => x.level === 'WARN').length };
    if (policy !== undefined) { res.policy = policy; res.allowed = allowed; }   // a film with no policy keeps the 5.2.6 shape
    return res;
  }
  /* runs: consecutive shots on one surface (the same `run` id, or with no id the same clip), each starting within
     runGap of the end of the one before -> [[shot index, ...], ...] */
  function runsOf(SHOTS) {
    const key = sh => (sh.run !== undefined && sh.run !== null ? 'run:' + sh.run : 'clip:' + sh.clip), out = [];
    SHOTS.forEach(function (sh, i) {
      const p = i ? SHOTS[i - 1] : null;
      if (p && key(p) === key(sh) && sh.t0 - (p.t1 === undefined ? sh.t0 : p.t1) <= POLICY.pump.runGap + 1e-6) out[out.length - 1].push(i); else out.push([i]);
    });
    return out;
  }
  /* the policy rules (levels: FAIL blocks the build, WARN is printed, NOTE lists an allowed push and is not counted).
     o: {T, HL, CL, guards} add the highlight rules; `allowed` collects {shot, reason} of every accepted allow_push. */
  function lintPolicy(SHOTS, policy, o, items, allowed, name) {
    if (POLICY.names.indexOf(policy) < 0) { items.push({ shot: '*', level: 'FAIL', rule: 'camera policy', detail: `unknown product_camera ${JSON.stringify(policy)} (locked | establish-push)` }); return; }
    const PL = POLICY.locked, PP = POLICY.pump, opener = {}, earlier = {};
    runsOf(SHOTS).forEach(r => r.slice(1).forEach((i, k) => { opener[i] = r[0]; earlier[i] = r.slice(0, k + 1); }));
    /* a shot that leaves the whole screen at any point: it opens framed, or one of its legs lands off it */
    const LAD = SHOTS.map(sh => ladder(sh)), framed = LAD.map(L => offWhole(L.open) || L.legs.some(l => offWhole(l.to)));
    SHOTS.forEach(function (sh, i) {
      const L = LAD[i], id = name(sh, i), add = (level, rule, detail) => items.push({ shot: id, level, rule, detail });
      /* the leg FOOT.fullscreen wrote for `establish` */
      const keyed = (sh.establish && L.legs.find(l => Math.abs(l.t0 - (sh.t0 + sh.establish.hold)) < 2e-3 && Math.abs(l.dur - sh.establish.dur) < 2e-3)) || null;
      const moves = L.legs.filter(l => l.verb !== 'hold');
      const reason = reasonOf(sh.allow_push), clip = o.CL ? o.CL[sh.clip] : null, shown = shownScale(clip);
      let pump = policy === 'establish-push';
      if (policy === 'locked') {
        if (sh.allow_push !== undefined && !reason) add('FAIL', 'allow_push reason', `allow_push must say why, in words (got ${JSON.stringify(sh.allow_push)})`);
        if (reason) { allowed.push({ shot: id, reason }); add('NOTE', 'allowed push', reason); pump = true; }
        else {
          const st = L.open;
          if (clip && !clip.broll && shown > 1 + PL.scaleTol) add('FAIL', 'locked crop', clip.kind === 'page'
            ? `clip ${sh.clip} is a page drawn without its chrome, x${shown.toFixed(3)} the size it was recorded at (a locked shot is the whole recorded screen: add "chrome": {} to the clip)`
            : `clip ${sh.clip} is a ${sourceWidth(clip)} px wide part of the recording, drawn x${shown.toFixed(3)} the size it was recorded at (a locked shot is the whole recorded screen: extract the full frame)`);
          if (!sh.establish && offWhole(st)) add('FAIL', 'locked start', `opens framed at x${st.s.toFixed(3)} (a locked shot is the whole recorded screen at scale 1)`);
          if (sh.establish) add('FAIL', 'locked establish', `establish {hold ${sh.establish.hold}, dur ${sh.establish.dur}} (no establishing push on a locked film)`);
          /* every leg that moves the picture, also one too slow to earn a verb (under 2 % of scale, under 8 px of travel) */
          L.legs.filter(l => l !== keyed && (l.verb !== 'hold' || offWhole(l.to))).forEach(l => add('FAIL', 'locked move', `${l.verb === 'hold' ? 'slow move' : l.verb} to x${l.to.s.toFixed(3)} at ${l.t0} s (no camera move on a locked film)`));
        }
        if (sh.drift) add('FAIL', 'locked drift', `drift ${sh.drift} per second`);
        if (sh.idle) add('FAIL', 'locked idle', 'idle breathes the scale of the footage');
        if (sh.staged) add('FAIL', 'locked staging', 'staged: true shows the screen in a window on a wallpaper (a locked shot fills the frame)');
        if (sh.enter) add('FAIL', 'locked entry', `enter: ${sh.enter.kind} moves the screen through the cut`);
      }
      if (pump) {
        const zooms = moves.filter(l => /in$|out$|reveal/.test(l.verb)), dir = l => (/in$/.test(l.verb) ? 1 : -1);
        /* the establish: the leg `establish` wrote, or a first push-in written by hand on a shot that opens on the whole screen */
        const byHand = !keyed && !offWhole(L.open) && moves.length && /in$/.test(moves[0].verb) ? moves[0] : null;
        const est = keyed || byHand, extra = moves.filter(l => l !== est);
        if (extra.length > PP.moves) add('FAIL', 'one move', `${est ? 'establish + ' : ''}${extra.length} moves (${extra.map(l => l.verb).join(', ')}): one establish plus at most one move per shot`);
        if (zooms.some((l, j) => j && dir(l) !== dir(zooms[j - 1]))) add('FAIL', 'scale reversal', `${zooms.map(l => l.verb).join(' then ')} inside one shot (zooming in and back out reads as pumping)`);
        if (sh.t1 !== undefined && sh.t1 - sh.t0 < PP.minShot - 1e-6 && moves.length) add('FAIL', 'short shot move', `${moves[0].verb} on a ${(sh.t1 - sh.t0).toFixed(2)} s shot (no move on a shot under ${PP.minShot} s)`);
        if (opener[i] !== undefined && sh.establish) add('FAIL', 'run establish', `establishes again inside the run ${name(SHOTS[opener[i]], opener[i])} opened (only the first shot of a run establishes; open this one framed)`);
        else if (opener[i] !== undefined && byHand && earlier[i].some(j => framed[j])) add('FAIL', 'run establish', `goes back to the whole screen and pushes in again inside the run ${name(SHOTS[opener[i]], opener[i])} opened (only the first shot of a run establishes; open this one framed)`);
      }
      /* time_lapse: true says a wait is shown faster than it ran, so the film can label it; say it when it is so */
      const rate = sh.play && typeof sh.play.rate === 'number' ? sh.play.rate : 1, kind = o.CL && o.CL[sh.clip] ? o.CL[sh.clip].kind : null;
      if (sh.time_lapse !== undefined && typeof sh.time_lapse !== 'boolean') add('WARN', 'time lapse', `time_lapse is true or false (got ${JSON.stringify(sh.time_lapse)})`);
      else if (sh.time_lapse === true && kind && kind !== 'seq') add('WARN', 'time lapse', `time_lapse on a ${kind} clip: nothing plays`);
      else if (!sh.time_lapse && rate > POLICY.lapse.rate + 1e-9) add('WARN', 'time lapse', `plays at x${rate} with no time_lapse: true (declare it so the film can label the shortened wait)`);
      /* page scroll: it ends before the shot does, and stays under the cap */
      const cap = (sh.scrollPlan && sh.scrollPlan.pxs) || POLICY.scroll.pxs; let y = sh.y0 || 0;
      (sh.scroll || []).forEach(function (k) {
        if (sh.t1 !== undefined && k.t0 + k.dur > sh.t1 + 1e-3) add('FAIL', 'scroll across cut', `the scroll to y ${k.y} is still running when the shot ends at ${sh.t1}`);
        const v = Math.abs(k.y - y) / Math.max(1e-6, k.dur);
        if (v > cap * 1.001) add('WARN', 'scroll fast', `${Math.round(Math.abs(k.y - y))} px in ${k.dur} s = ${Math.round(v)} px/s (cap ${cap})`);
        y = k.y;
      });
    });
    if (allowed.length > PL.maxAllowed) items.push({ shot: '*', level: 'FAIL', rule: 'allowed pushes', detail: `${allowed.length} shots carry allow_push (at most ${PL.maxAllowed} per film): ${allowed.map(a => a.shot).join(', ')}` });
    /* highlights: at most two at once, none that never shows, none the lane cannot draw, none that ends before it starts */
    const F = root.FOOT;
    if (!(o.T && o.HL && F && F.hlSchedule)) return;
    const SC = F.hlSchedule(o.HL, o.T, SHOTS, o.guards, o.CL, policy);
    /* reversed: the `until` word is spoken before the highlight starts. It is an error of its own, named with both moments,
       and it is not among the highlights counted below (it is on screen at no time) */
    SC.filter(e => e.dropped).forEach(e => items.push(e.reversed
      ? { shot: e.shot >= 0 ? name(SHOTS[e.shot], e.shot) : '*', level: 'FAIL', rule: 'highlight reversed', detail: `'${e.id}' (${e.kind}) on clip ${e.clip}: ${e.dropped}` }
      : e.invalid
      ? { shot: '*', level: 'FAIL', rule: 'highlight invalid', detail: `'${e.id}' (${e.kind}) on clip ${e.clip}: ${e.dropped}` }
      : e.shot < 0
        ? { shot: '*', level: 'WARN', rule: 'highlight off shot', detail: `'${e.id}' (${e.kind}): ${e.dropped}` }
        : { shot: name(SHOTS[e.shot], e.shot), level: 'FAIL', rule: 'highlight dropped', detail: `'${e.id}' (${e.kind}) never shows: ${e.dropped}` }));
    SHOTS.forEach(function (sh, i) {
      const ev = [];
      SC.filter(e => e.shot === i && !e.dropped && e.kind !== 'tag' && e.b > e.a).forEach(e => { ev.push([e.a, 1, e.id]); ev.push([e.b, -1, e.id]); });
      ev.sort((p, q) => p[0] - q[0] || p[1] - q[1]);                    // an end before a start at the same instant: back to back is not stacked
      const live = []; let worst = null;
      ev.forEach(function (x) {
        if (x[1] > 0) { live.push(x[2]); if (live.length > POLICY.hl.maxAtOnce && (!worst || live.length > worst.n)) worst = { n: live.length, t: x[0], ids: live.slice() }; }
        else { const k = live.indexOf(x[2]); if (k >= 0) live.splice(k, 1); }       // an end with no start before it takes nothing off the list
      });
      if (worst) items.push({ shot: name(sh, i), level: 'FAIL', rule: 'highlights stacked', detail: `${worst.n} highlights at once from ${worst.t.toFixed(2)} s (${worst.ids.join(', ')}): at most ${POLICY.hl.maxAtOnce}` });
    });
  }

  /* ---------- trace: 30 fps camera curve + windows of scheduled non-camera motion (for gates/motion_diag.py) ---------- */
  /* ctx: {T (timeline), CL (clips), HL (highlights), fps:30} */
  function trace(sh, ctx) {
    ctx = ctx || {}; const fps = ctx.fps || 30, T = ctx.T, c = ctx.CL && ctx.CL[sh.clip], t1 = sh.t1 || sh.t0 + 5;
    const samples = [], spd = []; let prev = null;
    for (let i = Math.ceil(sh.t0 * fps - 1e-6); i <= Math.floor(t1 * fps + 1e-6); i++) {
      const t = i / fps, p = resolve(sh, t);
      samples.push({ t: +t.toFixed(4), s: +p.s.toFixed(5), cx: +p.cx.toFixed(2), cy: +p.cy.toFixed(2) });
      spd.push(prev ? +speed(prev, p).toFixed(3) : 0); prev = p;
    }
    const W = { scroll: [], seq: [], reveal: [], stream: [], hl: [], seam: [], focus: [], establish: [] };
    (sh.scroll || []).forEach(k => W.scroll.push([k.t0, k.t0 + k.dur]));
    if (c && c.kind === 'seq') { const S = seqSchedule(sh, c, fps); W.seq.push([S.at, sh.play && sh.play.loop ? t1 : Math.min(t1, S.end + 1 / fps)]); }
    if (sh.reveal && T && root.FOOT) { const R = root.FOOT.REVEAL; W.reveal.push([sh.t0, R.end(sh.reveal, T) + 0.1]); }
    if (sh.stream) W.stream.push([sh.stream.t0, sh.stream.t0 + sh.stream.dur + 0.25]);
    if (T && ctx.HL && ctx.HL[sh.clip]) ctx.HL[sh.clip].forEach(h => {
      /* an entry the lane cannot draw (no cue, no rect) is the lint's finding, not a crash here: always for the v5.3 kinds,
         and for box / row / tag under a policy (with no policy they are traced as 5.2.6 traced them) */
      const v53 = h && (h.kind === 'mark' || h.kind === 'line');
      if ((v53 || (ctx.policy !== undefined && ctx.policy !== null)) && root.FOOT && root.FOOT.hlFault && root.FOOT.hlFault(h)) return;
      if (v53 && root.FOOT && root.FOOT.hlState) {     // drawn kinds: the draw-on and the fade-out of the shot's own window
        const st = root.FOOT.hlState(h, sh.t0, T, sh, ctx.guards || [], c ? root.FOOT.kOfClip(c) : 1280 / 1920);
        if (st.win) { W.hl.push([+st.win.a.toFixed(3), +(st.win.a + st.draw).toFixed(3)]); W.hl.push([+(st.win.b - root.FOOT.HLK.fadeOut).toFixed(3), +st.win.b.toFixed(3)]); }
        return;
      }
      const a = T.wt(h.cue[0], h.cue[1], h.cue[2]) + (h.dt || 0), pol = ctx.policy !== undefined && ctx.policy !== null;
      /* the `until` word: its first occurrence, as 5.2.6 traced it; under a policy the occurrence the entry names
         (until: [phase, word, n]), which is the one the lane then fades the highlight on (lib/footage.js) */
      const b = h.until ? T.wt(h.until[0], h.until[1], pol ? h.until[2] : undefined) : null;
      /* under a policy a box, row or tag gets no window in a shot it does not show in: neither of its two fades is scheduled
         motion or life on screen there. That is one whose `until` word is spoken before it starts (FOOT.hlSchedule lists it
         as reversed and the lint fails it as `highlight reversed`), and one that is on screen at no time of this shot: it
         starts when the shot has ended, or has faded out before the shot opens (the test FOOT.hlSchedule makes shot by
         shot; one that fails it in every shot of its clip is the lint's `highlight off shot`). With no policy both windows
         are written as 5.2.6 wrote them. (A mark or a line that does not show has no window of its own, so the branch above
         writes none for it.) */
      if (pol && !v53) {
        const end = sh.t1 === undefined ? 1e9 : sh.t1;                  // the end of the shot as FOOT.hlSchedule reads it
        if (Array.isArray(h.until) && b < a) return;
        if (a >= end || (h.until ? Math.min(end, b + 0.3) : end) <= sh.t0) return;
      }
      W.hl.push([a, a + 0.32]);
      if (h.until) W.hl.push([b, b + 0.3]);
      if (h.kind === 'focus') W.focus.push([a, h.until ? b : t1]);
    });
    if (sh.enter) W.seam.push([sh.t0, sh.t0 + seamDur(sh) + 0.05]);
    if (sh.focus) W.focus.push([sh.focus.t0, sh.focus.end || t1]);
    if (sh.establish) W.establish.push([sh.t0, sh.t0 + sh.establish.hold]);
    const L = ladder(sh), peak = Math.max.apply(null, spd.concat([0]));
    const out = { shot: sh.name || sh.clip + '@' + (+sh.t0).toFixed(2), clip: sh.clip, kind: c ? c.kind : null, t0: +sh.t0.toFixed(3), t1: +t1.toFixed(3), seam: !!sh.seam,
      enter: sh.enter ? sh.enter.kind : null, cutAt: +seamCutAt(sh).toFixed(3), fps, samples, speed: spd, peak: +peak.toFixed(3), shape: L.shape,
      verbs: L.legs.map(l => l.verb), dwell: L.holds.map(h => h.dur), windows: W };
    if (ctx.policy !== undefined && ctx.policy !== null) {             // what the policy gates read; a film with no policy keeps the 5.2.6 shape
      out.staged = !!sh.staged; out.allow_push = typeof sh.allow_push === 'string' ? sh.allow_push.trim() : null;
      out.run = sh.run === undefined ? null : sh.run; out.time_lapse = !!sh.time_lapse;
      out.shown = +shownScale(c).toFixed(4); out.broll = !!(c && c.broll);       // x the recorded size at camera scale 1; camera footage (clips.json "broll")
      out.scrollStops = [{ t: +sh.t0.toFixed(3), y: sh.y0 || 0 }].concat((sh.scroll || []).map(k => ({ t: +(k.t0 + k.dur).toFixed(3), y: k.y })));
      out.fade = root.FOOT && root.FOOT.fadeOf ? root.FOOT.fadeOf(sh, c) : null;   // the page fade of the shot {top, bottom (stage px), bg}, for gates/edge_gate.py
    }
    return out;
  }
  /* the highlights a film draws, for gates/highlight_gate.py: clip-space rects, the window on the clock, the seq frame it
     sits on, and its rects on the 1280x720 stage (through the page scroll and the camera) once it is fully drawn.
     policy: the film's camera policy (default window.FILM_CFG.product_camera), which decides the occurrence of an `until` word */
  function highlightLedger(SHOTS, CL, HL, T, guards, policy) {
    const F = root.FOOT; if (!F || !F.hlSchedule || !T) return [];
    const r3 = x => +(+x).toFixed(3);
    return F.hlSchedule(HL, T, SHOTS, guards, CL, policy).map(function (e) {
      const sh = e.shot >= 0 ? SHOTS[e.shot] : null, c = CL && CL[e.clip];
      const row = { shot: sh ? (sh.name || sh.clip + '@' + (+sh.t0).toFixed(2)) : null, clip: e.clip, id: e.id, kind: e.kind, space: c && c.kind === 'page' ? 'doc' : 'source',
        rects: e.rects, t0: r3(e.a), t1: r3(e.b) };
      if (c) { row.k = +F.kOfClip(c).toFixed(5); row.origin = c.kind === 'page' ? [0, 0] : [c.crop[0], c.crop[1]]; row.w = c.kind === 'page' ? c.w : c.crop[2]; }
      if (e.draw !== undefined) row.draw = r3(e.draw);
      if (e.dropped) row.dropped = e.dropped;
      if (e.invalid) row.invalid = true;
      if (e.reversed) row.reversed = true;                             // its `until` word comes before its start: t1 is then earlier than t0
      if (sh && c && !e.dropped) {
        const tm = Math.min(e.b, e.a + Math.max(0.5, (e.draw || 0) + 0.1)), q = resolve(sh, tm), y = F.scrollAt(sh, tm);
        row.at = r3(tm);
        if (c.kind === 'seq') row.frame = F.seqFrameIndex(sh, c, tm);
        row.stage = e.rects.filter(r => r.length >= 4).map(function (r) { const b = F.laneRect(c, r, y);
          return [r3(STAGE[0] / 2 + q.s * (b[0] - q.cx)), r3(STAGE[1] / 2 + q.s * (b[1] - q.cy)), r3(b[2] * q.s), r3(b[3] * q.s)]; });
        if (sh.staged) row.staged = true;
      }
      return row;
    });
  }

  /* ---------- node CLI ---------- */
  function cli(argv) {
    const path = require('path'), fs = require('fs');
    const args = argv.slice(); const opt = (k, d) => { const i = args.indexOf(k); if (i < 0) return d; const v = args.splice(i, 2)[1]; return v; };
    const outDir = opt('--out', 'out'), fps = parseInt(opt('--fps', '30'), 10), polArg = opt('--policy'), filmArg = opt('--film'); args.splice(args.indexOf('--curves'), 1);
    const [timing, shots, clips] = args;
    if (!timing || !shots) { console.error('usage: node camera.js --curves scenes/timing_<name>_data.js scenes/shots.js [broll/clips.js] [--out out] [--fps 30] [--policy locked|establish-push] [--film film.json]'); process.exit(2); }
    global.window = global; const here = __dirname;
    /* camera policy: --policy, else film.json "product_camera". It is set before shots.js loads, so the edit can read it too. */
    const filmPath = [filmArg, path.resolve(outDir, '..', 'film.json'), path.resolve(path.dirname(path.resolve(shots)), '..', 'film.json'), path.resolve('film.json')].filter(Boolean).find(p => fs.existsSync(p));
    let policy = polArg;
    if (policy === undefined && filmPath) { try { policy = JSON.parse(fs.readFileSync(filmPath, 'utf8')).product_camera; } catch (e) { /* an unreadable film.json is the build's finding, not the lint's */ } }
    if (policy === null) policy = undefined;
    if (policy !== undefined) global.FILM_CFG = Object.assign({}, global.FILM_CFG, { product_camera: policy });
    /* guard windows: the seams the build planned (out/timeline.json, written by export_timeline.js just before this runs) */
    let guards = [];
    if (policy !== undefined) {
      try { const TLJ = JSON.parse(fs.readFileSync(path.resolve(outDir, 'timeline.json'), 'utf8'));
        guards = (TLJ.seams || []).filter(w => w && typeof w.t0 === 'number' && typeof w.t1 === 'number').map(w => [w.t0, w.t1])
          .concat((TLJ.glSeams || []).filter(g => g && typeof g.at === 'number' && typeof g.dur === 'number').map(g => [g.at, +(g.at + g.dur).toFixed(3)]));
      } catch (e) { /* no timeline yet: no guard windows */ }
      guards.sort((a, b) => a[0] - b[0]);
    }
    require(path.resolve(here, 'grammar.js'));
    global.TX = require(path.resolve(here, 'timeline.js')).load(timing);
    require(path.resolve(here, 'footage.js'));
    if (clips && fs.existsSync(clips)) require(path.resolve(clips));
    require(path.resolve(shots));
    const F = global.FILM || {}, SH = global.SHOTS || [], CL = global.CLIPS || {}, HL = global.HL || {};
    if (policy !== undefined) {
      /* camera footage is declared in clips.json ("broll": true); broll/clips.js does not carry the flag, so it is read here */
      try {
        const cj = [path.resolve(outDir, '..', 'clips.json'), path.resolve(path.dirname(path.resolve(shots)), '..', 'clips.json'), path.resolve('clips.json')].find(p => fs.existsSync(p));
        const rows = cj ? JSON.parse(fs.readFileSync(cj, 'utf8')) : [];
        (Array.isArray(rows) ? rows : []).forEach(c => { if (c && c.broll === true && CL[c.name] && CL[c.name].broll === undefined) CL[c.name].broll = true; });
      } catch (e) { /* no readable clips.json: every clip is taken for a product screen */ }
    }
    const cuts = [F.openEnd, F.close].concat(SH.filter(s => !s.seam).map(s => s.t0)).filter(x => typeof x === 'number');
    const curves = SH.map(sh => trace(sh, policy === undefined ? { T: global.TX, CL, HL, fps } : { T: global.TX, CL, HL, fps, policy, guards }));
    const L = lint(SH, policy === undefined ? { cuts } : { cuts, policy, T: global.TX, HL, CL, guards });
    const budgets = SH.map(sh => Object.assign({ shot: sh.name || sh.clip + '@' + (+sh.t0).toFixed(2), clip: sh.clip, sourceWidth: sourceWidth(CL[sh.clip]) }, budget(sh, CL[sh.clip])));
    const seqs = SH.filter(sh => CL[sh.clip] && CL[sh.clip].kind === 'seq').map(sh => Object.assign({ shot: sh.name || sh.clip + '@' + (+sh.t0).toFixed(2), clip: sh.clip, t0: sh.t0, t1: sh.t1 }, seqSchedule(sh, CL[sh.clip], fps)));
    const ladders = SH.map((sh, i) => Object.assign({ shot: sh.name || sh.clip + '@' + (+sh.t0).toFixed(2), t0: sh.t0, t1: sh.t1 }, ladder(sh)));
    // recreated overlays that move inside the footage act (lower thirds: fade in 0.3 s, fade out 0.35 s) are not footage motion
    const acts = (F.acts || []).filter(a => typeof a.t0 === 'number').map(a => [[a.t0 + 0.3, a.t0 + 0.65], [a.t0 + 3.4, a.t0 + 3.85]]).flat();
    fs.mkdirSync(path.resolve(outDir), { recursive: true });
    const curvesDoc = { fps, total: global.TX.total, openEnd: F.openEnd, close: F.close, cuts, allow: acts, shots: curves };
    const reportDoc = { fps, rules: RULES, ladders, lint: L, budget: budgets, seqs, cuts };
    if (policy !== undefined) {                                        // a film with no policy writes the two files exactly as 5.2.6 did
      curvesDoc.policy = policy;
      reportDoc.policy = { name: policy, rules: POLICY, allowed: L.allowed || [], runs: runsOf(SH).filter(r => r.length > 1).map(r => r.map(i => curves[i].shot)), guards };
      reportDoc.highlights = highlightLedger(SH, CL, HL, global.TX, guards, policy);
    }
    fs.writeFileSync(path.resolve(outDir, 'camera_curves.json'), JSON.stringify(curvesDoc, null, 1));
    fs.writeFileSync(path.resolve(outDir, 'camera_report.json'), JSON.stringify(reportDoc, null, 1));
    const pad = (s, n) => String(s).padEnd(n);
    console.log(pad('shot', 18) + pad('verbs', 34) + pad('peak px/f', 11) + pad('dwell s', 16) + 'upsample');
    curves.forEach((c, i) => console.log(pad(c.shot, 18) + pad(c.verbs.join(',') || 'flat', 34) + pad(c.peak, 11) + pad(c.dwell.map(d => d.toFixed(1)).join(','), 16) + budgets[i].upsample + ' ' + budgets[i].level));
    L.items.forEach(x => console.log(`  ${x.level}  ${x.shot}  ${x.rule}: ${x.detail}`));
    if (policy !== undefined) console.log(`camera policy ${policy}${filmPath && polArg === undefined ? ' (' + path.basename(filmPath) + ')' : ''} | ${(L.allowed || []).length} allowed push | ${reportDoc.highlights.length} highlights | ${guards.length} guard windows`);
    const bad = budgets.filter(b => b.level === 'fail' || b.headroomFails.length);
    console.log(`${curves.length} shots -> ${outDir}/camera_curves.json, ${outDir}/camera_report.json | lint ${L.fails} FAIL ${L.warns} WARN | budget ${bad.length} over`);
    process.exit(L.fails || bad.length ? 1 : 0);
  }

  /* ---------- selftest (node): the ease aliases agree with the grammar table, the idle respects the footage lane, lint sees it ---------- */
  function selftest() {
    const fails = [], near = (a, b, eps) => Math.abs(a - b) <= (eps || 1e-12);
    const closed = { out: x => Math.sin(x * Math.PI / 2), io: x => 0.5 - 0.5 * Math.cos(x * Math.PI), p2: x => 1 - Math.pow(1 - x, 2), p3: x => 1 - Math.pow(1 - x, 3), p4: x => 1 - Math.pow(1 - x, 4),
      expo: x => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * x)), p2in: x => x * x, p3in: x => x * x * x, p4in: x => x * x * x * x, p2io: x => (x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2), p3io: x => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2), lin: x => x };
    for (const k of Object.keys(EASE_GSAP)) for (const x of [0, 0.1, 0.25, 0.5, 0.73, 0.9, 1]) if (!near(EASE[k](x), closed[k](x))) fails.push(`ease ${k}(${x}) = ${EASE[k](x)} != ${closed[k](x)}`);
    for (const k of Object.keys(EASE_GSAP)) if (EASE[k](-1) !== 0 || EASE[k](2) !== 1) fails.push(`ease ${k} does not clamp`);
    if (easeOf('power3.inOut')(0.5) !== 0.5 || !near(easeOf('power3.inOut')(0.25), 4 * 0.25 * 0.25 * 0.25)) fails.push('GSAP name power3.inOut not routed through G.easeFn');
    if (!near(easeOf('back.out(1.6)')(1), 1) || easeOf('back.out(1.6)')(0.7) <= 1) fails.push('back.out(1.6) overshoot missing');
    if (easeOf('no-such-ease') !== EZ || !knownEase('p4') || knownEase('bogus.ease')) fails.push('easeOf fallback / knownEase');
    const card = idle(1.3, 0, { dur: 6 }), lane = idle(1.3, 0, { dur: 6, footage: true }), hot = idle(1.3, 0, { dur: 6, footage: true, ds: 0.05, ax: 12 });
    if (!(Math.abs(card.dx) > 0 && Math.abs(card.dy) > 0)) fails.push('recreated idle froze'); if (lane.dx !== 0 || lane.dy !== 0) fails.push('footage idle travels');
    if (Math.abs(hot.ds - 1) > RULES.idle.footageMax + 1e-12 || Math.abs(hot.ds - lane.ds) > 1e-12) fails.push('footage breath not capped at footageMax');
    const sh = { t0: 0, t1: 6, s0: 1.3, c0: [640, 360], idle: { ds: 0.05, ax: 12 } };
    const rl = resolve(sh, 1.3, { footage: true }), rc = resolve(sh, 1.3, { footage: false });
    if (near(rl.s, rc.s) || !near(rl.s, 1.3 * lane.ds)) fails.push('resolve does not scope the idle to the lane');
    const L = lint([sh]); if (L.items.filter(x => x.rule === 'idle on footage').length !== 2) fails.push('lint: idle-on-footage warnings ' + JSON.stringify(L.items));
    const Lc = lint([sh], { footage: false }); if (Lc.items.some(x => x.rule === 'idle on footage')) fails.push('lint flags a recreated idle');
    const pz = clampPose({ s: 2, cx: 0, cy: 0 }); if (pz.cx !== 320 || pz.cy !== 180) fails.push('clampPose');
    if (!near(nudge(1), 1) || nudge(0) !== 0 || whipBlur(1, 18) !== 0) fails.push('whip curve ends');
    const lu = lint([{ t0: 0, t1: 6, moves: [{ t0: 1, dur: 1, s: 1.3, c: [640, 360], ease: 'power4.inOut' }] }]); if (lu.items.some(x => x.rule === 'unknown ease')) fails.push('lint rejects a grammar-table GSAP ease');
    const pol = selftestPolicy(); pol.fails.forEach(f => fails.push(f));
    return { ok: !fails.length, fails, eases: Object.keys(EASE_GSAP).length, footageMax: RULES.idle.footageMax, footage: RULES.idle.footage, policyChecks: pol.checks };
  }
  /* camera policy (v5.3): every rule on a shot that must trigger it and on one that must not; no policy = the 5.2.6 lint */
  function selftestPolicy() {
    const fails = []; let n = 0;
    const ok = (c, m) => { n++; if (!c) fails.push('policy: ' + m); };
    if (!root.FOOT && typeof require === 'function') { try { require('./footage.js'); } catch (e) { /* the checks below say so */ } }
    const F = root.FOOT; ok(F && F.hlSchedule, 'lib/footage.js (v5.3) not beside camera.js'); if (!F || !F.hlSchedule) return { fails, checks: n };
    const C = [640, 360], full = shots => F.fullscreen(shots, {});
    const failsOf = L => L.items.filter(x => x.level === 'FAIL').map(x => x.rule).sort().join(','), warnsOf = L => L.items.filter(x => x.level === 'WARN').map(x => x.rule).sort().join(',');
    const pumpy = () => ({ t0: 0, t1: 20, clip: 'a', moves: [1, 4, 7, 10, 13, 16].map((t, j) => ({ t0: t, dur: 1, s: j % 2 ? 1 : 1.5, c: C })) });
    /* no policy: the lint, the trace and RULES are what 5.2.6 had, even for a zoom pump and a staged, drifting shot */
    ok(JSON.stringify(lint([pumpy(), { t0: 20, t1: 22, clip: 'a', staged: true, drift: 0.01, establish: { hold: 0.9, dur: 1.2 }, allow_push: true, run: 'x' }])) === '{"items":[],"fails":0,"warns":0}', 'no policy: the lint result changed');
    ok(JSON.stringify(Object.keys(trace({ t0: 0, t1: 1, clip: 'a', staged: true }, {}))) === '["shot","clip","kind","t0","t1","seam","enter","cutAt","fps","samples","speed","peak","shape","verbs","dwell","windows"]', 'no policy: the trace gained keys');
    ok(Object.keys(RULES).join(',') === 'punch,zoom,headroom,budget,whip,zoomThrough,connector,focus,dolly,idle,hit,streak,seams,onion', 'RULES changed (the legacy report dumps it)');
    ok(policyOf({}) === undefined && policyOf({ policy: null }) === undefined && policyOf({ policy: 'locked' }) === 'locked', 'policyOf');
    /* locked: an honest film (whole screen, scale 1, a scroll that ends in time) has nothing to report */
    const flat = () => ({ t0: 0, t1: 8, clip: 'a' }), page = () => ({ t0: 8, t1: 12, clip: 'b', s0: 1, c0: C, y0: 0, scroll: [{ t0: 9, dur: 1, y: 600 }] });
    let L = lint([flat(), page()], { policy: 'locked' });
    ok(L.items.length === 0 && L.policy === 'locked' && L.allowed.length === 0, 'locked: an honest film is flagged ' + JSON.stringify(L.items));
    const one = (sh, want, msg, o) => { const r = lint([sh], Object.assign({ policy: 'locked' }, o || {})); ok(failsOf(r) === want, 'locked: ' + msg + ' -> [' + failsOf(r) + ']'); return r; };
    one({ t0: 0, t1: 8, clip: 'a', s0: 1.15, c0: [700, 380] }, 'locked start', 'a framed start');
    one({ t0: 0, t1: 8, clip: 'a', s0: 1.002, c0: C }, '', 'scale 1.002 is inside the 0.003 tolerance');
    one(full([{ t0: 0, t1: 8, clip: 'a', s0: 1.3, c0: C, establish: { hold: 0.9, dur: 1.2 } }])[0], 'locked establish', 'an establishing push (reported once)');
    one({ t0: 0, t1: 8, clip: 'a', moves: [{ t0: 2, dur: 1, s: 1.2, c: C }] }, 'locked move', 'a push');
    one({ t0: 0, t1: 8, clip: 'a', s0: 1.2, c0: C, moves: [{ t0: 2, dur: 1, s: 1, c: C }] }, 'locked move,locked start', 'a framed start that pulls back');
    L = one({ t0: 0, t1: 8, clip: 'a', moves: [{ t0: 2, dur: 4, s: 1.018, c: C }] }, 'locked move', 'a 1.8 % push over 4 s, too slow to earn a verb');
    ok(/slow move to x1\.018/.test(L.items[0].detail), 'locked: the slow push is named with its scale: ' + L.items[0].detail);
    one({ t0: 0, t1: 8, clip: 'a', moves: [{ t0: 2, dur: 2, s: 1.004, c: C }] }, 'locked move', 'a move to x1.004, outside the tolerance');
    one({ t0: 0, t1: 8, clip: 'a', moves: [{ t0: 2, dur: 2, s: 1.002, c: C }] }, '', 'a move to x1.002 is inside the tolerance');
    /* locked: the clip itself is the whole recorded screen (a 1920 px recording) */
    const CLc = { whole: { kind: 'still', crop: [0, 0, 1920, 1080] }, part: { kind: 'still', crop: [320, 180, 1280, 720] }, bare: { kind: 'page', w: 1200, h: 3000, band: [360, 100, 1200, 900] },
      framed: { kind: 'page', w: 1400, h: 2420, band: [480, 150, 1400, 900], chrome: 3 }, harbour: { kind: 'seq', frames: 90, fps: 30, crop: [240, 135, 1440, 810], broll: true } };
    const crop = (clip, want, msg, more, policy) => { const r = lint([Object.assign({ t0: 0, t1: 8, clip }, more || {})], { policy: policy || 'locked', CL: CLc }); ok(failsOf(r) === want, 'locked crop: ' + msg + ' -> [' + failsOf(r) + ']'); return r; };
    crop('whole', '', 'the whole frame'); crop('framed', '', 'a page inside its chrome');
    L = crop('part', 'locked crop', 'a still cut to a 1280 px crop');
    ok(/1280 px wide part of the recording, drawn x1\.500/.test(L.items[0].detail), 'locked crop: the finding gives the crop and the scale: ' + L.items[0].detail);
    L = crop('bare', 'locked crop', 'a page drawn without its chrome');
    ok(/without its chrome, x1\.600/.test(L.items[0].detail), 'locked crop: a bare page is told to add its chrome: ' + L.items[0].detail);
    crop('harbour', '', 'camera footage (clips.json "broll": true) may be cropped');
    crop('part', '', 'allow_push exempts the framing a crop is', { allow_push: 'the owner asked to see this panel closer' });
    crop('part', '', 'an establish-push film may show a part of the screen', null, 'establish-push');
    ok(shownScale(CLc.whole) === 1 && shownScale(CLc.part) === 1.5 && shownScale(CLc.framed) === 1 && shownScale(undefined) === 1 && shownScale({ kind: 'still' }) === 1, 'shownScale');
    one({ t0: 0, t1: 8, clip: 'a', drift: 0.01 }, 'locked drift', 'drift');
    one({ t0: 0, t1: 8, clip: 'a', idle: {} }, 'locked idle', 'idle');
    one({ t0: 0, t1: 8, clip: 'a', staged: true }, 'locked staging', 'staging');
    one({ t0: 0, t1: 8, clip: 'a', enter: { kind: 'zoomthrough' } }, 'locked entry', 'an entry accent');
    /* locked: allow_push exempts the push, is listed, needs a reason, is capped at two, and follows the pump rules */
    const push = why => Object.assign(full([{ t0: 0, t1: 8, clip: 'a', s0: 1.6, c0: [900, 300], establish: { hold: 1.0, dur: 1.2 } }])[0], why === undefined ? {} : { allow_push: why });
    L = one(push('the owner asked to see the run log closer'), '', 'an allowed push');
    ok(L.allowed.length === 1 && L.allowed[0].reason === 'the owner asked to see the run log closer' && L.items.filter(x => x.level === 'NOTE' && x.rule === 'allowed push').length === 1 && L.fails === 0 && L.warns === 0, 'locked: an allowed push is listed as a NOTE and not counted');
    one(push(true), 'allow_push reason,locked establish', 'allow_push: true is not a reason');
    one(push('ok'), 'allow_push reason,locked establish', 'a three-letter reason');
    one(push('........'), 'allow_push reason,locked establish', 'eight dots are not words');
    ok(reasonOf('  the owner asked  ') === 'the owner asked' && reasonOf('12345678') === '' && reasonOf(12345678) === '' && reasonOf('\u00dcbersicht gr\u00f6\u00dfer') !== '', 'reasonOf: at least 8 characters with a letter, in any script');
    one(Object.assign(push('the owner asked to see the run log closer'), { staged: true, drift: 0.01 }), 'locked drift,locked staging', 'allow_push does not allow staging or drift');
    one(Object.assign(push('the owner asked to see the run log closer'), { moves: push().moves.concat([{ t0: 4, dur: 1, s: 1.8, c: C, abs: true }, { t0: 6, dur: 1, s: 1.9, c: C, abs: true }]) }), 'one move', 'an allowed push still gets one establish plus one move');
    const three = [0, 8, 16].map(t => Object.assign(push('the owner asked for this panel'), { t0: t, t1: t + 8, clip: 'c' + t, moves: [{ t0: t + 1, dur: 1.2, s: 1.6, c: [900, 300], ease: 'io' }] }));
    ok(failsOf(lint(three, { policy: 'locked' })) === 'allowed pushes' && failsOf(lint(three.slice(0, 2), { policy: 'locked' })) === '', 'locked: three allowed pushes fail, two pass');
    /* establish-push: the zoom-pump rules */
    const est = (t0, t1, clip, more) => Object.assign(full([{ t0, t1, clip, s0: 1.4, c0: [700, 300], establish: { hold: 0.9, dur: 1.2 } }])[0], more || {});
    const framed = (t0, t1, clip, more) => Object.assign({ t0, t1, clip, s0: 1.4, c0: [700, 300] }, more || {});
    const ep = (shots, want, msg) => { const r = lint(shots, { policy: 'establish-push' }); ok(failsOf(r) === want, 'establish-push: ' + msg + ' -> [' + failsOf(r) + ']'); };
    ep([est(0, 10, 'a', {}), framed(10, 18, 'a', { moves: [{ t0: 13, dur: 1, s: 1.7, c: [760, 300] }] }), est(18.4, 26, 'b')], '', 'an honest edit (establish + one move; a run whose first shot establishes)');
    ep([Object.assign(est(0, 10, 'a'), { moves: est(0, 10, 'a').moves.concat([{ t0: 4, dur: 1, s: 1.7, c: C, abs: true }]) })], '', 'establish plus one move');
    ep([Object.assign(est(0, 12, 'a'), { moves: est(0, 12, 'a').moves.concat([{ t0: 4, dur: 1, s: 1.7, c: C, abs: true }, { t0: 7, dur: 1, s: 1.9, c: C, abs: true }]) })], 'one move', 'establish plus two moves');
    ep([{ t0: 0, t1: 10, clip: 'a', moves: [{ t0: 1, dur: 1, s: 1.3, c: C }, { t0: 4, dur: 1, s: 1.6, c: C }] }], '', 'the whole screen, a push written by hand, one more move: the first push is the establish');
    ep([{ t0: 0, t1: 12, clip: 'a', moves: [{ t0: 1, dur: 1, s: 1.3, c: C }, { t0: 4, dur: 1, s: 1.6, c: C }, { t0: 8, dur: 1, s: 1.9, c: C }] }], 'one move', 'an establish by hand plus two moves');
    ep([{ t0: 0, t1: 10, clip: 'a', s0: 1.3, c0: C, moves: [{ t0: 1, dur: 1, s: 1.5, c: C }, { t0: 4, dur: 1, s: 1.7, c: C }] }], 'one move', 'two moves on a shot that opens framed');
    ep([{ t0: 0, t1: 10, clip: 'a', moves: [{ t0: 1, dur: 1, s: 1.3, c: C }] }], '', 'one move, no establish');
    const hand = (t0, t1, clip) => ({ t0, t1, clip, moves: [{ t0: t0 + 0.9, dur: 1.2, s: 1.5, c: [700, 300] }] });
    ep([hand(0, 8, 'a'), hand(8, 16, 'a'), hand(16, 24, 'a')], 'run establish,run establish', 'every shot of a run goes back to the whole screen and pushes in again, written by hand');
    ep([{ t0: 0, t1: 8, clip: 'a' }, hand(8, 16, 'a')], '', 'a run that has only held the whole screen may push in on its second shot');
    ep([hand(0, 8, 'a'), framed(8, 16, 'a', { moves: [{ t0: 10, dur: 1, s: 1.7, c: [760, 300] }] })], '', 'after an establish by hand the next shot opens framed and makes its one move');
    ep([Object.assign(est(0, 10, 'a'), { moves: est(0, 10, 'a').moves.concat([{ t0: 5, dur: 1, s: 1, c: C, abs: true }]) })], 'scale reversal', 'push in, then pull back');
    ep([{ t0: 0, t1: 10, clip: 'a', s0: 1.5, c0: C, moves: [{ t0: 3, dur: 1, s: 1.5, c: [800, 360] }] }], '', 'a pan is not a reversal');
    ep([{ t0: 0, t1: 2.2, clip: 'a', s0: 1.15, c0: [720, 400], moves: [{ t0: 0.5, dur: 0.8, s: 1, c: C }] }], 'short shot move', 'a move on a 2.2 s shot');
    ep([{ t0: 0, t1: 2.2, clip: 'a', s0: 1.15, c0: [720, 400] }, { t0: 2.2, t1: 5.2, clip: 'b', moves: [{ t0: 3.2, dur: 1, s: 1.3, c: C }] }], '', 'a held 2.2 s shot, and a move on a 3.0 s shot');
    ep([est(0, 8, 'a'), est(8, 16, 'a')], 'run establish', 'the same clip establishes twice in a row');
    ep([est(0, 8, 'a'), est(10, 18, 'a')], '', 'the same clip after a 2 s card is a new run');
    ep([est(0, 8, 'a', { run: 'console' }), est(8.3, 16, 'b', { run: 'console' })], 'run establish', 'two clips of one declared surface');
    ep([est(0, 8, 'a', { run: 'list' }), est(8, 16, 'a', { run: 'detail' })], '', 'different run ids on one clip are different surfaces');
    ep([pumpy()], 'one move,scale reversal', 'a zoom pump');
    ok(JSON.stringify(runsOf([est(0, 8, 'a'), framed(8, 12, 'a'), est(12, 20, 'b'), est(22, 30, 'b')])) === '[[0,1],[2],[3]]', 'runsOf');
    ok(failsOf(lint([flat()], { policy: 'lock' })) === 'camera policy', 'an unknown policy name fails');
    /* page scroll */
    ok(failsOf(lint([{ t0: 8, t1: 12, clip: 'b', scroll: [{ t0: 11.5, dur: 1, y: 600 }] }], { policy: 'locked' })) === 'scroll across cut', 'a scroll still running at the cut');
    L = lint([{ t0: 8, t1: 12, clip: 'b', scroll: [{ t0: 9, dur: 0.3, y: 900 }] }], { policy: 'establish-push' });
    ok(failsOf(L) === '' && warnsOf(L) === 'scroll fast', 'a 3000 px/s scroll warns');
    ok(failsOf(lint([{ t0: 8, t1: 12, clip: 'b', scroll: [], scrollPlan: { issues: ['stop 1: too far'] } }])) === 'scroll plan', 'a scroll plan issue fails with or without a policy');
    /* time_lapse: a wait played fast is declared; the key means nothing on a still */
    const CLq = { a: { kind: 'seq', frames: 300, fps: 30, crop: [0, 0, 1920, 1080] }, b: { kind: 'still', crop: [0, 0, 1920, 1080] } };
    const lapse = (sh, want, msg) => { const r = lint([sh], { policy: 'locked', CL: CLq }); ok(warnsOf(r) === want && failsOf(r) === '', 'time lapse: ' + msg + ' -> [' + warnsOf(r) + '] [' + failsOf(r) + ']'); };
    lapse({ t0: 0, t1: 4, clip: 'a', play: { at: 0, rate: 6 } }, 'time lapse', 'x6 playback with no declaration');
    lapse({ t0: 0, t1: 4, clip: 'a', play: { at: 0, rate: 6 }, time_lapse: true }, '', 'x6 playback, declared');
    lapse({ t0: 0, t1: 4, clip: 'a', play: { at: 0, rate: 1.4 } }, '', 'x1.4 needs no declaration');
    lapse({ t0: 0, t1: 4, clip: 'b', time_lapse: true }, 'time lapse', 'time_lapse on a still');
    lapse({ t0: 0, t1: 4, clip: 'a', time_lapse: 'yes' }, 'time lapse', 'a value that is not true or false');
    /* highlights: at most two at once, none that never shows; tags and back-to-back highlights are fine */
    const T = { wt: (ph, w) => ({ s: 0, a: 1, b: 1.5, c: 2, d: 6, e: 7.9, z: 40 }[w]) };
    const h1 = { id: 'h1', kind: 'mark', r: [300, 300, 600, 30], cue: ['p', 'a'], until: ['p', 'd'] }, h2 = { id: 'h2', kind: 'box', r: [300, 340, 600, 30], cue: ['p', 'b'], until: ['p', 'd'] };
    const h3 = { id: 'h3', kind: 'mark', r: [300, 380, 600, 30], cue: ['p', 'c'] }, h4 = { id: 'h4', kind: 'line', r: [300, 420, 600, 30], cue: ['p', 'd'] }, tg = { id: 'tg', kind: 'tag', r: [300, 460], label: 'x', cue: ['p', 'a'] };
    const hl = (list, want, wantW, msg, guards) => { const r = lint([flat()], { policy: 'locked', T, HL: { a: list }, CL: { a: { kind: 'still', crop: [0, 0, 1920, 1080] } }, guards }); ok(failsOf(r) === want && warnsOf(r) === wantW, 'highlights: ' + msg + ' -> [' + failsOf(r) + '] [' + warnsOf(r) + ']'); };
    hl([h1, h2, tg], '', '', 'two highlights and a tag');
    hl([h1, h2, h3], 'highlights stacked', '', 'three at once');
    hl([h1, h2, h4], '', '', 'one ends as the next starts');
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 9, 9], cue: ['p', 'e'] }], 'highlight dropped', '', 'a mark 0.1 s before the cut');
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'b'] }], 'highlight dropped', '', 'a mark swallowed by a guard window', [[1.1, 1.45]]);
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'd'] }], '', '', 'a mark trimmed by a guard window still shows', [[5.5, 6.2]]);
    hl([{ id: 'x', kind: 'box', r: [0, 0, 9, 9], cue: ['p', 'z'] }], '', 'highlight off shot', 'a cue spoken after the last shot of the clip');
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 300, 20], cue: ['p', 's'], dt: -0.15, until: ['p', 'c'] }], '', '', 'a mark that leads the first word of its shot by 0.15 s');
    hl([{ id: 'x', kind: 'box', r: [0, 0, 9, 9] }], 'highlight invalid', '', 'a box with no cue (the lane would throw on it)');
    hl([{ id: 'x', kind: 'mark', cue: ['p', 'a'] }], 'highlight invalid', '', 'a mark with no rect');
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 0, 20], cue: ['p', 'a'] }], 'highlight invalid', '', 'a mark with no width');
    hl([{ id: 'x', kind: 'mark', r: [0, 0, 300, 20], cue: ['p', 'a'], until: ['p', 'b'] }, { id: 'x', kind: 'mark', r: [0, 40, 300, 20], cue: ['p', 'c'] }], 'highlight invalid', '', 'two highlights of one clip with the same id');
    /* a highlight whose `until` word is spoken before it starts: an error of its own, and not one of the highlights on screen.
       rvS ends at 0 s and starts at 2 s, while h1 and h2 are up; rvE ends at 1 s and starts at 7.9 s, after the three have gone */
    const rvS = { id: 'rv', kind: 'box', r: [300, 500, 600, 30], cue: ['p', 'c'], until: ['p', 's'] }, rvE = { id: 'rv', kind: 'box', r: [300, 500, 600, 30], cue: ['p', 'e'], until: ['p', 'a'] };
    hl([Object.assign({}, rvS, { kind: 'mark' })], 'highlight reversed', '', 'a mark whose `until` word is spoken before its cue (its own rule, not "highlight dropped")');
    hl([rvS], 'highlight reversed', '', 'a box whose `until` word is spoken before its cue');
    hl([h1, h2, rvS], 'highlight reversed', '', 'two highlights and a reversed box: the box is not counted as a third');
    hl([h1, h2, h3, rvE], 'highlight reversed,highlights stacked', '', 'three at once are still found beside a reversed box');
    hl([{ id: 'x', kind: 'tag', r: [300, 460], label: 'x', cue: ['p', 'z'], until: ['p', 'a'] }], 'highlight reversed', '', 'a reversed tag whose cue is spoken after the last shot of its clip (an error, not "off shot")');
    hl([{ id: 'x', kind: 'box', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'a'] }], '', '', 'a box that ends on its own cue word is not reversed');
    L = lint([flat()], { policy: 'locked', T, HL: { a: [rvS] }, CL: { a: { kind: 'still', crop: [0, 0, 1920, 1080] } } });
    ok(L.items.length === 1 && L.items[0].shot === 'a@0.00#0' && L.items[0].detail === "'rv' (box) on clip a: it ends before it starts: its `until` word (p, s) ends it at 0.00 s and its cue starts it at 2.00 s",
      'highlights: the reversed finding names the shot and both moments: ' + JSON.stringify(L.items));
    let threw = null;
    try { trace(flat(), { T, HL: { a: [{ id: 'x', kind: 'mark', cue: ['p', 'a'] }, { id: 'y', kind: 'box', r: [0, 0, 9, 9] }] }, CL: { a: { kind: 'still', crop: [0, 0, 1920, 1080] } }, policy: 'locked' }); } catch (e) { threw = e; }
    ok(!threw, 'trace: an entry the lane cannot draw is left to the lint, it does not throw: ' + (threw && threw.message));
    ok(JSON.stringify(lint([flat()], { T, HL: { a: [h1, h2, h3] } })) === '{"items":[],"fails":0,"warns":0}', 'no policy: highlights are not linted');
    /* what the gates read */
    const tr = trace(Object.assign(page(), { allow_push: ' the owner asked for it ', run: 'console', time_lapse: true }), { policy: 'locked' });
    ok(tr.staged === false && tr.allow_push === 'the owner asked for it' && tr.run === 'console' && tr.time_lapse === true && JSON.stringify(tr.scrollStops) === '[{"t":8,"y":0},{"t":10,"y":600}]', 'trace: policy keys ' + JSON.stringify([tr.staged, tr.allow_push, tr.run, tr.time_lapse, tr.scrollStops]));
    /* the page fade of a shot rides along under a policy (gates/edge_gate.py measures it); null when the shot has none */
    const trF = trace({ t0: 8, t1: 12, clip: 'framed', y0: 760, fade: { top: 32, bottom: 24 } }, { policy: 'locked', CL: CLc });
    const trW = trace(F.withScroll({ t0: 8, t1: 12, clip: 'framed', y0: 0 }, [{ y: 760, at: 10 }], { CL: CLc }), { policy: 'establish-push', CL: CLc });
    ok(JSON.stringify(trF.fade) === '{"top":32,"bottom":24,"bg":"#fff"}' && JSON.stringify(trW.fade) === '{"top":32,"bottom":32,"bg":"#fff"}' && tr.fade === null
      && trace({ t0: 0, t1: 2, clip: 'whole', fade: { top: 32 } }, { policy: 'locked', CL: CLc }).fade === null && !('fade' in trace({ t0: 8, t1: 12, clip: 'framed', y0: 760, fade: { top: 32 } }, { CL: CLc })),
      'trace: the page fade of a shot, written by hand or by FOOT.withScroll, is carried under a policy and only there: ' + JSON.stringify([trF.fade, trW.fade, tr.fade]));
    const trC = trace({ t0: 0, t1: 2, clip: 'part' }, { policy: 'locked', CL: CLc }), trB = trace({ t0: 0, t1: 2, clip: 'harbour' }, { policy: 'locked', CL: CLc });
    ok(tr.shown === 1 && tr.broll === false && trC.shown === 1.5 && trC.broll === false && trB.shown === 1.3333 && trB.broll === true, 'trace: how large the clip is drawn, and whether it is camera footage ' + JSON.stringify([tr.shown, trC.shown, trB.shown, trB.broll]));
    const CLs = { a: { kind: 'still', crop: [0, 0, 1920, 1080] } };
    ok(JSON.stringify(trace(flat(), { T, HL: { a: [h1, h2] }, CL: CLs, policy: 'locked' }).windows.hl) === '[[1,1.4],[5.75,6],[1.5,1.82],[6,6.3]]', 'trace: a mark schedules its draw-on and its fade-out ' + JSON.stringify(trace(flat(), { T, HL: { a: [h1, h2] }, CL: CLs, policy: 'locked' }).windows.hl));
    /* the occurrence of an `until` word on a box ('x' is spoken at 3 s and again at 5 s): the first one with no policy, as
       5.2.6 traced it; the one the entry names under a policy, in the trace and in the ledger the gates read */
    const T2 = { wt: (ph, w, k) => (w === 'x' ? (k === 2 ? 5 : 3) : T.wt(ph, w)) };
    const hu = { id: 'hu', kind: 'box', r: [300, 340, 600, 30], cue: ['p', 'a'], until: ['p', 'x', 2] };
    const hlOf = o => JSON.stringify(trace(flat(), Object.assign({ T: T2, HL: { a: [hu] }, CL: CLs }, o)).windows.hl);
    ok(hlOf({}) === '[[1,1.32],[3,3.3]]' && hlOf({ policy: null }) === '[[1,1.32],[3,3.3]]' && hlOf({ policy: 'locked' }) === '[[1,1.32],[5,5.3]]' && hlOf({ policy: 'establish-push' }) === '[[1,1.32],[5,5.3]]',
      'trace: a box fades out on the first occurrence of its `until` word with no policy and on the named one under a policy ' + hlOf({}) + ' ' + hlOf({ policy: 'locked' }));
    const ledU = pol => highlightLedger([flat()], CLs, { a: [hu] }, T2, [], pol)[0].t1;
    ok(ledU('locked') === 5.3 && ledU(null) === 3.3, 'highlightLedger: the end of a box follows the same occurrence ' + JSON.stringify([ledU('locked'), ledU(null)]));
    const led = highlightLedger([flat()], CLs, { a: [h1, tg, { id: 'x', kind: 'mark', r: [0, 0, 9, 9], cue: ['p', 'e'] }] }, T, []);
    ok(led.length === 3 && led[0].shot === 'a@0.00' && led[0].space === 'source' && JSON.stringify(led[0].stage) === '[[200,200,400,20]]' && led[0].t0 === 1 && led[0].t1 === 6 && led[0].draw === 0.4 && led[0].at === 1.5 && led[1].stage.length === 0 && /under 0.2 s/.test(led[2].dropped) && led[2].stage === undefined,
      'highlightLedger: ' + JSON.stringify(led));
    const pg = { kind: 'page', w: 1400, h: 2420, band: [480, 150, 1400, 900], chrome: 3, offsets: [0] };
    const ledP = highlightLedger([{ t0: 0, t1: 8, clip: 'a', y0: 0, scroll: [{ t0: 0.2, dur: 0.6, y: 760 }] }], { a: pg }, { a: [Object.assign({}, h1, { r: [16, 1030, 400, 26] })] }, T, []);
    ok(ledP[0].space === 'doc' && Math.abs(ledP[0].stage[0][1] - (150 + 1030 - 760) * 1280 / 1920) < 0.01 && Math.abs(ledP[0].stage[0][0] - 496 * 1280 / 1920) < 0.01, 'highlightLedger: a page highlight follows the scroll ' + JSON.stringify(ledP[0].stage));
    const ledR = highlightLedger([flat()], CLs, { a: [rvS] }, T, [], 'locked');
    ok(ledR.length === 1 && ledR[0].reversed === true && ledR[0].invalid === true && ledR[0].shot === 'a@0.00' && ledR[0].t0 === 2 && ledR[0].t1 === 0 && /ends before it starts/.test(ledR[0].dropped) && ledR[0].stage === undefined,
      'highlightLedger: a reversed highlight is listed with its flag, its two moments and no stage rect: ' + JSON.stringify(ledR));
    /* the trace of a highlight that never shows: no window under a policy (gates/motion_diag.py reads windows.hl as scheduled
       motion, the freeze rule of the QA runner as life on screen); with no policy the two fades, as 5.2.6 traced them. That
       is the reversed one, and a box, row or tag that is on screen at no time of the shot: its cue is spoken after the shot
       has ended (offL, at 40 s), or it has faded out before the shot opens (offE is gone at 2.3 s; the shot `late` opens at
       8 s). One that is still fading when its shot opens (`mid` opens at 6.2 s, `upto` fades from 6 s) keeps both fades. */
    const hlR = (list, o, sh) => JSON.stringify(trace(sh || flat(), Object.assign({ T, HL: { a: list }, CL: CLs }, o)).windows.hl);
    const rvRow = Object.assign({}, rvS, { kind: 'row' }), rvTag = { id: 'rv', kind: 'tag', r: [300, 500], label: 'x', cue: ['p', 'c'], until: ['p', 's'] }, rvMark = Object.assign({}, rvS, { kind: 'mark' });
    const offL = k => ({ id: 'x', kind: k, r: k === 'tag' ? [300, 460] : [0, 0, 9, 9], label: 'x', cue: ['p', 'z'] }), offE = { id: 'x', kind: 'box', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'c'] };
    const upto = { id: 'x', kind: 'box', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'd'] }, late = { t0: 8, t1: 12, clip: 'a' }, mid = { t0: 6.2, t1: 12, clip: 'a' };
    const revOk = ['locked', 'establish-push'].every(p => [rvS, rvRow, rvTag, rvMark].every(h => hlR([h], { policy: p }) === '[]')) && hlR([h2, rvS], { policy: 'locked' }) === '[[1.5,1.82],[6,6.3]]'
      && hlR([{ id: 'x', kind: 'box', r: [0, 0, 9, 9], cue: ['p', 'a'], until: ['p', 'a'] }], { policy: 'locked' }) === '[[1,1.32],[1,1.3]]'
      && hlR([rvS], {}) === '[[2,2.32],[0,0.3]]' && hlR([rvS], { policy: null }) === '[[2,2.32],[0,0.3]]';
    const offOk = ['locked', 'establish-push'].every(p => ['box', 'row', 'tag'].every(k => hlR([offL(k)], { policy: p }) === '[]') && hlR([offE], { policy: p }, late) === '[]' && hlR([upto], { policy: p }, late) === '[]')
      && hlR([upto], { policy: 'locked' }, mid) === '[[1,1.32],[6,6.3]]' && hlR([h2, offL('box')], { policy: 'locked' }) === '[[1.5,1.82],[6,6.3]]'
      && hlR([offL('box')], {}) === '[[40,40.32]]' && hlR([offE], {}, late) === '[[1,1.32],[2,2.3]]' && hlR([offE], { policy: null }, late) === '[[1,1.32],[2,2.3]]';
    ok(revOk && offOk,
      'trace: a box, row, tag or mark that ends before it starts, and a box, row or tag that is on screen at no time of the shot, get no window under a policy; a box that ends on its own cue word, or is still fading when its shot opens, keeps both; with no policy the two of a box are written as 5.2.6 wrote them: '
      + JSON.stringify([hlR([rvS], { policy: 'locked' }), hlR([rvRow], { policy: 'locked' }), hlR([rvTag], { policy: 'establish-push' }), hlR([h2, rvS], { policy: 'locked' }), hlR([rvS], {}),
        hlR([offL('box')], { policy: 'locked' }), hlR([offL('tag')], { policy: 'establish-push' }), hlR([offE], { policy: 'locked' }, late), hlR([upto], { policy: 'locked' }, mid), hlR([offL('box')], {}), hlR([offE], {}, late)]));
    /* what gates/overlay_gate.py reads from out/camera_curves.json, with and without a policy: per shot t0, samples {t, s, cx, cy},
       and windows.scroll / stream / reveal / seq as [t0, t1] pairs */
    const pairs = w => Array.isArray(w) && w.every(p => Array.isArray(p) && p.length === 2 && typeof p[0] === 'number' && typeof p[1] === 'number' && p[1] >= p[0]);
    const busy = { t0: 8, t1: 12, clip: 'a', y0: 0, scroll: [{ t0: 9, dur: 1, y: 600 }], stream: { t0: 8.4, dur: 1.2, from: 380, to: 620 }, play: { at: 8.5 },
      reveal: { lines: [[522, 982, 991, 1012]], sync: 'ask', tailPxs: 260, ends: [640, 900] } };
    const TR = { P: { ask: 8 }, WORDS: { ask: [{ w: 'Ask', t: 0.1 }, { w: 'question', t: 1.4 }] } };
    [undefined, 'locked'].forEach(function (pol) {
      const k = trace(busy, pol ? { CL: CLq, T: TR, policy: pol } : { CL: CLq, T: TR });
      ok(k.t0 === 8 && k.samples.length === 121 && Object.keys(k.samples[0]).join(',') === 't,s,cx,cy' && ['scroll', 'stream', 'reveal', 'seq'].every(w => pairs(k.windows[w]))
        && k.windows.scroll.length === 1 && k.windows.scroll[0][0] === 9 && k.windows.scroll[0][1] === 10 && k.windows.stream.length === 1 && Math.abs(k.windows.stream[0][1] - 9.85) < 1e-9
        && k.windows.seq.length === 1 && k.windows.seq[0][0] === 8.5 && k.windows.seq[0][1] === 12 && k.windows.reveal.length === 1 && k.windows.reveal[0][0] === 8 && k.windows.reveal[0][1] > 9.4,
        'trace: the keys the overlay gate reads (t0, samples {t, s, cx, cy}, windows.scroll / stream / reveal / seq as pairs)' + (pol ? ' under a policy' : ' with no policy') + ': ' + JSON.stringify(k.windows));
    });
    return { fails, checks: n };
  }

  const CAM = { RULES, POLICY, policy: policyOf, runsOf, highlightLedger, EASE, EASE_GSAP, easeOf, knownEase, isFootage, EZ, EIO, P2, P3, P4, EXPO, P2IN, P3IN, P4IN, P2IO, P3IO, LIN,
    clampPose, pose, resolve, applyPose, movesOf, startPose,
    punchTo, punchOut, isPunch, fitScale, pushToFit, sourceWidth, upsample, maxScale, budget,
    nudge, whipBlur, whip, zoomThrough, connector, seam, seamCutAt, seamDur, applySeam, ensureStreakFilter,
    matchCut, toStage, velocityAt, velocityMatch, focus, rack, holePath, applyFocus, dolly, applyDolly, revealOut,
    followCaret, caretX, idle, withIdle, pushLong, hit, speed, streak, travelBlur, frameIdx, stepHold, seqSchedule,
    verbOf, ladder, lint, trace, selftest };
  root.CAM = CAM;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = CAM;
    if (require.main === module) {
      const argv = process.argv.slice(2);
      if (argv.indexOf('--selftest') >= 0) { const r = selftest(); process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok ? 0 : 1); }
      else if (argv.indexOf('--curves') >= 0) cli(argv);
      else { process.stderr.write('usage: node camera.js --curves scenes/timing_<name>_data.js scenes/shots.js [broll/clips.js] [--out out] [--fps 30] | --selftest\n'); process.exit(2); }
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
