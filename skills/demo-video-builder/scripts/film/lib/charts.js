/* charts.js — CHART: data-truth chart blocks on the film clock (GSAP via lib/motion.js, SVG only).

   WHY. A chart in a demo film is a claim. Every number it shows is something the narration asserts and the product
   screen must be able to back. So no chart here accepts a literal number: a series entry says `claim: 'late_west'`
   and the value is looked up in the claims map (claims.json → "values": { id: { value, unit, source } }). A reference
   that does not resolve throws at BUILD time, so the film cannot render. Axis ticks are scale, not statements: they
   are "nice" round numbers derived from the largest claimed value (step = nice(max / 4)). Derived figures (shares,
   deltas, totals) are never computed and drawn — if the narration says "a third", "a third" is its own claim.
   Free text (labels, legend, notes) may not carry something that reads as a figure (12.4 %, $3.2M, 1,204) unless
   strict: false — "Q3", "2025", "Week 12" are fine.

   MOTION (measured, shared by every chart): marks grow FROM THE BASELINE over 0.6 s on power3.out, staggered 0.06 s
   per mark; value labels count up on the same tween with tabular digits; the frame (axis, labels, legend) arrives
   0.45 s before the first mark (MOTION.arrive). `land` is the absolute film second on which the LAST value must sit
   still — pass wt(phase, word) — and the block solves its own start: growStart = land − 0.6 − 0.06·(n − 1).
   Type: axis labels 14 px (13–16 allowed), tick labels 13 px, value labels 16 px semibold, legend sentence 14 px.
   Colours are the house palette (series order mint, coral, gold, cream), ink text on the navy ground.

   DATA STORY (v5.3; every key is optional, and a chart with none of them is drawn exactly as 5.2.6 drew it; the dash of
   a line chart on a film with a camera policy is the one difference, see the assembly order below):
     heading: 'West misses its target'   the one point the chart makes, 18 px above the plot. '{claim_id}' in the text is
                                         replaced by that claim's formatted value and joins refs; any other figure is refused
     source: true | '<claim id>'         an attribution line under the chart, at the chart's own label size (14 px; `axisPx`
                                         13–16 sets both): 'Source: ' + the "source" text of the claims
                                         the chart draws (true; a repeated text is written once) or of one named claim. The
                                         text is read from claims.json, never typed. A claim with no source throws; a text that
                                         does not fit two lines throws. source: false states that the chart carries none
     reference: {claim, label}           a dashed reference line at a claimed value, with its label and figure (bars, line)
     emphasis: <index | label>           the one series in the accent colour (coral, or `accent`); the others take the base
     count: 1.2 … 1.6                    seconds. Only the emphasised figure counts, for this long, and it ends on `land`;
                                         the other figures are written at rest. Needs emphasis. (Without it every figure
                                         counts with its mark, as before.)
     note: 'twice the target'            one note on the emphasised mark, shown 0.1 s after `land` (bars, line)
     labels: 'direct'                    donut: each segment is labelled beside its arc, no key
     swaps: 2 | [{period, up, down}]     race: the rank changes the narration speaks of; the build fails when the data
                                         shows a different number, or other ones
   Assembly order, fixed: the frame and axis, the reference line (0.3 s, starting 0.4 s before the data), the data, the
   note. A line is drawn on by its dash. On a film with a camera policy (film.json "product_camera", which reaches the
   page as window.FILM_CFG) the gap is two 3 px pads longer than the path and the hidden offset sits one pad beyond it,
   so a round cap paints nothing on the path before the draw (CHART.dashCover is the proof); while it draws, the line
   runs up to 3 px behind the 5.2.6 one. A film without the key, and a scene that does not load
   scenes/film_cfg_data.js, gets the 5.2.6 dash and the 5.2.6 pixels: on some paths the cap of the dash that begins
   where the path ends shows there as a dot until the line draws.
   Fit: an inline svg cuts what leaves its box, so a heading, a note, a reference label or a direct label that is wider
   than the chart stops the build (the width is estimated, the same way as the attribution's). The heading and the
   attribution take their height from the plot; KPI tiles do not shrink, so with either of them the build asks for a
   taller chart and names the height (h: 157 with a legend and a one-line attribution).

   SEEK-SAFETY. Count-ups are rendered by a GSAP property plugin (`claimText`), not by onUpdate callbacks:
   MOTION.seek sets timelines with totalTime(t, true), which suppresses callbacks but renders every plugin. Every
   tween is a fromTo with explicit values and immediateRender: false; initial attributes are written at build, so
   a worker whose first frame is mid-chart shows the same pixels as one that played from the start.

   API (host = a stage-level element, usually a child of #ovl or a card; never the footage lane):
     CHART.use(claims)                                  default claims map (window.CLAIMS from scenes/claims_data.js)
     CHART.resolve(ref, claims?) → {id, value, unit, source}         throws when the id is missing
     CHART.fmt(v, {dec, unit, unitPos:'suffix'|'prefix', locale:'en-US'})
     CHART.bars(host, { id, series:[{label, claim}], land, end, start?, w:640, h:360, legend, unit?, dec?, exit? })
     CHART.line(host, { id, points:[{label, claim}], land, end, legend, … })          straight segments only
     CHART.kpiTiles(host, { id, tiles:[{label, claim, note?, dec?, unit?}], land, end, w:900, h:150, legend })
     CHART.race(host, { id, series:[{name}], periods:[{label, values:{name: claimId}}], periodDur:1.2, land, end, barCount:6 })
     CHART.donut(host, { id, segments:[{label, claim}], total?:claimId, land, end, legend, w:520, h:360 })
       → block { id, kind, el (svg), wrap, start, end, land, refs:[{claim, value}], tl, story }   (also registered in MOTION)
     CHART.manifest() → [{id, kind, start, end, land, refs, heading, source, asked, reference, emphasis, note, accents,
                          series, key, counts, swaps?, draw?}]
                        the gate hook: every rendered figure with its claim id, and what gates/chart_gate.py judges for
                        'chart source' (source: {text, lines, px, box, rect} — rect is the line's place on the stage,
                        from layout offsets, or null when it cannot be known). draw: {t, color, width, ends, stage} is
                        the draw cue of a line chart whose dash is padded, for the look 'chart figures' takes one
                        frame before it; a line on a film with no camera policy lists none
   Node CLI (gate hook, no browser):
     node lib/charts.js --check claims.json scenes/film.html scenes/shots.js …   every `claim: '<id>'` in the authored
       files must exist in claims.json "values" (exit 1 with the list of missing ids); a chart that says source: true
       needs a "source" on every claim it draws; a count must be 1.2 to 1.6 s  — gates/chart_gate.py 'chart claims',
       'chart source'
     node lib/charts.js --selftest        pure parts: resolve, fmt, ticks, layout, race ranks and swaps, strict-text guard,
                                          the attribution text, the schedule of a count and a reference, the dash proof, and
                                          every chart on a stand-in DOM (a chart with no v5.3 key writes what 5.2.6 wrote
                                          on a film with no camera policy; with one, only the dash of a line differs) */
(function (root) {
  'use strict';
  const PAL = { navy: '#082A34', navy2: '#204A56', ink: '#E9F3F9', cream: '#ECDEC3', coral: '#E56B5E', mint: '#81A9AB', gold: '#E8C874' };
  const SERIES = [PAL.mint, PAL.coral, PAL.gold, PAL.cream];
  const NEUTRAL = [PAL.mint, PAL.cream, PAL.gold, PAL.ink];      // a mark in any other colour is an accent series (v5.3)
  const FONT = "Arial,'Segoe UI',sans-serif";
  const M = { grow: 0.6, stagger: 0.06, lead: 0.45, ease: 'power3.out', axisPx: 14, tickPx: 13, valuePx: 16, legendPx: 14,
    headPx: 18, notePx: 14, refLead: 0.4, refDraw: 0.3, countMin: 1.2, countMax: 1.6, countRest: 0.1, noteAt: 0.1, noteDur: 0.3, capPad: 3 };
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const FIGURE = /\d[\d,]*\.\d+|\d+\s?%|[$€£]\s?\d|\d{1,3}(,\d{3})+/;     // "reads as a figure" in free text
  let CLAIMS = null, charts = [];

  /* ---------- claims ---------- */
  function use(c) { CLAIMS = c || null; return CLAIMS; }
  function valuesOf(c) { c = c || CLAIMS; if (!c) throw new Error('charts.js: no claims map — CHART.use(window.CLAIMS) or pass {claims}'); return c.values && typeof c.values === 'object' ? c.values : c; }
  function resolve(ref, c) {
    const V = valuesOf(c), e = V[ref];
    if (e === undefined || e === null) throw new Error('charts.js: value "' + ref + '" is not in claims.json values — a chart may only show what the narration claims and the screen shows');
    const v = typeof e === 'number' ? e : e.value;
    if (typeof v !== 'number' || !isFinite(v)) throw new Error('charts.js: claims value "' + ref + '" is not a finite number');
    return { id: ref, value: v, unit: typeof e === 'object' ? (e.unit || '') : '', source: typeof e === 'object' ? (e.source || '') : '' };
  }
  function guardText(s, strict, what) {
    if (strict !== false && s && FIGURE.test(String(s))) throw new Error('charts.js: ' + what + ' "' + s + '" reads as a figure; figures must be claims (or pass strict:false)');
    return s === undefined || s === null ? '' : String(s);
  }
  function fmt(v, o) {
    o = o || {}; const dec = o.dec === undefined ? (Math.abs(v) < 10 && v % 1 !== 0 ? 1 : 0) : o.dec;
    const s = Number(v).toLocaleString(o.locale || 'en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    if (!o.unit) return s;
    return (o.unitPos === 'prefix' || /^[$€£]$/.test(o.unit)) ? o.unit + s : s + (o.unit === '%' ? '%' : ' ' + o.unit);
  }
  function niceStep(x) { if (x <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(x))), f = x / p; return (f <= 1.2 ? 1 : f <= 2.4 ? 2 : f <= 3.2 ? 2.5 : f <= 6 ? 5 : 10) * p; }   // loose nice numbers: 3–6 ticks
  function ticks(max, n) { const step = niceStep(Math.max(1e-9, max) / (n || 4)), out = []; for (let v = 0; v <= max * 1.0001 + step * 0.999; v += step) { out.push(+v.toFixed(10)); if (out.length > 12) break; } return { step, ticks: out, top: out[out.length - 1] }; }
  function decOf(refs, o) { if (o.dec !== undefined) return o.dec; return refs.some(r => r.value % 1 !== 0) ? 1 : 0; }

  /* ---------- v5.3 data story: heading, attribution, reference, emphasis, count, note ---------- */
  const decimals = v => Math.min(3, (String(v).split('.')[1] || '').length);       // a claimed 15.2 is written 15.2, never 15
  /* '{claim_id}' in a heading or a note becomes that claim's formatted value; the claim joins refs, so the gate checks it */
  function fillText(s, o, refs, what) {
    const raw = String(s);
    guardText(raw.replace(/\{[^{}]*\}/g, ''), o.strict, what);
    return raw.replace(/\{([^{}]+)\}/g, function (m, id) { const r = resolve(id.trim(), o.claims); refs.push(r); return fmt(r.value, { dec: decimals(r.value), unit: r.unit, unitPos: o.unitPos, locale: o.locale }); });
  }
  /* the width of a text, estimated from Arial-like advance widths: the same number in Node and in any browser, no layout read */
  function textW(s, px) {
    let w = 0;
    for (const ch of String(s)) w += /[il.,;:'|!]/.test(ch) ? 0.26 : ch === ' ' ? 0.28 : /[fjtrI()\-]/.test(ch) ? 0.34 : /[mwMW@]/.test(ch) ? 0.86 : /[A-Z]/.test(ch) ? 0.68 : /[0-9]/.test(ch) ? 0.556 : 0.54;
    return w * px;
  }
  /* greedy word wrap into at most maxLines lines of maxW px; null when the text does not fit */
  function wrapText(s, maxW, px, maxLines) {
    const lines = []; let cur = '';
    for (const w of String(s).split(/\s+/).filter(Boolean)) {
      const t = cur ? cur + ' ' + w : w;
      if (textW(t, px) <= maxW) { cur = t; continue; }
      if (!cur || textW(w, px) > maxW) return null;
      lines.push(cur); cur = w;
    }
    if (cur) lines.push(cur);
    return lines.length && lines.length <= maxLines ? lines : null;
  }
  /* a heading, a note, a reference label or a direct label has to stay inside the chart's own box: an inline svg clips what
     leaves it, so a text that is too long would be cut at the edge. Same width estimate as the attribution (semibold runs
     about 6 % wider). x and anchor are where the text is drawn. Throws when it would be cut. */
  function fitText(o, s, px, x, anchor, what, bold) {
    const tw = textW(s, px) * (bold ? 1.06 : 1), a = anchor === 'end' ? x - tw : anchor === 'middle' ? x - tw / 2 : x;
    if (a < -0.5 || a + tw > o.w + 0.5) throw new Error('charts.js: ' + o.id + ' ' + what + ' "' + String(s).slice(0, 48) + (String(s).length > 48 ? '…' : '') + '" does not fit the chart: about ' + Math.round(tw) + ' px from x ' + Math.round(a) + ' on a chart ' + o.w + ' px wide — shorten it or widen the chart (w)');
  }
  /* the attribution is a label of the chart, so it takes the chart's label size: 14 px, or what `axisPx` asks for inside 13–16 */
  const srcPx = o => clamp(o.axisPx || M.axisPx, 13, 16);
  /* the attribution line: the claims' own "source" text. {text, lines, px, box (chart px)} or null when the chart asks for none */
  function sourceLines(o, refs) {
    if (o.source === undefined || o.source === null || o.source === false) return null;
    let list;
    if (o.source === true) list = refs; else if (typeof o.source === 'string') list = [resolve(o.source, o.claims)];
    else throw new Error('charts.js: ' + o.id + ' source is true or one claim id — the attribution is read from claims.json, never typed');
    const texts = [], bare = [];
    list.forEach(function (r) { const s = String(r.source || '').trim(); if (!s) bare.push(r.id); else if (texts.indexOf(s) < 0) texts.push(s); });
    if (bare.length) throw new Error('charts.js: ' + o.id + ' source needs a "source" in claims.json values for: ' + bare.join(', '));
    const text = guardText(o.sourcePrefix === undefined ? 'Source: ' : o.sourcePrefix, o.strict, 'source prefix') + texts.join('; ');
    const px = srcPx(o), lines = wrapText(text, o.w - 16, px, 2);
    if (!lines) throw new Error('charts.js: ' + o.id + ' attribution does not fit two lines of ' + (o.w - 16) + ' px (' + text.length + ' characters: "' + text.slice(0, 48) + '…") — shorten the claim\'s source, or name one claim: source: \'<claim id>\'');
    const lh = px + 3, top = o.h - 6 - (lines.length - 1) * lh - px;
    return { text: text, lines: lines, px: px, box: [8, top, +Math.max.apply(null, lines.map(l => textW(l, px))).toFixed(1), (lines.length - 1) * lh + px + 4] };
  }
  function emphasisIndex(o, labels) {
    if (o.emphasis === undefined || o.emphasis === null) return -1;
    const i = typeof o.emphasis === 'number' ? o.emphasis : labels.indexOf(o.emphasis);
    if (!Number.isInteger(i) || i < 0 || i >= labels.length) throw new Error('charts.js: ' + o.id + ' emphasis "' + o.emphasis + '" is not one of its series (give an index or a label)');
    return i;
  }
  function countOf(o, e) {
    if (o.count === undefined || o.count === null) return 0;
    if (typeof o.count !== 'number' || !(o.count >= M.countMin && o.count <= M.countMax)) throw new Error('charts.js: ' + o.id + ' count is ' + o.count + ' — a count runs ' + M.countMin + ' to ' + M.countMax + ' s, ends on its spoken word (land), then rests');
    if (e < 0) throw new Error('charts.js: ' + o.id + ' count needs emphasis: the one figure that counts');
    return o.count;
  }
  /* mark colour: `legacy` is the 5.2.6 expression and is used untouched when the chart names no emphasis */
  const colourOf = (o, e, i, own, legacy) => (e < 0 ? legacy : (own || (i === e ? (o.accent || PAL.coral) : (o.color || SERIES[0]))));
  const isAccent = c => NEUTRAL.map(x => x.toLowerCase()).indexOf(String(c).toLowerCase()) < 0;
  /* every v5.3 option of one chart, validated: X = {top, bottom (px the plot gives up), heading, source, ref, note, e, count, plan} */
  function story(o, refs, labels, allow) {
    allow = allow || {};
    const X = { top: 0, bottom: 0, heading: null, source: null, ref: null, note: null, e: emphasisIndex(o, labels), count: 0, plan: null };
    X.count = countOf(o, X.e);
    if (X.count && allow.count === false) throw new Error('charts.js: ' + o.id + ' count is not for this chart: in a race every figure moves with its bar');
    if (o.reference !== undefined && o.reference !== null) {
      if (!allow.reference) throw new Error('charts.js: ' + o.id + ' reference is drawn on bars and line charts only');
      const id = o.reference.claim !== undefined ? o.reference.claim : o.reference.value;
      if (typeof id !== 'string') throw new Error('charts.js: ' + o.id + ' reference needs a claim id (reference: {claim: \'target\', label: \'Target\'}) — a reference line is a figure, so it is a claim');
      const r = resolve(id, o.claims); refs.push(r);
      X.ref = { claim: r.id, value: r.value, unit: r.unit, label: guardText(o.reference.label, o.strict, 'reference label') };
    }
    if (o.note !== undefined && o.note !== null && o.note !== '') {
      if (!allow.note) throw new Error('charts.js: ' + o.id + ' note is drawn on bars and line charts only (a tile carries its own note)');
      if (typeof o.note !== 'string') throw new Error('charts.js: ' + o.id + ' takes one note, a string: one note on the decisive point');
      if (X.e < 0) throw new Error('charts.js: ' + o.id + ' note needs emphasis: the mark it speaks about');
      X.note = fillText(o.note, o, refs, 'note'); X.top += M.notePx + 8;
    }
    if (o.heading !== undefined && o.heading !== null && o.heading !== '') { X.heading = fillText(o.heading, o, refs, 'heading'); fitText(o, X.heading, M.headPx, 8, 'start', 'heading', true); X.top += M.headPx + 12; }
    X.source = sourceLines(o, refs); if (X.source) X.bottom = X.source.lines.length * (X.source.px + 3) + 4;
    if (X.count || X.ref) X.plan = { count: X.count, e: X.e, ref: !!X.ref };
    return X;
  }

  /* ---------- GSAP plugin: formatted digits as a rendered property ---------- */
  let pluginReady = false;
  function ensurePlugin(G) {
    if (pluginReady) return;
    // rawVars: GSAP otherwise treats function-valued vars (our fmt) as function-based values and calls them at init
    G.registerPlugin({ name: 'claimText', rawVars: 1, init(target, vars) { this.t = target; this.a = vars.from || 0; this.d = vars.to - this.a; this.f = vars.fmt || (v => String(v)); return true; },
      render(ratio, data) { const v = data.a + data.d * ratio; data.t.textContent = data.f(v); } });
    pluginReady = true;
  }

  /* ---------- svg helpers ---------- */
  const NS = 'http://www.w3.org/2000/svg';
  function mk(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) if (attrs[k] !== undefined) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
  function text(parent, x, y, s, o) {
    o = o || {}; const e = mk('text', { x, y, fill: o.fill || PAL.ink, 'font-family': FONT, 'font-size': o.px || M.axisPx, 'font-weight': o.weight || 400, 'text-anchor': o.anchor || 'start', 'dominant-baseline': o.base || 'auto' }, parent);
    e.style.fontVariantNumeric = 'tabular-nums'; e.textContent = s; return e;
  }
  function frameFor(host, o, kind) {
    const wrap = document.createElement('div'); wrap.className = 'chart chart-' + kind; wrap.id = o.id;
    wrap.style.cssText = 'position:absolute;left:' + (o.x || 0) + 'px;top:' + (o.y || 0) + 'px;width:' + o.w + 'px;height:' + o.h + 'px;visibility:hidden';
    const svg = mk('svg', { width: o.w, height: o.h, viewBox: '0 0 ' + o.w + ' ' + o.h }, null); wrap.appendChild(svg); host.appendChild(wrap);
    return { wrap, svg };
  }
  function legendLine(svg, o, y) { if (o.legend) text(svg, o.w / 2, y, guardText(o.legend, o.strict, 'legend'), { px: M.legendPx, fill: PAL.cream, anchor: 'middle' }); }
  /* the heading above the plot and the attribution lines under it (v5.3); nothing is drawn for a chart that asks for neither */
  function drawStory(svg, o, X) {
    if (X.heading) text(svg, 8, M.headPx + 2, X.heading, { px: M.headPx, weight: 600 }).setAttribute('class', 'chart-heading');
    if (X.source) X.source.lines.forEach(function (ln, i) { text(svg, 8, o.h - 6 - (X.source.lines.length - 1 - i) * (X.source.px + 3), ln, { px: X.source.px, fill: PAL.mint }).setAttribute('class', 'chart-source'); });
  }
  /* a dashed line at a claimed value: built at zero length, grown left to right before the data (butt caps, so no end cap) */
  function referenceLine(svg, o, X, x1, x2, y) {
    const words = (X.ref.label ? X.ref.label + ' ' : '') + fmt(X.ref.value, { dec: decimals(X.ref.value), unit: o.unit === undefined ? X.ref.unit : o.unit, unitPos: o.unitPos, locale: o.locale });
    fitText(o, words, M.tickPx, x2, 'end', 'reference label');
    const ln = mk('line', { class: 'chart-reference', x1: x1, x2: x1, y1: y, y2: y, stroke: PAL.cream, 'stroke-width': 1.5, 'stroke-dasharray': '6 5' }, svg);
    const lab = text(svg, x2, y - 6, words, { px: M.tickPx, fill: PAL.cream, anchor: 'end' });
    lab.setAttribute('opacity', 0);
    return { ln: ln, lab: lab, x1: x1, x2: x2 };
  }
  function referenceTween(tl, R, S) {
    tl.fromTo(R.ln, { attr: { x2: R.x1 } }, { attr: { x2: R.x2 }, duration: M.refDraw, ease: 'power2.out', immediateRender: false }, S.refAt);
    tl.fromTo(R.lab, { attr: { opacity: 0 } }, { attr: { opacity: 1 }, duration: M.refDraw, ease: 'none', immediateRender: false }, S.refAt);
  }
  function noteText(svg, o, X, cx, y) {
    const anchor = cx < o.w * 0.3 ? 'start' : cx > o.w * 0.7 ? 'end' : 'middle';
    fitText(o, X.note, M.notePx, cx, anchor, 'note');
    const e = text(svg, cx, y, X.note, { px: M.notePx, fill: PAL.cream, anchor: anchor });
    e.setAttribute('class', 'chart-note'); e.setAttribute('opacity', 0); return e;
  }
  const noteTween = (tl, e, o, S) => tl.fromTo(e, { attr: { opacity: 0 } }, { attr: { opacity: 1 }, duration: M.noteDur, ease: 'none', immediateRender: false }, o.land - S.start + M.noteAt);
  /* schedule(o, n, perMark, plan): when the frame, the reference line and each mark start (seconds on the block's own clock).
     Without a plan this is the 5.2.6 arithmetic. plan.count: every other mark grows first, then the emphasised one counts for
     plan.count seconds and ends on land. plan.ref: the frame arrives refLead earlier and the reference line is drawn in between. */
  function schedule(o, n, perMark, plan) {
    if (typeof o.land !== 'number') throw new Error('charts.js: ' + o.id + ' needs land (absolute film second the last value sits still on)');
    plan = plan || {};
    const step = perMark === undefined ? M.stagger : perMark, pre = plan.ref ? M.refLead : 0;
    let span = M.grow + step * Math.max(0, n - 1), at = i => i * step, dur = () => M.grow;
    if (plan.count) {
      const others = Math.max(0, n - 1), lead = others ? M.grow + M.stagger * (others - 1) + M.countRest : 0;
      span = lead + plan.count;
      at = i => (i === plan.e ? lead : (i < plan.e ? i : i - 1) * M.stagger); dur = i => (i === plan.e ? plan.count : M.grow);
    }
    const growStart = o.land - span, start = o.start === undefined ? growStart - M.lead - pre : o.start;
    if (growStart - start < 0.2 + pre) throw new Error('charts.js: ' + o.id + ' start is too late for its land (frame needs >= 0.2 s before the first mark' + (pre ? ', and the reference line ' + M.refLead + ' s more' : '') + ')');
    const growAt = growStart - start;
    return { span, growStart, start, end: o.end === undefined ? Infinity : o.end, growAt, refAt: growAt - pre, at: i => growAt + at(i), dur: dur };
  }
  const r3 = v => +(+v).toFixed(3);
  /* what the manifest says about a chart beyond its figures (gates/chart_gate.py 'chart source' and its notes) */
  function storyOut(o, X, S, marks, cols, more) {
    const counts = marks.map((r, i) => ({ claim: r.id, t0: r3(S.start + S.at(i)), t1: r3(S.start + S.at(i) + S.dur(i)) })).filter((c, i) => !X.count || i === X.e);
    return Object.assign({ heading: X.heading, source: X.source ? { text: X.source.text, lines: X.source.lines.length, px: X.source.px, box: X.source.box } : null,
      asked: o.source === undefined || o.source === null ? null : !!o.source, reference: X.ref ? { claim: X.ref.claim, value: X.ref.value, label: X.ref.label } : null,
      emphasis: X.e, note: X.note, accents: cols.filter(isAccent).length, series: marks.length, key: 0, counts: counts }, more || {});
  }
  function register(kind, o, S, el, refs, build, st) {
    const G = root.MOTION && root.MOTION.gsap; if (!G) throw new Error('charts.js: load gsap and lib/motion.js before lib/charts.js charts are built');
    ensurePlugin(G);
    const b = root.MOTION.block(o.id, (tl, elx, api) => {
      root.MOTION.arrive(tl, elx, 0, { dy: 18, dur: 0.5 });
      build(tl, api);
      if (o.exit && Number.isFinite(api.exitAt)) root.MOTION.leave(tl, elx, api.exitAt, { dx: -80, dur: 0.36 });
    }, { el: el.wrap, start: S.start, end: S.end, exit: o.exit ? 0.4 : 0 });
    const block = { id: o.id, kind, el: el.svg, wrap: el.wrap, start: S.start, end: S.end, land: o.land, refs: refs.map(r => ({ claim: r.id, value: r.value })), tl: b.tl, story: st || null };
    const i = charts.findIndex(c => c.id === o.id); if (i >= 0) charts[i] = block; else charts.push(block);
    return block;
  }
  const fmtOf = (o, dec) => v => fmt(v, { dec, unit: o.unit, unitPos: o.unitPos, locale: o.locale });

  /* ---------- bars ---------- */
  function barsLayout(o, refs, X) {
    X = X || {};
    const w = o.w, h = o.h, ml = 56, mr = 16, mt = 30 + (X.top || 0), mb = (o.legend ? 66 : 44) + (X.bottom || 0), n = refs.length;
    const T = ticks(Math.max.apply(null, refs.map(r => r.value).concat([0], X.ref ? [X.ref.value] : [])), o.ticks || 4), pw = w - ml - mr, ph = h - mt - mb, base = mt + ph;
    const pitch = pw / n, bw = Math.min(72, pitch * 0.58);
    const bars = refs.map((r, i) => { const bh = ph * r.value / T.top; return { x: ml + pitch * (i + 0.5) - bw / 2, w: bw, y: base - bh, h: bh, cx: ml + pitch * (i + 0.5) }; });
    return { ml, mr, mt, mb, pw, ph, base, T, bars };
  }
  function bars(host, o) {
    o = Object.assign({ w: 640, h: 360 }, o || {}); if (!o.id || !Array.isArray(o.series) || !o.series.length) throw new Error('charts.js: bars needs id and series[]');
    const marks = o.series.map(s => resolve(s.claim, o.claims)), refs = marks.slice(), dec = decOf(marks, o);
    const X = story(o, refs, o.series.map(s => s.label), { reference: true, note: true });
    const L = barsLayout(o, marks, X), S = schedule(o, marks.length, undefined, X.plan), el = frameFor(host, o, 'bars'), svg = el.svg;
    L.T.ticks.forEach(v => { const y = L.base - L.ph * v / L.T.top; mk('line', { x1: L.ml, x2: o.w - L.mr, y1: y, y2: y, stroke: v === 0 ? 'rgba(233,243,249,.55)' : 'rgba(233,243,249,.14)', 'stroke-width': 1 }, svg); text(svg, L.ml - 8, y + 4, fmt(v, { dec: 0, unit: o.unit, unitPos: o.unitPos }), { px: M.tickPx, fill: PAL.mint, anchor: 'end' }); });
    drawStory(svg, o, X);
    const R = X.ref ? referenceLine(svg, o, X, L.ml, o.w - L.mr, L.base - L.ph * X.ref.value / L.T.top) : null;
    const rects = [], vals = [], cols = [], rest = i => !!X.count && i !== X.e;
    L.bars.forEach((b, i) => {
      cols.push(colourOf(o, X.e, i, o.series[i].color, o.series[i].color || o.color || SERIES[0]));
      rects.push(mk('rect', { x: b.x, y: L.base, width: b.w, height: 0, rx: 3, fill: cols[i] }, svg));
      text(svg, b.cx, L.base + 20, guardText(o.series[i].label, o.strict, 'bar label'), { px: clamp(o.axisPx || M.axisPx, 13, 16), fill: PAL.ink, anchor: 'middle' });
      const v = text(svg, b.cx, b.y - 8, fmt(rest(i) ? marks[i].value : 0, { dec, unit: o.unit, unitPos: o.unitPos }), { px: M.valuePx, weight: 600, fill: PAL.ink, anchor: 'middle' }); v.setAttribute('y', L.base - 8); vals.push(v);
    });
    const note = X.note ? noteText(svg, o, X, L.bars[X.e].cx, L.bars[X.e].y - 14 - M.valuePx) : null;
    legendLine(svg, o, o.h - 14 - X.bottom);
    return register('bars', o, S, el, refs, (tl) => {
      if (R) referenceTween(tl, R, S);
      L.bars.forEach((b, i) => { const at = S.at(i);
        tl.fromTo(rects[i], { attr: { y: L.base, height: 0 } }, { attr: { y: b.y, height: b.h }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at);
        tl.fromTo(vals[i], { attr: { y: L.base - 8 } }, { attr: { y: b.y - 8 }, claimText: { from: rest(i) ? marks[i].value : 0, to: marks[i].value, fmt: fmtOf(o, dec) }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at); });
      if (note) noteTween(tl, note, o, S);
    }, storyOut(o, X, S, marks, cols));
  }

  /* ---------- line ---------- */
  function line(host, o) {
    o = Object.assign({ w: 640, h: 360 }, o || {}); if (!o.id || !Array.isArray(o.points) || o.points.length < 2) throw new Error('charts.js: line needs id and >= 2 points');
    const marks = o.points.map(p => resolve(p.claim, o.claims)), refs = marks.slice(), dec = decOf(marks, o), n = marks.length;
    const X = story(o, refs, o.points.map(p => p.label), { reference: true, note: true });
    const S = schedule(o, n, undefined, X.plan), el = frameFor(host, o, 'line'), svg = el.svg;
    const ml = 56, mr = 24, mt = 30 + X.top, mb = (o.legend ? 66 : 44) + X.bottom, pw = o.w - ml - mr, ph = o.h - mt - mb, base = mt + ph, T = ticks(Math.max.apply(null, marks.map(r => r.value).concat(X.ref ? [X.ref.value] : [])), o.ticks || 4);
    const pts = marks.map((r, i) => ({ x: ml + pw * (n === 1 ? 0.5 : i / (n - 1)), y: base - ph * r.value / T.top }));
    T.ticks.forEach(v => { const y = base - ph * v / T.top; mk('line', { x1: ml, x2: o.w - mr, y1: y, y2: y, stroke: v === 0 ? 'rgba(233,243,249,.55)' : 'rgba(233,243,249,.14)' }, svg); text(svg, ml - 8, y + 4, fmt(v, { dec: 0, unit: o.unit, unitPos: o.unitPos }), { px: M.tickPx, fill: PAL.mint, anchor: 'end' }); });
    drawStory(svg, o, X);
    const R = X.ref ? referenceLine(svg, o, X, ml, o.w - mr, base - ph * X.ref.value / T.top) : null;
    const d = pts.map((p, i) => (i ? 'L' : 'M') + p.x.toFixed(2) + ' ' + p.y.toFixed(2)).join(' ');
    let len = 0; for (let i = 1; i < n; i++) len += Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
    /* the draw-on. 5.2.6 wrote dash = gap = hidden offset = the path, and the round cap of a dash that only touches the path
       can show as a dot until the line draws (in Chrome: at the path end, on some paths). v5.3, on a film with a camera policy
       (film.json "product_camera", handed to the page as window.FILM_CFG; lib/blocks.js gates its ring and its line the same
       way): gap = the path + two cap pads, hidden offset = the path + one pad, so CHART.dashCover(len, len, len + 2 * pad,
       len + pad, 1.5) is empty, and the line runs up to one pad behind the 5.2.6 one while it draws. A film without the key
       gets pad 0: the 5.2.6 strings and the 5.2.6 pixels. */
    const pol = root.FILM_CFG ? root.FILM_CFG.product_camera : undefined, pad = pol !== undefined && pol !== null ? M.capPad : 0;
    const col = o.color || SERIES[0], rest = i => !!X.count && i !== X.e;
    const path = mk('path', { d, fill: 'none', stroke: col, 'stroke-width': 3, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'stroke-dasharray': len + ' ' + (len + 2 * pad), 'stroke-dashoffset': len + pad }, svg);
    const dots = [], vals = [];
    pts.forEach((p, i) => { dots.push(mk('circle', { cx: p.x, cy: base, r: i === X.e ? 6 : 4.5, fill: PAL.ink, stroke: i === X.e ? (o.accent || PAL.coral) : col, 'stroke-width': 2 }, svg));
      text(svg, p.x, base + 20, guardText(o.points[i].label, o.strict, 'point label'), { px: clamp(o.axisPx || M.axisPx, 13, 16), anchor: 'middle' });
      vals.push(text(svg, p.x, base - 12, fmt(rest(i) ? marks[i].value : 0, { dec, unit: o.unit, unitPos: o.unitPos }), { px: M.valuePx, weight: 600, anchor: 'middle' })); });
    const note = X.note ? noteText(svg, o, X, pts[X.e].x, pts[X.e].y - 18 - M.valuePx) : null;
    legendLine(svg, o, o.h - 14 - X.bottom);
    /* the path ends the gate looks at one frame before the draw (chart figures). An end within 12 px of the baseline is left
       out: the resting point marks and the zero line sit there, in the stroke's own colour range, and would be read as a dot.
       Only a line with a padded dash names its draw cue: without a camera policy the cap before the draw is the 5.2.6 picture,
       kept on purpose, and the gate has nothing to report */
    const ends = [pts[0], pts[n - 1]].filter(p => base - p.y > 12).map(p => [r3(p.x), r3(p.y)]);
    const more = { series: 1 }; if (pad > 0) more.draw = { t: r3(S.growStart), color: col, width: 3, ends: ends };
    return register('line', o, S, el, refs, (tl) => {
      if (R) referenceTween(tl, R, S);
      tl.fromTo(path, { attr: { 'stroke-dashoffset': len + pad } }, { attr: { 'stroke-dashoffset': 0 }, duration: S.span, ease: 'power2.out', immediateRender: false }, S.growAt);
      pts.forEach((p, i) => { const at = S.at(i);
        tl.fromTo(dots[i], { attr: { cy: base } }, { attr: { cy: p.y }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at);
        tl.fromTo(vals[i], { attr: { y: base - 12 } }, { attr: { y: p.y - 12 }, claimText: { from: rest(i) ? marks[i].value : 0, to: marks[i].value, fmt: fmtOf(o, dec) }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at); });
      if (note) noteTween(tl, note, o, S);
    }, storyOut(o, X, S, marks, [col].concat(X.e >= 0 ? [o.accent || PAL.coral] : []), more));
  }

  /* ---------- kpi tiles ---------- */
  function kpiTiles(host, o) {
    o = Object.assign({ w: 900, h: 150, gap: 18 }, o || {}); if (!o.id || !Array.isArray(o.tiles) || !o.tiles.length) throw new Error('charts.js: kpiTiles needs id and tiles[]');
    const marks = o.tiles.map(t => resolve(t.claim, o.claims)), refs = marks.slice(), n = marks.length;
    const X = story(o, refs, o.tiles.map(t => t.label)), S = schedule(o, n, undefined, X.plan), el = frameFor(host, o, 'kpi'), svg = el.svg;
    const legendH = o.legend ? 26 : 0, tw = (o.w - o.gap * (n - 1)) / n, th = o.h - legendH - X.top - X.bottom, groups = [], vals = [], cols = [], rest = i => !!X.count && i !== X.e;
    /* a heading and an attribution line take their height from the tiles, whose label (baseline 46) and 42 px figure do not
       shrink: under 110 px (124 with a tile note, the lowest 5.2.6 drew) the figure runs into the label */
    const need = o.tiles.some(t => t.note) ? 124 : 110;
    if ((X.top || X.bottom) && th < need) throw new Error('charts.js: ' + o.id + ' tiles would be ' + Math.round(th) + ' px high with ' + (X.top && X.bottom ? 'the heading and the attribution line' : X.top ? 'the heading' : 'the attribution line') + ' in the chart, and the figure would run into its label — give h: ' + Math.ceil(o.h + need - th) + ' or more');
    drawStory(svg, o, X);
    marks.forEach((r, i) => {
      const x = i * (tw + o.gap), g = mk('g', { transform: 'translate(0 ' + (X.top + th * 0.35) + ')', opacity: 0 }, svg);
      cols.push(colourOf(o, X.e, i, o.tiles[i].color, o.tiles[i].color || SERIES[i % SERIES.length]));
      mk('rect', { x, y: 0, width: tw, height: th, rx: 12, fill: 'rgba(32,74,86,.72)', stroke: 'rgba(233,243,249,.12)' }, g);
      mk('rect', { x: x + 18, y: 18, width: 28, height: 3, rx: 1.5, fill: cols[i] }, g);
      text(g, x + 18, 46, guardText(o.tiles[i].label, o.strict, 'tile label'), { px: clamp(o.axisPx || M.axisPx, 13, 16), fill: PAL.cream });
      const dec = o.tiles[i].dec === undefined ? (r.value % 1 !== 0 ? 1 : 0) : o.tiles[i].dec, unit = o.tiles[i].unit === undefined ? (r.unit || o.unit || '') : o.tiles[i].unit;
      vals.push({ el: text(g, x + 18, th - (o.tiles[i].note ? 44 : 28), fmt(rest(i) ? r.value : 0, { dec, unit }), { px: 42, weight: 600, fill: PAL.ink }), dec, unit, v: r.value });
      if (o.tiles[i].note) text(g, x + 18, th - 18, guardText(o.tiles[i].note, o.strict, 'tile note'), { px: 13, fill: PAL.mint });
      groups.push(g);
    });
    legendLine(svg, o, o.h - 8 - X.bottom);
    return register('kpi', o, S, el, refs, (tl) => {
      groups.forEach((g, i) => { const at = S.at(i), from = rest(i) ? vals[i].v : 0;
        tl.fromTo(g, { attr: { transform: 'translate(0 ' + (X.top + th * 0.35) + ')', opacity: 0 } }, { attr: { transform: 'translate(0 ' + X.top + ')', opacity: 1 }, duration: M.grow, ease: M.ease, immediateRender: false }, at);
        tl.fromTo(vals[i].el, { claimText: { from: from, to: from, fmt: v => fmt(v, { dec: vals[i].dec, unit: vals[i].unit }) } }, { claimText: { from: from, to: vals[i].v, fmt: v => fmt(v, { dec: vals[i].dec, unit: vals[i].unit }) }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at); });
    }, storyOut(o, X, S, marks, cols));
  }

  /* ---------- race ---------- */
  /* pure: per period, series sorted by value (ties by series order) → rank table + the scale top per period */
  function racePlan(o, claims) {
    const names = o.series.map(s => s.name), refsAll = [];
    const periods = o.periods.map(p => {
      const vals = names.map(nm => { const ref = p.values[nm]; if (ref === undefined) throw new Error('charts.js: race period "' + p.label + '" has no value for series "' + nm + '"'); const r = resolve(ref, claims); refsAll.push(r); return r.value; });
      const order = names.map((_, i) => i).sort((a, b) => vals[b] - vals[a] || a - b), rank = []; order.forEach((si, k) => { rank[si] = k; });
      return { label: guardText(p.label, o.strict, 'period label'), vals, rank, top: ticks(Math.max.apply(null, vals), 4).top };
    });
    return { names, periods, refs: refsAll };
  }
  /* pure: every pair of series whose order flips between two consecutive periods → [{period, up, down}] (v5.3) */
  function raceSwaps(P) {
    const out = [];
    for (let k = 1; k < P.periods.length; k++) {
      const a = P.periods[k - 1].rank, b = P.periods[k].rank;
      for (let i = 0; i < P.names.length; i++) for (let j = 0; j < P.names.length; j++) if (a[i] > a[j] && b[i] < b[j]) out.push({ period: P.periods[k].label, up: P.names[i], down: P.names[j] });
    }
    return out;
  }
  /* declared rank changes against the measured ones: a number is compared with the count, a list entry by entry. '' when equal */
  function swapFault(declared, measured) {
    if (declared === undefined || declared === null) return '';
    const key = s => [s.period, s.up, s.down].join('|'), show = L => (L.length ? L.map(s => s.up + ' passes ' + s.down + ' in ' + s.period).join(', ') : 'none');
    if (typeof declared === 'number') return declared === measured.length ? '' : 'declares ' + declared + ' rank change(s), the data shows ' + measured.length + ' (' + show(measured) + ')';
    if (!Array.isArray(declared)) return 'swaps is a number or a list of {period, up, down}';
    const want = declared.map(key).sort(), have = measured.map(key).sort();
    return want.length === have.length && want.every((w, i) => w === have[i]) ? '' : 'declares ' + show(declared) + '; the data shows ' + show(measured);
  }
  function race(host, o) {
    o = Object.assign({ w: 640, h: 360, periodDur: 1.2, barCount: 6 }, o || {}); if (!o.id || !Array.isArray(o.series) || !Array.isArray(o.periods) || !o.periods.length) throw new Error('charts.js: race needs id, series[] and periods[]');
    const P = racePlan(o, o.claims), n = P.names.length, T = P.periods.length, refs = P.refs.slice(), X = story(o, refs, P.names, { count: false });
    const measured = raceSwaps(P), fault = swapFault(o.swaps, measured); if (fault) throw new Error('charts.js: ' + o.id + ' ' + fault);
    const S = schedule(o, T, o.periodDur), el = frameFor(host, o, 'race'), svg = el.svg;
    const nameW = 120, ml = nameW + 12, mr = 90, mt = 44 + X.top, mb = (o.legend ? 40 : 16) + X.bottom, pw = o.w - ml - mr, rows = Math.min(o.barCount, n), pitch = (o.h - mt - mb) / rows, bh = Math.max(14, pitch * 0.62);
    const dec = decOf(P.refs, o), yOf = k => mt + k * pitch + (pitch - bh) / 2, wOf = (v, top) => pw * v / top, cols = [];
    drawStory(svg, o, X);
    // one label per period, toggled with attr opacity set()s (a rendered property; never textContent via a callback)
    const periodEls = P.periods.map((pd, k) => text(svg, o.w - mr + 70, 30 + X.top, pd.label, { px: 26, weight: 600, fill: PAL.gold, anchor: 'end' }));
    periodEls.forEach((e, k) => e.setAttribute('opacity', k === 0 ? 1 : 0));
    mk('line', { x1: ml, x2: ml, y1: mt - 6, y2: o.h - mb, stroke: 'rgba(233,243,249,.45)' }, svg);
    const bars = P.names.map((nm, i) => {
      const g = mk('g', { transform: 'translate(0 ' + yOf(P.periods[0].rank[i]) + ')' }, svg);
      text(g, nameW, bh / 2 + 5, guardText(nm, o.strict, 'series name'), { px: clamp(o.axisPx || M.axisPx, 13, 16), anchor: 'end' });
      cols.push(colourOf(o, X.e, i, o.series[i].color, o.series[i].color || SERIES[i % SERIES.length]));
      const r = mk('rect', { x: ml, y: 0, width: 0, height: bh, rx: 3, fill: cols[i] }, g);
      const v = text(g, ml + 8, bh / 2 + 5, fmt(0, { dec, unit: o.unit, unitPos: o.unitPos }), { px: M.valuePx, weight: 600 });
      return { g, r, v };
    });
    legendLine(svg, o, o.h - 10 - X.bottom);
    return register('race', o, S, el, refs, (tl) => {
      P.periods.forEach((pd, k) => {
        const at = S.growAt + k * o.periodDur, prev = P.periods[Math.max(0, k - 1)];
        P.names.forEach((nm, i) => {
          const w0 = k === 0 ? 0 : wOf(prev.vals[i], prev.top), w1 = wOf(pd.vals[i], pd.top), y0 = yOf(prev.rank[i]), y1 = yOf(pd.rank[i]);
          tl.fromTo(bars[i].r, { attr: { width: w0 } }, { attr: { width: w1 }, duration: M.grow, ease: M.ease, immediateRender: false }, at + (k === 0 ? i * M.stagger : 0));
          tl.fromTo(bars[i].v, { attr: { x: ml + 8 + w0 }, claimText: { from: k === 0 ? 0 : prev.vals[i], to: k === 0 ? 0 : prev.vals[i], fmt: fmtOf(o, dec) } }, { attr: { x: ml + 8 + w1 }, claimText: { from: k === 0 ? 0 : prev.vals[i], to: pd.vals[i], fmt: fmtOf(o, dec) }, duration: M.grow, ease: M.ease, immediateRender: false }, at + (k === 0 ? i * M.stagger : 0));
          if (k > 0 && y0 !== y1) tl.fromTo(bars[i].g, { attr: { transform: 'translate(0 ' + y0 + ')' } }, { attr: { transform: 'translate(0 ' + y1 + ')' }, duration: M.grow, ease: M.ease, immediateRender: false }, at);
        });
        if (k > 0) { const sw = at + M.grow * 0.5; tl.set(periodEls[k - 1], { attr: { opacity: 0 } }, sw); tl.set(periodEls[k], { attr: { opacity: 1 } }, sw); }
      });
    }, Object.assign(storyOut(o, X, S, [], cols), { series: n, swaps: { declared: o.swaps === undefined ? null : (typeof o.swaps === 'number' ? o.swaps : (o.swaps || []).length), measured: measured.length, list: measured } }));
  }

  /* ---------- donut ---------- */
  function donut(host, o) {
    o = Object.assign({ w: 520, h: 360 }, o || {}); if (!o.id || !Array.isArray(o.segments) || !o.segments.length) throw new Error('charts.js: donut needs id and segments[]');
    const marks = o.segments.map(s => resolve(s.claim, o.claims)), refs = marks.slice(), n = marks.length;
    const X = story(o, refs, o.segments.map(s => s.label)), S = schedule(o, n, undefined, X.plan), el = frameFor(host, o, 'donut'), svg = el.svg;
    if (o.labels !== undefined && o.labels !== 'direct' && o.labels !== 'key') throw new Error('charts.js: ' + o.id + ' labels is \'direct\' or \'key\'');
    const direct = o.labels === 'direct', H = o.h - X.top - X.bottom;
    const dec = decOf(marks, o), R = Math.min(H - (o.legend ? 60 : 30), o.w * 0.55) / 2 - 24, sw = 34, cx = direct ? o.w / 2 : o.w * 0.34, cy = X.top + (H - (o.legend ? 30 : 0)) / 2, C = 2 * Math.PI * R;
    const sum = marks.reduce((a, r) => a + r.value, 0); if (sum <= 0) throw new Error('charts.js: donut segments must sum to > 0');
    drawStory(svg, o, X);
    mk('circle', { cx, cy, r: R, fill: 'none', stroke: 'rgba(233,243,249,.10)', 'stroke-width': sw }, svg);
    const arcs = [], vals = [], cols = [], rest = i => !!X.count && i !== X.e; let acc = 0, plain = 0;
    marks.forEach((r, i) => {
      /* with an emphasis the other segments take the three neutral tones in turn, so the accent is the only accent */
      const len = C * r.value / sum, col = X.e < 0 ? (o.segments[i].color || SERIES[i % SERIES.length]) : (o.segments[i].color || (i === X.e ? (o.accent || PAL.coral) : NEUTRAL[plain++ % 3]));
      cols.push(col);
      arcs.push({ el: mk('circle', { cx, cy, r: R, fill: 'none', stroke: col, 'stroke-width': sw, 'stroke-dasharray': '0 ' + C, 'stroke-dashoffset': -acc, transform: 'rotate(-90 ' + cx + ' ' + cy + ')' }, svg), len });
      const first = fmt(rest(i) ? r.value : 0, { dec, unit: o.unit, unitPos: o.unitPos });
      if (direct) {                                                   // the label and the value beside the arc's middle, outside the ring
        const a = (acc + len / 2) / R - Math.PI / 2, lx = cx + (R + sw / 2 + 12) * Math.cos(a), ly = cy + (R + sw / 2 + 12) * Math.sin(a), right = Math.cos(a) >= 0;
        fitText(o, guardText(o.segments[i].label, o.strict, 'segment label'), clamp(o.axisPx || M.axisPx, 13, 16), lx, right ? 'start' : 'end', 'direct label (labels: \'key\' lists it beside the ring instead)');
        fitText(o, fmt(r.value, { dec, unit: o.unit, unitPos: o.unitPos }), M.valuePx, lx, right ? 'start' : 'end', 'direct value', true);
        text(svg, lx, ly - 3, guardText(o.segments[i].label, o.strict, 'segment label'), { px: clamp(o.axisPx || M.axisPx, 13, 16), fill: PAL.cream, anchor: right ? 'start' : 'end' });
        vals.push(text(svg, lx, ly + 16, first, { px: M.valuePx, weight: 600, anchor: right ? 'start' : 'end' }));
      } else {
        const ly = cy - R + 14 + i * 30, lx = o.w * 0.66;
        mk('rect', { x: lx, y: ly - 11, width: 12, height: 12, rx: 3, fill: col }, svg);
        text(svg, lx + 20, ly, guardText(o.segments[i].label, o.strict, 'segment label'), { px: clamp(o.axisPx || M.axisPx, 13, 16), fill: PAL.cream });
        vals.push(text(svg, o.w - 8, ly, first, { px: M.valuePx, weight: 600, anchor: 'end' }));
      }
      acc += len;
    });
    let total = null; if (o.total) { total = resolve(o.total, o.claims); refs.splice(n, 0, total); text(svg, cx, cy - 4, X.count ? fmtOf(o, dec)(total.value) : '', { px: 34, weight: 600, anchor: 'middle' }); }
    const totalEl = total ? svg.lastChild : null; if (total && o.totalLabel) text(svg, cx, cy + 22, guardText(o.totalLabel, o.strict, 'total label'), { px: 13, fill: PAL.mint, anchor: 'middle' });
    legendLine(svg, o, o.h - 10 - X.bottom);
    return register('donut', o, S, el, refs, (tl) => {
      arcs.forEach((a, i) => { const at = S.at(i), from = rest(i) ? marks[i].value : 0;
        tl.fromTo(a.el, { attr: { 'stroke-dasharray': '0 ' + C } }, { attr: { 'stroke-dasharray': a.len + ' ' + (C - a.len) }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at);
        tl.fromTo(vals[i], { claimText: { from: from, to: from, fmt: fmtOf(o, dec) } }, { claimText: { from: from, to: marks[i].value, fmt: fmtOf(o, dec) }, duration: S.dur(i), ease: M.ease, immediateRender: false }, at); });
      /* with a count the total is written at rest: only the emphasised figure counts */
      if (totalEl && !X.count) tl.fromTo(totalEl, { claimText: { from: 0, to: 0, fmt: fmtOf(o, dec) } }, { claimText: { from: 0, to: total.value, fmt: fmtOf(o, dec) }, duration: S.span, ease: M.ease, immediateRender: false }, S.growAt);
    }, (function () { const st = storyOut(o, X, S, marks, cols, { key: direct ? 0 : n }); if (total && !X.count) st.counts.push({ claim: total.id, t0: r3(S.start + S.growAt), t1: r3(S.start + S.growAt + S.span) }); return st; })());
  }

  /* where a chart-local box sits on the stage: layout offsets summed up to #stage. A transform is not layout, so a card that is
     mid-move reports its resting place. null when it cannot be known (no DOM, or an ancestor that is not laid out). */
  function stageRect(wrap, box) {
    let x = 0, y = 0, e = wrap, guard = 0;
    const done = () => [x + box[0], y + box[1], box[2], box[3]].map(r3);
    while (e && guard++ < 40) {
      if (e.id === 'stage') return done();
      if (typeof e.offsetLeft !== 'number' || typeof e.offsetTop !== 'number') return null;
      x += e.offsetLeft; y += e.offsetTop;
      if (!e.offsetParent) return /^(BODY|HTML)$/i.test(e.tagName || '') ? done() : null;
      e = e.offsetParent;
    }
    return null;
  }
  function manifest() {
    return charts.map(function (c) {
      const out = { id: c.id, kind: c.kind, start: c.start, end: c.end, land: c.land, refs: c.refs };
      if (!c.story) return out;
      const st = Object.assign({}, c.story);
      if (st.source) st.source = Object.assign({}, st.source, { rect: stageRect(c.wrap, st.source.box) });
      if (st.draw) st.draw = Object.assign({}, st.draw, { stage: st.draw.ends.map(function (p) { const r = stageRect(c.wrap, [p[0], p[1], 0, 0]); return r ? [r[0], r[1]] : null; }) });
      return Object.assign(out, st);
    });
  }

  /* pure: the stretches of a path of length L that a dash pattern paints, caps included → [[a, b], …] in path units.
     dash / gap / offset as SVG reads them (the pattern starts `offset` in); cap = how far a round or square cap reaches past
     a dash end (half the stroke width; 0 for butt). A dash that only touches the path with its cap counts: that is the dot. */
  function dashCover(L, dash, gap, offset, cap) {
    const P = dash + gap, out = []; cap = cap || 0;
    if (!(P > 0) || !(dash >= 0)) return out;
    for (let k = Math.floor((offset - dash - cap) / P) - 1; k <= Math.ceil((L + offset + cap) / P) + 1; k++) {
      const a = k * P - offset - cap, b = k * P + dash - offset + cap;
      if (b > -1e-9 && a < L + 1e-9 && b - a > 0) out.push([Math.max(0, a), Math.min(L, b)]);
    }
    return out;
  }

  /* ---------- node: gate hook + selftest ---------- */
  const stripJs = s => s.replace(/\/\*[\s\S]*?\*\/|<!--[\s\S]*?-->/g, m => m.replace(/[^\n]/g, ' ')).replace(/(^|[^:'"\\])\/\/[^\n]*/g, (m, p) => p + ' '.repeat(m.length - p.length));
  function callArgs(src, pos) { let depth = 1, i = pos; while (i < src.length && i - pos < 8000) { const ch = src[i]; if ('([{'.indexOf(ch) >= 0) depth++; else if (')]}'.indexOf(ch) >= 0 && --depth === 0) break; i++; } return src.slice(pos, i); }
  /* how many brackets are open at src[index], quoted text skipped: 1 for a key of the options object of a CHART call */
  function depthAt(src, index) {
    let depth = 0, q = '';
    for (let i = 0; i < index; i++) { const ch = src[i];
      if (q) { if (ch === '\\') i++; else if (ch === q) q = ''; continue; }
      if (ch === '\'' || ch === '"' || ch === '`') q = ch; else if ('([{'.indexOf(ch) >= 0) depth++; else if (')]}'.indexOf(ch) >= 0) depth--; }
    return depth;
  }
  function checkFiles(claimsPath, files, fs) {
    const claims = JSON.parse(fs.readFileSync(claimsPath, 'utf8')), V = (claims.values && typeof claims.values === 'object') ? claims.values : {};
    const missing = [], found = [], sourceMissing = [], storyFaults = [];
    const sourced = id => V[id] !== null && typeof V[id] === 'object' && String(V[id].source || '').trim() !== '';
    files.forEach(f => { const src = fs.readFileSync(f, 'utf8'); const re = /\b(?:claim|total)\s*:\s*(['"])([^'"\n]+)\1/g; let m;
      while ((m = re.exec(src))) { const id = m[2], line = src.slice(0, m.index).split('\n').length; (V[id] === undefined ? missing : found).push({ file: f, line, id }); }
      /* v5.3: inside each CHART.<kind>(…) call — the attribution needs a source on every claim the chart draws, a reference
         written as value: '<id>' and a '{id}' in a heading or a note must resolve, a count stays inside its range */
      const code = stripJs(src), call = /\bCHART\s*\.\s*(bars|line|kpiTiles|race|donut)\s*\(/g; let c;
      while ((c = call.exec(code))) {
        const args = callArgs(code, c.index + c[0].length), line = code.slice(0, c.index).split('\n').length, idm = /\bid\s*:\s*(['"])([^'"\n]+)\1/.exec(args), chart = idm ? idm[2] : 'CHART.' + c[1];
        const ids = []; let k;
        const idRe = /\b(?:claim|total)\s*:\s*(['"])([^'"\n]+)\1/g; while ((k = idRe.exec(args))) ids.push(k[2]);
        /* a race names its claims per period (values: {name: id}). 5.2.6 did not count these, and a call with no v5.3 key is
           still counted the way 5.2.6 counted it; with one, an unknown period id is reported like any other */
        const story5 = /\b(?:source|heading|reference|emphasis|count|labels|swaps)\s*:/.test(args);
        const perRe = /\bvalues\s*:\s*\{([^{}]*)\}/g; while ((k = perRe.exec(args))) { const vr = /:\s*(['"])([^'"\n]+)\1/g; let v; while ((v = vr.exec(k[1]))) { ids.push(v[2]); if (story5) (V[v[2]] === undefined ? missing : found).push({ file: f, line, id: v[2] }); } }
        const refm = /\breference\s*:\s*\{([^{}]*)\}/.exec(args), rv = refm && /\bvalue\s*:\s*(['"])([^'"\n]+)\1/.exec(refm[1]);
        if (rv) { ids.push(rv[2]); (V[rv[2]] === undefined ? missing : found).push({ file: f, line, id: rv[2] }); }
        if (refm && /\bvalue\s*:\s*-?[\d.]/.test(refm[1])) storyFaults.push({ file: f, line, chart, what: 'reference value is a literal number — give a claim id' });
        /* '{id}' is a claim only in the chart's own heading and note (depth 1 of the options); a tile's note is plain text, as in 5.2.6 */
        const txt = /\b(?:heading|note)\s*:\s*(['"`])((?:(?!\1).)*)\1/g; while ((k = txt.exec(args))) { if (depthAt(args, k.index) !== 1) continue; const ph = /\{([^{}$]+)\}/g; let p; while ((p = ph.exec(k[2]))) { const id = p[1].trim(); ids.push(id); (V[id] === undefined ? missing : found).push({ file: f, line, id }); } }
        const sm = /\bsource\s*:\s*(true\b|(['"])([^'"\n]+)\2)/.exec(args);
        if (sm) (sm[3] ? [sm[3]] : ids).forEach(id => { if (V[id] === undefined) { if (sm[3]) missing.push({ file: f, line, id }); } else if (!sourced(id)) sourceMissing.push({ file: f, line, chart, id }); });
        const cm = /\bcount\s*:\s*(-?[\d.]+)/.exec(args);
        if (cm && !(+cm[1] >= M.countMin && +cm[1] <= M.countMax)) storyFaults.push({ file: f, line, chart, what: 'count ' + cm[1] + ' s is outside ' + M.countMin + ' to ' + M.countMax + ' s' });
        if (cm && !/\bemphasis\s*:/.test(args)) storyFaults.push({ file: f, line, chart, what: 'count without emphasis: name the one figure that counts' });
        if (/\bnote\s*:\s*\[/.test(args)) storyFaults.push({ file: f, line, chart, what: 'more than one note: a chart carries one, on the decisive point' });
      } });
    return { values: Object.keys(V).length, found: found.length, missing, source_missing: sourceMissing, story: storyFaults };
  }

  /* a stand-in DOM and MOTION for the node selftest: every element, attribute, text and tween a chart writes is recorded */
  function standIn() {
    const els = [], tw = [];
    const mkEl = function (tag) {
      const e = { n: els.length, tag: tag, attrs: {}, style: {}, kids: [], textContent: '', className: '', id: '' };
      e.setAttribute = (k, v) => { e.attrs[k] = String(v); }; e.appendChild = c => { e.kids.push(c.n); e.last = c; return c; };
      Object.defineProperty(e, 'lastChild', { get: () => e.last || null });
      els.push(e); return e;
    };
    const smp = v => (typeof v === 'function' ? [v(0), v(1.5), v(1204.26)] : v && typeof v === 'object' && !('n' in v) ? Object.keys(v).reduce((a, k) => { a[k] = smp(v[k]); return a; }, {}) : v);
    const prev = { doc: Object.prototype.hasOwnProperty.call(root, 'document') ? root.document : undefined, hadDoc: Object.prototype.hasOwnProperty.call(root, 'document'), motion: root.MOTION };
    root.document = { createElementNS: (ns, tag) => mkEl(tag), createElement: tag => mkEl(tag) };
    root.MOTION = { gsap: { registerPlugin() {} },
      block(id, build, o) { const tl = { fromTo(t, a, b, at) { tw.push(['fromTo', t.n, smp(a), smp(b), at]); return tl; }, set(t, v, at) { tw.push(['set', t.n, smp(v), at]); return tl; }, to(t, v, at) { tw.push(['to', t.n, smp(v), at]); return tl; } };
        build(tl, o.el, { exitAt: Number.isFinite(o.end) ? Math.max(0, o.end - o.start - (o.exit || 0)) : Infinity }); tw.push(['block', id, o.el.n, o.start, o.end, o.exit]); return { tl: tl }; },
      arrive(tl, el, at, oo) { tw.push(['arrive', el.n, at, oo]); }, leave(tl, el, at, oo) { tw.push(['leave', el.n, at, oo]); } };
    return { els: els, tw: tw, host: mkEl('host'),
      dump: (skip) => JSON.stringify([els.map(e => [e.tag, e.id, e.className, Object.keys(e.attrs).sort().filter(k => !skip || !skip.test(k)).map(k => k + '=' + e.attrs[k]), Object.keys(e.style).sort().map(k => k + '=' + e.style[k]), e.textContent, e.kids]),
        tw.filter(t => !skip || !skip.test(JSON.stringify(t)))]),
      restore() { if (prev.hadDoc) root.document = prev.doc; else delete root.document; if (prev.motion === undefined) delete root.MOTION; else root.MOTION = prev.motion; } };
  }
  /* f() on a film whose scene data is cfg (window.FILM_CFG; undefined for a film that has none). What was there is put back. */
  function withCfg(cfg, f) {
    const had = Object.prototype.hasOwnProperty.call(root, 'FILM_CFG'), prev = root.FILM_CFG;
    root.FILM_CFG = cfg;
    try { return f(); } finally { if (had) root.FILM_CFG = prev; else delete root.FILM_CFG; }
  }
  /* every chart kind with 5.2.6 options only, on the stand-in: one sha256 per kind of everything the chart writes, on a film
     with no camera policy, or with the policy named. line_no_dash is the line chart once more without its two dash attributes
     and its dash tween: on a film with a camera policy that dash is the one place where 5.3 writes something else on purpose. */
  const LEGACY_SHA = { bars: 'e2844df813113dbbe91cf367bcf012e4364dec794cb00c144a58e6802df6ab32', kpi: '16c26f03559d5ab77f6bd98f6364064d982dffdb8194bd7a1b090075e68b4f8d',
    race: 'd209a8ad580873582e2dc8414e1610f3882b6ac6ac6a7c762557cb8281debd77', donut: 'bf4dbba779bd7d6c18e8e0a7f8bbb9c0447726fdea8a9ad0fe4c4589282a923b',
    line: '9e6dba6ff97ce7b4918d81df83396e0b8775814a13956652a1a3f6f2e6f4dbec', line_no_dash: '8de6f6d590ea606d18f4c84e2d84de33422df2edfdcb978cd0b391c99c5b9486' };     // taken from the 5.2.6 file with this sweep
  function legacySweep(C, policy) {
    const crypto = require('crypto'), out = {}, sha = s => crypto.createHash('sha256').update(s).digest('hex');
    const claims = { values: { a: { value: 15.2, unit: '%', source: 'Deliveries table' }, b: 9.8, c: { value: 1204, unit: '', source: 'count' }, d: 4, tot: 1229 } };
    const kinds = {
      bars: h => C.bars(h, { id: 'b', claims, series: [{ label: 'West', claim: 'a' }, { label: 'North', claim: 'b', color: '#ECDEC3' }, { label: 'South', claim: 'd' }], legend: 'Late rate by region, Q3 2025', unit: '%', land: 12.4, end: 30, exit: true, x: 40, y: 60 }),
      kpi: h => C.kpiTiles(h, { id: 'k', claims, tiles: [{ label: 'Late', claim: 'a', note: 'West' }, { label: 'Orders', claim: 'c', dec: 0 }, { label: 'Regions', claim: 'd', unit: 'x' }], legend: 'This week', land: 8, end: 20 }),
      race: h => C.race(h, { id: 'r', claims, series: [{ name: 'North' }, { name: 'South' }, { name: 'West', color: '#fff' }], periods: [{ label: 'Jan', values: { North: 'b', South: 'a', West: 'c' } }, { label: 'Feb', values: { North: 'c', South: 'b', West: 'a' } }, { label: 'Mar', values: { North: 'd', South: 'c', West: 'b' } }], legend: 'Orders by region', land: 20, end: 40 }),
      donut: h => C.donut(h, { id: 'd', claims, segments: [{ label: 'West', claim: 'a' }, { label: 'North', claim: 'b' }, { label: 'South', claim: 'd' }], total: 'tot', totalLabel: 'orders', legend: 'Share of late orders', land: 15, end: 25 }),
      line: h => C.line(h, { id: 'l', claims, points: [{ label: 'Q1', claim: 'd' }, { label: 'Q2', claim: 'b' }, { label: 'Q3', claim: 'a' }, { label: 'Q4', claim: 'b' }], legend: 'Late rate by quarter', unit: '%', land: 9.5, end: 18 })
    };
    withCfg(policy === undefined || policy === null ? undefined : { product_camera: policy }, function () {
      Object.keys(kinds).forEach(function (k) {
        const D = standIn();
        try { kinds[k](D.host); out[k] = sha(D.dump()); if (k === 'line') out.line_no_dash = sha(D.dump(/stroke-dash/)); } finally { D.restore(); }
      });
    });
    return out;
  }
  function selftest() {
    const out = [], fail = m => out.push('FAIL ' + m), ok = m => out.push('ok   ' + m);
    const thrown = (f, re) => { try { f(); } catch (e) { return re.test(e.message); } return false; };
    const claims = { values: { a: { value: 12.4, unit: '%', source: 'row West' }, b: 7, c: { value: 1204, unit: '', source: 'count' }, tot: 1223 } };
    (resolve('a', claims).value === 12.4 && resolve('b', claims).value === 7 ? ok : fail)('resolve: object and plain-number claims');
    let threw = false; try { resolve('nope', claims); } catch (e) { threw = /not in claims\.json/.test(e.message); } (threw ? ok : fail)('resolve throws on an untraceable value');
    (fmt(12.4, { dec: 1, unit: '%' }) === '12.4%' && fmt(1204) === '1,204' && fmt(3.5, { unit: '$' }) === '$3.5' ? ok : fail)('fmt: 12.4% · 1,204 · $3.5');
    const T = ticks(12.4, 4); (T.step === 2.5 && T.top === 12.5 ? ok : fail)('ticks: max 12.4 → step 2.5, top 12.5 (got ' + T.step + '/' + T.top + ')');
    (ticks(1204, 4).step === 250 && ticks(1204, 4).top === 1250 ? ok : fail)('ticks: max 1204 → step 250, top 1250');
    let g = false; try { guardText('up 12.4% this week', true, 'legend'); } catch (e) { g = true; } (g ? ok : fail)('strict text guard refuses "12.4%" in free text');
    (guardText('Q3 2025, week 12', true, 'legend') === 'Q3 2025, week 12' ? ok : fail)('strict text guard allows Q3 / 2025 / week 12');
    const refs = [resolve('a', claims), resolve('b', claims)], L = barsLayout({ w: 640, h: 360, legend: 'x' }, refs);
    (Math.abs(L.bars[0].h - L.ph * 12.4 / 12.5) < 1e-9 && Math.abs(L.bars[0].y + L.bars[0].h - L.base) < 1e-9 ? ok : fail)('bars layout grows from the baseline to value/top');
    const plan = racePlan({ series: [{ name: 'N' }, { name: 'S' }, { name: 'W' }], periods: [{ label: 'Jan', values: { N: 'b', S: 'a', W: 'c' } }, { label: 'Feb', values: { N: 'c', S: 'b', W: 'a' } }] }, claims);
    (plan.periods[0].rank.join('') === '210' && plan.periods[1].rank.join('') === '021' ? ok : fail)('race ranks: Jan W>S>N, Feb N>W>S (got ' + plan.periods.map(p => p.rank.join('')).join(' ') + ')');
    const n = 4, land = 10, span = M.grow + M.stagger * (n - 1); (Math.abs(land - span - (land - 0.78)) < 1e-9 ? ok : fail)('schedule: 4 marks land at 10.0 → grow starts 9.22 (0.6 + 3×0.06)');
    const sched = schedule({ id: 'x', land: 10 }, 4); (Math.abs(sched.start - (10 - span - M.lead)) < 1e-9 ? ok : fail)('schedule: frame arrives 0.45 s before the first mark');

    /* ----- v5.3 ----- */
    const near = (a, b) => Math.abs(a - b) < 1e-9;
    /* the draw-on end cap, by geometry: what a dash pattern paints on a 400 px path with a 3 px round-capped stroke */
    const old = dashCover(400, 400, 400, 400, 1.5), now = dashCover(400, 400, 400 + 2 * M.capPad, 400 + M.capPad, 1.5);
    (old.length === 2 && near(old[0][0], 0) && near(old[0][1], 1.5) && near(old[1][0], 398.5) ? ok : fail)('dash proof: gap = dash and offset = dash (5.2.6) leaves a cap at both ends of the path before the draw ' + JSON.stringify(old));
    (now.length === 0 ? ok : fail)('dash proof: the longer gap and the padded offset paint nothing before the draw ' + JSON.stringify(now));
    const mid = dashCover(400, 400, 406, 403 * 0.5, 1.5), end = dashCover(400, 400, 406, 0, 1.5);
    (mid.length === 1 && near(mid[0][0], 0) && near(mid[0][1], 400 - 201.5 + 1.5) && end.length === 1 && near(end[0][0], 0) && near(end[0][1], 400) ? ok : fail)('dash proof: half-way the line reaches 200 px, at the end it is whole ' + JSON.stringify([mid, end]));
    (dashCover(400, 400, 400, 400, 0).length === 2 && dashCover(400, 400, 400, 400, 0).every(c => c[1] - c[0] < 1e-6) ? ok : fail)('dash proof: with a butt cap the same pattern paints two zero-length stretches only');
    /* the attribution text */
    const o640 = { id: 'x', w: 640, h: 360, claims: claims };
    let sl = sourceLines(Object.assign({ source: true }, o640), [resolve('a', claims), resolve('c', claims), resolve('a', claims)]);
    (sl && sl.text === 'Source: row West; count' && sl.lines.length === 1 && sl.px === 14 && sl.box[1] === 360 - 6 - 14 && sourceLines(Object.assign({ source: true, axisPx: 16 }, o640), [resolve('a', claims)]).px === 16 ? ok : fail)('source: true joins the claims\' own source texts, a repeated one once: ' + JSON.stringify(sl));
    sl = sourceLines(Object.assign({ source: 'c' }, o640), [resolve('a', claims)]);
    (sl && sl.text === 'Source: count' ? ok : fail)('source: \'<claim id>\' shows that claim\'s source');
    (sourceLines(o640, refs) === null && sourceLines(Object.assign({ source: false }, o640), refs) === null ? ok : fail)('no source key, or source: false: no attribution line');
    (thrown(() => sourceLines(Object.assign({ source: true }, o640), refs), /needs a "source".*: b$/) ? ok : fail)('source: true on a claim with no source throws and names it');
    (thrown(() => sourceLines(Object.assign({ source: 'typed by hand' }, o640), refs), /not in claims\.json/) && thrown(() => sourceLines(Object.assign({ source: { text: 'x' } }, o640), refs), /never typed/) ? ok : fail)('an attribution cannot be typed: a string is a claim id');
    const long = { values: { z: { value: 1, source: 'Acme Console, Deliveries workspace, the regional late-delivery table for the week that ended on the last Sunday of the third quarter, as exported by the operations analyst' } } };
    (thrown(() => sourceLines({ id: 'x', w: 320, h: 200, source: true, claims: long }, [resolve('z', long)]), /does not fit two lines/) ? ok : fail)('an attribution that does not fit two lines throws');
    const two = sourceLines({ id: 'x', w: 640, h: 360, source: true, claims: long }, [resolve('z', long)]);
    (two && two.lines.length === 2 && two.lines.every(l => textW(l, 14) <= 624) && two.box[3] === 17 + 14 + 4 ? ok : fail)('a long source wraps to two lines inside the chart width: ' + JSON.stringify(two && two.lines.map(l => l.length)));
    /* a claimed figure inside a heading */
    const rr = [];
    (fillText('West misses {a} of orders', o640, rr, 'heading') === 'West misses 12.4% of orders' && rr.length === 1 && rr[0].id === 'a' ? ok : fail)('heading: {claim_id} becomes the claim\'s figure and joins refs');
    (thrown(() => fillText('West misses 12.4% of orders', o640, [], 'heading'), /reads as a figure/) && thrown(() => fillText('West misses {nope}', o640, [], 'heading'), /not in claims\.json/) ? ok : fail)('heading: a typed figure and an unknown claim id both throw');
    /* emphasis, count, schedule */
    (emphasisIndex({ id: 'x', emphasis: 'North' }, ['West', 'North']) === 1 && emphasisIndex({ id: 'x', emphasis: 0 }, ['West']) === 0 && emphasisIndex({ id: 'x' }, ['West']) === -1 && thrown(() => emphasisIndex({ id: 'x', emphasis: 'East' }, ['West']), /not one of its series/) ? ok : fail)('emphasis: an index or a label; an unknown one throws');
    (countOf({ id: 'x', count: 1.4 }, 0) === 1.4 && countOf({ id: 'x' }, -1) === 0 && thrown(() => countOf({ id: 'x', count: 0.6 }, 0), /1\.2 to 1\.6/) && thrown(() => countOf({ id: 'x', count: 2 }, 0), /1\.2 to 1\.6/) && thrown(() => countOf({ id: 'x', count: 1.4 }, -1), /needs emphasis/) ? ok : fail)('count: 1.2 to 1.6 s and only with an emphasis');
    const sc = schedule({ id: 'x', land: 10 }, 4, undefined, { count: 1.4, e: 1 });
    (near(sc.start + sc.at(1) + sc.dur(1), 10) && sc.dur(1) === 1.4 && near(sc.at(0), sc.growAt) && near(sc.at(2), sc.growAt + 0.06) && near(sc.at(3), sc.growAt + 0.12) && sc.at(3) + sc.dur(3) < sc.at(1) && near(sc.span, 0.6 + 0.12 + 0.1 + 1.4) ? ok : fail)('schedule with a count: the other marks grow first, the emphasised one counts 1.4 s and ends on land');
    const sr = schedule({ id: 'x', land: 10 }, 3, undefined, { ref: true });
    (near(sr.growAt, M.lead + M.refLead) && near(sr.refAt, M.lead) && sr.refAt + M.refDraw < sr.growAt && near(sr.start + sr.at(2) + sr.dur(2), 10) ? ok : fail)('schedule with a reference: frame, then the line 0.45 to 0.75 s, then the data from 0.85 s');
    const s0 = schedule({ id: 'x', land: 10 }, 4), s1 = schedule({ id: 'x', land: 10 }, 4, undefined, null);
    (s0.start === s1.start && s0.growAt === 10 - (M.grow + M.stagger * 3) - s0.start && s0.at(2) === s0.growAt + 2 * M.stagger && s0.dur(2) === M.grow && s0.refAt === s0.growAt ? ok : fail)('schedule without a plan is the 5.2.6 arithmetic');
    /* race swaps */
    const sw = raceSwaps(plan);
    (sw.length === 2 && sw.map(s => s.up + '>' + s.down).sort().join(' ') === 'N>S N>W' && sw.every(s => s.period === 'Feb') ? ok : fail)('race swaps: Jan W>S>N to Feb N>W>S is two crossings, N past S and N past W (got ' + JSON.stringify(sw) + ')');
    (swapFault(2, sw) === '' && swapFault(undefined, sw) === '' && /declares 1 rank change\(s\), the data shows 2/.test(swapFault(1, sw)) && swapFault(sw.slice().reverse(), sw) === '' && /the data shows/.test(swapFault([{ period: 'Feb', up: 'W', down: 'N' }], sw)) ? ok : fail)('race swaps: a declared count or list must equal the measured crossings');
    /* every chart on the stand-in DOM */
    const hadD = typeof require === 'function';
    if (hadD) {
      const was = charts.slice();
      /* the sweep twice: a film with no camera policy writes the 5.2.6 file's own hashes; under a policy the whole line chart is
         the one hash that has to differ, and without its dash it is the 5.2.6 one again */
      const wrong = (sw, padded) => Object.keys(LEGACY_SHA).filter(k => (sw[k] === LEGACY_SHA[k]) === (padded && k === 'line')).reduce((a, k) => { a[k] = sw[k]; return a; }, {});
      const sweep = wrong(legacySweep(CHART), false), swept = wrong(legacySweep(CHART, 'locked'), true);
      (Object.keys(sweep).length + Object.keys(swept).length === 0 ? ok : fail)('a chart with no v5.3 key writes what 5.2.6 wrote on a film with no camera policy (bars, kpi tiles, race, donut, line); under a camera policy only the dash of the line differs ' + JSON.stringify([sweep, swept]));
      const C2 = { values: { west: { value: 15.2, unit: '%', source: 'Acme Console, Deliveries table' }, north: { value: 9.8, unit: '%', source: 'Acme Console, Deliveries table' }, south: { value: 4.1, unit: '%', source: 'Acme Console, Deliveries table' }, target: { value: 8, unit: '%', source: 'Acme service charter' }, bare: 3 } };
      charts = [];
      let D = standIn();
      try {
        const b = bars(D.host, { id: 'late', claims: C2, series: [{ label: 'West', claim: 'west' }, { label: 'North', claim: 'north' }, { label: 'South', claim: 'south' }], heading: 'West is late twice as often as its target', source: true,
          reference: { claim: 'target', label: 'Target' }, emphasis: 'West', count: 1.4, note: 'above {target}', unit: '%', land: 20, end: 30 });
        const mf = manifest()[0], tw = D.tw, byEl = k => D.els.filter(e => e.attrs.class === k);
        const refT = tw.filter(t => t[0] === 'fromTo' && D.els[t[1]].attrs.class === 'chart-reference')[0], noteT = tw.filter(t => t[0] === 'fromTo' && D.els[t[1]].attrs.class === 'chart-note')[0];
        const dataT = tw.filter(t => t[0] === 'fromTo' && D.els[t[1]].tag === 'rect').map(t => t[4]);
        (tw.findIndex(t => t[0] === 'arrive') === 0 && refT[4] + M.refDraw < Math.min.apply(null, dataT) && noteT[4] > Math.max.apply(null, dataT) + 1.39 && near(noteT[4], 20 - b.start + M.noteAt) ? ok : fail)('assembly order: frame and axis, reference line, data, note (' + [refT[4], dataT, noteT[4]].join(' | ') + ')');
        (mf.counts.length === 1 && mf.counts[0].claim === 'west' && near(mf.counts[0].t1, 20) && near(mf.counts[0].t1 - mf.counts[0].t0, 1.4) ? ok : fail)('with a count one figure counts, 1.4 s, ending on land: ' + JSON.stringify(mf.counts));
        const valEls = D.els.filter(e => e.tag === 'text' && e.attrs['font-size'] === '16');
        (valEls.map(e => e.textContent).join(' ') === '0.0% 9.8% 4.1%' ? ok : fail)('the other figures are written at rest, the emphasised one starts at zero: ' + valEls.map(e => e.textContent).join(' '));
        (mf.accents === 1 && mf.emphasis === 0 && D.els.filter(e => e.tag === 'rect').map(e => e.attrs.fill).join(' ') === PAL.coral + ' ' + PAL.mint + ' ' + PAL.mint ? ok : fail)('one emphasised series: the accent on West, the base colour on the others');
        (byEl('chart-source').length === 1 && byEl('chart-source')[0].textContent === 'Source: Acme Console, Deliveries table; Acme service charter' && mf.source.text === byEl('chart-source')[0].textContent && mf.asked === true && mf.source.rect === null ? ok : fail)('the attribution line is drawn from the claims and listed in the manifest: ' + JSON.stringify(mf.source));
        (byEl('chart-heading')[0].textContent === 'West is late twice as often as its target' && byEl('chart-note')[0].textContent === 'above 8%' && D.els.filter(e => e.textContent === 'Target 8%').length === 1 && mf.refs.map(r => r.claim).join(' ') === 'west north south target target' ? ok : fail)('heading, note and reference label are drawn; every claimed figure is in refs: ' + mf.refs.map(r => r.claim).join(' '));
        (byEl('chart-reference')[0].attrs['stroke-dasharray'] === '6 5' && byEl('chart-reference')[0].attrs.x1 === byEl('chart-reference')[0].attrs.x2 && !('stroke-linecap' in byEl('chart-reference')[0].attrs) ? ok : fail)('the reference line is built at zero length with butt caps and grown, not offset');
        (valEls.every(e => e.style.fontVariantNumeric === 'tabular-nums') ? ok : fail)('digits are tabular');
        (thrown(() => bars(D.host, { id: 'q', claims: C2, series: [{ label: 'x', claim: 'bare' }], source: true, land: 5 }), /needs a "source".*bare/) ? ok : fail)('bars: source: true with an unsourced claim refuses to build');
        (thrown(() => bars(D.host, { id: 'q', claims: C2, series: [{ label: 'x', claim: 'west' }], reference: { value: 8 }, land: 5 }), /reference needs a claim id/) && thrown(() => bars(D.host, { id: 'q', claims: C2, series: [{ label: 'x', claim: 'west' }], note: ['a', 'b'], emphasis: 0, land: 5 }), /one note/)
          && thrown(() => kpiTiles(D.host, { id: 'q', claims: C2, tiles: [{ label: 'x', claim: 'west' }], reference: { claim: 'target' }, land: 5 }), /bars and line charts only/) ? ok : fail)('a literal reference, two notes, and a reference on tiles all refuse to build');
        /* what a chart writes has to stay inside its own box */
        const wide = 'West is late more often than every other region the operations team looks at in the weekly review of deliveries';
        (thrown(() => bars(D.host, { id: 'q', claims: C2, series: [{ label: 'x', claim: 'west' }], heading: wide, land: 5 }), /heading .* does not fit the chart/)
          && thrown(() => bars(D.host, { id: 'q', claims: C2, series: [{ label: 'x', claim: 'west' }], emphasis: 0, note: wide, land: 5 }), /note .* does not fit the chart/)
          && thrown(() => donut(D.host, { id: 'q', claims: C2, segments: [{ label: 'West', claim: 'west' }, { label: 'North', claim: 'north' }, { label: 'South and every island the southern depot serves', claim: 'south' }], labels: 'direct', land: 5 }), /direct label .* does not fit the chart/) ? ok : fail)('a heading, a note or a direct label wider than the chart refuses to build');
        (thrown(() => kpiTiles(D.host, { id: 'q', claims: C2, tiles: [{ label: 'Late', claim: 'west' }], legend: 'This week', source: true, land: 5 }), /tiles would be 103 px high .* give h: 157 or more/) ? ok : fail)('tiles: at the default height a legend and an attribution line leave no room, and the refusal names the height');
        charts = [];
        kpiTiles(D.host, { id: 'tiles', claims: C2, tiles: [{ label: 'Late', claim: 'west' }], legend: 'This week', source: true, h: 157, land: 5 });
        (manifest()[0].source.text === 'Source: Acme Console, Deliveries table' && manifest()[0].source.box[1] === 157 - 6 - 14 ? ok : fail)('tiles: with the named height the attribution line is drawn under the legend');
      } finally { D.restore(); }
      D = standIn(); charts = [];
      try {
        const trend = { id: 'trend', claims: C2, points: [{ label: 'Q1', claim: 'south' }, { label: 'Q2', claim: 'north' }, { label: 'Q3', claim: 'west' }], land: 9, end: 20 };
        /* one line chart on a film whose scene data is cfg: the dash and the gap of its path, its hidden offset, its dash tween, its manifest row */
        const lineOn = function (cfg, opts) {
          charts = []; withCfg(cfg, () => line(D.host, opts));
          const ps = D.els.filter(e => e.tag === 'path'), p = ps[ps.length - 1];
          return { da: p.attrs['stroke-dasharray'].split(' ').map(Number), off: +p.attrs['stroke-dashoffset'], dt: D.tw.filter(t => t[0] === 'fromTo' && t[1] === p.n)[0], mf: manifest()[0] };
        };
        const plain = [undefined, {}, { product_camera: null }].map(cfg => lineOn(cfg, trend));
        (plain.every(q => q.da[1] === q.da[0] && q.off === q.da[0] && q.dt[2].attr['stroke-dashoffset'] === q.da[0] && q.dt[3].attr['stroke-dashoffset'] === 0 && q.mf.draw === undefined && q.mf.counts.length === 3 && q.mf.asked === null) ? ok : fail)('line on a film with no camera policy (no scene data, scene data without the key, the key null): the 5.2.6 dash, offset and tween, and no draw cue in the manifest (dash ' + plain[0].da.map(v => v.toFixed(1)).join(' ') + ', offset ' + plain[0].off.toFixed(1) + ')');
        const lk = lineOn({ product_camera: 'locked' }, trend), da = lk.da, off = lk.off, dt = lk.dt, mf = lk.mf;
        (near(da[1], da[0] + 2 * M.capPad) && near(off, da[0] + M.capPad) && dashCover(da[0], da[0], da[1], off, 1.5).length === 0 && near(dt[2].attr['stroke-dashoffset'], off) && dt[3].attr['stroke-dashoffset'] === 0 ? ok : fail)('line on a film with a camera policy: the hidden dash paints nothing on its own path before the draw (dash ' + da.map(v => v.toFixed(1)).join(' ') + ', offset ' + off.toFixed(1) + ')');
        (mf.draw && near(mf.draw.t, mf.start + dt[4]) && mf.draw.ends.length === 2 && mf.draw.stage[0] === null && mf.counts.length === 3 && mf.asked === null ? ok : fail)('line: the manifest names the draw cue and the path ends; a 5.2.6 chart lists every count and no attribution');
        const C3 = { values: { nil: 0, top: 20 } };
        const rise = lineOn({ product_camera: 'establish-push' }, { id: 'rise', claims: C3, points: [{ label: 'Q1', claim: 'nil' }, { label: 'Q2', claim: 'top' }], land: 9, end: 20 }).mf;
        (rise.draw && rise.draw.ends.length === 1 && rise.draw.ends[0][1] < 100 ? ok : fail)('line: a path end on the baseline is not handed to the draw-cue check (the resting marks sit there): ' + JSON.stringify(rise.draw && rise.draw.ends));
        charts = [];
        donut(D.host, { id: 'share', claims: C2, segments: [{ label: 'West', claim: 'west' }, { label: 'North', claim: 'north' }, { label: 'South', claim: 'south' }], labels: 'direct', emphasis: 'West', source: 'west', land: 9, end: 20 });
        const md = manifest()[0], keyRects = D.els.filter(e => e.tag === 'rect' && e.attrs.width === '12');
        (md.key === 0 && keyRects.length === 0 && md.accents === 1 && md.source.text === 'Source: Acme Console, Deliveries table' ? ok : fail)('donut: labels \'direct\' draws no key; with an emphasis one accent');
        charts = [];
        donut(D.host, { id: 'share2', claims: C2, segments: [{ label: 'West', claim: 'west' }, { label: 'North', claim: 'north' }], land: 9, end: 20 });
        (manifest()[0].key === 2 && manifest()[0].accents === 1 ? ok : fail)('donut: the 5.2.6 key is reported (2 entries) so the gate can ask for direct labels');
        (thrown(() => race(D.host, { id: 'rc', claims: C2, series: [{ name: 'A' }, { name: 'B' }], periods: [{ label: 'Jan', values: { A: 'west', B: 'north' } }, { label: 'Feb', values: { A: 'south', B: 'north' } }], swaps: 0, land: 9 }), /declares 0 rank change\(s\), the data shows 1/)
          && thrown(() => race(D.host, { id: 'rc', claims: C2, series: [{ name: 'A' }, { name: 'B' }], periods: [{ label: 'Jan', values: { A: 'west', B: 'north' } }], count: 1.4, emphasis: 'A', land: 9 }), /not for this chart/) ? ok : fail)('race: a wrong swaps declaration and a count both refuse to build');
        charts = [];
        race(D.host, { id: 'rc', claims: C2, series: [{ name: 'A' }, { name: 'B' }], periods: [{ label: 'Jan', values: { A: 'west', B: 'north' } }, { label: 'Feb', values: { A: 'south', B: 'north' } }], swaps: [{ period: 'Feb', up: 'B', down: 'A' }], land: 9, end: 20 });
        (manifest()[0].swaps.declared === 1 && manifest()[0].swaps.measured === 1 && manifest()[0].counts.length === 0 ? ok : fail)('race: declared swaps equal the measured crossing; a race lists no count');
      } finally { D.restore(); charts = was; }
      /* stageRect on a stand-in layout chain */
      const stage = { id: 'stage', offsetLeft: 0, offsetTop: 0, offsetParent: null, tagName: 'DIV' }, card = { id: 'card', offsetLeft: 100, offsetTop: 80, offsetParent: stage, tagName: 'DIV' }, wrap = { id: 'c', offsetLeft: 40, offsetTop: 60, offsetParent: card, tagName: 'DIV' };
      (JSON.stringify(stageRect(wrap, [8, 342, 200, 16])) === '[148,482,200,16]' && stageRect({ id: 'c', offsetLeft: 1, offsetTop: 1, offsetParent: null, tagName: 'DIV' }, [0, 0, 1, 1]) === null && stageRect({ id: 'c' }, [0, 0, 1, 1]) === null ? ok : fail)('stageRect: layout offsets up to #stage; unknown when an ancestor is not laid out');
      /* --check: the attribution needs a source, a reference written as value: \'id\' must resolve, a count stays in range */
      const fs = require('fs'), os = require('os'), path = require('path'), dir = fs.mkdtempSync(path.join(os.tmpdir(), 'charts_selftest_'));
      try {
        fs.writeFileSync(path.join(dir, 'claims.json'), JSON.stringify(C2));
        fs.writeFileSync(path.join(dir, 'good.js'), "CHART.bars(h, { id: 'late', series: [{label: 'West', claim: 'west'}], source: true, reference: {value: 'target', label: 'Target'}, emphasis: 0, count: 1.4, heading: 'Above {target}', land: 9 });\n// CHART.bars(h, { id: 'x', series: [{label: 'x', claim: 'bare'}], source: true }) in a comment is inert\nCHART.bars(h, { id: 'plain', series: [{label: 'x', claim: 'bare'}], land: 9 });\n");
        fs.writeFileSync(path.join(dir, 'bad.js'), "CHART.bars(h, { id: 'late', series: [{label: 'x', claim: 'bare'}], source: true, reference: {value: 'nope'}, count: 0.6, heading: 'Above {gone}', note: ['a', 'b'], land: 9 });\nCHART.line(h, { id: 'l2', points: [{label: 'a', claim: 'west'}, {label: 'b', claim: 'north'}], reference: {value: 8}, land: 9 });\n");
        const cg = checkFiles(path.join(dir, 'claims.json'), [path.join(dir, 'good.js')], fs), cb = checkFiles(path.join(dir, 'claims.json'), [path.join(dir, 'bad.js')], fs);
        (cg.missing.length === 0 && cg.source_missing.length === 0 && cg.story.length === 0 && cg.found === 5 ? ok : fail)('--check good file: every id resolves, every drawn claim of the sourced chart has a source, the unsourced plain chart is not asked for one ' + JSON.stringify(cg));
        (cb.missing.map(m => m.id).sort().join(' ') === 'gone nope' && cb.source_missing.length === 1 && cb.source_missing[0].id === 'bare' && cb.source_missing[0].chart === 'late' && cb.story.length === 4 ? ok : fail)('--check bad file: unknown reference and heading ids, a sourced chart on an unsourced claim, a short count without emphasis, two notes, a literal reference ' + JSON.stringify([cb.missing.map(m => m.id), cb.source_missing.map(m => m.id), cb.story.map(s => s.what.slice(0, 22))]));
        fs.writeFileSync(path.join(dir, 'race.js'), "CHART.race(h, { id: 'old', series: [{name: 'A'}, {name: 'B'}], periods: [{label: 'Jan', values: {A: 'west', B: 'nope'}}], land: 9 });\nCHART.race(h, { id: 'new', series: [{name: 'A'}, {name: 'B'}], periods: [{label: 'Jan', values: {A: 'west', B: 'gone'}}], swaps: 0, land: 9 });\n"
          + "CHART.kpiTiles($('#ovl'), { id: 'tiles', tiles: [{label: 'Late', claim: 'north', note: 'against {last week}'}], land: 9 });\n");
        const cr = checkFiles(path.join(dir, 'claims.json'), [path.join(dir, 'race.js')], fs);
        (cr.found === 2 && cr.missing.map(m => m.id).join(' ') === 'gone' ? ok : fail)('--check: a call with no v5.3 key is counted as 5.2.6 counted it (a race\'s period ids and the braces in a tile\'s note are not read); with one, an unknown period id is reported ' + JSON.stringify([cr.found, cr.missing.map(m => m.id)]));
      } finally { fs.rmSync(dir, { recursive: true, force: true }); }
    }
    const bad = out.filter(l => l.startsWith('FAIL')).length; return { ok: bad === 0, lines: out, failures: bad };
  }
  function cli(argv) {
    const fs = require('fs');
    if (!argv.length || argv.includes('--help') || argv.includes('-h')) { console.log('charts.js — data-truth charts\n  node lib/charts.js --check claims.json <authored files…>   every claim:/total: ref must exist in claims.json values;\n                                                           a chart with source: true needs a "source" on each claim it draws\n  node lib/charts.js --selftest\n  exit 0 ok · 1 findings · 2 usage'); return argv.length ? 0 : 2; }
    if (argv.includes('--selftest')) { const r = selftest(); console.log(r.lines.join('\n')); console.log(JSON.stringify({ selftest: 'charts.js', ok: r.ok, failures: r.failures })); return r.ok ? 0 : 1; }
    if (argv.includes('--check')) {
      const i = argv.indexOf('--check'), claimsPath = argv[i + 1], files = argv.slice(i + 2).filter(f => !f.startsWith('--'));
      if (!claimsPath || !fs.existsSync(claimsPath) || !files.length) { console.error('usage: --check claims.json <files…>'); return 2; }
      const r = checkFiles(claimsPath, files.filter(f => fs.existsSync(f)), fs); console.log(JSON.stringify(r, null, 1)); return r.missing.length || r.source_missing.length || r.story.length ? 1 : 0;
    }
    console.error('usage: --check claims.json <files…> | --selftest | --help'); return 2;
  }

  const CHART = { use, resolve, fmt, ticks, niceStep, bars, line, kpiTiles, race, donut, manifest, racePlan, raceSwaps, swapFault, barsLayout, guardText, checkFiles, selftest,
    schedule, sourceLines, wrapText, textW, fillText, dashCover, stageRect, legacySweep, PAL, SERIES, NEUTRAL, M };
  root.CHART = CHART;
  if (typeof module !== 'undefined' && module.exports) { module.exports = CHART; if (require.main === module) process.exit(cli(process.argv.slice(2))); }
})(typeof window !== 'undefined' ? window : globalThis);
