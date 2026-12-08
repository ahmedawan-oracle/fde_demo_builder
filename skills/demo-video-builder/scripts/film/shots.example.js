/* shots.example.js — the edit for film.example.html (fictional Acme sample, v5.3). Loaded after timeline.js.

   The film is locked (film.json "product_camera": "locked"): every recorded screen is shown whole, at the size it was
   recorded, and it does not move. So a shot here has no establish, no moves, no framed start (s0 / c0) and no staged
   window; `node scenes/lib/camera.js --curves ...` refuses the build when one creeps in (references/product-camera.md).
   What leads the eye instead:
     highlights   HL[clip]: a marker over the product's own text (kind 'mark'), an outline (kind 'box'), keyed to the
                  spoken word. Every rect below was read off the clip's own picture:
                      python gates/highlight_gate.py --find nb "late orders: 412"
                      python gates/highlight_gate.py --find answer "3" --box --n 2
     scroll       FOOT.withScroll(shot, stops, {HL}) writes the page's scroll steps from its stops: 800 px a second at
                  most, a second of rest before each step, landing 0.3 s before the cue. A stop takes its time from a
                  highlight (hl: its cue) or from a word (cue:), and its place from `y`, chosen here so that neither
                  edge of the page band cuts a line of text: the notebook's parts are 425 px apart, so each stop
                  shows two whole parts with white page at both edges. A page that continues beyond its band gets a
                  soft edge.
     captions     the burned-in caption lies on a blank part of a product screen or it is not burned in over that
                  screen, and a line that the screen itself spells out is not captioned as well. This film burns none
                  in over its product screens (scenes/captions.json): the notebook fills its band and scrolls under
                  the lane, the typed question is its own caption, and the answer card shows the sentence the voice
                  reads while a marker is drawn over it as the voice starts to read it. The lane shows one line, the
                  narrator's second sentence over the opening card (phase today): no screen spells it out, and the
                  ground under the card is blank. The first sentence (phase hook) is dropped like the rest: the card
                  types the question while the narrator says it, and the kicker carries the sentence's first two words.
   Every t0 is a spoken word or the start of a phase. node check_cues.js fails if a cue does not resolve.

   Joins (seams.json; references/joins-and-page-fades.md): a card and a product screen meet in a dissolve, and so do two
   surfaces (the notebook, then the chat). Inside the chat the take goes on: `seam: true` hands one clip to the next
   with no visible change. The first shot starts on P.nb (FILM.openEnd) and the last ends on P.close, the same
   expressions the ledger's rows cut on, and no shot that leaves through a dissolve carries `hold:`.

   FILM.holds declares the hold window of each card (the fraction of the segment after which only the background may
   move; gates/hold_gate.py). A card that leaves through a dissolve ends its row where the dissolve opens.
   FILM.hook* / title / close*   the copy the scene draws.   FILM.cursor   when the redrawn pointer is on screen. */
(function (root) {
  const T = root.TX, P = T.P, wt = T.wt, R = root.FOOT.REVEAL;

  // the typed question: line box + word ends measured with `extract_clips.py --word-ends`
  const RVQ = { lines: [[522, 982, 991, 1012]], sync: 'ask', tailPxs: 260,
    ends: [572, 632, 691, 730, 791, 854, 902, 935, 988] };
  // the click on Send: a short breath after the last typed glyph. The 52 real frames of the send (clip 'send', from
  // 15.05 s of the recording) then play at the speed they were recorded: the question lifts into its bubble, the
  // answer card arrives 1.45 s after the click and has settled when the still takes over
  const SEND = R.end(RVQ, T) + 0.3;
  const ANSWER_AT = SEND + 1.75;
  // the assistant reads the card aloud, so the card is up before its first word (vo_script.py: "pause" on the ask phase)
  if (ANSWER_AT > P.answer + 0.05) throw new Error('shots.js: the answer card settles at ' + ANSWER_AT.toFixed(2) + ' s, after the answer line starts (' + P.answer.toFixed(2) + ' s): lengthen "pause" on the ask phase in vo_script.py');

  // highlights in DOC px (pages) or source px (stills), keyed to a spoken word. On the notebook: the output row of
  // Part 2 while the filter is named (it starts just before its word and leaves on "counts"), then the row of Part 3,
  // which carries the figure, from the word that says it. On the answer card: an outline around the figure, and the
  // two lines of the sentence it opens, one rect per text line (rs).
  const HL = {
    nb: [ { id: 'flt', kind: 'mark', r: [28, 665, 243, 37], cue: ['nb', 'filters'], dt: -0.15, until: ['nb', 'counts'] },
          { id: 'late', kind: 'mark', r: [28, 1113, 601, 37], cue: ['nb', 'three'] } ],
    answer: [ { id: 'fig', kind: 'box', r: [534, 435, 41, 54], cue: ['answer', 'Three'], until: ['answer', 'Central'] },
              { id: 'ans', kind: 'mark', rs: [[592, 445, 623, 37], [546, 493, 457, 38]], cue: ['answer', 'regions'] } ]
  };

  root.FILM = {
    openEnd: P.nb,                          // the title card until here: the title->notebook dissolve ends on this cut
    close: P.close,                         // the closing card from here: the answer->close dissolve ends on this cut
    send: SEND,
    title: 'The Monday question',
    heroWord: 'question',
    subtitle: 'Asked where the data already is',
    caption: '',                            // a data tag above the title card's headline (#tCap). This film writes none there: the narrator says it over that card, and the hook card carries the tag (hookLabel). A film that tags its title card writes the tag text here
    hookKicker: 'Every Monday',
    // the old way: the question goes to a colleague, who answers a day later. It is the question the product is asked
    // in beat 05, word for word (the `ask` line of vo_script.py and the typed line of the recording): the title card
    // calls it "the same question", so the two may not differ by a word. It is the one string here that is also a
    // narration line, which is why qa.json lists it under text.exempt (QA row `text budget`)
    hookQuestion: 'Which regions missed their on-time delivery target last week?',
    hookReply: 'On it. I will have it by tomorrow.',
    hookLabel: 'fictional · synthetic data',   // film.json labels.synthetic_data: the data tag, on screen from the first beat
    closeKicker: 'From data the team already trusts',
    closeTitle: 'The answer comes before the first meeting.',
    closeSub: 'Acme Console',
    // move first, then hold (gates/hold_gate.py). The title card has said everything by "asked" and holds until its
    // dissolve opens (0.5 s before FILM.openEnd, the dur of the seams.json row). The close card is complete by the end
    // of the narration and holds through the tail while the credit lands. The opening card waives its hold in the
    // storyboard, in both of its beats: the question types to the end of the first line, and in the second the reply
    // streams in up to the word answer while the caption lane changes under the card to the end of the line.
    holds: [ { id: 'title', t0: P.title, t1: P.nb - 0.5, hold: 0.8 },
             { id: 'close', t0: P.close, t1: T.total + 3.6, hold: 0.7, bg: 1.0 } ],
    // the presenter's hand, redrawn from events.jsonl: recording second 13.7 plays from 1.35 s before the click, so the
    // pointer travels to Send while the last words are typed and its click lands on the frame the send plays from
    cursor: [ { t0: SEND - 1.35, t1: ANSWER_AT, src: 13.7 } ]
  };

  root.SHOTS = [
    // the notebook, whole and still. The page rests on Parts 1 and 2, scrolls one part down before "filters" and one
    // more before "region", so the part the analyst names is the upper one of the two in the band. At each stop both
    // edges of the band lie on white page between two parts (doc px, checked by `edges clean`)
    root.FOOT.withScroll({ t0: P.nb, t1: P.ask, clip: 'nb', run: 'notebook', y0: 0 },
      [ { hl: 'flt', y: 425 }, { y: 850, cue: ['nb', 'region'] } ], { HL: HL }),
    // the chat, one take in three clips. The question is uncovered word by word as it is spoken (the typed line is real
    // pixels; a plate lifts off it), then the real send plays, then the settled answer holds while it is read aloud
    { t0: P.ask, t1: SEND, clip: 'q', run: 'chat', reveal: RVQ },
    { t0: SEND, t1: ANSWER_AT, clip: 'send', run: 'chat', play: { at: SEND }, seam: true },
    // the shot's own contract (gates/spec_gate.py): words that may never show on its frames, the figure it must trace
    { t0: ANSWER_AT, t1: P.close, clip: 'answer', run: 'chat', seam: true,
      spec: { forbidden: ['TODO', 'lorem', 'placeholder'], claims: ['regions_over_target'], references: [] } }
  ];

  root.HL = HL;
})(typeof window !== 'undefined' ? window : globalThis);
