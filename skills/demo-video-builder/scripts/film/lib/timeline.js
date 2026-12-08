/* timeline.js — the narration is the clock. Builds TX from the timing that gen_vo_multivoice.py emits:
     TX.P[phase]            phase start (s);  TX.P[phase + '_end']
     TX.wt(phase, word, n)  the moment the n-th occurrence of `word` is spoken in `phase` (falls back to the
                            phase start — check_cues.js fails the build if any cue falls back)
     TX.find(phase, word, n)  the index of that word in WORDS[phase], or -1 when it is not spoken that often
   A word is compared by its letters and digits, in any script (v5.3): full-width and half-width forms are folded,
   case is ignored, combining marks stay with their letter, spaces and punctuation do not count. For a cue and a
   token written in ASCII, the cue holding a letter or a digit, this is the 5.2 rule and the time is the one 5.2 gave.
   Two things differ from 5.2. A cue with no letter or digit matches only a token spelled exactly the same (5.2 took
   the first token without an ASCII letter or digit, whatever it was); nothing else matches an empty comparison.
   And a letter outside ASCII now counts: `café` finds the token café as before, `caf` no longer does.
   Browser: reads window.PHASES / window.WORDS (scenes/timing_<name>.js).
   Node:    TL.load('scenes/timing_<name>_data.js'). Proof: node check_cues.js --selftest */
(function (root) {
  'use strict';
  const bare = s => String(s).replace(/[^\p{L}\p{M}\p{N}]/gu, '');
  const norm = s => bare(bare(s).normalize('NFKC').toLowerCase());       // symbols go first, so a trademark sign never becomes letters
  function build(PH, WD) {
    const P = {}; PH.phases.forEach(p => { P[p.name] = p.start; P[p.name + '_end'] = p.start + p.dur; });
    function find(phase, word, n) {
      const list = WD[phase] || [], want = norm(word), raw = String(word).trim(); let k = 0;
      for (let i = 0; i < list.length; i++) {
        const hit = want ? norm(list[i].w) === want : (raw !== '' && String(list[i].w).trim() === raw);
        if (hit && ++k === (n || 1)) return i;
      }
      return -1;
    }
    function wt(phase, word, n) {
      const i = find(phase, word, n);
      return i < 0 ? P[phase] : P[phase] + WD[phase][i].t;
    }
    return { PHASES: PH, WORDS: WD, P: P, wt: wt, find: find, total: PH.total, norm: norm };
  }
  const TL = { build: build, load: f => { const d = require(require('path').resolve(f)); return build(d.PHASES, d.WORDS); } };
  if (typeof module !== 'undefined' && module.exports) module.exports = TL;          // node (build / QA tools)
  if (typeof window !== 'undefined') { root.TL = TL; if (window.PHASES) root.TX = build(window.PHASES, window.WORDS); }
})(typeof window !== 'undefined' ? window : globalThis);
