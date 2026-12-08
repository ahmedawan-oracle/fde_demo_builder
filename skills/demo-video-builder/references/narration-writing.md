# Narration writing - one spoken standard, a check before any speech is made, a recorded read-aloud (v5.3)

This is the one home for how narration is written. It holds the writing standard, the rules about what a line
may claim, the way a line is written for the voice and for the reader, and the tools that hold a script to all of
it: a check that runs before any speech is synthesized and again in QA, a sign-off that records that a person
read the script aloud, and a comparison for a script whose picture is already cut. Fictional examples only
("Acme").

| Piece | When | What it does |
|---|---|---|
| `python narration_lint.py` | on every draft, before any speech is synthesized | reads `vo_script.py` and lists what cannot be spoken, what breaks the glossary, and every device and cadence finding, line by line |
| `python narration_lint.py approve --by "<name>"` | after a person has read the script aloud | writes `vo/script_approval.json`, bound to the exact words (a script file other than `vo_script.py` gets a record of its own) |
| `python narration_lint.py --against OLD_vo_script.py` | revising a script whose picture is cut | lists every broken lock: cue words, length, figures, names, sentences |
| `gates/narration_gate.py` | QA | `narration lint`, `narration devices`, `narration terms`, `narration signoff` |

`narration_lint.py` sits beside the voice generator. It uses the standard library only, synthesizes nothing and
sends nothing anywhere. On the shipped Acme sample (7 phases, 120 words) one run takes about a second.

## 1. The standard

Narration is one person telling a colleague what happened and what the product did, with the screen in front of them. It is not a trailer, not an advert and not a row of captions.

### The test

Read every line aloud, in order. A line passes when a product specialist would say it to a customer across a table without feeling silly, and without sounding like a form being read out.

There are two ways to fail, and fixing one must not produce the other.

- **Advert cadence.** Clipped fragments, slogans, "not this, that", three beats and a product name. It sounds like a social post.
- **Memo cadence.** One flat fact per sentence, every sentence the same shape, lists cut in two, "It also...", "That happened...", or a whole beat poured into one long comma chain. It sounds like a log, or like minutes being read.

A rule of thumb: a sentence for a fact, a beat for an action, and one signature line a film.

### How to tell it

1. **Say who did what.** A line that makes a claim (what the product did, who decides, what changed) is a whole sentence with a subject and a verb. Name the real actor: "the platform connects", "the agent flags", "the planner approves". A plan does not phone anyone, so say "the plan is to call two hundred customers". Do not give the viewer the product's job ("Now add the data", "Now match the two lists") or leave a caption where a sentence belongs ("In the chat, expert mode.", "Approved.").

2. **Join causes, separate actions.** Link cause to effect with *so*, *because*, *but*, *which*, *when*, *while*. Keep a short list in one sentence, and let two facts about the same thing share a sentence. Give parallel actions, steps or cases a short sentence each, with its own verb. Vary the shape: do not start three sentences running with "It" or "This", do not give every fact a sentence of its own, and do not chain a whole beat together with commas and "and".
   - Flat: "Its load went above one hundred eighteen percent of its rating. That happened on nine evenings. It also serves two hundred twelve homes."
   - Told: "Two hundred twelve homes depend on this transformer. On nine evenings in the last three weeks, its load went above one hundred eighteen percent of its rating."
   - Chained: "The first agent logs the fault, and the second orders the part, and the third books the crew, and the fourth tells the customer."
   - Told: "The first agent logs the fault. The second orders the part. The third books the crew. The fourth tells the customer."

3. **Introduce a thing before it acts.** The first time a screen, an assistant or a person appears, the line says what it is: "She types the question into Acme Assistant, the platform's chat." Name anything a pronoun could confuse: "the plan holds flight eight eighty", not "hold it". If the script holds no fact to introduce it with, flag it for the author; do not invent one.

4. **Use the plain word for the fact.** Say the fact, not a figure of speech for it: "the pump's vibration has risen for three days", not "the pump has been crying for help". If a literal-minded listener would have to translate a phrase, say the plain thing. Say trade shorthand and letter-names in full once: "a late inbound flight".

5. **Short beats carry facts and actions, not claims.** A short line is right when the beat is the meaning: a time and place that matter to the story ("Six in the morning, forty minutes before the first departures."), a step in a drill, a number that needs its own breath, a turn in the scene ("That part stays the same."), a status the product reports while a clock runs, a line a person in the scene would really say ("Copy that. The crew is on its way."). A short line that carries a claim is a slogan: "No guesswork.", "One platform. Zero silos.", "Not more dashboards. Answers." Scenery for mood ("Dawn at the depot.") is not a fact: a line spoken over b-roll carries what the footage stands for, such as today's baseline, the time and place, or what is at stake.

6. **Contrast only what the film has shown.** "Not X, Y" is earned when the viewer has just seen X, or does X today, and both halves carry information. A plain statement of who decides is earned: "Acme Assistant does not decide. The duty manager approves every plan." Say it where the film shows the approval; do not save it for the close. So is an honest concession: "The quarter still missed. But now the board pack says why." Give a contrast room: its own sentence or pair of sentences, not a clause that arrives mid-breath. If nobody claimed X, state Y.

7. **Claim what the film shows, and say whose fact it is.** "A bank", "many vendors", "often" and "this repair" are more credible than "every", "always", "never" and "the most advanced". Cut a salesman's emphasis: "every single", "truly", "simply". A sweeping claim about the world stays only with a source. A statement of scope, or of a rule the product enforces ("no order goes out until the planner approves"), stands when the film shows it. Keep the owner on a fact: "At Acme Utilities, an overloaded transformer is usually found when it fails" is one customer's fact; without the name it is a claim about every utility. Every time or speed claim says what it is compared with, like for like: "today that takes about twenty-five minutes by phone and spreadsheet". When the only comparison the facts support is the customer's own past, say that much: "eleven days earlier than before". If the script has no baseline at all, flag it; do not invent one. Softening a claim changes a fact, so the person who owns the facts confirms it.

8. **Numbers the ear can hold.** Two figures in a sentence are comfortable and three are the limit; a pair such as "nine of forty-six" counts as one, and a flight number or an asset tag counts too. When two pairs must share a sentence, give the second its own clause: "nine of the forty-six passengers make the connection, and so do fourteen of their sixty-one bags". When a before and an after are compared, keep the base in both ("nine of forty-six", later "forty-four of forty-six") so the ear can compare them; vary the sentence, not the facts. A list of more than three product names or labels goes on screen. The voice names up to three and says what they are for; it does not announce a count the viewer has no reason to keep ("its six kinds of entry", "all seven parts"). Say the unit. Decide once how an identifier is spoken ("eight eighty" or "eight eight zero") and keep it. The spoken number is the number on screen.

9. **The product's words stay the product's.** A typed question is spoken exactly as typed, and everyone who names the same thing afterwards uses the same name for it. An answer read aloud gets verbs: a label and a colon ("Likely cause: a worn bearing") are for the eye. Use the verb a person would use ("the nine alarms come from one pump", not "nine alarms are one pump"), and turn a label into a clause ("each one needs approval"). Keep it brisk, in short sentences, with the same figures in the same order as the screen: "The plan holds flight eight eighty for six minutes and moves it two gates closer." People in the film speak like their job; none of them speaks marketing.

10. **End on what changed.** The close goes back to what the opening set up and says what changed for the customer, as a sentence: "This one was found while it was still working, and replaced as planned work." A measured time is proof, not the ending. Say it where the answer appears, baseline first and result last: "By phone and spreadsheet this takes about twenty-five minutes. In the recorded run, the plan was ready in forty seconds." The last line says something new; it does not repeat a line or a figure the viewer has just heard. Let the end card carry the product name. One signature line may follow in a film that needs one; a bare product name as the last spoken word adds nothing. A pitch has no event to end on. The team speaks in its own voice to the person watching ("we stay for ninety days", "you keep the code"), not about itself from a distance ("the engineers of Acme Field Team work inside the customer's team"), and it ends on what the viewer keeps and a plain invitation: "If that is worth a conversation, book a meeting."

11. **Turns yes, run-ups no.** A turn tells the viewer where they are now and is useful: "Back on the asset map, ...", "At six that morning, ...", "Take one transformer.". A run-up only announces that something is coming: "Picture this", "Here is the thing", "Now for the clever part". Cut run-ups. Do not follow a fact with a line that tells the viewer how to feel about it. The narrator does not ask a question and answer it in the next breath; people in the film may ask real ones.

12. **Write for the mouth.** No dashes, brackets, slashes or symbols. Numbers and letter-by-letter names are written as they are said. No page syntax: "in which", an inverted sentence ("Alongside them are ..."), a chain of "that" clauses. A sentence over twenty-six words is split at a joint, never chopped into fragments. The point of the film gets a sentence of its own; it is not tucked in after "and". Every line makes sense with the eyes closed: "operations like this one" points at a picture the listener may not be watching.

13. **Never trade a sharp line for a vague one, and never keep a slogan because it is short.** If a rewrite carries less information than the original ("This needs attention" for a line that said what needed attention), say the specific thing. The same goes for a result: "most" for forty-four of forty-six is the vaguer line, so say "nearly all" or the figure. If the original carried none ("Nothing is left to chance."), cut it or put the fact behind it in its place. A repair nobody would say aloud is worse than the line it replaces. Hold the length too: a revision that adds words takes them out somewhere else.

### Devices and how many a film may hold

The register is set in the film's brief. These are ceilings, not targets, and a device inside its limit still has to pass the read-aloud test. A film that uses none of them is not too plain.

| Device | boardroom | product | showreel |
|---|---|---|---|
| Run of short verbless beats by the narrator (never more than three in a run) | 1 | 2 | 2 |
| Verbless line that carries a claim (a slogan); a showreel may keep one as its signature | 0 | 0 | 1 |
| "Not X, Y" contrast, in any form (never in neighbouring lines) | 1 | 2 | 2 |
| Three parallel beats of three words or fewer ("Faster. Safer. Simpler.", "We connect. We predict. We deliver.") | 0 | 1 | 1 |
| Narrator question answered by the narrator | 0 | 0 | 0 |
| Sentences after the outcome sentence in the close | 1 | 1 | 2 |

Every narrating voice counts together. Lines spoken by people in the film, typed questions and the product's own answers are outside these counts. A sentence of four words or more with a subject and a verb ("The second orders the part.") is not a beat. A statement of who decides that is built as a denial and then the person who does decide counts as a contrast, and so does an honest concession. A positive statement on its own ("The decision stays with the duty manager.") does not, nor does a plain negative statement of fact ("A vibration alarm is not a failure."), and a before and after with figures is a baseline, not a contrast. In a pitch, the sentence about what the viewer keeps is the outcome sentence; the terms of the offer and the invitation are what may follow it.

### When the picture is already cut (locked mode)

The picture is keyed to spoken words and every line has a time slot, so a revision is a different job from a draft.

a. Every cue word stays: the same word, in the same order, at the same occurrence in its line.
b. Every line holds its length: within ten percent of its word count, or within two words for a line under twenty words. The real test is the synthesised clip against its slot.
c. Names, numbers and the way they are spoken do not change.
d. A line keeps its number of sentences when the film's subtitles are built one per sentence.
e. No fact is added.
f. **Do not patch.** If the only fix that fits is a line nobody would say, leave the original and flag it for the next re-cut. A clumsy repair is worse than the line it replaces.
g. A line that already meets the standard is left exactly as it is.

### Order of work

Draft, check, read aloud, sign off, then synthesise and key the picture. Free rewriting, by the author, a colleague or any rewriting tool, belongs before sign-off, where it can break nothing. After the picture is keyed, every change goes through locked mode. The automatic check counts devices and catches broken locks; it cannot hear. A person reads the script aloud before sign-off, every time.

## 2. Each failure the check names, before and after

The ids are the rule names the check prints. One film is used throughout: Acme Water, whose maintenance planner
finds a failing pump in Acme Console before a street loses pressure.

### Advert cadence (counted against the register's budget)

| Rule | Before | After |
|---|---|---|
| `fragment_run` | "The pump is back. Same alarm. Third callout." | "The pump is back with the same alarm, on its third callout this month." |
| `slogan` | "The planner has the list. No guesswork." | "The planner sees which pump the alarm belongs to before she sends a crew." |
| `slogan` ("many, one") | "Nine stations, one console." | "All nine stations report to one console." |
| `contrast_pair` | "This is not a dashboard. It is a decision." | "Acme Console ranks the pumps, so the planner can decide which crew goes first." |
| `triad` | "Detect. Rank. Repair." | "Acme Console detects the fault and ranks it, and the crew repairs the pump." |
| `self_question` | "So what changed? The crew saw the fault early." | "This time the crew saw the fault early." |
| `stacked_close` | "The district kept its pressure. Planned. Calm. Acme Console." | "This time the pump was repaired as planned work, and the district kept its pressure." The end card carries the name. |
| `echo_line` | "The crew replaced the bearing before the pump failed. And that matters." | "The crew replaced the bearing before the pump failed, so no street lost pressure." |
| `run_up` | "Now for the clever part." | "Back on the station map, pump forty-one is green." |
| `hype_word` | "A powerful engine unlocks seamless insight." | "Acme Console reads each vibration sensor once a minute and marks a pump amber when the trend rises." |

A contrast that is earned stays, inside its budget. "Acme Assistant does not decide. The planner books the crew."
is a statement of who decides, and "The pump still failed that week. But now the log says why." is a concession:
both are earned, and each counts as one contrast. A plain negative statement of fact ("A vibration alarm is not a
failure.") is not counted.

### Memo cadence, writing for the mouth and the pitch (always a warning)

| Rule | Before | After |
|---|---|---|
| `same_start` | "It moves the crew to station four. It orders the bearing. It tells the planner." | "The plan moves the crew to station four and orders the bearing, and the planner sees both on her list." |
| `flat_run` | "The map shows nine pumps in red. Pump four has run hot for two days. Its vibration rose again on Thursday night. The planner opens the work order." | "Nine pumps are red on the map. Pump four has run hot for two days, and when its vibration rose again on Thursday night the planner opened a work order." |
| `backfill` | "The map shows three hundred pumps. It also shows two hundred valves." | "The map shows three hundred pumps and two hundred valves." |
| `comma_chain` | "Acme Console reads the sensors, and it ranks the pumps, and it opens a work order, and it tells the crew." | "Acme Console reads the sensors and ranks the pumps. Then it opens a work order, and the crew hears about it on the radio." |
| `page_syntax` | "It builds a model in which each pump is tied to its station." | "It builds a model that ties each pump to its station." |
| `label_colon` | the answer voice reads "Likely cause: a worn bearing. Held for the planner: two orders." | "The likely cause is a worn bearing. Two orders are held for the planner." |
| `third_person_pitch` (a pitch) | "Acme planners sit with the customer's dispatchers. The rota they build is handed to the customer. When they go, the customer runs it alone." | "Our planners sit with your dispatchers. You run the rota we build together, and you keep it when we go." |
| `no_ask` (a pitch) | the pitch ends on "You keep the rota when we go." | it ends on "If you want to see it on your own routes, ask for a trial week." |
| `close_on_stopwatch` | the film ends on "In the recorded run the list was ready in forty seconds." | that line moves to where the list appears, and the film ends on "This time the pump was repaired as planned work." |
| `few_joiners` | eight sentences, one fact each, and none of them holds *and*, *but*, *so*, *because*, *which*, *when* or *while* | two or three of those facts are joined to the fact they explain |

`flat_run` and `same_start` leave parallel actions alone: "The first agent logs the fault. The second orders the
part. The third books the crew. The fourth tells the customer." is told the way rule 2 asks, and is not reported.
`same_start` counts the pronouns It, This, That, They, There, He, She and We, and nothing else.

### Checked in every voice

| Rule | Before | After |
|---|---|---|
| `breath` | one sentence of thirty words about the map, the pump, the alarm and the crew | two sentences, split where *so* or *and* joins them |
| `number_load` | "On five nights in two weeks the flow fell below sixty percent at four of the nine pumps." | "At four of the nine pumps the flow fell below sixty percent. It did so on five nights in two weeks." |
| `unspeakable` | "Pump 41 is at 64% (peak) - check the SQL." | "Pump forty-one is at sixty-four percent, its peak. Check the S Q L." The caption keeps "Pump 41", "64%" and "SQL". |
| `glossary` | "ADC shows the map." | "Acme Data Cloud shows the map." After that line, "the platform" is allowed. |
| `absolute` | "Acme Console is the fastest way to find a failing pump." | "In the recorded run, Acme Console listed the failing pumps in forty seconds." Or the line stays and `claims.json` lists it with its source. |

## 3. The three registers

The register is asked in the brief and written to `film.json` `register`. It sets the device budgets here, and
the same key sets how much motion the picture uses (`motion-register.md`).

| Register | Right for | What it allows |
|---|---|---|
| `boardroom` | executives, finance, regulators, a customer's leadership: people who read a slogan as a reason to doubt | whole sentences. No slogan, no triad, no narrator question, no echo line. One run of beats, one contrast, one line after the outcome |
| `product` | a walkthrough or a proof film for the people who use or buy the product. The default when the key is absent | two runs of beats, two contrasts, one triad, one line after the outcome. No slogan, no narrator question, no echo line |
| `showreel` | an event loop, a pitch, a social cut, where the film has seconds to be noticed | two runs of beats, two contrasts, one triad, one slogan as its signature, one echo line, two lines after the outcome. No narrator question |

Run-ups, hype words and a question the narrator answers have a budget of zero in every register. A showreel is
not asked to use its allowance: a pitch written in plain sentences passes as a showreel too. When a film will be
cut down for a second audience, write it to the stricter register of the two.

A pitch is named by `film.json` `"genre": "pitch"`, in any register. A pitch has no event to end on, so two
warnings ask what rule 10 asks. `third_person_pitch` has two cases: the narrator says "the customer" or
"customers" three times or more and never "you" or "your"; or the narrator never says "we", "our" or "us", so the
team does not speak in its own voice. `no_ask` is raised when the last narrator phase holds no invitation (book,
talk, meet, call, ask, see, try, start, contact, visit). A showreel that is not a pitch (an event loop, a social
cut) does not get either warning.

## 4. What the film may say

These rules are about substance. The check cannot test most of them; the wording sheet and the claims gates
(`claims-and-wording.md`) test some, the storyboard check holds a product beat to its problem, its result and the
sourced "today" line (`story-structure.md`), and a person reads for the rest.

1. **Name the screen and why it is up.** When a product screen appears, the line says what it is before it reads
   anything off it. Before: "Nine pumps at risk, four warnings in five right." After: "This is the risk page in
   Acme Console. It marks the nine pumps most likely to fail, and on last winter's records four of its five
   warnings were followed by a failure."
2. **The problem before the capability.** Every product beat says what is wrong before it says what the product
   does. Before: "Acme Console reads four systems at once." After: "Four systems each hold a part of this pump's
   history, and none holds the whole of it. Acme Console reads the four and shows one record for the pump."
3. **One sourced "today" sentence, never an unsourced duration.** Say in one plain sentence how the work is done
   now, with a source the brief lists. Before: "Today this takes most of a shift." After: "Today the planner
   learns of a failing pump when a resident reports low pressure, as the district's own procedure describes." A
   duration needs a source of its own.
4. **The outcome in the customer's own terms.** The close says what the customer gains, in the word they use for
   it. A measured time is proof and belongs where the answer appears. Before: "A leak found in forty seconds."
   After: "The pump was repaired as planned work, and the district kept its pressure."
5. **Concede what already works.** Say what the existing system or team does well, then name what is left.
   "The alarm itself is reliable. What it cannot say is which pump will fail next." If the line must get shorter,
   shorten something else.
6. **People decide and the system points.** The product ranks, flags, prepares and recommends; a named role
   approves, releases and decides. Before: "The agent dispatches the crew." After: "The agent drafts the work
   order, and the planner sends it to the crew."
7. **Credit a capability only with what the recorded build does.** A line about a mechanism is spoken over the
   take that shows it. If the take shows three analysis steps and no optimisation step, the line names the three
   steps. A capability that is stated and not shown is said as a statement, and the screen says so.
8. **Figures and their order follow the recorded take.** Record the take first. The answer lines are then
   written from what the take shows, with its figures in the order of the screen. When a take is recorded again,
   the words are brought into line with it; the take is not edited to fit the words.
9. **A list of more than three goes on screen.** The voice names up to three and says what they are for; the
   screen carries the rest. The voice does not announce a count the viewer has no reason to keep. A sentence
   holds two figures comfortably and three at most, with a pair counted as one (rule 8), and a table is left to
   the screen.
10. **Every pronoun names its thing.** "The planner sends it" is read as sending whatever was named last. Say
    "sends the work order".
11. **Sentences that stand alone.** A cut-down keeps whole sentences. A sentence that leans on "it" or "that"
    from the sentence before cannot be kept alone, so the lines a short cut will need name their subject.

## 5. Voices and their jobs

| Voice | Job | Lines |
|---|---|---|
| narrator | tells the story, makes the turns, says what each screen is, speaks the close | whole sentences; every device budget counts this voice |
| a person in the film | asks the typed question exactly as typed; states the problem or the decision in the first person | short, in the words of the job; never explains the product |
| the product's answer | reads what the product showed: the headline of the recorded answer, shortened, with its caveat | the product's own facts in short sentences with verbs, the figures in the order of the screen; never a new claim |
| a character, optional | one or two lines from the field | a line a person on a radio would really say |

A voice change marks a job, not variety: a film with one job to do has one voice. When one voice reads more
slowly than the rest, give it fewer words; do not speed it up.

Tell the check which voices are not the narrator: `qa.json` `narration.verbatim_voices` lists the people, the
typed questions and the product's answers. Their lines are outside the device counts and the cadence warnings,
and inside every other check. One warning reads them: `label_colon`, for an answer line made of a label, a colon
and a value with no verb. Such a line is for the eye; read aloud, the answer gets a verb. A question is never
touched.

When the key is absent, the voice with the most words is taken as the narrator and every other voice as
verbatim; the report says which voice it took. A list that names none of the script's voices (one copied from
another film) is read the same way, with a warning to correct it. With `"verbatim_voices": []` every voice
narrates. When one voice reads a typed question as well, say in the line that it is a question somebody asks
("The planner types her question into Acme Console. Which pumps will fail this month?"); the check then reads
it as a real question and not as the narrator answering herself.

## 6. Spoken form and display form

Every line exists twice: as the voice reads it and as the viewer reads it.

- `text` in `vo_script.py` is written for the voice. Numbers are words, the way they are said ("forty-one", "six
  ten", "valve V two twelve"). An abbreviation is written the way the engine needs it, which is often letter by
  letter ("S Q L") and sometimes not; test it, then record it.
- `caption` on the same phase is the display form of the line ("Pump 41", "SQL"). `tools/wording_sheet.py` and
  the claims gates read it: a figure in a caption is covered by what covers its spoken line. No check compares
  the figures of a caption with those of its text, so read the two side by side on the wording sheet. The
  burned-in captions are built from the spoken words and take their display spellings from
  `scenes/captions.json` (`captions-and-overlays.md`).
- `glossary.json` (template `templates/glossary.example.json`, named by `film.json` `glossary`) locks the names:

```json
{
  "terms": [
    {"name": "Acme Data Cloud", "short": "Data Cloud", "after_first": ["the platform"],
     "never": ["ADC", "Acme DC"], "say": "Acme Data Cloud", "display": "Acme Data Cloud"}
  ],
  "spoken": {"SQL": "S Q L", "API": "A P I"},
  "retired": ["instantly"]
}
```

| Key | Meaning | What the check does with it |
|---|---|---|
| `name` | the full name, said on first mention | a `short` or `after_first` form before the first full name fails |
| `short`, `after_first` | forms allowed once the full name has been said | counted from the first full name, whoever says it |
| `never` | forms that are banned everywhere | fails as a whole word, in any case, and letter by letter ("A D C") |
| `say` | what the voice reads when the engine needs another spelling than the name | the name in its display spelling fails, unless `pronunciation.json` covers it (below); the `say` spelling passes |
| `display` | what captions and screens show | read by the caption and screen gates |
| `spoken` | a written abbreviation and the spelling the voice needs | the written form in a spoken line fails, unless `pronunciation.json` covers it (below) |
| `retired` | words a review has ruled out | fail in narration here, and in captions and on screen in `screen terms` |

- `pronunciation.json` (see `voice-check.md`) holds what was learned about each voice: `say` spellings and
  `bad_initial`, the words a voice garbles when they open a line. The generator sends each whole-word use of a
  written form in `say` in its spoken spelling, and the check reads each line as it is sent. So a written form
  that `say` lists for the voice of the line (the `all` block, or the block of that voice by role or by voice id)
  is not a finding: the line keeps the written form and the captions show it. The generator does not apply the
  glossary, so a form that only `glossary.json` lists (`spoken`, or a term's `say`) still fails, and the message
  names both ways out: write the spoken spelling in the line, or list the form under `pronunciation.json` `say`.
  A phase whose first word, as it is sent, is a `bad_initial` word fails; the fix is another word in front.
- Decide once how an identifier is spoken and keep it. The check for a revision treats "eight eighty" and "eight
  eight zero" as two different figures.
- When a reviewer rules a word out, add it to `retired`. The list then stops the next draft, and the next film,
  from bringing the word back.
- Choose `short` and `after_first` forms that the film uses for nothing else. In a film about a railway "the
  platform" is also a place, and the check cannot tell the two apart.

## 7. Fitting a line to a slot and a film to a cap

A line that is too long for its slot, or a film that is over its cap, is fitted in this order. `python
tools/budget.py` prints the same order with the seconds each step saves.

1. **Cut or merge lines.** Two neighbouring phases of one voice merged into one lose a gap and no word. Then cut
   a sentence that says earlier words again.
2. **Move a line to the screen.** The tool proposes a sentence that lists more than three things, or carries
   more than two figures. Such a sentence becomes a card or a label, and the voice says the one thing that
   matters about it.
3. **Shorten pauses and the tail.** The tool goes no lower than 0.3 s for a pause, 0.2 s for the gap between
   phases and 2.0 s for the tail.
4. **Raise the rate, by 5 percent at most.** Beyond that the voice sounds rushed, and the line needs fewer words.

A revision that adds words takes them out somewhere else. A line that gets longer or shorter shifts every cut
after it, unless the pause that follows takes up the difference. Work out what a rewrite costs before it is
voiced.

## 8. The order of work

1. **Draft** the script in `vo_script.py`. Rewrite freely: the author, a colleague or any rewriting tool may
   change anything at this stage, because nothing is keyed to the words yet.
2. **Check**: `python narration_lint.py`. Fix every fail. Read every warning; each one is a line to listen to.
   `python tools/budget.py` says at the same stage whether the script fits the film's cap (section 7).
3. **Read aloud**, in order, to another person or to an empty room. Mark every line the mouth trips on and every
   line that sounds like an advert or like minutes, and rewrite it. Run the check again.
4. **Sign off**: `python narration_lint.py approve --by "<name>"`. The record holds a fingerprint of the words,
   so any later change makes it stale.
5. **Synthesise** the voice. In a project whose `qa.json` carries a `narration` block the generator runs the same
   check first and refuses a script that fails it; without the block it prints the count and carries on
   (`takes-and-revoice.md`).
6. **Key the picture** to the spoken words.

After step 6 the script is locked: set `"mode": "locked"` in `qa.json` `narration`, keep a copy of the script the
picture was cut to, and take every change through `--against` (section 9).

### The sign-off

```
python narration_lint.py approve --by "<name>" [--note "read aloud on the review call"]
python narration_lint.py approve --by "<the agent's run>" --delegated
```

`approve` runs the check first and refuses a script with a fail. It writes `vo/script_approval.json` with
`fingerprint` (sha256 of every scene, phase, voice and text in order, white space collapsed), `by`, `mode`
(`human` or `delegated`), `note`, and one fingerprint per scene so that a check of one scene still matches.
`--delegated` records a run in which nobody read the script aloud. It never stands for a person:
`require_signoff: "require"` does not accept it. `--by` names the person who read the script aloud.

The record is kept per script file. `vo_script.py` has `vo/script_approval.json`. Any other script file has its
own, named after the file: `python narration_lint.py approve vo_script_ja.py --by "<name>"` writes
`vo/script_approval.vo_script_ja.json`, which also carries `script`. Signing a second-language script leaves the
sign-off of the source script in place, and the generator and `tools/revoice.py`, run with `--script`, ask for
that file's own sign-off (`second-language.md`).

| `qa.json` `narration.require_signoff` | missing, stale or delegated sign-off |
|---|---|
| `"off"` | not looked at |
| `"warn"` (the default once the block exists) | `narration signoff` passes with `warn:` |
| `"require"` | `narration signoff` fails |

## 9. Revising a script whose picture is cut

```
python narration_lint.py --against vo_script_cut.py [--scenes-dir scenes]
```

`vo_script_cut.py` is the script the picture was cut to. The cue words are read from the scene sources: every
`wt('phase', 'word')`, `wt("phase", "word", 2)`, `cue: ['phase', 'word']` and `until: ['phase', 'word', 2]` with
a literal phase and word, in `scenes/` (not in `scenes/lib/`), and the same calls inside `seams.json` and
`reveals.json`. A call whose word or occurrence is computed cannot be read and is listed as a note.

| Finding | What it means for the film |
|---|---|
| `cue_gone` | the word a picture event waits for is no longer spoken in its phase; the event falls back to the start of the phase |
| `cue_order` | the cue words of a phase are spoken in another order, so the picture events swap places |
| `cue_occurrence` | the same word is now also spoken earlier, or an earlier one was removed: the event lands on another place |
| `length` | the word count moved by more than 10 percent, or by more than 2 words in a phase under 20 words. The finding gives the change in seconds from an estimate |
| `sentences` | the number of sentences changed, in a film that builds one subtitle line per sentence (`"keep_sentences": true`) |
| `figure` | a figure was added, dropped or is spoken another way. A bare "one" is ignored, because it is usually a pronoun |
| `glossary_term` | a glossary name is said more or less often |
| `phase_added`, `phase_removed`, `phase_order`, `speaker` | the structure of the script changed |
| `cue_unknown` (a warning) | a cue the scene sources name is not spoken in the old line either: the cue list and the old script do not match |

The length in seconds is an estimate: letters spoken at 0.065 s each, 0.38 s per sentence end and 0.15 s per
comma. On recorded narration at ordinary rates such an estimate is off by about 7 percent a line. The
synthesized clip against its slot is the real test.

In locked mode a plain `python narration_lint.py` also checks that every cue word is still in the text of its
phase (rule `cue`), so a lost cue is found before any speech is made. A second-language script is not checked
that way, and the run says so in one line: a script given with `--lang`, or a script file other than
`vo_script.py` that a `film.json` variant names. Its cues are placed by its language clock, not by its words
(`second-language.md`). So do not pass `--lang` for the film's own script in locked mode.

Voice a locked revision with `python tools/revoice.py <scene> --hold`: only the changed lines are sent and every
later start is kept (`takes-and-revoice.md`). `python qa_film.py --profile words` then runs the narration, claims,
label and text gates again without the picture gates; it is not the full run.

**Do not patch.** A revision under these locks sometimes has one fix that fits and that nobody would say. The
opening "The pump is back. Same alarm. Third callout." has cue words on "Same" and "Third", so it cannot become
one sentence without moving them. "It has the same alarm on a third callout." keeps both cues and the
length, and no planner would say it. Leave the original line, add a waiver with the reason, and flag the line
for the next re-cut. A line that already meets the standard is left exactly as it is; a locked revision changes
only what is plainly broken.

## 10. The check

```
python narration_lint.py [vo_script.py] [--scene NAME] [--register R] [--lang CODE] [--project DIR] [--json]
```

Exit codes: 0 clean, 1 findings, 2 usage. The project is the folder of `vo_script.py` unless `--project` names
it. `--scene` limits the run to one scene or placed segment; `--register` overrides `film.json`; `--lang` names
the language of the script (`ja`, `pt-BR`) when it is not English.

### How the text is read

- A sentence ends at `.`, `!` or `?`. Consecutive phases by one voice are one text; a phase that ends on a colon,
  a comma or a semicolon runs on into the next.
- A *beat* is a narrator sentence of three words or fewer, or one of four to twelve words with no verb. A
  sentence of four words or more with a subject and a verb is never a beat.
- "No verb" is decided from a built-in list of auxiliaries and about six hundred common verbs with their forms,
  read with the words around them. The regular past of a verb the list does not hold is read from its ending ("discussed"). A
  rare verb can be missed in the present tense, and a noun that is also a verb can be misread. The remedy is a
  waiver.
- A bare product name that ends the film is the sign-off. It is not counted as a beat or a slogan; it counts as
  one line after the outcome sentence, and it gets a warning that the end card can carry the name.

### Configuration

All of it is optional. `qa.json`:

```json
"narration": {
  "mode": "draft",
  "verbatim_voices": ["planner", "assistant"],
  "budgets": {"contrast_pair": 1},
  "waive": [{"rule": "slogan", "phase": "close", "reason": "the customer's own tag line, kept at their request"}],
  "require_signoff": "warn",
  "keep_sentences": false
}
```

| Key | Values | Meaning |
|---|---|---|
| `mode` | `"draft"` \| `"locked"` | locked: the picture is keyed; a plain run also checks the cue words |
| `verbatim_voices` | list of voice names | the voices that are not the narrator |
| `budgets` | `{device: n}` | overrides one number of the register's table |
| `waive` | `[{"rule", "phase", "reason"}]` | a finding the author keeps. `phase` is a phase name, `scene/phase` or `"*"`. A waiver needs a reason; a waived finding is reported as `warn:` and counted; a waiver that matches nothing is reported (one for a finding of section 9 is looked at only by the revision check) |
| `require_signoff` | `"warn"` \| `"require"` \| `"off"` | section 8 |
| `keep_sentences` | `true` \| `false` | section 9 |

Also read: `qa.json` `banned_phrases` and `absolutes`; `film.json` `register`, `genre`, `glossary`, `labels`,
`status` and `variants`; `glossary.json`; `pronunciation.json`; `claims.json`.

### What it finds

Devices, counted for the narrator against the register (boardroom / product / showreel). Over a budget every
instance is a fail, so the author chooses which to keep.

| Rule | What it finds | Budget |
|---|---|---|
| `fragment_run` | two or more beats in a row. A run of more than three always fails | 1 / 2 / 2 |
| `slogan` | a verbless line that opens with no, not, never, zero, just, only, same, one, every, all, fewer, more, less, better, faster or smarter; "From X, to Y"; a line that ends ", not ..."; a count followed by "one ...". A showreel may keep one as its signature | 0 / 0 / 1 |
| `contrast_pair` | a sentence with *not* (also *isn't*, *doesn't*), *no longer* or *never* followed by one that starts It is, This is, That is, They or Now; "not just", "not only", "not merely", "more than just", "rather than", "instead of"; a full sentence that ends ", not a week"; a statement of who decides ("does not decide", "never approves", "does not make the call"); a concession ("still ..." followed by "But ...", or "still ..., but now ..."). Two in neighbouring phases always fail | 1 / 2 / 2 |
| `triad` | three beats in a row of three words or fewer ("We connect. We predict. We deliver."); a verbless "A, B and C" | 0 / 1 / 1 |
| `self_question` | one narrator question that the narrator answers in the same phase or the next | 0 / 0 / 0 |
| `stacked_close` | sentences after the last full sentence of the close, the sign-off among them | 1 / 1 / 2 |
| `echo_line` | six words or fewer, "It is ...", "That is ...", "And that matters.", after a longer sentence, with no name and no figure | 0 / 0 / 1 |
| `run_up` | a sentence that opens with imagine, picture this, what if, here is the thing, meet, enter, let's, now watch, welcome to, introducing, now for | 0 / 0 / 0 |
| `hype_word` | seamless, effortless, powerful, robust, revolutionary, game-changing, cutting-edge, next-generation, world-class, unlock, unleash, supercharge, transform, reimagine, empower, elevate, harness, leverage, journey, magic, at your fingertips, single pane of glass, breakthrough, stunning, incredible, amazing | 0 / 0 / 0 |

Not counted: two or more questions in a row; a question the line says somebody asks or types; a plain negative
statement of fact with no "It is ..." after it ("A vibration alarm is not a failure."); ", not twenty minutes"
(a baseline with a figure); a verbless line that opens with a time ("One in the morning, two hours before the
first train.", "Just before six, at the east gate.") or with a count of two words or more ("One hundred and
four homes."); a day, a time and a place ("Tuesday, six ten, depot four."), which hold a figure and are not a
triad; a hype word inside a product name of the glossary; "transformer"; "the wiring harness"; "the leverage
ratio".

Warnings, never a fail:

| Rule | What it finds | Read in |
|---|---|---|
| `same_start` | three or more sentences in a row open with the same pronoun: It, This, That, They, There, He, She or We ("It's" opens with It). A parallel list ("The first ... The second ...", "Some ... Some ...") is not counted | the narrator |
| `flat_run` | four or more sentences in a row of five to twelve words, none with a joining word (and, but, so, because, which, when, while, as, although, since, then, or, if) and none with a colon | the narrator |
| `backfill` | a sentence that opens "It also", "That happened", "This happened", "That was", "There is also", "There are also" or "Also," | the narrator |
| `comma_chain` | a sentence of more than twenty words that joins three or more actions with commas and "and" | the narrator |
| `page_syntax` | "in which", "of which", "whereby", "the former", "the latter", "Alongside them are", or three "that" clauses in one sentence | the narrator |
| `label_colon` | a line made of a label, a colon and a value, with no verb. A question is never touched | the verbatim voices |
| `third_person_pitch` | "the customer" or "customers" three times or more, and never "you" or "your"; or never "we", "our" or "us", so the team does not speak in its own voice | the narrator, in a pitch only (`film.json` `"genre": "pitch"`, any register) |
| `no_ask` | the last narrator phase (with the phase before it, when the last one is, or opens with, the sign-off) holds none of book, talk, meet, call, ask, see, try, start, contact, visit | the narrator, in a pitch only |
| `close_on_stopwatch` | the last sentence before any sign-off holds a measured time or a speed: a figure in milliseconds, seconds, minutes or hours; or one in days, weeks, months or years that a measuring word brings in (in, within, inside, under, from, down to, takes, took; "to" when a "from" stands before it) or that faster, sooner or earlier follows. A named period is left alone: "the ninety days", "four weeks on one site", "for six weeks", "after ninety days" | the narrator |
| `few_joiners` | eight or more sentences, and fewer than one in four holds a joining word | the narrator |
| `signoff_name` | a bare product name is the last spoken line: the end card can carry the name | the narrator |

Every voice:

| Rule | What it finds | Level |
|---|---|---|
| `breath` | a sentence of more than 26 words | fail |
| `number_load` | more than three figures in a sentence. "Nine of forty-six" is one figure, and so is "two zero six" | warn |
| `unspeakable` | digits, symbols (`%`, `$`, `&`), brackets, a slash, a dash used as punctuation, a web address, an abbreviation in its display form, a phase that starts with a `bad_initial` word. The line is read as the generator sends it, so a written form that `pronunciation.json` `say` lists for the voice of the line is not a finding (section 6) | fail |
| `glossary` | a `never` form, a short form before the first full name, a `retired` word, a banned phrase (also in its spoken spelling: "one hundred percent accurate" for `100% accurate`) | fail |
| `absolute` | a claim to stand above everything else, outside a claim that has a source: best, fastest, the most ..., the first to, the only, guarantee, zero, instantly, in real time, in seconds, one hundred percent | fail |
| `absolute` | a sweeping word outside a sourced claim: every, all, never, always, nobody, nothing | warn; fail with `qa.json` `"absolutes": {"sweeping": "fail"}` |
| `structure` | a phase with no word to speak or no voice, two phases of one scene with the same name | fail |
| `structure` | a phase name with other characters than letters, digits and underscores: the picture cannot key to it | warn |
| `draft` | a phase marked `"draft": True` | warn; fail once `film.json` `status` is `approved` (read trimmed and in lower case, as the scene reads it: `"Approved"` is approved) |
| `config` | an unknown register; a budget, a waiver, a glossary, a `claims.json` or a banned list in the wrong shape | fail |
| `config` | a waiver that matches no finding | warn |

The absolute words, the two kinds and the claims lookup are those of `tools/wording_sheet.py`, which
`claims_gate.py` uses after the render, so the check before any speech and the QA row `absolutes` judge a word
alike. A sweeping word is a warning because only a person can tell a claim about the world from a statement of
scope that the film shows (rule 7). "Two hundred percent" is a figure, not the absolute. Cover a word of either
kind by listing its wording in `claims.json` with a source (`claims-and-wording.md`).

### In QA

| Row | Fails when | Passes with a warning when |
|---|---|---|
| `narration lint` | a line cannot be spoken; a sentence has more than 26 words; a phase has no text or no voice; a draft phase is left in an approved film | a cadence or number-load warning; a draft phase in a draft film |
| `narration devices` | a device is over the register's budget; a run of more than three beats; two contrasts in neighbouring phases | a device is waived |
| `narration terms` | a `never` form, an early short form, a `retired` word or a banned phrase is spoken; a claim word (best, the only, instantly ...) stands outside a sourced claim; a sweeping word does and `absolutes.sweeping` is `fail`; the glossary is named and missing | a sweeping word stands outside a sourced claim |
| `narration signoff` | `require_signoff` is `require` and the sign-off is missing, stale or delegated | `require_signoff` is `warn` and the sign-off is missing, stale or delegated |

The rows run when `qa.json` carries a `narration` block. Without one each row passes with `not configured -
skipped`, so a 5.2 project behaves as before. A project that has a glossary and no `narration` block gets its
spoken lines held to the glossary in `narration terms`, and nothing else. `film.json` `register` alone switches
nothing on.

On a second-language run (`python qa_film.py --variant <lang>`) the rules above are not applied, because they
are English: `narration lint`, `narration devices` and `narration terms` pass with a note that says so. `narration
signoff` is judged as on the film itself. It reads the sign-off of the variant's own script
(`vo/script_approval.<stem>.json`) and applies `require_signoff`; the sign-off of the source script does not sign
a variant (`second-language.md`).

## 11. A clean check is not a read-aloud

The check counts devices, catches what a voice cannot say and what a glossary forbids, and lists the shapes that
usually sound like a memo. It cannot hear. It does not know whether a line is true, whether a sentence lands,
whether two lines say the same thing, whether a pronoun points at the right noun, or whether a script that
passes every count still sounds like a form being read out. A script with no finding can be dull, and a script
with a warning can be right. So a clean check never replaces a person reading the script aloud, in order,
before any voice is made. When that is done, record it:

```
python narration_lint.py approve --by "<name>"
```

## 12. Worked example

Acme Water, a 40 s proof film, `register: product`. The first draft:

```python
{"name": "hook",   "voice": "narrator",  "text": "Imagine a district that never loses pressure."},
{"name": "today",  "voice": "narrator",  "text": "A pump fails. A street goes dry. A crew drives out."},
{"name": "map",    "voice": "narrator",  "text": "Three hundred pumps. It also shows their vibration sensors."},
{"name": "ask",    "voice": "planner",   "text": "Which pumps are likely to fail this month?"},
{"name": "answer", "voice": "assistant", "text": "Nine pumps are at high risk this month, and pump forty-one is first on the list."},
{"name": "decide", "voice": "narrator",  "text": "The planner books a crew for Thursday in 40 seconds."},
{"name": "close",  "voice": "narrator",  "text": "Not more dashboards. Answers. Acme Console."},
```

`python narration_lint.py` (shortened):

```
narration lint: register product; narrator narrator (listed in qa.json); verbatim planner, assistant
  FAIL  run_up             hook#1    opens with "imagine": it announces instead of telling (1 in the film, the product budget is 0 ...)
  FAIL  unspeakable        decide    digits (40): write numbers as they are said
  FAIL  slogan             close#1   a verbless line that opens with "not": a short line that carries a claim (1 in the film ...)
  FAIL  stacked_close      close#1   a line after the outcome sentence (3 in the film, the product budget is 1: choose which to keep)
  FAIL  stacked_close      close#2   a line after the outcome sentence (3 in the film, the product budget is 1: choose which to keep)
  FAIL  stacked_close      close#3   the sign-off, after the outcome sentence (3 in the film, the product budget is 1: choose which to keep)
  warn  absolute           hook#1    "never" is a sweeping word under no sourced claim: the owner of the facts confirms it ...
  warn  backfill           map#2     a fact added after the sentence it belongs to: lead with it, or join the two
  warn  signoff_name       close#3   a bare product name is the last spoken line: the end card can carry the name
  warn  few_joiners        the film  fewer than one sentence in four joins two things (and, but, so, because, which, when, while ...)
  devices (product): fragment_run 1/2, slogan 1/0 OVER, contrast_pair 0/2, triad 0/1, self_question 0/0, stacked_close 3/1 OVER, ...
6 fails, 4 warnings in 7 phases, 12 sentences, 67 words
```

The revision says whose fact the opening is, names the screen, puts the measured time where the list appears,
and ends on what changed:

```python
{"name": "today",  "voice": "narrator",  "text": "At Acme Water, a pump that is about to fail is usually found when a street loses pressure."},
{"name": "map",    "voice": "narrator",  "text": "This is the station map in Acme Console, with three hundred pumps and their vibration sensors."},
{"name": "ask",    "voice": "planner",   "text": "Which pumps are likely to fail this month?"},
{"name": "answer", "voice": "assistant", "text": "Nine pumps are at high risk this month, and pump forty-one is first on the list."},
{"name": "ready",  "voice": "narrator",  "text": "In the recorded run, that list was ready in forty seconds.",
                                         "caption": "In the recorded run, that list was ready in 40 seconds."},
{"name": "decide", "voice": "narrator",  "text": "Acme Assistant does not decide. The planner books a crew for Thursday."},
{"name": "close",  "voice": "narrator",  "text": "This time pump forty-one was repaired as planned work, and the district kept its pressure."},
```

```
  devices (product): fragment_run 0/2, slogan 0/0, contrast_pair 1/2, triad 0/1, self_question 0/0, stacked_close 0/1, ...
  sign-off: missing (no vo/script_approval.json)
0 fails, 0 warnings in 7 phases, 8 sentences, 96 words
A clean lint counts devices and catches what cannot be spoken. It cannot hear: a person reads the script aloud before sign-off.
```

The one device left is the statement of who decides in `decide`, inside the budget of two contrasts. Read aloud,
the revision holds. After `approve`, QA prints:

```
  narration lint     PASS  7 phases, 8 sentences, 96 words: every line can be spoken, no sentence over 26 words
  narration devices  PASS  product register, narrator narrator: contrast_pair 1/2
  narration terms    PASS  7 phases, 8 sentences, 96 words: no never form, retired word or banned phrase is spoken, ...
  narration signoff  PASS  signed off by <name>
```

The picture is then keyed to "sensors", "forty" and "planned". A later edit turns the `ready` line into "In the
recorded run, the list of nine pumps was on screen within a minute." `python narration_lint.py --against
vo_script_cut.py`:

```
narration revision against vo_script_cut.py: 1 of 7 phases changed, 3 cue words read from the scene sources, 1 of them in changed phases
  FAIL  cue_gone   ready   the cue word "forty" is no longer spoken in this phase: the picture falls back to the start of the phase
  FAIL  length     ready   15 words, 11 before (+36%): about +0.8 s by a pause-aware estimate; an estimate only, ...
  FAIL  figure     ready   no longer said: forty; new: nine: a figure and the way it is spoken do not change once the picture is cut
```

## Limits

- The cadence rules, the verb list, the number words and the absolute words are English. A script is read as
  English unless there is evidence that it is not: most of its letters are not Latin letters; or, in thirty
  words or more, fewer than one word in twenty marks English while at least one in twenty is a small word of
  French, Spanish, Portuguese, Italian, German or Dutch or carries a letter English does not use. `--lang` names
  the language when the check cannot tell (a short script, or a language written in plain Latin letters that is
  not one of those six); the script of a `film.json` variant is read in that variant's `lang`. A script that is
  not English is checked for structure, breath, the glossary, banned phrases and the pronunciation lists only,
  and the report says so. A second-language script is read aloud by a speaker of that language.
- The verb test is a word list read in context, not a parser; the selftest holds it to 51 sentences and
  fragments. What it still gets wrong: a noun followed by a clause with no "that" ("One answer the whole team
  can trust." is read as a sentence), a clause that ends in "late" or "early" right before the main verb ("Every
  truck that leaves late costs the depot a slot." is read as verbless), and a verb outside its list in the
  present tense. A wrong verdict on one line is waived with its reason.
- The check reads `vo_script.py`. It does not see the picture, so it cannot tell whether a line names the screen
  that is up, or whether a spoken figure is the figure on screen.
- `flat_run` and `few_joiners` see the shape of sentences, not their sense. Four short sentences that are four
  parallel actions are right; say so by reading them aloud, and leave the warning.
- A waiver is for a line a person has decided to keep. It is not a way to switch a rule off for a film:
  `"phase": "*"` exists for a word that is plain in one trade and hype in another ("journey" in a film about a
  railway), and the reason says so.
- In locked mode the cue words are read from literal calls in the scene sources. A cue a script computes while it
  runs is not seen; `check_cues.js` reads the real word marks after synthesis.
- Cues are keyed by phase name. In locked mode a second scene of the script that reuses a phase name of the film
  is checked against the film's cue words; a waiver in `narration.waive` clears it.
- A second-language scene that is kept inside `vo_script.py` is read in the film's language by the command line.
  Check it alone with `--scene <name> --lang <code>`; the generator reads it in its own language by itself.
- `gen_vo.py`, the single-voice flow of the older demo recipe, does not run this check and keeps no take cache.

Selftest: `python narration_lint.py --selftest` (303 checks, 1 to 5 s: every rule on a line that must trigger it
and a line that must not, whole sentences that must not be read as beats, files of the wrong shape, the
sign-off, locked mode, the cue reader, the command line, scripts in other languages, and the agreement of its
figure and claims reading with `tools/wording_sheet.py`), `python gates/narration_gate.py --selftest` (66
checks, 1 to 9 s), and, from the repository root, `python scripts/test_narration_lint.py` and
`python scripts/test_wording_readers.py`. Fictional lines in a temporary folder; no speech, no render, no network.
