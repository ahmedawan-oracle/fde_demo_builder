/* check_cues.js — every word cue in the film must resolve to a real spoken word; a cue that silently falls
   back to its phase start is a sync bug waiting to happen.
     node check_cues.js scenes/timing_film_data.js scenes/shots.js scenes/film.html [more files…] [--json] [--film film.json]
     node check_cues.js --selftest
   Exit 1 on any miss, 2 on a usage error.

   The call shapes it reads (single or double quotes; the occurrence defaults to 1):
     wt('phase', 'word')    wt('phase', 'word', 2)    T.wt(…)    TX.wt(…)      scripts, scenes, seam and reveal expressions
     cue: ['phase', 'word']    cue: ['phase', 'word', 2]    "cue": ["phase", "word"]     highlights, scroll stops
     until: ['phase', 'word'(, n)]     only when film.json sets product_camera (a 5.2 project is checked as before)
     ['w1', 'w2'].map(w => wt('phase', w))                          every word of a literal list, first occurrence
     [['w1', 1], ['w2', 2]].map(([w, n]) => wt('phase', w, n))      every word with its own occurrence

   v5.3: the occurrence is honoured (wt('a', 'One', 3) fails when the phase says "One" twice), a double-quoted phase
   is read, and words are compared by the letters and digits of any script (lib/timeline.js), so a cue word that is
   not spoken fails in every language. A call the check cannot read (a variable phase or word, an occurrence that
   is an expression) is listed as NOT READ, or READ IN PART when only its occurrence is unknown, instead of being
   skipped in silence. Neither is a failure: it is a cue nobody checked, and the summary line counts it.
   Inside a comment nothing is new: a single-quoted call there still has its word looked up, as in 5.2.6, and the
   shapes added in 5.3 are taken for prose. wt('phase', 'word') is the placeholder of a note and is never a cue. */
'use strict';
const fs = require('fs'), path = require('path');

function loadTimeline() {                                   // scenes/lib/ in a project, lib/ in the plugin folder
  const dirs = [path.dirname(path.resolve(process.argv[1] || __filename)), __dirname];
  for (const d of dirs) for (const rel of ['scenes/lib/timeline.js', 'lib/timeline.js']) {
    const p = path.resolve(d, rel);
    if (fs.existsSync(p)) return require(p);
  }
  throw new Error('timeline.js not found beside check_cues.js (scenes/lib/timeline.js)');
}

/* ---------------------------------------------------------------- reading the sources ---- */
const HEAD = /^\s*(['"])((?:\\.|(?!\1)[^\\\n])*)\1\s*,\s*(['"])((?:\\.|(?!\3)[^\\\n])*)\3/;      // 'phase', 'word'
const HEAD_IDENT = /^\s*(['"])((?:\\.|(?!\1)[^\\\n])*)\1\s*,\s*([A-Za-z_$][\w$]*)\s*(?:,\s*([^()]*?)\s*)?\)/;   // 'phase', w[, n])
const TAIL_CALL = /^\s*(?:,\s*(\d+)\s*)?,?\s*\)/, TAIL_ARR = /^\s*(?:,\s*(\d+)\s*)?,?\s*\]/;      // a trailing comma (a formatter writes one) is not an occurrence
const OLD_CALL = /^\s*'[A-Za-z0-9_]+'\s*,\s*(?:'[^']*'|"[^"]*")/, OLD_CUE = /^\s*'[A-Za-z0-9_]+'\s*,\s*'[^']*'/;      // the two shapes 5.2.6 read
const MAP_HEAD = /(\[(?:[^\[\]]|\[[^\[\]]*\])*\])\s*\.map\(\s*\(?\s*(\[[^\]]*\]|[A-Za-z_$][\w$]*)\s*(?:,\s*[A-Za-z_$][\w$]*\s*)?\)?\s*=>/g;
const unesc = s => s.replace(/\\(.)/g, '$1');

/* comments blanked out, every other character and every line break kept in place (so offsets stay true).
   Used only to decide whether a call that cannot be read is real code; a literal cue is checked wherever it stands. */
function maskComments(src) {
  const out = src.split(''), n = src.length;
  let i = 0, q = null;
  const blank = end => { for (; i < end; i++) if (src[i] !== '\n' && src[i] !== '\r') out[i] = ' '; };
  while (i < n) {
    const c = src[i];
    if (q) { if (c === '\\') { i += 2; continue; } if (c === q || (c === '\n' && q !== '`')) q = null; i++; continue; }
    if (c === '"' || c === "'" || c === '`') { q = c; i++; continue; }
    if (c === '/' && src[i + 1] === '/' && src[i - 1] !== ':') { let e = src.indexOf('\n', i); blank(e < 0 ? n : e); continue; }
    if (c === '/' && src[i + 1] === '*') { const e = src.indexOf('*/', i + 2); blank(e < 0 ? n : e + 2); continue; }
    if (c === '<' && src.startsWith('<!--', i)) { const e = src.indexOf('-->', i + 4); blank(e < 0 ? n : e + 3); continue; }
    i++;
  }
  return out.join('');
}

/* a literal array ('a', "b", [..], 3) as data, or null when it holds anything else */
function parseLiteral(txt) {
  let out = '', i = 0;
  while (i < txt.length) {
    const c = txt[i];
    if (c === "'" || c === '"') {
      let j = i + 1, s = '';
      while (j < txt.length && txt[j] !== c) { if (txt[j] === '\\') { s += txt[j + 1] || ''; j += 2; } else { s += txt[j]; j++; } }
      if (j >= txt.length) return null;
      out += JSON.stringify(s); i = j + 1;
    } else { out += c; i++; }
  }
  try { return JSON.parse(out.replace(/,(\s*\])/g, '$1')); } catch (e) { return null; }
}

/* wt('phase', w[, n]) written inside ['a', 'b'].map(w => …) or [['a', 1], …].map(([w, n]) => …): the words of the
   literal list with their occurrences, or null when the call does not sit inside such a list */
function mappedList(code, at, hi) {
  const off = Math.max(0, at - 1500), back = code.slice(off, at);
  let mh = null, x; MAP_HEAD.lastIndex = 0;
  while ((x = MAP_HEAD.exec(back))) mh = x;
  if (!mh) return null;
  let depth = 1;                                                             // is the call still inside that .map( … )?
  for (const ch of back.slice(mh.index + mh[0].length)) { if (ch === '(') depth++; else if (ch === ')' && --depth === 0) return null; }
  const list = parseLiteral(mh[1]), par = mh[2], pair = par[0] === '[';
  const names = pair ? par.slice(1, -1).split(',').map(s => s.trim()) : [par];
  if (!Array.isArray(list) || !list.length || names[0] !== hi[3]) return null;
  const third = hi[4] === undefined ? '' : hi[4].replace(/,\s*$/, '').trim();
  const occ = e => third === '' ? 1 : /^\d+$/.test(third) ? +third : (pair && third === names[1] && Number.isInteger(e[1]) && e[1] > 0) ? e[1] : null;
  const rows = list.map(e => (!pair && typeof e === 'string') ? [e, occ(e)] : (pair && Array.isArray(e) && typeof e[0] === 'string') ? [e[0], occ(e)] : null);
  return rows.every(r => r) ? { rows: rows, index: off + mh.index } : null;
}

/* scan(src, opts) → { cues: [{line, kind, phase, word, n, text, comment?}], unread: [{line, text, why}] }
   kind: 'wt' a call · 'cue' / 'until' a highlight array · 'list' a word of a mapped literal list.
   n: the occurrence (1 when the call gives none), or null when the call gives one the check cannot read.
   comment: true for a call read inside a comment (checked as 5.2.6 checked it; not a cue the picture uses).
   opts.until: also read until: [...] arrays.  opts.json: the file is JSON (no comments to blank). */
function scan(src, opts) {
  opts = opts || {};
  const code = opts.json ? src : maskComments(src), cues = [], unread = [];
  const starts = [0]; for (let i = 0; i < src.length; i++) if (src[i] === '\n') starts.push(i + 1);
  const lineOf = idx => { let a = 0, b = starts.length - 1; while (a < b) { const m = (a + b + 1) >> 1; if (starts[m] <= idx) a = m; else b = m - 1; } return a + 1; };
  const snip = idx => { const e = src.indexOf('\n', idx); return src.slice(idx, e < 0 ? src.length : e).trim().slice(0, 90); };
  const inCode = idx => code[idx] === src[idx];                              // false inside a blanked comment
  let m;

  /* Inside a comment the check does what 5.2.6 did and no more: a call in the shape 5.2.6 read (a single-quoted phase)
     has its word looked up, any occurrence; the shapes that are new in 5.3 are prose there. In code every shape counts. */
  const placeholder = h => h[2] === 'phase' && h[4] === 'word';              // wt('phase', 'word') in a note
  const call = /wt\(/g;
  while ((m = call.exec(src))) {
    const at = m.index, rest = src.slice(at + 3), h = HEAD.exec(rest), line = lineOf(at);
    if (h) {                                                                 // a literal phase and word
      if (placeholder(h)) continue;
      if (!inCode(at)) {
        if (OLD_CALL.test(rest)) cues.push({ line: line, kind: 'wt', phase: unesc(h[2]), word: unesc(h[4]), n: null, text: snip(at), comment: true });
        continue;
      }
      const t = TAIL_CALL.exec(rest.slice(h[0].length));
      cues.push({ line: line, kind: 'wt', phase: unesc(h[2]), word: unesc(h[4]), n: t ? (t[1] ? +t[1] : 1) : null, text: snip(at) });
      if (!t) unread.push({ line: line, text: snip(at), part: true, why: 'the occurrence is an expression: only the word was checked' });
      continue;
    }
    const before = at ? src[at - 1] : '';
    if (/[A-Za-z0-9_$]/.test(before) || !inCode(at)) continue;               // another name ending in wt, or a comment
    if (/^\s*(\)|<|phase\s*,\s*word\b)/.test(rest) || /function\s+$/.test(src.slice(Math.max(0, at - 12), at))) continue;   // wt() and wt(phase, word) in prose, wt(<phase>,…) in a note, the definition
    const hi = HEAD_IDENT.exec(code.slice(at + 3)), ml = hi ? mappedList(code, at, hi) : null;
    if (ml) {                                                                // wt('phase', w …) inside [ … ].map(w => …)
      ml.rows.forEach(r => cues.push({ line: lineOf(ml.index), kind: 'list', phase: unesc(hi[2]), word: r[0], n: r[1], text: snip(at) }));
      if (ml.rows.some(r => r[1] === null)) unread.push({ line: line, text: snip(at), part: true, why: 'the occurrence is an expression: only the words were checked' });
      continue;
    }
    unread.push({ line: line, text: snip(at), why: 'the phase or the word is not a quoted string' });
  }

  const arr = /(^|[^A-Za-z0-9_$.])(["']?)(cue|until)\2\s*:\s*\[/g;
  while ((m = arr.exec(src))) {
    const kind = m[3], at = m.index + m[1].length, rest = src.slice(m.index + m[0].length), h = HEAD.exec(rest), line = lineOf(at);
    if (kind === 'until' && !opts.until) continue;
    if (h) {
      if (placeholder(h)) continue;
      if (!inCode(at)) {
        if (kind === 'cue' && m[2] === '' && OLD_CUE.test(rest)) cues.push({ line: line, kind: kind, phase: unesc(h[2]), word: unesc(h[4]), n: null, text: snip(at), comment: true });
        continue;
      }
      const t = TAIL_ARR.exec(rest.slice(h[0].length));
      cues.push({ line: line, kind: kind, phase: unesc(h[2]), word: unesc(h[4]), n: t ? (t[1] ? +t[1] : 1) : null, text: snip(at) });
      if (!t) unread.push({ line: line, text: snip(at), part: true, why: 'the occurrence is an expression: only the word was checked' });
    } else if (inCode(at) && !/^\s*(phase\s*,\s*word\b|<|\])/.test(rest)) {   // not the placeholder of a note, not an empty list
      unread.push({ line: line, text: snip(at), why: 'the phase or the word is not a quoted string' });
    }
  }
  cues.sort((a, b) => a.line - b.line);
  return { cues: cues, unread: unread };
}

/* verdict for one cue on a timeline → null (resolves) or { code, detail } */
function verdict(T, c) {
  const list = T.WORDS[c.phase];
  if (!list) return { code: 'MISSING PHASE', detail: c.phase };
  if (T.find(c.phase, c.word, 1) < 0) return { code: 'UNRESOLVED CUE', detail: 'wt(' + c.phase + ', ' + c.word + ')', words: list.map(x => x.w).join(' ') };
  if (c.n !== null && T.find(c.phase, c.word, c.n) < 0) {
    let k = 0; while (T.find(c.phase, c.word, k + 1) >= 0) k++;
    return { code: 'WRONG OCCURRENCE', detail: 'wt(' + c.phase + ', ' + c.word + ', ' + c.n + '): the phase says it ' + k + (k === 1 ? ' time' : ' times') };
  }
  return null;
}

/* run(timing, files, opts) → { checked, bad, cues, unread }; opts.until, opts.T (a built timeline, for tests) */
function run(timing, files, opts) {
  opts = opts || {};
  const T = opts.T || loadTimeline().load(timing), cues = [], unread = [];
  for (const f of files) {
    const r = scan(fs.readFileSync(f, 'utf8'), { until: opts.until, json: /\.json$/i.test(f) });
    r.cues.forEach(c => { const v = verdict(T, c); cues.push(Object.assign({ file: f }, c, v ? { ok: false, code: v.code, detail: v.detail, words: v.words } : { ok: true })); });
    r.unread.forEach(u => unread.push(Object.assign({ file: f }, u)));
  }
  return { checked: cues.length, bad: cues.filter(c => !c.ok).length, cues: cues, unread: unread };
}

function report(res) {
  const pad = s => s.length < 16 ? (s + '                ').slice(0, 16) : s + ' ', L = [];      // the two 5.2.6 labels keep their column; a longer one still gets a space
  for (const c of res.cues) {
    if (c.ok) continue;
    const where = c.file + ':' + c.line + (c.kind === 'cue' || c.kind === 'until' ? ' (highlight' + (c.kind === 'until' ? ' until' : '') + ')' : '');
    L.push(pad(c.code) + where + '  ' + c.detail + (c.words !== undefined ? '\n                phase words: ' + c.words : ''));
  }
  for (const u of res.unread) L.push(pad(u.part ? 'READ IN PART' : 'NOT READ') + u.file + ':' + u.line + '  ' + u.text + '\n                ' + u.why);
  const part = res.unread.filter(u => u.part).length;
  const tail = res.unread.length ? '; ' + res.unread.length + (res.unread.length === 1 ? ' call' : ' calls') + ' not read' + (part ? ' (' + part + ' in part)' : '') : '';
  L.push((res.bad ? 'FAIL ' + res.bad + ' of ' + res.checked + ' cues' : 'OK ' + res.checked + ' cues all resolve') + tail);
  return L.join('\n');
}

/* ---------------------------------------------------------------- selftest ---- */
function selftest() {
  const os = require('os'), cp = require('child_process');
  const TL = loadTimeline();
  let ok = true, n = 0;
  const t = (cond, msg) => { n++; if (!cond) ok = false; console.log('  ' + (cond ? 'PASS' : 'FAIL') + '  ' + msg); };

  /* 1. the word lookup returns what 5.2.6 returned, on ASCII fixtures (the 5.2.6 rule, verbatim) */
  const norm526 = s => String(s).toLowerCase().replace(/[^a-z0-9]/g, '');
  const wt526 = (P, WD, phase, word, k) => { const list = WD[phase] || [], want = norm526(word); let c = 0; for (const x of list) if (norm526(x.w) === want && ++c === (k || 1)) return P[phase] + x.t; return P[phase]; };
  const lines = { hook: 'Every Monday, the depot lead at Acme Freight asks the same question. And every Monday, it takes a day to answer.',
    nb: "My notebook loads the orders, filters the late deliveries, and counts them by region. Three regions are over target; that's twenty-three more than last week.",
    ask: 'Which depots missed their on-time target last week?',
    close: 'One notebook. One question. One answer the depot can check, at 8 a.m. on day 1 of 30. Q&A-style R&D is "out of scope".' };
  const PH = { total: 0, phases: [] }, WD = {}; let clock = 0.2;
  for (const name of Object.keys(lines)) {
    const ws = lines[name].split(' '); WD[name] = ws.map((w, i) => ({ t: +(0.09 + i * 0.31).toFixed(3), w: w }));
    PH.phases.push({ name: name, start: +clock.toFixed(3), dur: +(ws.length * 0.31 + 0.4).toFixed(3) }); clock += ws.length * 0.31 + 0.85;
  }
  PH.total = +clock.toFixed(3);
  const T = TL.build(PH, WD);
  let same = 0, diff = [];
  for (const name of Object.keys(lines).concat(['nophase'])) {
    const vocab = (WD[name] || []).map(x => x.w).concat(['absent', 'Monday', 'one', 'ONE', 'twenty three', 'twentythree', 'R and D', "that's", 'thats', '8', 'a.m.', 'am']);
    for (const w of vocab) for (const form of [w, w.toLowerCase(), w.toUpperCase(), w.replace(/[^A-Za-z0-9]/g, ''), ' ' + w + '.', '"' + w + '"'])
      for (const k of [undefined, 0, 1, 2, 3, 4, 7]) {
        const a = T.wt(name, form, k), b = wt526(T.P, WD, name, form, k);
        if (Object.is(a, b)) same++; else diff.push([name, form, k, a, b]);
      }
  }
  t(!diff.length && same > 3000, 'wt() returns the 5.2.6 time for every ASCII cue that holds a letter or a digit: ' + same + ' lookups compared (hits, later occurrences, absent words, an unknown phase)' + (diff.length ? ' — ' + diff.length + ' differ, first ' + JSON.stringify(diff[0]) : ''));
  t(T.wt('close', 'One', 3) === T.P.close + WD.close[4].t && T.find('close', 'One', 4) === -1 && T.wt('close', 'One', 4) === T.P.close, 'the third "One" resolves; a fourth falls back to the phase start and find() says -1');
  t(T.norm('Twenty-three,') === 'twentythree' && T.norm("that's") === 'thats' && T.norm('Q&A-style') === 'qastyle', 'ASCII words keep their 5.2 spelling for comparison');

  /* 2. any script: three Japanese cue words give three times, an unknown word gives none */
  const JA = { total: 12, phases: [{ name: 'risk', start: 1.0, dur: 9.5 }, { name: 'th', start: 10.6, dur: 1.2 }, { name: 'ar', start: 11.0, dur: 1.0 }] };
  const JW = { risk: [['先週', 0.10], ['四十二台', 0.62], ['の', 1.31], ['変圧器', 1.42], ['が', 1.98], ['定格', 2.10], ['を', 2.52], ['超え', 2.63], ['て', 2.95], ['運転', 3.06], ['し', 3.44], ['そのうち', 4.02],
    ['九台', 4.61], ['は', 5.05], ['病院', 5.33], ['に', 5.80], ['電力', 5.92], ['を', 6.35], ['送っ', 6.46], ['て', 6.80], ['い', 6.91], ['ます', 7.00], ['ＡＩ', 7.60], ['Ａｃｍｅ™', 8.1], ['&', 8.5], ['—', 8.8]].map(x => ({ w: x[0], t: x[1] })),
    th: [{ w: 'กิน', t: 0.1 }, { w: 'กัน', t: 0.5 }], ar: [{ w: 'تسعة', t: 0.1 }, { w: 'محولات', t: 0.5 }] };
  const J = TL.build(JA, JW);
  const a = J.wt('risk', '四十二台'), b = J.wt('risk', '九台'), c = J.wt('risk', '病院');
  t(a === 1.62 && b === 5.61 && c === 6.33, 'three Japanese cue words resolve to three different times (' + [a, b, c].join(', ') + ')');
  t(J.find('risk', '東京') === -1 && J.wt('risk', '東京') === 1.0, 'a word that is not spoken does not resolve (5.2.6 matched the first non-Latin token)');
  t(J.wt('risk', 'を', 2) === 7.35 && J.wt('risk', 'て', 2) === 7.8 && J.find('risk', 'を', 3) === -1, 'occurrences are counted per word in any script');
  t(J.wt('risk', 'AI') === 8.6 && J.wt('risk', 'acme') === 9.1, 'full-width letters fold to their plain form; a trademark sign is not part of the word');
  t(J.wt('th', 'กัน') === 11.1 && J.wt('th', 'กิน') === 10.7, 'combining vowel marks tell two Thai words apart');
  t(J.wt('ar', 'محولات') === 11.5, 'an Arabic cue word resolves');
  t(J.wt('risk', '&') === 9.5 && J.wt('risk', '—') === 9.8 && J.find('risk', '%') === -1 && J.find('risk', '') === -1 && J.find('risk', '  ') === -1, 'a cue with no letter or digit matches only the identical token; an empty cue matches nothing');

  /* 3. the scanner: shapes that must be read, shapes that must be listed, text that must be left alone */
  const src = [
    "const A = wt('nb', 'filters') - 0.3, B = T.wt(\"nb\", \"counts\", 1), C = TX.wt('nb', \"region.\");",        // 1
    "const D = wt('close', 'One', 3), E = wt('close', 'One', 4);",                                                 // 2
    "const F = wt('nb', 'absent'), G = wt('gone', 'x'), H = wt( 'ask' , 'depots' , 1 );",                          // 3
    "// wt('nb', 'commented') stays checked, as in 5.2.6; wt(phase, word) in a comment is prose",                  // 4
    "/* wt(phase, word, n), wt('phase', 'word'), wt(\"nb\", \"nowhere\"), \"cue\": [\"nb\", \"nowhere\"] are prose; wt('close', 'One', 9): word only */",   // 5
    "const at = (ph, w) => wt(ph, w) - 0.1, late = wt('nb', word), odd = wt('nb', 'Three', k + 1);",               // 6
    "const HL = { nb: [{ id: 'a', cue: ['nb', 'Three'] }, { id: 'b', cue: [\"nb\", \"regions\", 2], until: ['nb', 'gone'] },",   // 7
    "  { id: 'c', \"cue\": [\"nb\", \"late\"], until: ['nb', 'target;', 1] }, { id: 'd', cue: [ph, w] }, { id: 'e', rescue: ['nb', 'no'] }] };",   // 8
    "const W1 = ['One', 'notebook.', \"question.\"].map((w, i) => wt('close', w) - 0.1);",                         // 9
    "const W2 = [['One', 1], ['One', 2], [\"answer\", 1], ['One', 5]].map(([w, n]) => wt(\"close\", w, n) - 0.1);",    // 10
    "const W3 = ['One', 'answer'].map((w, i) => wt('close', w, w === 'One' ? 3 : 1));",                            // 11
    "const W4 = names.map(w => wt('close', w)), W5 = [a, 'One'].map(w => wt('close', w));",                        // 12
    "function wt(phase, word, n) { return 0; }  const s = \"see http://example.test/wt\"; // wt() is the helper",   // 13
    "const cwt = (p, w) => 0; const Z = cwt('nb', 'orders,');"                                                     // 14
  ].join('\n');
  const S0 = scan(src, {}), S1 = scan(src, { until: true });
  const key = c => c.line + ':' + c.kind + ':' + c.phase + ':' + c.word + ':' + c.n;
  const want = ['1:wt:nb:filters:1', '1:wt:nb:counts:1', '1:wt:nb:region.:1', '2:wt:close:One:3', '2:wt:close:One:4', '3:wt:nb:absent:1', '3:wt:gone:x:1', '3:wt:ask:depots:1',
    '4:wt:nb:commented:null', '5:wt:close:One:null', '6:wt:nb:Three:null', '7:cue:nb:Three:1', '7:cue:nb:regions:2', '8:cue:nb:late:1', '9:list:close:One:1', '9:list:close:notebook.:1', '9:list:close:question.:1',
    '10:list:close:One:1', '10:list:close:One:2', '10:list:close:answer:1', '10:list:close:One:5', '11:list:close:One:null', '11:list:close:answer:null', '14:wt:nb:orders,:1'];
  const got = S0.cues.map(key);
  t(JSON.stringify(got.slice().sort()) === JSON.stringify(want.slice().sort()), 'every literal shape is read: calls, both quote kinds, occurrences, highlight arrays, mapped word lists (' + got.length + ' cues)' +
    (JSON.stringify(got.slice().sort()) === JSON.stringify(want.slice().sort()) ? '' : ' — got ' + got.filter(k => want.indexOf(k) < 0).join(' | ') + ' ; missing ' + want.filter(k => got.indexOf(k) < 0).join(' | ')));
  const ul = S0.unread.map(u => u.line).sort((x, y) => x - y);
  t(JSON.stringify(ul) === JSON.stringify([6, 6, 6, 8, 11, 12, 12]), 'calls that cannot be read are listed, each once: a variable phase, a variable word, an occurrence that is an expression (lines ' + ul.join(', ') + ')');
  t(!S0.unread.some(u => [4, 5, 13].indexOf(u.line) >= 0), 'a comment, a definition and a URL are not reported as unread calls');
  t(got.indexOf('4:wt:nb:commented:null') >= 0 && got.indexOf('5:wt:close:One:null') >= 0 && !got.some(k => /nowhere|:phase:word/.test(k)),
    'inside a comment the check does what 5.2.6 did: a single-quoted call has its word looked up, the occurrence and the shapes new in 5.3 are left alone');
  t(!S0.cues.some(c => c.kind === 'until') && S1.cues.filter(c => c.kind === 'until').map(key).join(' ') === '7:until:nb:gone:1 8:until:nb:target;:1', 'until: [...] is read only when asked (film.json product_camera)');
  const R = run(null, [], { T: T }), VR = c => { const v = verdict(T, c); return v ? v.code : 'ok'; };
  const codes = S1.cues.map(c => key(c) + '=' + VR(c));
  const bad = codes.filter(x => !/=ok$/.test(x));
  t(JSON.stringify(bad) === JSON.stringify(['2:wt:close:One:4=WRONG OCCURRENCE', '3:wt:nb:absent:1=UNRESOLVED CUE', '3:wt:gone:x:1=MISSING PHASE', '4:wt:nb:commented:null=UNRESOLVED CUE',
    '7:cue:nb:regions:2=WRONG OCCURRENCE', '7:until:nb:gone:1=UNRESOLVED CUE', '10:list:close:One:5=WRONG OCCURRENCE']) && R.checked === 0,
    'verdicts: a word that is not spoken, an occurrence the phase does not reach, a phase that does not exist; the rest resolve (' + (codes.length - bad.length) + ' ok, ' + bad.length + ' failing)' + (bad.length === 7 ? '' : ' — ' + bad.join(' | ')));
  const js = scan('{"seams": [{"id": "s1", "cut": "wt(\'nb\',\'notebook\') - 0.9"}, {"id": "s2", "cut": "wt(\'nb\', \'counts\', 2) + P.nb"}], "_doc": ["cut = wt(<phase>,<word>[,n]) or seconds // not a comment"]}', { json: true });
  t(js.cues.map(key).join(' ') === '1:wt:nb:notebook:1 1:wt:nb:counts:2' && !js.unread.length, 'seam expressions in JSON are read; the placeholder in a note is not');
  const tc = scan("const a = wt(\n  'close',\n  'One',\n), b = wt('close', 'One', 4,), c = ['One', 'answer'].map((w, i) => wt('close', w,)), HL = [{ cue: ['nb', 'Three', 2,] }];\n", {});
  t(tc.cues.map(key).join(' ') === '1:wt:close:One:1 4:wt:close:One:4 4:list:close:One:1 4:list:close:answer:1 4:cue:nb:Three:2' && !tc.unread.length && (verdict(T, tc.cues[1]) || {}).code === 'WRONG OCCURRENCE',
    'a trailing comma after the word or the occurrence is read as written: the call is checked in full, not listed as an expression');

  /* 4. the command line, on a temporary project */
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'check_cues_'));
  try {
    const w = (name, text) => { fs.mkdirSync(path.dirname(path.join(dir, name)), { recursive: true }); fs.writeFileSync(path.join(dir, name), text); return path.join(dir, name); };
    const timing = w('timing_data.js', 'module.exports=' + JSON.stringify({ PHASES: PH, WORDS: WD }) + ';\n');
    const legacy = w('legacy.js', "const a = wt('nb', 'filters') - 0.3, b = wt('nb','counts'), c = wt('close', 'One');\nwindow.HL = { nb: [{ cue: ['nb', 'Three'], until: ['nb', 'nope'] }] };\n");
    const cli = args => cp.spawnSync(process.execPath, [__filename].concat(args), { encoding: 'utf8' });
    let r = cli([timing, legacy]);
    t(r.status === 0 && r.stdout.trim() === 'OK 4 cues all resolve', 'a 5.2.6 project prints the line it always printed and exits 0 (a mistyped until word is not read without product_camera)');
    const filmOn = w('film_on.json', JSON.stringify({ name: 'film', product_camera: 'locked' })), filmOff = w('film_off.json', JSON.stringify({ name: 'film' }));
    r = cli([timing, legacy, '--film', filmOn]);
    t(r.status === 1 && /UNRESOLVED CUE {2}.*legacy\.js:2 \(highlight until\) {2}wt\(nb, nope\)/.test(r.stdout) && /FAIL 1 of 5 cues/.test(r.stdout), 'with product_camera the mistyped until word fails and is named');
    r = cli([timing, legacy, '--film', filmOff]);
    t(r.status === 0 && /OK 4 cues all resolve/.test(r.stdout), 'a film.json without product_camera leaves until alone');
    const mixed = w('mixed.js', src);
    r = cli([timing, mixed, '--json']);
    let doc = null; try { doc = JSON.parse(r.stdout); } catch (e) { doc = null; }
    t(r.status === 1 && doc && doc.checked === 24 && doc.bad === 6 && doc.unread.length === 7 && doc.cues.every(c => typeof c.ok === 'boolean'), '--json lists every cue with its verdict and every call that was not read');
    r = cli([timing, mixed]);
    t(r.status === 1 && /WRONG OCCURRENCE.*wt\(close, One, 4\): the phase says it 3 times/.test(r.stdout) && /NOT READ/.test(r.stdout) && /READ IN PART/.test(r.stdout) && /FAIL 6 of 24 cues; 7 calls not read \(2 in part\)/.test(r.stdout), 'the text report names the wrong occurrence and counts what was not read');
    t(/^WRONG OCCURRENCE \S/m.test(r.stdout) && /^UNRESOLVED CUE {2}\S/m.test(r.stdout) && /^MISSING PHASE {3}\S/m.test(r.stdout) && /^NOT READ {8}\S/m.test(r.stdout), 'every report line keeps a space between its label and the file; the two 5.2.6 labels keep their column');
    const jt = w('ja_timing_data.js', 'module.exports=' + JSON.stringify({ PHASES: JA, WORDS: JW }) + ';\n');
    const jfile = w('ja.js', "const a = wt('risk', '四十二台'), b = wt('risk', '九台'), c = wt('risk', '病院');\n"), jbad = w('ja_bad.js', "const d = wt('risk', '東京');\n");
    r = cli([jt, jfile]); const r2 = cli([jt, jbad]);
    t(r.status === 0 && /OK 3 cues all resolve/.test(r.stdout) && r2.status === 1 && /UNRESOLVED CUE/.test(r2.stdout), 'a Japanese film: three cues resolve, an unknown cue word fails');
    r = cli([]); const r3 = cli([timing]);
    t(r.status === 2 && r3.status === 2, 'no timing file or no source file is a usage error (exit 2)');
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
  t(!fs.existsSync(dir), 'the temporary folder is removed');
  console.log('check_cues selftest ' + (ok ? 'PASS' : 'FAIL') + ' (' + n + ' checks)');
  return ok ? 0 : 1;
}

/* ---------------------------------------------------------------- command line ---- */
if (require.main === module) {
  const argv = process.argv.slice(2);
  if (argv.indexOf('--selftest') >= 0) process.exit(selftest());
  const fi = argv.indexOf('--film'), filmArg = fi >= 0 ? argv[fi + 1] : null;
  const pos = argv.filter((a, i) => !a.startsWith('--') && !(fi >= 0 && i === fi + 1));
  const timing = pos[0], files = pos.slice(1);
  if (!timing || !files.length) { console.error('usage: node check_cues.js <timing_data.js> <file> [file…] [--json] [--film film.json]'); process.exit(2); }
  let until = false;                                        // until: [...] is checked on a film with a camera policy only
  try {
    const cfg = JSON.parse(fs.readFileSync(filmArg || path.resolve(path.dirname(path.resolve(process.argv[1])), 'film.json'), 'utf8'));
    until = cfg.product_camera !== undefined && cfg.product_camera !== null;
  } catch (e) { until = false; }
  const res = run(timing, files, { until: until });
  if (argv.indexOf('--json') >= 0) console.log(JSON.stringify({ timing: timing, until: until, checked: res.checked, bad: res.bad, cues: res.cues, unread: res.unread }, null, 1));
  else console.log(report(res));
  process.exit(res.bad ? 1 : 0);
}
module.exports = { scan: scan, run: run, verdict: verdict, report: report, maskComments: maskComments };
