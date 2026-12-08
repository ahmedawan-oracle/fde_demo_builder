/* captions.js — the burned-in caption lane on the narration clock (window.CAP / module.exports).

   Every spoken phrase has one of three fates:
     drop    not shown (fillers in real-audio segments; a phase whose text is already on screen)
     rail    the verbatim lower-third lane — one group at a time, ≤ 2 lines, glyph-local legibility (DEFAULT)
     embed   the phrase becomes the picture: big, centred, one caption at a time (keynote/title beats)
   The lane is an OVERLAY composited on the finished frame, never a reserved band: compose on the true centre
   and only keep critical small text out of the bottom ~80 px centre span. The one real keep-out is the
   credit footer (bottom ~120 px of 1080, last 4 s) — the lane hides itself there.

   Browser:  <div id="cap"></div> in screen space OUTSIDE #camera (z above footage, below #black), then
               const lane = CAP.build(TX, window.CAPTIONS);     // CAPTIONS = scenes/captions_data.js (node export)
               frame(t) { … lane.draw($('#cap'), t, { lift: ltUp ? ltTopPx : 0 }); … }
   Node:     node scenes/lib/captions.js scenes/timing_film_data.js scenes/captions.json
               → out/caption_groups.json (SRT/VTT twin, QA) + scenes/captions_data.js (window.CAPTIONS)
   The grouping is pure arithmetic on WORDS, so browser and node produce identical groups; the sidecar
   (tools/captions_srt.py) is written from the same JSON, so burn-in and SRT cannot diverge.

   Measured defaults (1080-line frame, scaled by stage height): body 0.045*h, weight 600, box bottom 112 px up (inside title-safe),
   max-width 80 %, fade 0.12 s up / 0.15 s down (exits ≈ 60–75 % of entrances), one family + two weights,
   ≤ 6 words / 2.5 s / 42 chars per line / 2 lines, ≥ 0.5 s on screen, group.in = first − 0.08,
   group.out = min(next.in − 0.05, last.end + 0.6). Active-word envelope: attack 0.12 s, release 0.3 s,
   rest 0.55, scale ≤ 1.04 (rail allows ≤ 1.1). Doctrine: references/captions-and-overlays.md.

   v5 word-level styles (references/captions-karaoke-chapters.md):
     karaoke   the spoken word lights up on its own word time: colour → accent over 0.12 s, weight 600 → 700 by
               cross-fading a second, bold layer (the bold layer is in-flow at opacity 0, so the word's box is
               already the bold width and nothing reflows), a 1.06 scale pulse that peaks at 0.06 s and is back
               at 1.0 by 0.12 s; past words settle to ink at 0.82 opacity over 0.3 s, future words wait at 0.55.
     kinetic   each caption line arrives as a word waterfall (word i enters at Σ 0.06·0.84^j, cumulative delay
               capped at 0.3 s, each word 0.25 s rise 10 px + fade) and the whole caption leaves as one block.
   Both keep every lane rule: wrap honours maxChars, one group at a time, lane position, data-ov="cap". */
(function (root) {
  'use strict';
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const rmp = (t, a, b) => (b <= a ? (t >= b ? 1 : 0) : clamp((t - a) / (b - a), 0, 1));
  const lerp = (a, b, x) => a + (b - a) * x;
  /* local eases (transform/opacity only — never letter-spacing, size or blur on word spans) */
  const EO2 = u => 1 - Math.pow(1 - clamp(u, 0, 1), 2);
  const EO3 = u => 1 - Math.pow(1 - clamp(u, 0, 1), 3);
  const EI2 = u => { u = clamp(u, 0, 1); return u * u; };
  const EXPO = u => (u >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(u, 0, 1)));
  const norm = s => String(s).toLowerCase().replace(/[^a-z0-9]/g, '');
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');   // narration text → markup-safe
  const r3 = x => Math.round(x * 1000) / 1000;
  const IS_NODE = typeof module !== 'undefined' && module.exports && typeof window === 'undefined';

  /* ------------------------------------------------------------------ style presets (tokens at 1080p) ----
     font        local Windows/mac families only (never a web font URL: offline booth builds, determinism)
     sizeH       body size as a fraction of frame height (0.045 ≈ 48 px at 1080)
     bottomPx    baseline gap from the bottom edge at 1080 (scaled by h/1080)
     scrim       {kind:'shadow'|'pill'|'gradient'|'none', alpha}  — glyph-local, sized to the text box
     enter/exit  {dur, dy}  fade + small lift; exit ≈ 60–75 % of the entrance
     env         active-word envelope {attack, release, rest, scale}; perWord=false disables it
     fate        the default fate for groups drawn in this style ('rail' or 'embed') */
  const SANS = "'Segoe UI','Helvetica Neue',Arial,sans-serif";   // single-quoted families: safe inside style="…" attributes
  const MONO = "Consolas,'Courier New',monospace";
  const STYLES = {
    anchor:      { use: 'the quiet verbatim rail — pick it when unsure', font: SANS, weightBody: 600, weightEm: 700, sizeH: 0.045, bottomPx: 112,
                   ink: '#F2EFE9', dimInk: 'rgba(242,239,233,.55)', accent: '#EFCB9A', scrim: { kind: 'shadow', alpha: 0.65 }, align: 'center', case: 'none',
                   tracking: '0.012em', maxWords: 6, maxChars: 42, lines: 2, enter: { dur: 0.12, dy: 4 }, exit: { dur: 0.15, dy: 6 }, perWord: true,
                   env: { attack: 0.12, release: 0.3, rest: 0.55, scale: 0 }, fate: 'rail' },
    broadcast:   { use: 'white on a 40 % gradient pill, broadcast-length lines, for busy footage', font: SANS, weightBody: 600, weightEm: 700, sizeH: 0.045, bottomPx: 112,
                   ink: '#FFFFFF', dimInk: 'rgba(255,255,255,.55)', accent: '#FFFFFF', scrim: { kind: 'pill', alpha: 0.40 }, align: 'center', case: 'none',
                   tracking: '0.01em', maxWords: 6, maxChars: 34, lines: 2, enter: { dur: 0.20, dy: 6 }, exit: { dur: 0.15, dy: 6 }, perWord: true,
                   env: { attack: 0.06, release: 0.3, rest: 0.55, scale: 0 }, fate: 'rail' },
    documentary: { use: 'bone on charcoal, zero animation, bottom-left block — gravitas beats, trust beat', font: SANS, weightBody: 500, weightEm: 700, sizeH: 0.045, bottomPx: 108,
                   ink: '#F5EFE6', dimInk: '#F5EFE6', accent: '#F5EFE6', scrim: { kind: 'shadow', alpha: 0.55 }, align: 'left', case: 'none',
                   tracking: '0.005em', maxWords: 6, maxChars: 42, lines: 2, enter: { dur: 0, dy: 0 }, exit: { dur: 0, dy: 0 }, tail: 0.5, perWord: false,
                   env: { attack: 0, release: 0, rest: 1, scale: 0 }, fate: 'rail' },
    keynote:     { use: 'the title / thesis beat: 2–5 words, dead centre, opaque white, one caption at a time', font: SANS, weightBody: 800, weightEm: 800, sizeH: 0.16, bottomPx: 0,
                   ink: '#FFFFFF', dimInk: '#FFFFFF', accent: '#FFFFFF', scrim: { kind: 'none', alpha: 0 }, align: 'center', case: 'upper',
                   tracking: '-0.045em', maxWords: 5, maxChars: 22, lines: 2, enter: { dur: 0.40, dy: 0, wipe: 'x' }, exit: { dur: 0.30, dy: 0 }, perWord: false,
                   env: { attack: 0, release: 0, rest: 1, scale: 0 }, fate: 'embed' },
    ink:         { use: 'near-black type for bright product screens (lane luma > 150); letterpress stillness, no float', font: SANS, weightBody: 600, weightEm: 700, sizeH: 0.045, bottomPx: 112,
                   ink: '#111418', dimInk: 'rgba(17,20,24,.55)', accent: '#B23A2E', scrim: { kind: 'pill', alpha: 0.92, light: true }, align: 'center', case: 'none',   // .92: a near-transparent plate over code/prose is text-on-text; the pill is glyph-local so the page stays visible around the words
                   tracking: '0.008em', maxWords: 6, maxChars: 42, lines: 2, enter: { dur: 0.12, dy: 0 }, exit: { dur: 0.12, dy: 0 }, perWord: true,
                   env: { attack: 0.12, release: 0.3, rest: 0.55, scale: 0 }, fate: 'rail' },
    conference:  { use: 'persona lines: dual-weight card (role 400 / line 700), swipe-in once then static, inline active word', font: SANS, weightBody: 700, weightEm: 700, sizeH: 0.042, bottomPx: 116,
                   ink: '#FFFFFF', dimInk: 'rgba(255,255,255,.62)', accent: '#EFCB9A', scrim: { kind: 'pill', alpha: 0.72, dark: '#16181d' }, align: 'left', case: 'none',
                   tracking: '0', maxWords: 6, maxChars: 40, lines: 2, enter: { dur: 0.40, dy: 0, swipe: true }, exit: { dur: 0.30, dy: 12 }, perWord: true,
                   env: { attack: 0.08, release: 0.25, rest: 0.35, scale: 0 }, fate: 'rail' },
    typewriter:  { use: "the product's own voice: mono, 30 ms per char, 600 ms cursor blink after the last char, one line", font: MONO, weightBody: 500, weightEm: 700, sizeH: 0.040, bottomPx: 112,
                   ink: '#E9F3F9', dimInk: '#E9F3F9', accent: '#E8C874', scrim: { kind: 'gradient', alpha: 0.40 }, align: 'center', case: 'none',
                   tracking: '0', maxWords: 8, maxChars: 48, lines: 1, enter: { dur: 0.08, dy: 0, cps: 33 }, exit: { dur: 0.15, dy: 0 }, perWord: false,
                   env: { attack: 0, release: 0, rest: 1, scale: 0 }, fate: 'rail' },
    clipwipe:    { use: 'clean per-word clip-path wipe; weight 300 → 700 between line 1 and line 2 — openers, chapter lines', font: SANS, weightBody: 300, weightEm: 700, sizeH: 0.05, bottomPx: 112,
                   ink: '#FFFFFF', dimInk: '#FFFFFF', accent: '#FFFFFF', scrim: { kind: 'shadow', alpha: 0.6 }, align: 'center', case: 'none',
                   tracking: '-0.01em', maxWords: 6, maxChars: 36, lines: 2, enter: { dur: 0.25, dy: 0, wipe: 'word' }, exit: { dur: 0.18, dy: 0 }, perWord: false,
                   env: { attack: 0, release: 0, rest: 1, scale: 0 }, weightLine2: 700, fate: 'rail' },
    karaoke:     { use: 'the spoken word lights up on its word time: accent colour, +100 weight via a bold overlay, 1.06 pulse; past 0.82, future 0.55', font: SANS, weightBody: 600, weightEm: 700, sizeH: 0.045, bottomPx: 112,
                   ink: '#E9F3F9', dimInk: 'rgba(233,243,249,.55)', accent: '#E8C874', scrim: { kind: 'shadow', alpha: 0.65 }, align: 'center', case: 'none',
                   tracking: '0.012em', maxWords: 6, maxChars: 42, lines: 2, enter: { dur: 0.12, dy: 4 }, exit: { dur: 0.15, dy: 6 }, perWord: true,
                   env: { attack: 0.12, release: 0.3, rest: 0.82, future: 0.55, scale: 0.06, pulse: 0.12 }, karaoke: true, fate: 'rail' },
    kinetic:     { use: 'word waterfall in (0.06 s × 0.84^i, cumulative ≤ 0.3 s, 0.25 s rise each), block out — chapter lines, recreated beats', font: SANS, weightBody: 700, weightEm: 700, sizeH: 0.05, bottomPx: 112,
                   ink: '#E9F3F9', dimInk: '#E9F3F9', accent: '#E56B5E', scrim: { kind: 'shadow', alpha: 0.6 }, align: 'center', case: 'none',
                   tracking: '-0.01em', maxWords: 6, maxChars: 36, lines: 2, enter: { dur: 0.25, dy: 10, waterfall: { gap0: 0.06, decay: 0.84, cap: 0.3 } }, exit: { dur: 0.18, dy: 8 }, perWord: false,
                   env: { attack: 0, release: 0, rest: 1, scale: 0 }, lead: 0.3, fate: 'rail' }
  };
  /* never on a booth film (register): highlight sweeps, neon, glitch, slam, emoji pops, gradient fills */
  const FORBIDDEN = ['highlight-sweep', 'neon', 'glitch', 'kinetic-slam', 'particle-burst', 'emoji-pop', 'gradient-fill', 'matrix-decode'];

  /* ------------------------------------------------------------------ text measurement ----
     Browser: canvas measureText (memoised; local fonts → stable). Node / fallback: chars × em-advance
     (measured on Windows: Segoe UI ≈ 0.45–0.48 em per char incl. spaces, Consolas 0.55; uppercase ×1.2 for
     proportional faces; 0.56 em is the unknown-family default). Default wrap mode is
     'estimate' so node (SRT) and browser (burn-in) break lines identically; the QA gate re-measures with the
     real TTF and fails any line wider than 92 % of the box. */
  const EM = [[/segoe/i, 0.47], [/arial|helvetica/i, 0.47], [/consolas|courier|mono/i, 0.55], [/georgia|serif/i, 0.46]];
  const memo = new Map();
  let ctx2d = null;
  function fontParts(font) {                       // 'weight sizepx family' → {weight, px, family}
    const m = /^\s*(\d{3}|bold|normal)?\s*([\d.]+)px\s+(.+)$/.exec(font) || [];
    return { weight: m[1] === 'bold' ? 700 : parseInt(m[1] || '400', 10), px: parseFloat(m[2] || '48'), family: m[3] || 'sans-serif' };
  }
  function estimate(text, font) {
    const f = fontParts(font);
    let em = 0.56; for (const [re, v] of EM) if (re.test(f.family)) { em = v; break; }
    const upper = text === text.toUpperCase() && /[A-Z]/.test(text) && !/mono|consolas|courier/i.test(f.family);
    return text.length * em * f.px * (upper ? 1.2 : 1) * (f.weight >= 700 ? 1.05 : 1);
  }
  function measure(text, font, mode) {
    const key = mode + '|' + font + '|' + text;
    if (memo.has(key)) return memo.get(key);
    let w;
    if (mode === 'canvas' && typeof document !== 'undefined') {
      if (!ctx2d) ctx2d = document.createElement('canvas').getContext('2d');
      ctx2d.font = font; w = ctx2d.measureText(text).width;
    } else w = estimate(text, font);
    memo.set(key, w); return w;
  }
  /* shrink-to-fit: from base px down to min px in `step` px until the string fits maxWidth on one line.
     Only shrinks; returns {px, fits}. Heroes should widen the box instead of going under their floor. */
  function fitText(text, o) {
    o = Object.assign({ font: '600 48px ' + SANS, maxWidth: 1600, base: 78, min: 42, step: 2, mode: 'estimate' }, o || {});
    const fam = fontParts(o.font);
    for (let px = o.base; px >= o.min; px -= o.step) {
      if (measure(text, fam.weight + ' ' + px + 'px ' + fam.family, o.mode) <= o.maxWidth) return { px: px, fits: true };
    }
    return { px: o.min, fits: false };
  }
  /* greedy wrap into ≤ maxLines; a 2-line result is balanced so no line dangles a single word */
  function wrap(words, font, maxWidth, maxLines, mode, maxChars) {
    mode = mode || 'estimate'; maxLines = maxLines || 2;
    const W = words.slice(), lines = []; let cur = [];
    const width = arr => measure(arr.join(' '), font, mode);
    const over = arr => width(arr) > maxWidth || (maxChars && arr.join(' ').length > maxChars);   // pixels AND the measured char cap
    for (const w of W) {
      if (cur.length && over(cur.concat(w))) { lines.push(cur); cur = [w]; } else cur.push(w);
    }
    if (cur.length) lines.push(cur);
    if (lines.length === 2 && W.length >= 3) {                // balance: pick the break that minimises the widest line
      let best = null;
      for (let k = 1; k < W.length; k++) {
        const a = W.slice(0, k), b = W.slice(k), wa = width(a), wb = width(b);
        if (wa > maxWidth || wb > maxWidth || over(a) || over(b)) continue;
        if (b.length === 1 && a.length > 2) continue;         // no dangling 1-word second line
        const m = Math.max(wa, wb); if (!best || m < best.m) best = { m: m, a: a, b: b };
      }
      if (best) return [best.a, best.b];
    }
    return lines;                                             // may exceed maxLines: the QA gate fails it
  }

  /* ------------------------------------------------------------------ phrase cues: scripts written without spaces (v5.3) ----
     Japanese, Chinese, Thai, Lao, Khmer and Myanmar have no spaces to break on and most of their glyphs are twice as
     wide, so a phase in one of them is not grouped by words. It is split into phrases, and each phrase is a finished
     cue: the whole phrase is shown at once and no word lights up (group.finished = true).
       budget   a line holds unspaced.lineChars full-width characters (16; a full-width character is two cells, a Latin
                letter one), never more than the style's own line and never more than the box; a cue holds two lines
       breaks   a cue ends at a sentence mark or a pause of sentenceGap (0.5 s). Inside a sentence it prefers a clause
                mark (、 ， ; : or a space between two such characters) or a pause of clauseGap (0.2 s), then the end
                of a particle or a verb ending, then a gap between two tokens, and only as a last resort the inside of
                a token. A clause shorter than minChars (13) joins a neighbour when both fit one cue. Closing
                punctuation, small kana and the long-vowel mark never start a line.
       timing   each token is its own timed word: a cue starts on its first token and ends on its last
       text     cfg.text[phase] is the line as it should read (punctuation, digits, written forms). A string is split
                by the rules above; a list is used as written, one entry a cue, "\n" breaking its lines. The text is
                matched to the tokens character by character. A stretch that differs from what the voice says shares
                the time between its neighbours by character count, and so does a phase with text and no tokens.
     cfg.unspaced = { lineChars 16, minChars 13, lines 2, sentenceGap 0.5, clauseGap 0.2, maxDur 6, font, scale }, or
     false to send every phase through the word grouper. A phase in a script written with spaces never comes here,
     so its groups are what they were in 5.2. Rules of thumb cannot read a sentence: check the cues, and write the
     list form where a break is wrong. */
  const UNSPACED = [[0x3040, 0x30FF], [0x31F0, 0x31FF], [0x3400, 0x4DBF], [0x4E00, 0x9FFF], [0xF900, 0xFAFF], [0xFF66, 0xFF9F], [0x20000, 0x3134F],
                    [0x0E00, 0x0EFF], [0x1780, 0x17FF], [0x1000, 0x109F]];                       // kana, Han, half-width kana, Thai and Lao, Khmer, Myanmar
  const WIDE = [[0x1100, 0x115F], [0x2E80, 0x303E], [0x3041, 0x33FF], [0x3400, 0x4DBF], [0x4E00, 0x9FFF], [0xA000, 0xA4CF], [0xAC00, 0xD7A3], [0xF900, 0xFAFF],
                [0xFE30, 0xFE4F], [0xFF00, 0xFF60], [0xFFE0, 0xFFE6], [0x20000, 0x3FFFD]];       // glyphs that take two cells
  const inR = (cp, R) => { for (let i = 0; i < R.length; i++) if (cp >= R[i][0] && cp <= R[i][1]) return true; return false; };
  const RE_L = /\p{L}/u, RE_LN = /[\p{L}\p{N}]/u, RE_ZERO = /[\p{M}\p{Cf}]/u, RE_SP = /\s/u, RE_DIGIT = /\p{Nd}/u;
  const bareU = s => String(s).replace(/[^\p{L}\p{M}\p{N}]/gu, '');
  const unorm = s => bareU(bareU(s).normalize('NFKC').toLowerCase());                           // the word comparison of lib/timeline.js
  const cpOf = ch => (ch ? ch.codePointAt(0) : 0), lastCh = s => { const a = Array.from(String(s)); return a.length ? a[a.length - 1] : ''; };
  function unspaced(text) { let a = 0, n = 0; for (const ch of String(text)) { if (!RE_L.test(ch)) continue; n++; if (inR(cpOf(ch), UNSPACED)) a++; } return n > 0 && a * 2 >= n; }
  function cells(text) { let n = 0; for (const ch of String(text)) { if (RE_ZERO.test(ch)) continue; n += inR(cpOf(ch), WIDE) ? 2 : 1; } return n; }
  const P_SENT = '。．！？!?…‥', P_CLAUSE = '、，,；;：:', P_CLOSE = '」』）〕］｝〉》】”’)]}', P_OPEN = '「『（〔［｛〈《【“‘([{';
  const NO_START = P_SENT + P_CLAUSE + P_CLOSE + 'ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶー々ゝゞヽヾ・％%';
  /* tokens that lean on the word before them (particles, endings, counters): a line never starts with one, and the end of one is a good place to break */
  const ATTACH = new Set(('は が を に へ と で も の や か ね よ な から まで より ので のに けど けれど ば なら たら たり て し ます です ました でした まし ませ ましょ でしょ た だ ない なく ん ' +
    'する した して され さ せ れ れる られ られる い う る く き け ず つつ ながら など ほど だけ しか こそ さえ すら って という 的 了 吗 嗎 呢 吧 着 著 过 過 们 們 得 地').split(' '));
  const LEAD = new Set(['お', 'ご', '御', '第', '約', '各']);                                    // lean on the word after them: a line never ends with one
  const STARTERS = new Set('この その あの どの これ それ あれ どれ ここ そこ どこ いま まず また もう すぐ なぜ いつ だれ なに ほぼ やや ただ もし'.split(' '));
  const HAN = [[0x3400, 0x4DBF], [0x4E00, 0x9FFF]], KATA = [[0x30A0, 0x30FF]];
  const allHira = t => { const a = Array.from(t); return a.length > 0 && a.every(ch => { const c = cpOf(ch); return (c >= 0x3041 && c <= 0x3096) || c === 0x309D || c === 0x309E; }); };
  const oneHan = t => { const a = Array.from(t); return a.length === 1 && inR(cpOf(a[0]), HAN); };
  const allKata = t => { const a = Array.from(String(t || '')); return a.length > 0 && a.every(ch => inR(cpOf(ch), KATA)); };
  const tailHanKataDigit = t => { const c = cpOf(lastCh(t)); return inR(c, HAN) || inR(c, KATA) || (c >= 0x30 && c <= 0x39) || (c >= 0xFF10 && c <= 0xFF19); };
  function attaches(tok, prev, kana) {
    const t = String(tok || '');
    if (!t) return false;
    if (ATTACH.has(t)) return true;
    if (allHira(t) && Array.from(t).length <= 2 && !STARTERS.has(t) && !LEAD.has(t)) return true;
    return kana && oneHan(t) && !!prev && tailHanKataDigit(String(prev));                        // a one-character suffix or counter in Japanese: 台, 件, 線, 所
  }
  const spacedCh = ch => !!ch && RE_LN.test(ch) && !inR(cpOf(ch), UNSPACED) && !inR(cpOf(ch), WIDE);
  const hira = ch => { const c = cpOf(ch); return c >= 0x3041 && c <= 0x309F; };
  const PHRASE_DEFAULTS = { lineChars: 16, minChars: 13, lines: 2, sentenceGap: 0.5, clauseGap: 0.2, maxDur: 6.0, scale: 1 };
  /* the price of a break (lower is better) and of a cue's shape; the packer takes the cheapest way to cut a phase */
  const COST = { clause: 0.2, strong: 1.0, plain: 2.5, lean: 5, inside: 6, forbidden: 20,        // a break at a clause mark, after a particle, between tokens, after a clause of under
                                                                                                 // four characters ("そして、" leans on what follows), inside a token, where none may be
                 short: 1.5, brief: 4, long: 5, sentenceInside: 3.0,                            // a cue under minChars (in proportion), under minDur, over maxDur; a sentence end inside a cue
                 twoLines: 0.3, stub: 1.5, uneven: 0.02, beside: 1.0, overflow: 30 };           // a second line, a line under 5 characters, each cell of imbalance, a line broken
                                                                                                 // beside a clause mark instead of at it, a line over budget
  const STUB_CELLS = 10;

  function phraseText(cfg, name) {
    const t = cfg && cfg.text && cfg.text[name];
    if (typeof t === 'string') return t.trim() ? t : null;
    return Array.isArray(t) && t.some(x => String(x).trim()) ? t.filter(x => String(x).trim()) : null;
  }
  function wantsPhrases(T, name, cfg) {
    if (cfg && cfg.unspaced === false) return false;
    const L = T.WORDS[name] || [];
    if (L.length) { let s = ''; for (let i = 0; i < L.length; i++) s += L[i].w; return unspaced(s); }
    const txt = phraseText(cfg, name);
    return !!txt && unspaced(Array.isArray(txt) ? txt.join('') : txt);
  }
  /* when each token ends: its share by character count at the phase's median pace (a Latin letter or a digit is said in less
     than half the time of a kana, so it counts 0.45). With "grouping": {"wordEnds": "engine"} (v5.3) a token that carries the
     engine's own length d ends by it instead; without the key d is not read, as on the word path (wordsOf). */
  function tokenEnds(W, raw, engine) {
    const weigh = w => { let s = 0; for (const ch of unorm(w)) s += spacedCh(ch) ? 0.45 : 1; return Math.max(0.45, s); };
    const n = W.length, per = [], len = W.map(w => weigh(w.w));
    for (let i = 0; i + 1 < n; i++) { const g = W[i + 1].start - W[i].start; if (g > 0 && g < 1.2) per.push(g / len[i]); }
    per.sort((a, b) => a - b);
    const pace = per.length ? per[per.length >> 1] : 0.17;
    return W.map((w, i) => {
      const r = raw[w.i], next = i + 1 < n ? W[i + 1].start - w.start : Infinity;
      const d = engine && r && typeof r.d === 'number' ? r.d : Math.min(next, len[i] * pace * 1.25, i + 1 < n ? Infinity : Math.max(0.04, w.end - w.start));
      return w.start + Math.max(0.02, Math.min(d, next));
    });
  }
  function unitsFromTokens(W, ends) {
    return W.map((w, k) => {
      const t = String(w.w), a = Array.from(t);
      while (a.length && P_CLOSE.indexOf(a[a.length - 1]) >= 0) a.pop();                         // a token may carry its own punctuation (recognised speech does)
      const z = a.length ? a[a.length - 1] : '';
      return { text: t, sep: '', start: w.start, end: ends[k], toks: [k], tokA: t, tokZ: t, tokPrev: k ? String(W[k - 1].w) : '', whole: true, begins: true,
               mark: z && P_SENT.indexOf(z) >= 0 ? 3 : (z && P_CLAUSE.indexOf(z) >= 0 ? 2 : 0) };
    });
  }
  /* the display text cut into the smallest pieces a line may break between, each with its time from the tokens it matches */
  function unitsFromText(txt, W, ends, span) {
    const hand = Array.isArray(txt), chars = [], cutAt = {}, nlAt = {};
    (hand ? txt.map(String) : [String(txt)]).forEach((part, pi) => {
      if (pi) cutAt[chars.length] = true;
      part.split('\n').forEach((ln, li) => { if (li) nlAt[chars.length] = true; for (const ch of ln.replace(/[ \t\r]+/g, ' ').trim()) chars.push(ch); });
    });
    const N = chars.length, A = [], B = [], memo = new Map();
    const un = ch => { let v = memo.get(ch); if (v === undefined) { v = unorm(ch); memo.set(ch, v); } return v; };   // the comparison form of one character
    chars.forEach((ch, ci) => { for (const x of un(ch)) A.push([x, ci]); });
    W.forEach((w, k) => { const u = Array.from(unorm(w.w)); u.forEach((x, j) => B.push([x, k, j, u.length])); });
    const n = A.length, m = B.length, tk = new Array(N).fill(-1), a0 = new Array(N).fill(-1), a1 = new Array(N).fill(-1), am = new Array(N).fill(1);
    if (n && m && n * m <= 4e6) {                                                                 // longest common subsequence of the two character streams
      const Lc = new Uint16Array((n + 1) * (m + 1)), at = (i, j) => i * (m + 1) + j;
      for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
        Lc[at(i, j)] = A[i][0] === B[j][0] ? Lc[at(i + 1, j + 1)] + 1 : Math.max(Lc[at(i + 1, j)], Lc[at(i, j + 1)]);
      const pairs = []; let i = 0, j = 0;
      while (i < n && j < m) {
        if (A[i][0] === B[j][0]) { pairs.push([i, j]); i++; j++; } else if (Lc[at(i + 1, j)] >= Lc[at(i, j + 1)]) i++; else j++;
      }
      if (pairs.length * 4 >= Math.min(n, m)) for (const p of pairs) {                            // too few in common: the text is not this narration, share by count
        const ci = A[p[0]][1], b = B[p[1]];
        if (tk[ci] < 0) { tk[ci] = b[1]; a0[ci] = b[2]; am[ci] = b[3]; }
        if (tk[ci] === b[1]) a1[ci] = b[2];
      }
    }
    const spoken = chars.map(ch => un(ch) !== ''), t0 = new Array(N).fill(0), t1 = new Array(N).fill(0);
    for (let ci = 0; ci < N; ci++) if (tk[ci] >= 0) {
      const w = W[tk[ci]], d = ends[tk[ci]] - w.start;
      t0[ci] = w.start + d * a0[ci] / am[ci]; t1[ci] = w.start + d * (a1[ci] + 1) / am[ci];
    }
    for (let ci = 0; ci < N;) {                                                                   // characters the voice does not say as written share the time around them
      if (!spoken[ci] || tk[ci] >= 0) { ci++; continue; }
      let e = ci, q = 0; while (e < N && (!spoken[e] || tk[e] < 0)) { if (spoken[e]) q++; e++; }
      let left = span[0]; for (let p = ci - 1; p >= 0; p--) if (spoken[p] && tk[p] >= 0) { left = t1[p]; break; }
      const right = e < N ? Math.max(left, t0[e]) : Math.max(left, span[1]);
      let k = 0; for (let p = ci; p < e; p++) if (spoken[p]) { t0[p] = left + (right - left) * k / q; t1[p] = left + (right - left) * (k + 1) / q; k++; }
      ci = e;
    }
    const inNumber = ci => ci > 0 && ci + 1 < N && RE_DIGIT.test(chars[ci - 1]) && RE_DIGIT.test(chars[ci + 1]) && ',.:'.indexOf(chars[ci]) >= 0;
    const units = [], seen = {}; let cur = null;
    const fresh = () => ({ text: '', sep: '', start: Infinity, end: -Infinity, toks: [], tokA: null, tokZ: null, tokPrev: '', whole: false, begins: false, mark: 0,
                           hasSpoken: false, closed: false, lastTok: -1, lastC: '' });
    const push = () => { if (cur) units.push(cur); cur = null; };
    for (let ci = 0; ci < N; ci++) {
      const ch = chars[ci], k = tk[ci];
      if (cur && cutAt[ci]) { cur.cut = true; push(); } else if (cur && nlAt[ci]) { cur.nl = true; push(); }
      if (!cur) cur = fresh();
      if (spoken[ci] || inNumber(ci)) {
        const glue = !cur.hasSpoken || inNumber(ci) || (ci > 0 && inNumber(ci - 1)) || (!cur.closed && (
          (k >= 0 && k === cur.lastTok) || NO_START.indexOf(ch) >= 0 || RE_ZERO.test(ch) || (k < 0 && cur.lastTok < 0 && spacedCh(cur.lastC) && spacedCh(ch))));
        if (!glue) { push(); cur = fresh(); }
        if (spoken[ci]) {
          if (!cur.hasSpoken) { cur.begins = k >= 0 && a0[ci] === 0 && (ci === 0 || tk[ci - 1] !== k); cur.tokA = k >= 0 ? String(W[k].w) : null; }
          cur.hasSpoken = true; cur.lastC = ch; cur.start = Math.min(cur.start, t0[ci]); cur.end = Math.max(cur.end, t1[ci]);
          if (k >= 0) { if (!seen[k]) { seen[k] = true; cur.toks.push(k); } cur.lastTok = k; cur.tokZ = String(W[k].w); cur.tokPrev = k ? String(W[k - 1].w) : ''; cur.whole = a1[ci] === am[ci] - 1; }
          else { cur.lastTok = -1; cur.tokZ = null; cur.whole = false; }
        }
      } else if (P_OPEN.indexOf(ch) >= 0 && cur.hasSpoken) { push(); cur = fresh(); }
      else if (cur.hasSpoken) {
        cur.closed = true;
        if (P_SENT.indexOf(ch) >= 0) cur.mark = 3;
        else if (P_CLAUSE.indexOf(ch) >= 0) cur.mark = Math.max(cur.mark, 2);
        else if (RE_SP.test(ch) && ci + 1 < N && inR(cpOf(cur.lastC), UNSPACED) && inR(cpOf(chars[ci + 1]), UNSPACED)) cur.mark = Math.max(cur.mark, 2);
      }
      cur.text += ch;
    }
    push();
    const out = []; let lead = '';
    for (const u of units) {                                                                     // a piece with nothing spoken in it leans on its neighbour
      if (u.hasSpoken) { if (lead) { u.text = lead + u.text; lead = ''; } out.push(u); continue; }
      if (out.length) { const p = out[out.length - 1]; p.text += u.text; p.cut = p.cut || u.cut; p.nl = p.nl || u.nl; } else lead += u.text;
    }
    if (hand) out.forEach(u => { u.hand = true; });
    return out;
  }
  function phraseGroups(T, ph, cfg, o, tok, fate, style) {
    const U = Object.assign({}, PHRASE_DEFAULTS, (cfg && cfg.unspaced && typeof cfg.unspaced === 'object') ? cfg.unspaced : {});
    const engine = o.wordEnds === 'engine';                                                      // the engine's token lengths only when the config asks (v5.3)
    const raw = T.WORDS[ph.name] || [], W = wordsOf(T, ph.name, engine ? ENGINE_ENDS : null);
    for (let k = 0; k + 1 < W.length; k++) if (W[k].end > W[k + 1].start - 0.03) W[k].end = r3(Math.max(W[k].start + 0.02, W[k + 1].start - 0.03));   // a token ends 0.03 s before the next: two cues are never up together
    const H = o.stageH || 1080, Wd = o.stageW || H * 16 / 9, px = Math.round(tok.sizeH * H) * (U.scale || 1);
    const boxW = (fate === 'embed' ? 0.9 : (o.maxWidthFrac || 0.8)) * Wd, styleLine = o.maxChars !== undefined ? o.maxChars : tok.maxChars;
    const line = Math.max(4, Math.min(2 * U.lineChars, styleLine, Math.floor(boxW / (0.5 * px))));
    const Bd = { line: line, min: Math.min(2 * U.minChars, line), lines: Math.max(1, Math.min(2, U.lines, tok.lines)), maxDur: U.maxDur, minDur: o.minDur };
    const ends = tokenEnds(W, raw, engine);
    const span = W.length ? [W[0].start, ends[W.length - 1]] : [T.P[ph.name], T.P[ph.name] + ph.dur];
    let txt = phraseText(cfg, ph.name), units = txt ? unitsFromText(txt, W, ends, span) : [];
    if (!units.length) { txt = null; units = unitsFromTokens(W, ends); }                        // no text, or a text with nothing to say in it: the tokens speak
    const n = units.length;
    if (!n) return [];
    const kana = Array.from(units.map(u => u.text).join('')).some(ch => { const c = cpOf(ch); return c >= 0x3040 && c <= 0x30FF; });
    for (let i = 0; i < n; i++) units[i].gap = i + 1 < n ? Math.max(0, units[i + 1].start - units[i].end) : 0;
    if (!txt) for (let i = 1; i < n; i++) if (spacedCh(lastCh(units[i - 1].text)) && spacedCh(Array.from(units[i].text)[0])) units[i].sep = ' ';
    const kind = []; let run = 0;                                                                 // cells of letters and digits since the last mark
    for (let i = 0; i + 1 < n; i++) {
      const a = units[i], b = units[i + 1], first = Array.from(b.text)[0] || '';
      let k;
      for (const ch of a.text) if (RE_LN.test(ch)) run += cells(ch);
      if (a.cut) k = 'cut';
      else if (a.mark === 3 || a.gap >= U.sentenceGap) k = 'sentence';
      else if (a.mark === 2 || a.gap >= U.clauseGap) k = run < 8 ? 'lean' : 'clause';            // a clause under four characters leans on what follows
      else if (NO_START.indexOf(first) >= 0 || RE_ZERO.test(first) || P_OPEN.indexOf(lastCh(a.text)) >= 0) k = 'forbidden';
      else if (a.whole && b.begins) k = (attaches(b.tokA, a.tokZ, kana) || LEAD.has(a.tokZ)) ? 'forbidden' : attaches(a.tokZ, a.tokPrev, kana) ? 'strong'
        : ((allKata(a.tokZ) && allKata(b.tokA)) || (spacedCh(lastCh(a.text.trim())) && spacedCh(first))) ? 'inside' : 'plain';   // two katakana or two Latin tokens in a row are one name
      else if (spacedCh(lastCh(a.text)) && spacedCh(first)) k = 'forbidden';
      else k = hira(lastCh(a.text)) && !hira(first) ? 'plain' : 'inside';
      if (k === 'cut' || k === 'sentence' || k === 'clause' || k === 'lean') run = 0;
      kind.push(k);
    }
    const price = k => (k === 'sentence' || k === 'cut') ? 0 : COST[k];
    const textOf = (a, b) => { let s = ''; for (let i = a; i <= b; i++) s += (i > a ? units[i].sep : '') + units[i].text; return s.trim(); };
    const sum = [0], sepC = [], tailC = [];                                                       // running cell counts, so a stretch of units is measured without building its text
    for (let i = 0; i < n; i++) {
      const u = units[i], whole = cells(u.text); let e = u.text.length, tail = 0;
      while (e > 0 && RE_SP.test(u.text[e - 1])) { tail += cells(u.text[e - 1]); e--; }
      sepC.push(u.sep ? cells(u.sep) : 0); tailC.push(tail); sum.push(sum[i] + sepC[i] + whole);
    }
    const cellsOf = (a, b) => sum[b + 1] - sum[a] - sepC[a] - tailC[b];
    function layout(a, b) {                                                                       // units a..b on one or two lines, or null when they do not fit
      if (units[a].hand) { const L = []; let s = a; for (let i = a; i <= b; i++) if (units[i].nl || i === b) { L.push([s, i]); s = i + 1; }
        if (L.length > 1 || cellsOf(a, b) <= Bd.line) return { lines: L, cost: 0 }; }
      if (cellsOf(a, b) <= Bd.line) return { lines: [[a, b]], cost: 0 };
      let best = null, marked = false;
      for (let i = a; i < b; i++) if (kind[i] === 'clause' || kind[i] === 'sentence') marked = true;
      if (Bd.lines > 1) for (let s = a + 1; s <= b; s++) {
        const c1 = cellsOf(a, s - 1), c2 = cellsOf(s, b), at = kind[s - 1];
        if (c1 > Bd.line || c2 > Bd.line) continue;
        const c = COST.twoLines + 0.5 * price(at) + COST.uneven * Math.abs(c1 - c2) + (Math.min(c1, c2) < STUB_CELLS ? COST.stub : 0)
          + (marked && at !== 'clause' && at !== 'sentence' ? COST.beside : 0);
        if (!best || c < best.cost) best = { lines: [[a, s - 1], [s, b]], cost: c };
      }
      return best || ((a === b || units[a].hand) ? { lines: [[a, b]], cost: COST.overflow } : null);
    }
    const best = new Array(n + 1).fill(Infinity), from = new Array(n + 1).fill(-1), lay = new Array(n + 1).fill(null);
    best[0] = 0;
    for (let j = 1; j <= n; j++) {
      let inside = 0;
      for (let i = j - 1; i >= 0; i--) {
        if (i < j - 1) { if (kind[i] === 'cut') break; if (kind[i] === 'sentence') inside++; }
        const hand = !!units[i].hand;
        if (hand && !((i === 0 || kind[i - 1] === 'cut') && (j === n || kind[j - 1] === 'cut'))) continue;   // a hand cue is one whole entry
        if (best[i] === Infinity) continue;
        const L = layout(i, j - 1);
        if (!L) { if (cellsOf(i, j - 1) > Bd.line * Bd.lines) break; continue; }
        let c = best[i] + L.cost + inside * COST.sentenceInside + (j < n ? price(kind[j - 1]) : 0);
        if (!hand) {
          const dur = units[j - 1].end - units[i].start, size = cellsOf(i, j - 1);
          if (size < Bd.min) c += COST.short * (Bd.min - size) / Bd.min;
          if (dur > Bd.maxDur) c += COST.long;
          if (dur < Bd.minDur) c += COST.brief;
        }
        if (c < best[j]) { best[j] = c; from[j] = i; lay[j] = L; }
      }
    }
    const cues = [];
    for (let j = n; j > 0; j = from[j]) cues.unshift({ a: from[j], b: j - 1, lines: lay[j].lines.map(r => textOf(r[0], r[1])).filter(s => s), ks: [] });
    const owner = new Array(W.length).fill(-1);
    cues.forEach((c, ci) => { for (let i = c.a; i <= c.b; i++) for (const k of units[i].toks) if (owner[k] < 0) owner[k] = ci; });
    for (let k = 0; k < W.length; k++) if (owner[k] < 0) {                                        // a token the text does not show goes with the cue that is up when it is said
      let ci = 0, hi = cues.length - 1;
      for (let q = 0; q < cues.length; q++) if (units[cues[q].a].start <= W[k].start + 0.001) ci = q;
      for (let q = k + 1; q < W.length; q++) if (owner[q] >= 0) { hi = owner[q]; break; }
      owner[k] = Math.min(Math.max(ci, k ? owner[k - 1] : 0), hi);
    }
    for (let k = 0; k < W.length; k++) cues[owner[k]].ks.push(k);
    const joinLines = L => L.reduce((s, x) => s + (s && spacedCh(lastCh(s)) && spacedCh(Array.from(x)[0]) ? ' ' : '') + x, '');
    const out = [];
    cues.forEach((c, ci) => {
      if (W.length && !c.ks.length) { if (out.length) { const p = out[out.length - 1]; p.lines = p.lines.concat(c.lines); p.text = joinLines(p.lines); } else if (cues[ci + 1]) cues[ci + 1].lines = c.lines.concat(cues[ci + 1].lines); return; }
      if (!c.lines.length) {                                                                      // tokens with nothing to show (a token of spaces alone): they ride with a neighbour, never a cue with no line
        if (out.length) { const p = out[out.length - 1]; c.ks.forEach(k => p.words.push(W[k])); } else if (cues[ci + 1]) cues[ci + 1].ks = c.ks.concat(cues[ci + 1].ks);
        return;
      }
      const text = joinLines(c.lines);
      const stop = cues[ci + 1] ? units[cues[ci + 1].a].start - 0.03 : Infinity;                // as with tokens: 0.03 s of air before the next cue
      const words = W.length ? c.ks.map(k => W[k])
        : [{ w: text, display: text, start: r3(units[c.a].start), end: r3(Math.max(Math.min(units[c.b].end, stop), units[c.a].start + 0.04)), em: false, drop: false, i: ci, phase: ph.name }];
      out.push({ phase: ph.name, fate: fate, style: style, words: words, finished: true, text: text, lines: c.lines });
    });
    return out;
  }

  /* ------------------------------------------------------------------ word → caption grouping ----
     Editorial cuts: pause ≥ gap (0.35 s — our breath gaps come from vo_script pause/pad), a sentence
     terminator, a comma followed by ≥ 0.25 s, maxWords / maxDur / maxChars×lines reached. Never crosses a
     phase (a phase = one voice). Word end = min(next.t − 0.03, t + 0.35), the window rule, whether or not the
     timing carries the engine's own word length d: 5.2.6 read d when it was there, no 5.2.6 generator wrote it,
     and the 5.3 generator does, so the rule keeps the caption timing of a film that is voiced again. d is used
     only with captions.json "grouping": {"wordEnds": "engine"} (v5.3), and then a word still ends no later than
     0.03 s before the next word starts (the next of its phase, or the first of the phase that follows). Under
     either setting a word lasts at least 0.04 s, so two words less than 0.07 s apart keep that floor.
     Hard constraints: ≥ 2 words (merge singles into a neighbour), ≥ 0.5 s on screen, one group at a time.
     opts.density=true lowers the cap to 2 / 3 / 4 words at > 3.5 / > 2.5 / else words-per-second (1 s window). */
  /* maxWords / maxChars default to the style's own tokens (anchor 6 / 42, keynote 5 / 22 …); set them in
     cfg.grouping only to override every style at once. wordEnds: 'rule' (the window rule) | 'engine'. */
  const GROUP_DEFAULTS = { gap: 0.35, commaGap: 0.25, maxDur: 2.5, minWords: 2, minDur: 0.5, lead: 0.08, tail: 0.6, density: false,
                           maxWidthFrac: 0.8, wrapMode: 'estimate', wordEnds: 'rule' };
  const ENGINE_ENDS = { grouping: { wordEnds: 'engine' } };   // what the phrase path hands wordsOf when the config asks for the engine's lengths
  function wordsOf(T, phase, cfg) {
    const base = T.P[phase], L = (T.WORDS[phase] || []), subs = (cfg && cfg.overrides) || [];
    const engineEnds = !!(cfg && cfg.grouping && cfg.grouping.wordEnds === 'engine');
    let after = Infinity;                                      // engine ends: when the phase that follows starts to speak, in seconds of this phase
    if (engineEnds && T.PHASES && Array.isArray(T.PHASES.phases)) {
      const names = T.PHASES.phases.map(p => p.name);
      for (let k = names.indexOf(phase) + 1; k > 0 && k < names.length; k++) {
        const N = T.WORDS[names[k]] || [];
        if (N.length) { after = T.P[names[k]] + N[0].t - base; break; }
      }
    }
    const counts = {};
    return L.map((x, i) => {
      const nx = L[i + 1], start = base + x.t;
      /* the engine's length, cut back to 0.03 s before the next word; a phase that follows and starts before this word does is left alone */
      const room = nx ? nx.t - x.t - 0.03 : (after > x.t ? after - x.t - 0.03 : Infinity);
      const end = start + (engineEnds && typeof x.d === 'number' ? Math.min(x.d, room) : Math.min(nx ? nx.t - x.t - 0.03 : 0.35, 0.35));
      const k = norm(x.w); counts[k] = (counts[k] || 0) + 1;
      const w = { w: x.w, display: x.w, start: r3(start), end: r3(Math.max(end, start + 0.04)), em: false, drop: false, i: i, phase: phase };
      for (const o of subs) {                                  // per-word override file (templates/captions.example.json)
        if (o.phase !== phase || norm(o.word) !== k || (o.n || 1) !== counts[k]) continue;
        if (o.display != null) w.display = String(o.display);
        if (o.em) w.em = true;
        if (o.drop) w.drop = true;
        if (o.color) w.color = o.color;
        if (o.weight) w.weight = o.weight;
        if (o.scale) w.scale = o.scale;
      }
      return w;
    });
  }
  function group(T, cfg) {
    cfg = cfg || {};
    const o = Object.assign({}, GROUP_DEFAULTS, cfg.grouping || {});
    const fates = cfg.phases || {}, out = [];
    const chars = ws => ws.map(w => w.display).join(' ').length;
    const term = w => /[.?!]["')\]]?$/.test(w.display);
    const comma = w => /[,;:—–-]["')\]]?$/.test(w.display);
    for (const ph of T.PHASES.phases) {
      const fateCfg = fates[ph.name];
      const fate = typeof fateCfg === 'string' ? fateCfg : (fateCfg && fateCfg.fate) || cfg.mode || 'rail';
      const style = (fateCfg && fateCfg.style) || cfg.style || 'anchor';
      const tok = STYLES[style] || STYLES.anchor;
      const maxWords = o.maxWords !== undefined ? o.maxWords : tok.maxWords, maxChars = o.maxChars !== undefined ? o.maxChars : tok.maxChars;
      if (wantsPhrases(T, ph.name, cfg)) { phraseGroups(T, ph, cfg, o, tok, fate, style).forEach(g => out.push(g)); continue; }   // a script written without spaces: phrase cues (v5.3)
      const W = wordsOf(T, ph.name, cfg).filter(w => !w.drop);
      if (!W.length) continue;
      const density = i => { let n = 0; for (let j = i; j < W.length && W[j].start < W[i].start + 1.0; j++) n++; return n; };
      const groups = []; let cur = [];
      const flush = () => { if (cur.length) groups.push(cur); cur = []; };
      W.forEach((w, i) => {
        if (cur.length) {
          const prev = cur[cur.length - 1], g = w.start - prev.end;
          const cap = o.density ? Math.min(maxWords, density(i) > 3.5 ? 2 : density(i) > 2.5 ? 3 : 4) : maxWords;
          if (g >= o.gap || term(prev) || (comma(prev) && g >= o.commaGap) || cur.length >= cap ||
              (w.end - cur[0].start) > o.maxDur || chars(cur.concat(w)) > maxChars * tok.lines) flush();
        }
        cur.push(w);
      });
      flush();
      // minimum shape: merge single-word / too-short groups into a neighbour when the merge stays legal
      for (let k = 0; k < groups.length; k++) {
        const g = groups[k], dur = g[g.length - 1].end - g[0].start;
        if (g.length >= o.minWords && dur >= o.minDur) continue;
        const legal = m => m.length <= maxWords && chars(m) <= maxChars * tok.lines;
        if (k > 0 && legal(groups[k - 1].concat(g))) { groups[k - 1] = groups[k - 1].concat(g); groups.splice(k, 1); k -= 2; continue; }
        if (k + 1 < groups.length && legal(g.concat(groups[k + 1]))) { groups[k] = g.concat(groups[k + 1]); groups.splice(k + 1, 1); k--; continue; }
        if (k > 0 && groups[k - 1].length > o.minWords && legal(groups[k - 1].slice(-1).concat(g))) {   // borrow the previous group's last word
          g.unshift(groups[k - 1].pop()); k--; }
      }
      groups.forEach(g => out.push({ phase: ph.name, fate: fate, style: style, words: g }));
    }
    // windows: in = first − lead (never before the previous out + 0.02), out = min(next.in − 0.05, last.end + tail), ≥ last.end
    const leadOf = g => { const tk = STYLES[g.style] || STYLES.anchor; return tk.lead !== undefined ? tk.lead : o.lead; };   // kinetic needs its waterfall in the air before the first word
    out.forEach((g, i) => {
      const first = g.words[0], last = g.words[g.words.length - 1], tok = STYLES[g.style] || STYLES.anchor;
      g.id = 'cg-' + i;
      g.in = r3(Math.max(first.start - leadOf(g), i ? out[i - 1].out + 0.02 : 0, 0));
      if (g.in > first.start) g.in = r3(first.start);
      const nxt = out[i + 1];
      const tail = tok.tail !== undefined ? tok.tail : o.tail;
      let end = last.end + tail;
      if (nxt) end = Math.min(end, nxt.words[0].start - leadOf(nxt) - 0.05);
      g.out = r3(Math.max(end, last.end + 0.02));
      if (g.out - g.in < o.minDur) g.out = r3(g.in + o.minDur);
      if (nxt && g.out > nxt.words[0].start - 0.03) g.out = r3(Math.max(last.end + 0.02, nxt.words[0].start - 0.03));
    });
    // text + line breaks (identical in node and browser under wrapMode 'estimate')
    const H = o.stageH || 1080;
    out.forEach(g => {
      if (g.finished) { g.chars = Math.max.apply(null, g.lines.map(l => l.length)); return; }   // a phrase cue brings its own text and lines
      const tok = STYLES[g.style] || STYLES.anchor;
      const px = Math.round(tok.sizeH * H), font = tok.weightBody + ' ' + px + 'px ' + tok.font;
      const txt = g.words.map(w => tok.case === 'upper' ? w.display.toUpperCase() : w.display);
      const maxW = g.fate === 'embed' ? 0.9 * (o.stageW || H * 16 / 9) : (o.maxWidthFrac || 0.8) * (o.stageW || H * 16 / 9);
      g.text = txt.join(' ');
      const mc = o.maxChars !== undefined ? o.maxChars : tok.maxChars;          // the same cap the grouper used
      g.lines = wrap(txt, font, maxW, tok.lines, o.wrapMode, mc).map(l => l.join(' '));
      g.chars = Math.max.apply(null, g.lines.map(l => l.length));
    });
    return out;
  }

  /* ------------------------------------------------------------------ active-word envelope ----
     0 before start → linear attack to 1 → sustain to end → release to `rest` → hold rest. */
  function env(t, start, end, o) {
    o = Object.assign({ attack: 0.12, release: 0.3, rest: 0.55 }, o || {});
    if (t < start) return 0;
    if (t < end) return o.attack > 0 ? Math.min((t - start) / o.attack, 1) : 1;
    if (o.release > 0 && t < end + o.release) return 1 - ((t - end) / o.release) * (1 - o.rest);
    return o.rest;
  }
  /* ------------------------------------------------------------------ karaoke word state ----
     A word has three ages. Future: waits at `future` opacity (0.55), ink, regular weight. Spoken: over `attack`
     (0.12 s) its opacity climbs to 1, its colour slides to the accent and the bold layer cross-fades in; a scale
     pulse sin(π·u) over `pulse` (0.12 s) peaks at 1 + scale (1.06) after 0.06 s and is exactly 1.0 again when the
     pulse ends. Past: over `release` (0.3 s) the accent and the bold layer fade back out and the opacity settles
     at `rest` (0.82). Pure function of t; the release starts from whatever level the attack reached, so a word
     shorter than the attack never jumps. Returns { op: word opacity, u: how lit (0..1), sc: scale }. */
  function karaoke(t, w, o) {
    o = Object.assign({ attack: 0.12, release: 0.3, rest: 0.82, future: 0.55, scale: 0.06, pulse: 0.12 }, o || {});
    const a = o.attack, r = o.release, span = Math.max(w.end - w.start, 0.001);
    const uEnd = a > 0 ? Math.min(span / a, 1) : 1;
    let op, u;
    if (t < w.start) { op = o.future; u = 0; }
    else if (t < w.end) { u = a > 0 ? Math.min((t - w.start) / a, 1) : 1; op = lerp(o.future, 1, u); }
    else { const v = r > 0 ? clamp((t - w.end) / r, 0, 1) : 1; u = uEnd * (1 - v); op = lerp(lerp(o.future, 1, uEnd), o.rest, v); }
    const pu = o.pulse > 0 ? clamp((t - w.start) / o.pulse, 0, 1) : 1;
    const sc = 1 + (o.scale || 0) * Math.sin(Math.PI * pu);
    return { op: op, u: u, sc: sc < 1.0005 ? 1 : sc };
  }
  /* waterfall delay of word i: Σ_{j<i} gap0·decay^j, capped (0, 0.06, 0.110, 0.153, 0.188, 0.218, 0.243, 0.264 … ≤ 0.3) */
  function waterfallDelay(i, o) {
    o = Object.assign({ gap0: 0.06, decay: 0.84, cap: 0.3 }, o || {});
    let acc = 0, gap = o.gap0;
    for (let j = 0; j < i; j++) { acc += gap; gap *= o.decay; }
    return Math.min(acc, o.cap);
  }
  function mix(dim, bright, u) {                   // colour lerp between two css colours (#rgb/#rrggbb/rgba())
    const P = c => { let m;
      if ((m = /^#([0-9a-f]{6})$/i.exec(c))) return [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16), 1];
      if ((m = /^#([0-9a-f]{3})$/i.exec(c))) return [17 * parseInt(m[1][0], 16), 17 * parseInt(m[1][1], 16), 17 * parseInt(m[1][2], 16), 1];
      if ((m = /^rgba?\(([^)]+)\)$/i.exec(c))) { const v = m[1].split(',').map(parseFloat); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; }
      return [255, 255, 255, 1]; };
    const a = P(dim), b = P(bright), c = a.map((x, i) => lerp(x, b[i], u));
    return 'rgba(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ',' + c[3].toFixed(3) + ')';
  }

  /* ------------------------------------------------------------------ the lane ----
     build(T, cfg) → { groups, at(t), draw(el, t, o), yield(t0, t1, words), hide(el), style, cfg }
     cfg (window.CAPTIONS / scenes/captions.json): { style, mode:'rail'|'drop'|'embed', burn, phases:{name: fate|{fate,style,ink}},
       overrides:[…], grouping:{…}, stage:[1280,720], end: film length (default T.total + 1.2), creditKeepOut: 4.0,
       luma:{phase:{mean,p95}} (optional probe result → per-phase ink choice with hysteresis) } */
  function build(T, cfg) {
    cfg = Object.assign({ style: 'anchor', mode: 'rail', burn: true, stage: [1280, 720], creditKeepOut: 4.0 }, cfg || {});
    const stage = cfg.stage, Wd = stage[0], H = stage[1], K = H / 1080;
    const END = cfg.end !== undefined ? cfg.end : T.total + 1.2;
    const groups = group(T, Object.assign({}, cfg, { grouping: Object.assign({ stageW: Wd, stageH: H }, cfg.grouping || {}) }));
    const nocap = typeof location !== 'undefined' && /[?&]nocap/.test(location.search);   // captions-off pass for the luma probe
    const yields = [];
    /* per-phase ink decision from the luma probe (hysteresis: per phase, never per group) */
    const inkFor = g => {
      const ph = (cfg.phases || {})[g.phase], forced = ph && typeof ph === 'object' && ph.ink;
      const L = cfg.luma && cfg.luma[g.phase];
      const tok = STYLES[g.style] || STYLES.anchor;
      if (forced === 'dark' || (!forced && L && L.mean > 150)) return Object.assign({}, tok, { ink: STYLES.ink.ink, dimInk: STYLES.ink.dimInk, scrim: STYLES.ink.scrim, accent: STYLES.ink.accent, variant: 'dark' });
      if (L && L.mean < 60 && tok.scrim.kind !== 'none') return Object.assign({}, tok, { scrim: { kind: 'shadow', alpha: 0.5 }, variant: 'bare' });
      if (L && tok.scrim.kind === 'shadow') return Object.assign({}, tok, { scrim: { kind: 'pill', alpha: 0.45 }, variant: 'scrim' });
      return Object.assign({}, tok, { variant: 'default' });
    };
    function at(t) {
      if (nocap || cfg.burn === false || t >= END - cfg.creditKeepOut) return { group: null, opacity: 0 };
      let g = null;
      for (const x of groups) { if (t >= x.in && t < x.out) { g = x; break; } if (x.in > t) break; }
      if (!g || g.fate === 'drop') return { group: null, opacity: 0 };
      const tok = inkFor(g), first = g.words[0], last = g.words[g.words.length - 1];
      const fi = tok.enter.waterfall ? 0 : Math.min(tok.enter.dur, Math.max(0, first.start - g.in));   // never fade during speech (a waterfall enters word by word, the box itself is simply there):
      const fo = Math.min(tok.exit.dur, Math.max(0, g.out - last.end));             // clamp fades to the air around the words
      const uIn = fi > 0 ? EO2(rmp(t, g.in, g.in + fi)) : 1, uOut = fo > 0 ? EI2(rmp(t, g.out - fo, g.out)) : 0;
      let opacity = Math.min(uIn, 1 - uOut), dim = 1, hidden = false;
      for (const y of yields) {                                                     // hero hand-off: dim 0.55 from −0.2 s to +0.9 s
        if (t >= y.t0 - 0.2 && t < y.t1 + 0.9) dim = Math.min(dim, 0.55);
        if (y.words && t >= y.t0 && t < y.t1 && (g.finished ? y.uwords.some(u => u && (g.utext || (g.utext = unorm(g.text))).indexOf(u) >= 0)
          : g.words.some(w => y.words.indexOf(norm(w.display)) >= 0 || y.words.indexOf(norm(w.w)) >= 0))) hidden = true;
      }
      if (hidden) return { group: null, opacity: 0 };
      const dy = (1 - uIn) * tok.enter.dy * K + uOut * tok.exit.dy * K;
      return { group: g, tok: tok, opacity: opacity * dim, uIn: uIn, uOut: uOut, dy: dy, fi: fi, fo: fo, activeIdx: g.words.findIndex(w => t >= w.start && t < w.end) };
    }
    /* ---- DOM: the container `el` is screen space (outside #camera); one .cap-box child, rebuilt per group ---- */
    let built = null;
    function ensure(el, s) {
      if (!el.__capBox) {
        el.style.pointerEvents = 'none';
        const b = document.createElement('div'); b.setAttribute('data-ov', 'cap'); b.style.position = 'absolute'; b.style.whiteSpace = 'nowrap';
        b.style.lineHeight = '1.3'; b.style.textAlign = 'center'; el.appendChild(b); el.__capBox = b;   // 1.3: the active-word lift (dy 4) never overlaps the line below
      }
      const b = el.__capBox;
      if (built === s.group.id + '|' + s.tok.variant) return b;
      built = s.group.id + '|' + s.tok.variant;
      const g = s.group, tok = s.tok, px = Math.round(tok.sizeH * H);
      const embed = g.fate === 'embed';
      b.style.font = tok.weightBody + ' ' + px + 'px/1.2 ' + tok.font; b.style.letterSpacing = tok.tracking; b.style.color = tok.ink;
      if (g.finished) {                                                             // a phrase cue may name its own family and size (cfg.unspaced.font / scale)
        const U = (cfg.unspaced && typeof cfg.unspaced === 'object') ? cfg.unspaced : {};
        b.style.font = tok.weightBody + ' ' + Math.round(px * (U.scale || 1)) + 'px/1.2 ' + (U.font ? U.font + ',' : '') + tok.font; b.style.lineBreak = 'strict'; b.__fin = true;
      } else if (b.__fin) { b.style.lineBreak = ''; b.__fin = false; }
      b.style.textTransform = tok.case === 'upper' ? 'uppercase' : 'none';
      b.style.maxWidth = Math.round((embed ? 0.9 : 0.8) * Wd) + 'px'; b.style.width = 'max-content'; b.style.whiteSpace = 'normal'; b.style.overflow = 'visible';   // max-content: an absolutely positioned box at left:50% would otherwise shrink to the right half
      // position: bottom lane (centre / left 10 %) or dead centre for embed
      b.style.left = ''; b.style.right = ''; b.style.top = ''; b.style.bottom = '';
      if (embed) { b.style.left = '50%'; b.style.top = '50%'; b.style.textAlign = 'center'; }
      else if (tok.align === 'left') { b.style.left = Math.round(0.10 * Wd) + 'px'; b.style.bottom = Math.round(tok.bottomPx * K) + 'px'; b.style.textAlign = 'left'; }
      else { b.style.left = '50%'; b.style.bottom = Math.round(tok.bottomPx * K) + 'px'; b.style.textAlign = 'center'; }
      // glyph-local legibility: shadow | pill | gradient | none (never a frame-wide bar)
      const sc = tok.scrim; b.style.textShadow = 'none'; b.style.background = 'none'; b.style.padding = '0'; b.style.borderRadius = '0';
      b.style.borderRight = '';   // the typewriter caret is a border on this box: a group rebuilt after a cold seek has none, a stepped run inherited 2 px (box wider, centred text 1 px off) — reset on every rebuild
      if (sc.kind === 'shadow') b.style.textShadow = '0 ' + (3 * K).toFixed(1) + 'px ' + (14 * K).toFixed(1) + 'px rgba(0,0,0,' + sc.alpha + ')';
      if (sc.kind === 'pill') { b.style.background = sc.light ? 'rgba(255,255,255,' + sc.alpha + ')' : sc.dark ? 'rgba(22,24,29,' + sc.alpha + ')' : 'rgba(0,0,0,' + sc.alpha + ')';
        b.style.padding = '0.4em 0.7em'; b.style.borderRadius = '0.3em'; }
      if (sc.kind === 'gradient') { b.style.background = 'linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,' + sc.alpha + ') 55%, rgba(0,0,0,' + sc.alpha + ') 100%)';
        b.style.padding = '0.5em 1.2em 0.45em'; b.style.borderRadius = '0.2em'; }
      // per-word spans (inline-block so transform works without reflow; weight is set once, never animated)
      // karaoke: two layers per word — the bold layer is IN FLOW at opacity 0 (it reserves the bold width, so the
      // word never reflows when it lights), the regular layer sits absolutely centred on top; draw() cross-fades them.
      b.setAttribute('data-cap-style', g.style);
      if (g.finished) {                                                             // a phrase cue: one span a line, nothing lights up word by word
        b.innerHTML = g.lines.map(line => '<span class="cap-line" style="display:block;white-space:nowrap"><span class="cap-w" style="display:inline-block;line-height:1">' + esc(line) + '</span></span>').join('');
        return b;
      }
      let k = 0;
      b.innerHTML = g.lines.map((line, li) => {
        const n = line.split(' ').length, ws = g.words.slice(k, k + n); k += n;
        return '<span class="cap-line" style="display:block;' + (tok.weightLine2 && li === 1 ? 'font-weight:' + tok.weightLine2 : '') + '">' +
          ws.map(w => {
            const txt = esc(tok.case === 'upper' ? w.display.toUpperCase() : w.display);
            if (tok.karaoke) {
              return '<span class="cap-w" data-i="' + w.i + '" style="display:inline-block;position:relative;line-height:1;transform-origin:50% 70%;' +
                (w.em ? 'color:' + esc(w.color || tok.accent) + ';' : '') + '">' +
                '<span class="cap-kb" style="display:inline-block;font-weight:' + (w.weight || tok.weightEm) + ';opacity:0">' + txt + '</span>' +
                '<span class="cap-kr" style="position:absolute;left:0;right:0;top:0;text-align:center;font-weight:' + tok.weightBody + '">' + txt + '</span></span>';
            }
            return '<span class="cap-w" data-i="' + w.i + '" style="display:inline-block;line-height:1;transform-origin:50% 70%;' +
              (w.em ? 'font-weight:' + (w.weight || tok.weightEm) + ';color:' + esc(w.color || tok.accent) + ';' : '') + '">' + txt + '</span>';
          }).join(' ') + '</span>';
      }).join('');
      return b;
    }
    function draw(el, t, o) {
      const s = at(t);
      if (!s.group) { if (el.__capBox) { el.__capBox.style.opacity = '0'; el.__capBox.style.visibility = 'hidden'; } return s; }
      const b = ensure(el, s), g = s.group, tok = s.tok;
      let lift = (o && o.lift) || 0;
      if (o && o.avoid && g.fate !== 'embed') {                                       // lane bottom = overlay top − 24 px when they would collide
        const L = lane.laneRect(g), lb = L[1] + L[3];
        for (const r of o.avoid) {
          if (!r) continue;
          const hx = L[0] < r[0] + r[2] && r[0] < L[0] + L[2], vy = L[1] - lift < r[1] + r[3] && r[1] < lb - lift;
          if (hx && vy) lift = Math.max(lift, lb - r[1] + 24 * K);
        }
      }
      s.lift = lift;
      b.style.visibility = 'visible'; b.style.opacity = s.opacity.toFixed(3);
      const tx = g.fate === 'embed' || tok.align !== 'left' ? '-50%' : '0', ty = g.fate === 'embed' ? '-50%' : '0';
      b.style.transform = 'translate(' + tx + ',' + ty + ') translateY(' + (s.dy - lift).toFixed(2) + 'px)';
      if (g.fate !== 'embed' && lift) b.style.bottom = Math.round(tok.bottomPx * K) + 'px';
      // entrance treatments (clip-path / wipe / swipe / typewriter) — transform, opacity, clip-path only
      if (tok.enter.wipe === 'x') b.style.clipPath = 'inset(0 ' + ((1 - EXPO(s.uIn)) * 100).toFixed(2) + '% 0 0)';
      else if (tok.enter.swipe) b.style.clipPath = 'inset(0 ' + ((1 - EO3(rmp(t, g.in, g.in + tok.enter.dur))) * 100).toFixed(2) + '% 0 0)';
      else b.style.clipPath = 'none';
      if (g.finished) return s;                                                       // a phrase cue is whole: no per-word state to draw
      const spans = b.querySelectorAll('.cap-w');
      if (tok.enter.cps) {                                                            // typewriter: 1/cps s per char, cursor blink 600 ms after the last char
        const full = g.text, n = Math.floor(clamp((t - g.in) / (full.length / tok.enter.cps), 0, 1) * full.length);
        let shown = 0;
        spans.forEach(sp => { const w = sp.textContent.length; const vis = clamp(n - shown, 0, w); shown += w + 1;
          sp.style.clipPath = vis >= w ? 'none' : 'inset(0 ' + (100 - 100 * vis / w).toFixed(1) + '% 0 0)'; sp.style.opacity = vis > 0 ? '1' : '0'; });
        const done = g.in + full.length / tok.enter.cps, blink = t > done && t < done + 0.6 * 2 && Math.floor((t - done) / 0.3) % 2 === 0;
        b.style.borderRight = (t <= done || blink) ? '2px solid ' + tok.ink : '2px solid transparent';
        return s;
      }
      spans.forEach((sp, j) => {
        const w = g.words[j]; if (!w) return;
        if (tok.enter.wipe === 'word') {                                            // clean per-word clip wipe over 0.25 s
          const u = EO3(rmp(t, w.start - 0.05, w.start - 0.05 + tok.enter.dur));
          sp.style.clipPath = 'inset(0 ' + ((1 - u) * 100).toFixed(2) + '% 0 0)'; sp.style.opacity = u > 0 ? '1' : '0'; return;
        }
        if (tok.enter.waterfall) {                                                   // kinetic: word j arrives at in + Σ gap, rises dy and fades up over enter.dur
          const d = waterfallDelay(j, tok.enter.waterfall), u = EO3(rmp(t, g.in + d, g.in + d + tok.enter.dur));
          sp.style.opacity = u.toFixed(3);
          sp.style.transform = u < 0.9995 ? 'translateY(' + ((1 - u) * tok.enter.dy * K).toFixed(2) + 'px)' : 'none'; return;
        }
        if (tok.karaoke) {                                                           // the spoken word lights up: opacity, accent, bold cross-fade, pulse
          const ks = karaoke(t, w, tok.env), kb = sp.firstElementChild, kr = sp.lastElementChild;
          sp.style.opacity = ks.op.toFixed(3);
          if (!w.em) sp.style.color = mix(tok.ink, tok.accent, ks.u);
          if (kb) kb.style.opacity = ks.u.toFixed(3);
          if (kr) kr.style.opacity = (1 - ks.u).toFixed(3);
          sp.style.transform = ks.sc > 1 ? 'scale(' + Math.min(ks.sc, 1.10).toFixed(4) + ')' : 'none'; return;
        }
        if (!tok.perWord) { sp.style.transform = 'none'; return; }
        const e = env(t, w.start, w.end, tok.env);
        if (!w.em) sp.style.color = mix(tok.dimInk, tok.ink, e);
        const sc = (w.scale ? w.scale - 1 : tok.env.scale || 0) * e;
        sp.style.transform = sc > 0.0005 ? 'scale(' + (1 + Math.min(sc, 0.10)).toFixed(4) + ')' : 'none';
      });
      return s;
    }
    const lane = { groups: groups, at: at, draw: draw, cfg: cfg, style: cfg.style, END: END,
      yield: (t0, t1, words) => { if (!yields.some(y => y.t0 === t0 && y.t1 === t1)) yields.push({ t0: t0, t1: t1, words: words ? words.map(norm) : null, uwords: words ? words.map(unorm) : null }); },   // idempotent: heroes call it every frame
      hide: el => { if (el.__capBox) { el.__capBox.style.opacity = '0'; el.__capBox.style.visibility = 'hidden'; } built = null; },
      laneRect: g => {                                                                // nominal lane box for QA (stage px)
        const tok = STYLES[g.style] || STYLES.anchor, px = tok.sizeH * H, h = g.lines.length * px * 1.2 + (tok.scrim.kind === 'pill' ? 0.8 * px : 0);
        if (g.fate === 'embed') return [Wd * 0.05, H / 2 - h / 2, Wd * 0.9, h];
        const w = Math.min(0.8 * Wd, Math.max.apply(null, g.lines.map(l => g.finished ? cells(l) * 0.5 * px : estimate(l, tok.weightBody + ' ' + px + 'px ' + tok.font))) + (tok.scrim.kind === 'pill' ? 1.4 * px : 0));
        const x = tok.align === 'left' ? 0.10 * Wd : Wd / 2 - w / 2;
        return [x, H - tok.bottomPx * K - h, w, h]; } };
    root.CAP = root.CAP || CAP; CAP.lane = lane;
    return lane;
  }

  const CAP = { STYLES, FORBIDDEN, GROUP_DEFAULTS, group, build, env, karaoke, waterfallDelay, wrap, fitText, measure, estimate, mix, norm, EO2, EO3, EI2, EXPO, _wordsOf: wordsOf,
                PHRASE_DEFAULTS, unspaced, cells, unorm };
  if (typeof module !== 'undefined' && module.exports) module.exports = CAP;
  if (typeof window !== 'undefined') root.CAP = CAP;

  /* ------------------------------------------------------------------ node CLI: export the groups ----
       node lib/captions.js <timing_data.js> [captions.json] [--out out/caption_groups.json] [--js scenes/captions_data.js]
     Writes the groups (SRT/VTT twin for tools/captions_srt.py, QA input for gates/overlay_gate.py) and the
     browser twin of the config (window.CAPTIONS) so the scene and the sidecar read one source of truth. */
  if (IS_NODE && require.main === module) {
    const fs = require('fs'), path = require('path');
    const argv = process.argv.slice(2), flag = (n, d) => { const i = argv.indexOf('--' + n); return i >= 0 ? argv[i + 1] : d; };
    const pos = argv.filter((a, i) => !a.startsWith('--') && !(i > 0 && argv[i - 1].startsWith('--')));
    if (argv.indexOf('--selftest') >= 0) process.exit(selftest());
    if (!pos[0]) { console.error('usage: node captions.js <timing_data.js> [captions.json] [--out out/caption_groups.json] [--js scenes/captions_data.js] [--luma out/caption_luma.json]'); process.exit(2); }
    const TL = require(path.resolve(__dirname, 'timeline.js'));
    const T = TL.load(pos[0]);
    const cfg = pos[1] && fs.existsSync(pos[1]) ? JSON.parse(fs.readFileSync(pos[1], 'utf8')) : {};
    const wordEnds = cfg.grouping ? cfg.grouping.wordEnds : undefined;                // v5.3: 'rule' (the default) | 'engine'
    if (wordEnds !== undefined && wordEnds !== 'rule' && wordEnds !== 'engine') console.error('captions: grouping.wordEnds ' + JSON.stringify(wordEnds) + ' is not "rule" or "engine": the window rule is used');
    const lumaPath = flag('luma', null);                                              // out/caption_luma.json from gates/overlay_gate.py --probe
    if (lumaPath && fs.existsSync(lumaPath)) cfg.luma = Object.assign({}, cfg.luma || {}, JSON.parse(fs.readFileSync(lumaPath, 'utf8')));
    const stage = cfg.stage || [1280, 720];
    const groups = group(T, Object.assign({}, cfg, { grouping: Object.assign({ stageW: stage[0], stageH: stage[1] }, cfg.grouping || {}) }));
    const end = cfg.end !== undefined ? cfg.end : T.total + 1.2;
    const out = { luma: cfg.luma || undefined, style: cfg.style || 'anchor', mode: cfg.mode || 'rail', burn: cfg.burn !== false, total: T.total, end: end, creditKeepOut: cfg.creditKeepOut || 4.0,
      stage: stage, groups: groups.map(g => Object.assign({ id: g.id, phase: g.phase, fate: g.fate, style: g.style, in: g.in, out: g.out, text: g.text, lines: g.lines,
        words: g.words.map(w => ({ w: w.w, display: w.display, start: w.start, end: w.end, em: w.em, i: w.i })) }, g.finished ? { finished: true } : {})) };   // finished: a phrase cue (v5.3)
    const dest = flag('out', 'out/caption_groups.json'), js = flag('js', null);
    fs.mkdirSync(path.dirname(path.resolve(dest)), { recursive: true });
    fs.writeFileSync(dest, JSON.stringify(out, null, 1));
    if (js) { fs.mkdirSync(path.dirname(path.resolve(js)), { recursive: true }); fs.writeFileSync(js, 'window.CAPTIONS=' + JSON.stringify(cfg) + ';\n'); }
    const shown = out.groups.filter(g => g.fate !== 'drop'), phrases = out.groups.filter(g => g.finished).length;
    console.log('captions: ' + out.groups.length + ' groups (' + shown.length + ' shown, ' + out.groups.filter(g => g.fate === 'embed').length + ' embed) over ' +
      T.total.toFixed(2) + ' s -> ' + dest + (js ? ' + ' + js : '') + (phrases ? ' · ' + phrases + ' phrase cues (a script written without spaces)' : ''));
    /* ---------------------------------------------------------------- selftest:  node lib/captions.js --selftest ----
       1  a film in a script written with spaces gets the groups, the lane states, the markup and the files it got from
          5.2.6: three hashes recorded from the 5.2.6 file on the fixtures below (words with and without durations,
          with and without punctuation, seven configs; a Japanese word inside an English line stays on the word path).
          5.2.6 read a word's duration whenever the timing had one; v5.3 reads it only with "wordEnds": "engine", so the
          cases with durations ask for it. Without the key they give the timing of the same words without durations.
       2  phrase cues on fictional lines (Acme Utilities): budget, breaks, timing, text, list form, no tokens
       3  the lane draws a phrase cue whole, on a DOM just large enough to record what is written */
    function latinFixtures() {
      let seed = 20260107;
      const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
      const LINES = [
        ['hook', 'Every Monday, the depot lead at Acme Freight asks the same question. And every Monday, it takes a day to answer.'],
        ['title', 'Monday, answered. Acme is fictional, and so is its data.'],
        ['nb', "My notebook loads the orders, filters the late deliveries, and counts them by region. Three regions are over target; that's twenty-three more than last week."],
        ['ask', 'Which depots missed their on-time target last week?'],
        ['answer', 'Nine of forty-six depots missed it, and the café in Zürich — a naïve outlier — is one of them.'],
        ['mix', 'The planner calls it 改善 and moves on.'],
        ['close', 'One notebook. One question. One answer the depot can check.'],
        ['empty', '']
      ];
      const variants = [];
      for (const withD of [false, true]) for (const punct of [true, false]) {
        const PH = { total: 0, phases: [] }, WD = {}; let clock = 0.3;
        for (const [name, line] of LINES) {
          const toks = line ? line.split(' ') : [], ws = []; let t = 0.09;
          for (const w of toks) {
            const dur = +(0.12 + 0.03 * w.length + 0.1 * rnd()).toFixed(3);
            const rec = { t: +t.toFixed(3), w: punct ? w : w.replace(/[.,;?!—]/g, '') };
            if (rec.w) { if (withD) rec.d = dur; ws.push(rec); }
            t += dur + (/[.?!]$/.test(w) ? 0.55 + 0.2 * rnd() : /[,;]$/.test(w) ? 0.28 + 0.1 * rnd() : 0.04 + 0.05 * rnd());
          }
          WD[name] = ws;
          PH.phases.push({ name: name, start: +clock.toFixed(3), dur: +(t + 0.3).toFixed(3) });
          clock += t + 0.3 + 0.45;
        }
        PH.total = +clock.toFixed(3);
        variants.push({ PH: PH, WD: WD, withD: withD });
      }
      const CFGS = [
        {},
        { style: 'broadcast', grouping: { density: true } },
        { style: 'karaoke', phases: { title: 'drop', ask: 'drop', answer: { fate: 'rail', style: 'karaoke' }, close: { fate: 'embed', style: 'keynote' } },
          overrides: [{ phase: 'answer', word: 'depots', n: 1, em: true }, { phase: 'nb', word: 'region.', display: 'region.' }, { phase: 'nb', word: 'twenty-three', display: '23' },
            { phase: 'hook', word: 'Monday,', n: 2, drop: true }, { phase: 'answer', word: 'café', color: '#fff', weight: 800, scale: 1.08 }, { phase: 'mix', word: '改善', display: 'kaizen' }] },
        { style: 'kinetic', mode: 'rail', stage: [1920, 1080], grouping: { gap: 0.3, maxDur: 2.0, tail: 0.5, maxWords: 5, maxChars: 30, minWords: 1, lead: 0.1 } },
        { style: 'typewriter', phases: { nb: { fate: 'rail', style: 'documentary' }, hook: { fate: 'rail', style: 'conference' }, answer: { fate: 'rail', style: 'clipwipe' } }, end: 60, creditKeepOut: 3 },
        { style: 'ink', mode: 'embed', luma: { nb: { mean: 200, p95: 240 }, hook: { mean: 30, p95: 60 }, ask: { mean: 100, p95: 140 } }, phases: { ask: { fate: 'rail', ink: 'dark' } } },
        { style: 'nosuchstyle', mode: 'drop', grouping: { commaGap: 0.1, minDur: 0.8, maxWidthFrac: 0.5 } }
      ];
      /* 5.2.6 ended a word by the engine's length d whenever the timing carried one. v5.3 does so only when the config asks
         ("wordEnds": "engine"), so the cases whose words carry d ask for it: the records below are then still the 5.2.6 ones. */
      const ask = (cfg, v) => (v.withD ? Object.assign({}, cfg, { grouping: Object.assign({}, cfg.grouping || {}, { wordEnds: 'engine' }) }) : cfg);
      return { variants: variants, CFGS: CFGS, ask: ask };
    }
    function latinDigest(CAP, fx) {
      const out = [];
      for (const v of fx.variants) for (const plain of fx.CFGS) {
        const cfg = fx.ask(plain, v);
        const P = {}; v.PH.phases.forEach(p => { P[p.name] = p.start; P[p.name + '_end'] = p.start + p.dur; });
        const T = { PHASES: v.PH, WORDS: v.WD, P: P, total: v.PH.total };
        const stage = cfg.stage || [1280, 720];
        const groups = CAP.group(T, Object.assign({}, cfg, { grouping: Object.assign({ stageW: stage[0], stageH: stage[1] }, cfg.grouping || {}) }));
        const doc = groups.map(g => ({ id: g.id, phase: g.phase, fate: g.fate, style: g.style, in: g.in, out: g.out, text: g.text, lines: g.lines,
          words: g.words.map(w => ({ w: w.w, display: w.display, start: w.start, end: w.end, em: w.em, i: w.i })) }));
        const lane = CAP.build(T, JSON.parse(JSON.stringify(cfg)));
        const sample = () => { const s = []; for (let t = 0; t < v.PH.total + 2; t += 0.37) { const a = lane.at(t);
          s.push([a.group ? a.group.id : null, a.opacity.toFixed(3), a.group ? a.dy.toFixed(2) : '', a.group ? a.activeIdx : '', a.tok ? a.tok.variant : '']); } return s; };
        const s1 = sample();
        lane.yield(P.answer, P.answer + 3, ['depots', 'Zürich']); lane.yield(P.nb + 1, P.nb + 2, null);
        out.push({ groups: doc, keys: groups.map(g => Object.keys(g).join(',')), at: s1, yielded: sample(), rects: lane.groups.map(g => lane.laneRect(g).map(x => +x.toFixed(2))), end: lane.END });
      }
      out.push([CAP.wrap(['One', 'answer', 'the', 'whole', 'team', 'can', 'trust'], '600 32px ' + "'Segoe UI'", 300, 2, 'estimate', 20), CAP.fitText('ACME FREIGHT', { maxWidth: 400 }),
        CAP.karaoke(1.05, { start: 1, end: 1.3 }), CAP.env(1.4, 1, 1.3), CAP.waterfallDelay(5), CAP.mix('#fff', 'rgba(0,0,0,.5)', 0.25), CAP.norm('Zürich—café'), Object.keys(CAP.STYLES).join(',')]);
      return JSON.stringify(out);
    }
    /* a DOM just large enough for the lane: every style write, the markup and the per-word styles are kept */
    function fakeDom() {
      const strip = h => h.replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"');
      const mk = () => {
        const el = { style: {}, attrs: {}, children: [], _html: '', _spans: null,
          appendChild(c) { this.children.push(c); }, setAttribute(k, v) { this.attrs[k] = v; },
          querySelectorAll() {
            if (!this._spans) {
              this._spans = this._html.split('<span class="cap-w"').slice(1).map(seg => {
                const body = seg.slice(seg.indexOf('>') + 1), kar = body.indexOf('class="cap-kb"') >= 0;
                const sp = { style: {}, textContent: strip(body) };
                if (kar) { sp.firstElementChild = { style: {} }; sp.lastElementChild = { style: {} }; }
                return sp;
              });
              this._spans.forEach = Array.prototype.forEach.bind(this._spans);
            }
            return this._spans;
          } };
        Object.defineProperty(el, 'innerHTML', { get() { return this._html; }, set(v) { this._html = v; this._spans = null; } });
        return el;
      };
      return { createElement: mk, host: mk };
    }
    function domDigest(CAP, fx) {
      const out = [], D = fakeDom(), had = global.document;
      global.document = { createElement: D.createElement };
      try {
        fx.variants.forEach((v, vi) => fx.CFGS.forEach((plain, ci) => {
          if ((vi * 7 + ci) % 2) return;
          const cfg = fx.ask(plain, v);
          const P = {}; v.PH.phases.forEach(p => { P[p.name] = p.start; P[p.name + '_end'] = p.start + p.dur; });
          const T = { PHASES: v.PH, WORDS: v.WD, P: P, total: v.PH.total };
          const lane = CAP.build(T, JSON.parse(JSON.stringify(cfg))), host = D.host(), frames = [];
          for (let t = 0; t < v.PH.total + 1; t += 0.29) {
            const s = lane.draw(host, t, ci % 3 === 0 ? { lift: 12, avoid: [[300, 500, 400, 120], null] } : undefined), b = host.__capBox;
            frames.push(b ? [s.group ? s.group.id : null, JSON.stringify(b.style), b._html.length, b.attrs['data-cap-style'] || '', s.lift || 0,
              (b._spans || []).map(sp => JSON.stringify(sp.style) + (sp.firstElementChild ? JSON.stringify(sp.firstElementChild.style) + JSON.stringify(sp.lastElementChild.style) : '')).join('|')] : null);
            if (b && Math.round(t / 0.29) % 9 === 0) frames.push(b._html);
          }
          lane.hide(host);
          out.push(frames);
        }));
      } finally { if (had === undefined) delete global.document; else global.document = had; }
      return JSON.stringify(out);
    }
    /* fictional Japanese, Thai and Chinese lines as a voice would mark them: [token, pause after it (s)]; a kana or a Han
       character lasts 0.085 s, a Latin letter 0.04 s */
    function phraseFixture(withD) {
      const LINES = {
        open: [['今朝', 0], ['六時', 0.3], ['アクメ', 0], ['電力', 0], ['に', 0], ['は', 0], ['一つ', 0], ['の', 0], ['問い', 0], ['が', 0], ['あり', 0], ['まし', 0], ['た', 0]],
        risk: [['先週', 0.3], ['四十二台', 0], ['の', 0], ['変圧器', 0], ['が', 0], ['定格', 0], ['を', 0], ['超え', 0], ['て', 0], ['運転', 0], ['し', 0.32], ['そのうち', 0], ['九台', 0], ['は', 0],
          ['病院', 0], ['に', 0], ['電力', 0], ['を', 0], ['送っ', 0], ['て', 0], ['い', 0], ['ます', 0]],
        plan: [['計画', 0], ['担当者', 0], ['が', 0], ['リスト', 0], ['を', 0], ['承認', 0], ['し', 0.3], ['作業班', 0], ['は', 0], ['故障', 0], ['する', 0], ['前', 0], ['に', 0], ['交換', 0], ['し', 0], ['ます', 0.7],
          ['Acme', 0], ['Data', 0], ['Cloud', 0], ['が', 0], ['記録', 0], ['を', 0], ['残し', 0], ['ます', 0]],
        list: [['データウェア', 0], ['ハウス', 0.28], ['アラート', 0.28], ['そして', 0.25], ['チェック', 0], ['リスト', 0]],
        ask: [['Which', 0], ['transformers', 0], ['ran', 0], ['above', 0], ['their', 0], ['rating', 0], ['last', 0], ['week?', 0]],
        thai: [['หม้อแปลง', 0], ['สี่สิบสอง', 0], ['ตัว', 0.3], ['ทำงาน', 0], ['เกิน', 0], ['พิกัด', 0.6], ['เก้า', 0], ['ตัว', 0], ['จ่ายไฟ', 0], ['ให้', 0], ['โรงพยาบาล', 0]],
        zh: [['上周', 0.3], ['四十二台', 0], ['变压器', 0], ['超过', 0], ['了', 0], ['额定', 0], ['负荷', 0.3], ['其中', 0], ['九台', 0], ['为', 0], ['医院', 0], ['供电', 0]]
      };
      const PH = { total: 0, phases: [] }, WD = {}; let clock = 0.4;
      for (const name of Object.keys(LINES)) {
        let t = 0.1; const ws = [];
        for (const [w, pause] of LINES[name]) {
          let d = 0; for (const ch of w) d += /[A-Za-z0-9?]/.test(ch) ? 0.04 : 0.085;
          d = +d.toFixed(3);
          const rec = { t: +t.toFixed(3), w: w }; if (withD) rec.d = d; ws.push(rec);
          t += d + pause + (name === 'ask' ? 0.06 : 0);
        }
        WD[name] = ws; PH.phases.push({ name: name, start: +clock.toFixed(3), dur: +(t + 0.3).toFixed(3) }); clock += t + 0.3 + 0.5;
      }
      PH.total = +clock.toFixed(3);
      const P = {}; PH.phases.forEach(p => { P[p.name] = p.start; P[p.name + '_end'] = p.start + p.dur; });
      return { PHASES: PH, WORDS: WD, P: P, total: PH.total };
    }
    function selftest() {
      const os = require('os'), cp = require('child_process'), crypto = require('crypto');
      const sha = s => crypto.createHash('sha256').update(s).digest('hex');
      let ok = true, count = 0;
      const t = (cond, msg) => { count++; if (!cond) ok = false; console.log('  ' + (cond ? 'PASS' : 'FAIL') + '  ' + msg); };
      const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

      /* 1. scripts written with spaces: what 5.2.6 wrote */
      const GOLD = { api: '29ce456fac32110cb80bf0b71e1ab42207acc15d33fc8224b8aec32ec88b7eb6', dom: '44c6dbe8f3998bed9b2e1aa63334b37bceda5e537695fb70a89e5be785601de4',
        cli: 'c6e630ee969f98a2e61723de63524bd07a993a521559eaf7c52a817a89b7aef2' };
      const fx = latinFixtures(), api = latinDigest(CAP, fx);
      t(sha(api) === GOLD.api, 'groups, lane states and lane boxes of ' + fx.variants.length * fx.CFGS.length + ' Latin-script cases equal the 5.2.6 record (' + api.length + ' bytes, sha256 ' + sha(api).slice(0, 12) + ')');
      t(!JSON.parse(api).slice(0, -1).some(c => c.keys.some(k => /finished/.test(k))), 'no group of a Latin-script film is a phrase cue (the Japanese word inside an English line stays a word)');
      const dom = domDigest(CAP, fx);
      t(sha(dom) === GOLD.dom, 'every style and every markup string the lane writes for those films equals the 5.2.6 record (sha256 ' + sha(dom).slice(0, 12) + ')');

      /* where a word ends (v5.3): the engine's own length d only when the config asks for it */
      const stageOf = cfg => { const s = cfg.stage || [1280, 720]; return Object.assign({}, cfg, { grouping: Object.assign({ stageW: s[0], stageH: s[1] }, cfg.grouping || {}) }); };
      const timeOf = (PH, WD) => { const P = {}; PH.phases.forEach(p => { P[p.name] = p.start; P[p.name + '_end'] = p.start + p.dur; }); return { PHASES: PH, WORDS: WD, P: P, total: PH.total }; };
      const noD = WD => { const o = {}; Object.keys(WD).forEach(k => { o[k] = WD[k].map(x => ({ t: x.t, w: x.w })); }); return o; };
      const dv = fx.variants.filter(v => v.withD), endsOf = G => [].concat.apply([], G.map(g => g.words.map(w => w.end)));
      t(dv.length === 2 && dv.every(v => fx.CFGS.every(cfg => same(group(timeOf(v.PH, v.WD), stageOf(cfg)), group(timeOf(v.PH, noD(v.WD)), stageOf(cfg))))),
        'words that carry the engine\'s length d, with no "wordEnds" key: the groups, windows and word ends of the same words without d (' + dv.length * fx.CFGS.length + ' cases)');
      const ruleG = group(timeOf(dv[0].PH, dv[0].WD), stageOf({})), engG = group(timeOf(dv[0].PH, dv[0].WD), stageOf(fx.ask({}, dv[0])));
      t(engG.every(g => g.words.every(w => w.end === r3(dv[0].PH.phases.filter(p => p.name === g.phase)[0].start + dv[0].WD[g.phase][w.i].t + dv[0].WD[g.phase][w.i].d))) && !same(endsOf(ruleG), endsOf(engG))
        && same(group(timeOf(dv[0].PH, dv[0].WD), stageOf({ grouping: { wordEnds: 'rule' } })), ruleG) && same(group(timeOf(dv[0].PH, noD(dv[0].WD)), stageOf({ grouping: { wordEnds: 'engine' } })), ruleG),
        '"wordEnds": "engine" ends each word by its d (' + endsOf(engG).filter((e, i) => e !== endsOf(ruleG)[i]).length + ' of ' + endsOf(engG).length + ' word ends differ from the window rule); "rule" is the default; words without d keep the rule under "engine"');
      const tight = timeOf({ total: 4, phases: [{ name: 'a', start: 1, dur: 1.2 }, { name: 'b', start: 2.2, dur: 1 }] },
        { a: [{ t: 0.1, d: 0.5, w: 'One' }, { t: 0.4, d: 0.2, w: 'answer.' }, { t: 0.9, d: 0.45, w: 'Checked.' }], b: [{ t: 0.1, d: 0.3, w: 'Next' }, { t: 0.5, d: 0.3, w: 'line.' }] });
      const tightG = group(tight, stageOf({ grouping: { wordEnds: 'engine' } }));
      t(same(endsOf(tightG), [1.37, 1.6, 2.27, 2.6, 3]) && tightG.length === 2 && tightG[1].in >= tightG[0].out,
        '"wordEnds": "engine": a word whose d runs into the next word ends 0.03 s before it, also when that word opens the next phase, and the two groups are not up together (word ends ' + endsOf(tightG).join(', ') + ')');

      const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'captions_self_'));
      try {
        const parts = []; let asked = 0, keyed = 0;
        fx.variants.forEach((v, vi) => fx.CFGS.forEach((cfg, ci) => {
          if ((vi + ci) % 3) return;
          fs.writeFileSync(path.join(dir, 'timing_data.js'), 'module.exports=' + JSON.stringify({ PHASES: v.PH, WORDS: v.WD }) + ';\n');
          fs.writeFileSync(path.join(dir, 'captions.json'), JSON.stringify(fx.ask(cfg, v)));
          fs.writeFileSync(path.join(dir, 'luma.json'), JSON.stringify({ close: { mean: 180, p95: 220 } }));
          const r = cp.spawnSync(process.execPath, [__filename, 'timing_data.js', 'captions.json', '--out', 'out/caption_groups.json', '--js', 'scenes/captions_data.js'].concat(ci % 2 ? ['--luma', 'luma.json'] : []), { cwd: dir, encoding: 'utf8' });
          let twin = fs.readFileSync(path.join(dir, 'scenes/captions_data.js'), 'utf8');
          if (v.withD) {                                       // the config twin carries the key this run was given; the 5.2.6 record holds the config without it
            asked++;
            const m = /^window\.CAPTIONS=([\s\S]*);\n$/.exec(twin), got = m ? JSON.parse(m[1]) : null;
            if (got && got.grouping && got.grouping.wordEnds === 'engine') {
              keyed++; delete got.grouping.wordEnds; if (!cfg.grouping) delete got.grouping;
              twin = 'window.CAPTIONS=' + JSON.stringify(got) + ';\n';
            }
          }
          parts.push(r.status + '|' + r.stdout + '|' + r.stderr + '|' + fs.readFileSync(path.join(dir, 'out/caption_groups.json'), 'utf8') + '|' + twin);
        }));
        const u = cp.spawnSync(process.execPath, [__filename], { cwd: dir, encoding: 'utf8' });
        parts.push('usage ' + u.status + '|' + u.stderr);
        t(sha(parts.join('\n')) === GOLD.cli, 'the command line writes the same caption_groups.json, captions_data.js and messages as 5.2.6, byte for byte (' + (parts.length - 1) + ' runs and the usage error; the '
          + asked + ' runs on words with d ask for it, and their config twin is compared without that one key)');
        t(asked > 0 && keyed === asked, 'the config twin scenes/captions_data.js of those ' + asked + ' runs carries "wordEnds": "engine", so the scene\'s lane reads the word ends the export wrote');
        const cli = (WD, cfg, out) => {                        // one run of the command line on the first timing that carries d, or on its words without d
          fs.writeFileSync(path.join(dir, 'timing_data.js'), 'module.exports=' + JSON.stringify({ PHASES: dv[0].PH, WORDS: WD }) + ';\n');
          fs.writeFileSync(path.join(dir, 'captions.json'), JSON.stringify(cfg));
          const run = cp.spawnSync(process.execPath, [__filename, 'timing_data.js', 'captions.json', '--out', out], { cwd: dir, encoding: 'utf8' });
          return { status: run.status, stderr: run.stderr, text: run.status === 0 ? fs.readFileSync(path.join(dir, out), 'utf8') : '' };
        };
        const fileD = cli(dv[0].WD, {}, 'out/d_groups.json'), fileBare = cli(noD(dv[0].WD), {}, 'out/bare_groups.json'), fileEng = cli(dv[0].WD, { grouping: { wordEnds: 'engine' } }, 'out/eng_groups.json');
        t(fileD.text !== '' && fileD.text === fileBare.text && fileD.stderr === '' && fileEng.text !== '' && fileEng.text !== fileD.text && fileEng.stderr === '' && same(endsOf(JSON.parse(fileD.text).groups), endsOf(ruleG)),
          'the command line: a timing file whose words carry d, with no "wordEnds" key, gives the caption_groups.json of the same file without d, byte for byte; with "engine" it gives another');
        const typo = cli(dv[0].WD, { grouping: { wordEnds: 'Engine' } }, 'out/typo_groups.json');
        t(typo.status === 0 && /wordEnds "Engine" is not "rule" or "engine"/.test(typo.stderr) && typo.text === fileD.text,
          'a "wordEnds" value that is neither "rule" nor "engine" is said on stderr and the window rule is used');

        /* 2. phrase cues. The fixture tokens carry d and the rows below were written on those lengths, so cfg0 asks for them
              ("wordEnds": "engine"); cfgR is the same config without the key, where a token lasts its share by character count */
        const cfgR = { grouping: { stageW: 1280, stageH: 720 } }, cfg0 = { grouping: { stageW: 1280, stageH: 720, wordEnds: 'engine' } };
        const lines = (G, ph) => G.filter(g => g.phase === ph).map(g => g.lines);
        const check = (T, G, cellsMax, linesMax) => {
          const bad = [], by = {};
          G.forEach((g, gi) => {
            if (gi && g.in < G[gi - 1].out - 1e-3) bad.push(g.id + ' is up with ' + G[gi - 1].id);
            if (!g.finished) return;
            if (g.lines.length > linesMax) bad.push(g.id + ' has ' + g.lines.length + ' lines');
            g.lines.forEach(l => { const f = Array.from(l)[0]; if (cells(l) > cellsMax) bad.push(g.id + ' line of ' + cells(l) + ' cells'); if (NO_START.indexOf(f) >= 0 || RE_ZERO.test(f)) bad.push(g.id + ' line starts with ' + f); });
            if (g.in > g.words[0].start + 1e-9 || g.out < g.words[g.words.length - 1].end - 1e-9) bad.push(g.id + ' window does not hold its words');
            if (g.out - g.in < 0.5 - 1e-9) bad.push(g.id + ' is up for under 0.5 s');
            (by[g.phase] = by[g.phase] || []).push(g);
          });
          for (const ph in by) {
            const idx = [].concat.apply([], by[ph].map(g => g.words.map(w => w.i))), n = (T.WORDS[ph] || []).length;
            if (n && !same(idx, Array.from({ length: n }, (_, i) => i))) bad.push(ph + ' tokens ' + idx.join(','));
            if (n && by[ph].some(g => g.words.some(w => w.w !== T.WORDS[ph][w.i].w || Math.abs(w.start - (T.P[ph] + T.WORDS[ph][w.i].t)) > 0.0006))) bad.push(ph + ' a word is not its token');
          }
          return bad;
        };
        const JA = ['open', 'risk', 'plan', 'list'];
        for (const withD of [true, false]) {
          const T = phraseFixture(withD), G = group(T, withD ? cfg0 : cfgR), bad = check(T, G, 32, 2);
          t(!bad.length && G.filter(g => g.finished).length === 12 && G.filter(g => g.phase === 'ask').every(g => !g.finished),
            'tokens ' + (withD ? 'with durations, read with "wordEnds": "engine"' : 'without durations') + ': 12 phrase cues, every line within 16 full-width characters, at most two lines, every token once and on its own time, no two cues up together' + (bad.length ? ' — ' + bad.slice(0, 4).join('; ') : ''));
          t(same(lines(G, 'risk'), [['先週四十二台の変圧器が', '定格を超えて運転し'], ['そのうち九台は病院に', '電力を送っています']]) && same(lines(G, 'open'), [['今朝六時アクメ電力には'], ['一つの問いがありました']]),
            'a cue ends at a pause; a line ends after a particle (が, に, は), never before one');
          t(same(lines(G, 'plan'), [['計画担当者がリストを承認し'], ['作業班は故障する前に交換します'], ['Acme Data Cloudが記録を残します']]), 'a sentence pause always ends a cue; Latin words inside the line keep their spaces');
          t(same(lines(G, 'list'), [['データウェアハウスアラート', 'そしてチェックリスト']]), 'a short conjunction leans on what follows; two katakana tokens of one word are not parted');
          t(same(lines(G, 'zh'), [['上周四十二台变压器超过了额定负荷'], ['其中九台为医院供电']]) && lines(G, 'thai').length === 2 && G.filter(g => g.phase === 'thai').every(g => g.finished && g.lines.length === 1),
            'Chinese and Thai tokens are phrased the same way');
        }
        const T = phraseFixture(true), TEXT = {
          open: '今朝六時、アクメ電力には一つの問いがありました。',
          risk: '先週、42台の変圧器が定格を超えて運転し、そのうち9台は病院に電力を送っています。',
          plan: '計画担当者がリストを承認し、作業班は故障する前に交換します。Acme Data Cloud が記録を残します。',
          list: 'データウェアハウス、アラート、そして、チェックリスト。' };
        t(same(group(T, cfgR), group(phraseFixture(false), cfgR)) && same(group(T, Object.assign({ text: TEXT }, cfgR)), group(phraseFixture(false), Object.assign({ text: TEXT }, cfgR)))
          && !same(group(T, cfgR), group(T, cfg0)),
          'tokens that carry d, with no "wordEnds" key: the cues, windows and token ends of the same tokens without d, with and without a text; with the key the token ends follow d');
        /* the same tokens with lengths a third as long: each leaves air before the next one, which the share by character
           count does not see. Reading the lengths then breaks the cues elsewhere, so this row tells the two paths apart. */
        const TQ = phraseFixture(true); Object.keys(TQ.WORDS).forEach(k => TQ.WORDS[k].forEach(x => { x.d = +(x.d * 0.3).toFixed(3); }));
        const quick = lines(group(TQ, cfg0), 'risk');
        t(same(group(TQ, cfgR), group(phraseFixture(false), cfgR)) && same(group(TQ, { grouping: { stageW: 1280, stageH: 720, wordEnds: 'Engine' } }), group(TQ, cfgR)) && !same(quick, lines(group(TQ, cfgR), 'risk')),
          'tokens whose d leaves air before the next token: with no key, or a value that is not "engine", the cues of the same tokens without d; with the key the cues break where the air is (' + quick.length + ' cues in the phase risk, 2 without the key)');
        let G = group(T, Object.assign({ text: TEXT }, cfg0)), bad = check(T, G, 32, 2);
        t(!bad.length && same(lines(G, 'risk'), [['先週、42台の変圧器が', '定格を超えて運転し、'], ['そのうち9台は病院に', '電力を送っています。']]) && same(lines(G, 'open'), [['今朝六時、アクメ電力には'], ['一つの問いがありました。']]),
          'text: the cue shows the written line, punctuation stays with the word before it, and "42台" is timed on the token 四十二台' + (bad.length ? ' — ' + bad.slice(0, 4).join('; ') : ''));
        t(same(lines(G, 'list'), [['データウェアハウス、アラート、'], ['そして、チェックリスト。']]) && same(lines(G, 'plan')[2], ['Acme Data Cloud が', '記録を残します。']), 'text: a cue ends at a clause mark when the next clause does not fit beside it');
        t(same(group(T, cfg0).filter(g => g.phase === 'ask').map(g => [g.lines, g.words.map(w => w.i)]), G.filter(g => g.phase === 'ask').map(g => [g.lines, g.words.map(w => w.i)]))
          && same(G.filter(g => g.phase === 'ask').map(g => g.lines), [['Which transformers ran above their'], ['rating last week?']]), 'an English line in the same film is grouped by words, as before');
        const hand = { risk: ['先週、42台の変圧器が\n定格を超えて運転し、', 'そのうち9台は', '病院に電力を送っています。'] };
        G = group(T, Object.assign({ text: hand }, cfg0)); bad = check(T, G, 32, 2);
        t(!bad.length && same(lines(G, 'risk'), [['先週、42台の変圧器が', '定格を超えて運転し、'], ['そのうち9台は'], ['病院に電力を送っています。']])
          && same(G.filter(g => g.phase === 'risk').map(g => g.words.map(w => w.w).join('')), ['先週四十二台の変圧器が定格を超えて運転し', 'そのうち九台は', '病院に電力を送っています']),
          'text as a list: each entry is one cue, "\\n" breaks its lines, and each cue is timed on the tokens it shows');
        G = group(T, Object.assign({ unspaced: { lineChars: 10, minChars: 7 } }, cfg0)); bad = check(T, G, 20, 2);
        t(!bad.length && same(lines(G, 'risk')[0], ['先週四十二台の']), 'unspaced.lineChars 10: every line within 10 characters' + (bad.length ? ' — ' + bad.slice(0, 3).join('; ') : ''));
        G = group(T, Object.assign({ style: 'typewriter' }, cfg0)); bad = check(T, G, 32, 1);
        t(!bad.length && G.filter(g => g.phase === 'risk').length === 3, 'a one-line style gets one-line cues');
        G = group(T, Object.assign({ style: 'keynote', mode: 'embed' }, cfg0)); bad = check(T, G, 20, 2);
        t(!bad.length, 'a large style gets shorter lines: the box, not the character count, sets the limit' + (bad.length ? ' — ' + bad.slice(0, 3).join('; ') : ''));
        G = group(T, Object.assign({ unspaced: false }, cfg0));
        t(!G.some(g => g.finished) && G.filter(g => g.phase === 'open')[0].text === '今朝 六時 アクメ 電力 に は', 'unspaced: false sends every phase through the word grouper');
        const T2 = JSON.parse(JSON.stringify(T)); T2.WORDS.open = []; delete T2.WORDS.risk;
        G = group(T2, Object.assign({ text: TEXT }, cfg0)); bad = check(T2, G, 32, 2);
        const r2 = G.filter(g => g.phase === 'risk'), spokenIn = s => Array.from(unorm(s)).length, all = spokenIn(TEXT.risk), p0 = T2.P.risk, dur = T2.PHASES.phases[1].dur;
        t(!bad.length && r2.length === 2 && Math.abs(r2[0].words[0].start - p0) < 0.002 && Math.abs(r2[1].words[0].start - (p0 + dur * spokenIn(r2[0].text) / all)) < 0.002 && same(lines(G, 'open'), [['今朝六時、アクメ電力には', '一つの問いがありました。']]),
          'text and no tokens: the cues share the phase by character count (the second starts ' + (r2[1] ? (r2[1].words[0].start - p0).toFixed(2) : '?') + ' s in, ' + spokenIn(r2[0] ? r2[0].text : '') + ' of ' + all + ' characters)');
        t(!group(T2, cfg0).some(g => g.phase === 'open' || g.phase === 'risk'), 'no tokens and no text: no cue, as before');
        const T3 = phraseFixture(true); T3.WORDS.open = [{ t: 0.1, w: ' ', d: 0.05 }, { t: 0.2, w: 'インフラストラクチャーマネジメントプラットフォーム', d: 1.6 }, { t: 1.9, w: 'です', d: 0.2 }];
        const o3 = group(T3, cfg0).filter(g => g.phase === 'open');
        t(o3.length > 0 && o3.every(g => g.finished && g.lines.length > 0 && g.text !== '' && isFinite(g.chars)) && same([].concat.apply([], o3.map(g => g.words.map(w => w.i))), [0, 1, 2]),
          'a token of spaces beside a token longer than a line never makes a cue with no line: it rides with its neighbour, and every token is still shown once');
        t(same(group(T, Object.assign({ text: TEXT }, cfg0)), group(phraseFixture(true), Object.assign({ text: TEXT }, cfg0))), 'two runs give the same cues');
        t(cells('変圧器') === 6 && cells('Acme 42') === 7 && cells('หม้อแปลง') === 7 && cells('ｱｸﾒ') === 3 && cells('、。') === 4 && unspaced('先週、四十二台') && unspaced('หม้อแปลง') && unspaced('Acme の変圧器が定格を') && !unspaced('Acme Data Cloud')
          && !unspaced('تسعة محولات') && !unspaced('아홉 대의 변압기') && !unspaced('42'), 'cells: a full-width character is two, a Latin letter one, a combining mark none; Latin, Arabic and Korean lines are not unspaced');

        /* 3. the lane draws a phrase cue whole */
        const D = fakeDom(), had = global.document;
        global.document = { createElement: D.createElement };
        try {
          const TM = phraseFixture(true); TM.WORDS.open[2].w = '<アクメ>&';
          const lane = build(TM, { text: { risk: TEXT.risk }, unspaced: { font: "'Yu Gothic Medium'", scale: 0.9 }, grouping: { wordEnds: 'engine' } }), host = D.host();
          const rk = lane.groups.filter(g => g.phase === 'risk'), mid = g => (g.in + g.out) / 2;
          let s = lane.draw(host, mid(rk[0])), b = host.__capBox;
          t(s.group === rk[0] && b._html.split('class="cap-line"').length === 3 && b.querySelectorAll('.cap-w').length === 2 && b._html.indexOf('先週、42台の変圧器が') > 0
            && b.querySelectorAll('.cap-w').every(sp => same(sp.style, {})), 'a phrase cue is drawn as one span a line and no span is restyled while it is up');
          t(/^600 29px\/1\.2 'Yu Gothic Medium',/.test(b.style.font) && b.style.lineBreak === 'strict', 'unspaced.font and unspaced.scale reach the box (' + b.style.font.slice(0, 34) + ')');
          lane.draw(host, mid(lane.groups.filter(g => g.phase === 'open')[0]));
          t(b._html.indexOf('&lt;アクメ&gt;&amp;') > 0 && b._html.indexOf('<アクメ>') < 0, 'token text is escaped in the markup');
          const en = lane.groups.filter(g => g.phase === 'ask')[0];
          s = lane.draw(host, mid(en));
          t(s.group === en && b.querySelectorAll('.cap-w').length === en.words.length && b.style.lineBreak === '' && /^600 32px\/1\.2 'Segoe UI'/.test(b.style.font), 'an English group after it is drawn word by word in the style\'s own font');
          lane.yield(TM.P.risk, TM.P.risk_end, ['病院']);
          const a0 = lane.at(mid(rk[0])), a1 = lane.at(mid(rk[1]));
          t(a0.group === rk[0] && a0.opacity < 0.6 && a1.group === null, 'a hero that shows 病院 hides the cue that says it and only dims the other');
        } finally { if (had === undefined) delete global.document; else global.document = had; }

        /* the command line on a film in Japanese */
        fs.writeFileSync(path.join(dir, 'ja_data.js'), 'module.exports=' + JSON.stringify({ PHASES: T.PHASES, WORDS: T.WORDS }) + ';\n');
        fs.writeFileSync(path.join(dir, 'ja.json'), JSON.stringify({ text: TEXT, grouping: { wordEnds: 'engine' } }));
        const r = cp.spawnSync(process.execPath, [__filename, 'ja_data.js', 'ja.json', '--out', 'out/ja_groups.json'], { cwd: dir, encoding: 'utf8' });
        const doc = r.status === 0 ? JSON.parse(fs.readFileSync(path.join(dir, 'out/ja_groups.json'), 'utf8')) : { groups: [] };
        t(r.status === 0 && doc.groups.filter(g => g.finished === true).length === 13 && doc.groups.filter(g => g.phase === 'ask').every(g => !('finished' in g)) && / · 13 phrase cues/.test(r.stdout),
          'the command line marks the phrase cues "finished": true in caption_groups.json and counts them');
      } finally { fs.rmSync(dir, { recursive: true, force: true }); }
      t(!fs.existsSync(dir), 'the temporary folder is removed');
      console.log('captions selftest ' + (ok ? 'PASS' : 'FAIL') + ' (' + count + ' checks)');
      return ok ? 0 : 1;
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
