# Voice check - the finished film is transcribed and held against the script (v5.3)

The audio gates measure levels. None of them knows what the voice said. A take that reads "three" as "free", a
product name read with the wrong vowel and a master mixed with last week's narration pass every one of them, and
during an unattended build nobody is listening. Two gate rows close that gap by transcribing the audio of the
finished film with a local speech recogniser and comparing it with `vo_script.py`, word by word, on the film clock.
A sound sheet writes down what plays between the words. A small lexicon keeps the spellings that were tested.
Code: `gates/voice_gate.py` (two rows), `audio/sound_sheet.py` (the sheet), `templates/pronunciation.example.json`.

| Row | Reads | Fails when |
|---|---|---|
| `voice heard` | the film's audio, transcribed, against the script's words | a figure, a glossary name or a lexicon spelling is not heard as written; a line matches under 0.75; the film matches under 0.90. Only a model of the small size or larger fails the row: a smaller one lists the same findings in a `warn:` |
| `voice sync` | the heard time of every matched word against its scripted time, in the film and on the narration track | the film's narration sits more than 50 ms from where its own track puts it, either way |

A transcript is evidence about the words. It says nothing about delivery, warmth or emphasis, and it does not
replace a person who listens. What it gives is a short list of places where listening is worth the time.

The rules were calibrated on four finished films of two to five minutes (15 to 28 lines each, neural voices, one
film with a music bed), each read with three model sizes. Where this page says "measured on finished films", it
means those twelve runs.

## When the rows run

The rows run when `qa.json` has a `voice_check` block. `"voice_check": false` switches them off. A project without
the block passes both rows as `not configured - skipped`: the film is not opened and nothing is written, so a film
made before v5.3 behaves as it did. The rows are an audit of the sound and belong to the full QA profile, not to
the picture profile. A film scaffolded on v5.3 does not carry the block either: the check needs a local model, so
it is switched on by adding the block. For a project that has it, `python tools/doctor.py` says whether the
recogniser is installed and names a tiny or a base model as one that lists and does not decide.

They need two things on the machine, and neither is fetched for you:

- the speech-recognition package `faster-whisper`, the one the generator's take check already uses
  (`references/oci-speech.md`);
- a model folder on disk: `voice_check.model`, or the environment variable `FDE_WHISPER_MODEL_PATH` when the key is
  empty. The folder must hold `model.bin`. The folder of a model cache with one snapshot inside is accepted. A
  relative path is read from the project. The folder belongs to the machine and a path in `qa.json` travels with
  the project, so the environment variable is the better place for it; use the key for a model kept inside the
  project.

A model is never downloaded. Without the package or without a path both rows pass with `warn: not run`, and the
detail says the narration was measured, not heard. A path that is set and is not a model folder fails, and so does
a missing film: an input that is configured and absent is a failure, not a skip. The same holds for the names. A
`glossary.json` or a `pronunciation.json` that is there and cannot be read as a JSON object fails both rows, and so
does a glossary that `film.json` names and that is not there: the rows could not hold the names, and a pass
without them would say more than was measured. A file saved with a byte-order mark is read.

The transcripts are stored with the sha256 of the file, the model, the language and the speech-filter setting:
`out/qa/voice_heard.json` for the film and `out/qa/voice_heard_track.json` for the narration track (the sync row
needs it, see below). A second QA run on the same film reuses both. A rebuilt film is transcribed again and the
track's transcript is kept until the narration changes. `--fresh` on the command line transcribes again.

## Which model

Use the small English model for English narration. It is the size that decides: a finding of the `voice heard` row
fails only with a model of the small size or larger. A tiny or a base model slips too often on honest takes, so
with one of them the same findings are listed in a `warn:`, the row passes, and its detail says that a model of at
least the small size decides. `"trust_model": true` in the block makes a smaller model's findings fail.

Measured on finished films, before and after the rules on this page were repaired (the limits did not change):

| Model size | Words heard as written, before | After | Honest films with a failing item, before | After |
|---|---|---|---|---|
| small, English only | 1648 of 1669 | 1651 of 1670 | 1 of 4 (a possessive number) | 0 of 4 |
| base, English only | 1627 of 1669 | 1641 of 1670 | 4 of 4 | 0 of 4; findings listed in 2 (a person's name in a short line, an identifier) |
| smallest, English only | 1619 of 1669 | 1624 of 1670 | 2 of 4 | 0 of 4; findings listed in 1 (two figures) |

The "after" columns were read on the stored transcripts of the calibration and then on new transcriptions of the
four films with the small model: all four passed both rows with no failing item. An older cut of one of the films,
held against the current script, failed with every size before, on all five lines that had been re-voiced since
(match 0.32 to 0.67, the film 0.77 to 0.79). After, it fails the same way with the small model, and the smaller
models list the same five lines while `voice sync` still fails for all three (520 ms).

A recogniser does not write exactly the same thing on every pass. Of eleven transcriptions that were repeated on
the same file with the same model and settings, seven came back the same word for word and time for time. In four,
word starts moved (by up to 0.44 s), and in three of those one to seven words were written another way: capitals,
spacing, and a product name that one pass wrote as another word and the other wrote correctly. The verdicts were
the same each time. The stored transcript is what makes a verdict repeatable for one file on one machine: a
`--fresh` run, or another machine, can list other places.

Cost, on a laptop that was busy with other work: the seconds of computing for one second of sound, per file. A
first QA run reads two files, the film and the narration track.

| Model size | Computing for one second of sound |
|---|---|
| small, English only | 0.7 to 3.2 s |
| base, English only | 0.2 to 1.7 s |
| smallest, English only | 0.14 to 0.34 s |

So the first run on a two-minute film takes three to thirteen minutes with the small model, and a run on an
unchanged film takes a second or two, because both transcripts are stored. With the laptop otherwise idle the small
model took 0.4 s for one second of sound, a minute and a half for the same film. The times include loading the
model. The comparison itself took under 0.1 s for a script of 743 words. A line that is read a second time (see "A
second reading") costs one more load of the model and the length of that line, and a level that has to be read
costs one more decoding of the film's sound, a second or two.

How the size is told: the package does not say what size a loaded model is, so the gate asks the model folder. Its
`config.json` lists the decoder layers the word timing reads (`alignment_heads`), and the deepest of them tells a
tiny model (4 layers) and a base model (6) from a small one (12) or a larger one. A model with a short decoder
whose folder is named for a larger size (a distilled or a turbo model) is taken at its name. Without that list the
folder's name decides. A size that cannot be told counts as small. The report carries the size and what told it
(`model_size`, `model_size_from`, `decides`).

Two earlier measurements on fictional narrations still hold: the 5.2 sample film (89 words, four neural
voices, 39 s) and a second one of 153 words spoken by three system voices (75 s). The smallest English model heard
"four" as "full" on the second, the base English model heard both as written, and a base model for many languages
wrote "Acme" as "Akmi" in three names. An English-only model is the better choice for English narration. On the
5.3 sample film (120 words, four neural voices, 54 s) the four models heard 121 or 122 of the 123 words the row
counts as written; what differed is listed as a place to listen to and fails nothing ("out" heard as "up", and the
ending of "governed").

## `voice heard`

**What is compared.** The script side is the text of each phase in `vo_script.py`, timed by the word marks in
`vo/<name>_words.json`. The heard side is the recogniser's words with their start times. Both are read by
`tools/wording_sheet.py`, the reader the claims rows use, so a figure is one thing on both sides however it is
written. The two sequences are aligned for the whole film, and every stretch that does not line up is examined.

**Match.** (script words heard as written + heard words that are in the script) / (script words + heard words).
It falls when words are missing and when words are heard that the script does not have. A figure counts as one
word and so does a name. Words the recogniser wrote into silence (see "When the recogniser writes words nobody
spoke" below) are not heard words: they are left out of the match of the film and of every line.

| Check | Fails when | Key |
|---|---|---|
| per phase | the match of a line is under 0.75 and three or more of its words differ, or nothing at all was heard inside its window | `per_phase` |
| overall | the match of the film is under 0.90 | `overall` |
| figures | a figure of the script is not heard as written; a figure is heard where the script has none and the film is not silent | - |
| names | a glossary name (`name`, `short`, `say`), a glossary `spoken` abbreviation or a `pronunciation.json` spelling is not heard as written | - |
| wordless stretch | six or more words are heard in one stretch of a second or more where the script is silent and the film is not | - |

Each of these fails with a model of the small size or larger. With a smaller one it is listed in a `warn:`.

The limits were held against the finished films and stay as they were. Honest lines read 0.82 at least with the
small model, re-voiced lines 0.67 at most; honest films read 0.96 to 0.99 overall, the older cut 0.77 to 0.79.

A line of fewer than eight words can fall under 0.75 on one or two words, and a recogniser slips that often on an
honest take. Such a line is listed, not failed. It fails when three or more words differ, when it is not in the
audio at all, or when the difference touches a figure or a name. That last rule has no floor: one wrong figure
fails a line of any length.

Up to five words heard where the script is silent are a `warn:`. A recogniser can invent a word or two over the
tail of the film, and only a person can say whether anything is there. Six or more are treated as a sentence and
fail, unless the film is silent under them (see "When the recogniser writes words nobody spoke" below).

A wordless stretch is counted from where the scripted word before it was heard to end, and to where the scripted
word after it was heard to start. The script only estimates where the last word of a line ends (its mark plus a
fixed length), and a recogniser that goes on writing after that word starts where it heard the word end. Where the
word on one side was not heard, the script's time is used on that side, with a margin of 0.15 s. The stretch has
to be wordless in the script as well: two words that the script puts side by side and the film a second apart are
where the voice said something else, and what was heard between them belongs to the line.

Words that run straight on from the scripted word (they start less than 0.15 s after its heard end) need one more
look, because a recogniser that goes on writing and a voice that goes on speaking are the same thing in a
transcript. Up to five such words are in the stretch only when the film is silent under them (see "When the
recogniser writes words nobody spoke" below). Over sound, or when the film's level cannot be read, they are words
of the line, as they were before the stretch was counted from the heard end: they count against the line's match,
and a figure among them fails. Four words spoken on from the end of a seven-word line put that line at 0.67.

**What "heard as written" means.** A recogniser does not write the way a narration is written. It writes digits
where the script spells a number, American spellings, and compounds its own way. None of that is a difference:

| Script | Heard | Why it is the same |
|---|---|---|
| forty-one, ninety-two percent | 41, 92% | one figure, read by the shared number reader |
| six eighteen, zero four, four two six | 618, 04, 426 | digits said one by one or in groups join |
| nine thirty | 9:30, 9.30 | the same digits |
| four, two, one, eight | for, to / too, won, ate | a number word and its homophone are one sound |
| a hundred minutes | 100 minutes | the article is part of the number |
| first, the forty-second row | 1st, the 42nd row, the 40-second row | they sound the same |
| the hundredth order, the two hundredth | the 100th order, the 200th | the ordinal of a hundred, a thousand or a million is the figure |
| five dollars and fifty cents | $5.50 | an amount said in two parts is one figure: dollars, euros or pounds, then cents or pence |
| bay twelve's lights, the twelves | bay 12's lights, the 12s | the possessive or plural of a spelled number is the figure and an s |
| twenty-two crates | 20 to crates, twenty to crates | a tens figure and a digit sound after it are one number |
| the fourteenth of March, October the third | 14 March, October 3 | an ordinal is the day of a date in digits beside a month |
| forty pounds | £40 | the shared reader leaves out a currency sign and the word that says it, pounds like dollars and euros, so the currency itself is not compared |
| gate zero nine | gate 0.09 | a decimal that starts "0.0" is the digits said one by one |
| colour, organisations, centre, grey | color, organizations, center, gray | British and American spellings are one word |
| café, naïve | cafe, naive | an accent is not a difference |
| check-in, dockside | check in, dock side | compounds join |
| S Q L, Acme Data Cloud | SQL, Acme Datacloud | a letter-spaced abbreviation and a name join |

The five rows from "bay twelve's lights" to "gate zero nine" were added after the calibration: each stands for a
form that failed or was listed on an honest film. The shared reader reads two of them itself: the possessive of a
spelled number, and a currency. The gate reads the others on top of it: the plural of a spelled number ("the
twelves"), a tens figure with a digit sound after it, the day of a date, and a decimal that starts "0.0". The
gate also reads the two forms above them, the ordinal of a hundred, a thousand or a million and an amount said in
two parts. Each is a figure, so a misheard one fails: "three hundredth" heard as "400th".

These are differences, and each of them fails: "Three" heard as "free", "fifteen" heard as "50", "three point
five" heard as "35", "twenty-two" heard as "20 for", "the fourteenth of March" heard as "40 March", "Acme Data
Cloud" heard as "Acme Data Crowd", "S Q L" heard as "sequel".

Everything else that differs is listed and does not fail on its own: "passed" heard as "past", "report" heard as
"support", "the first alert" heard as "the third alert" (an ordinal on its own is a word to the shared reader, not
a figure). Those are the places worth your ear.

The number words, the homophones and the spelling pairs are English. With another `language` the words are
compared as they are written and figures are read from digits.

**Names.** A recogniser has never seen an invented product name or a person's name, and may spell it its own way
every time. Give every such name in the script one of two things:

- a glossary entry: the row then holds it as a name, and a difference says "the name ... was heard as ...";
- or, once a person has listened, an `accept` row with the recogniser's spelling.

Without either, the spelling counts as plain differing words, and a name of two words in a short line can put the
line under its limit. Measured on finished films: a person's name of two words on a radio line read 0.73 with one
model, 0.82 and 0.91 with the two others. With product names in the glossary, the small model failed two of the
four films on names until one `accept` row per spelling was added.

Listen at the time the row gives. If the voice is right, record the recogniser's spelling with the reason:
`"accept": [["Acme", "Akmi", "listened 7 May: the name is clear"]]`. Write the words that differ, with or without
the words around them. A row for one word of a name covers every glossary name that holds the word, and nothing
else that is wrong in the name: "Acme Console" heard as "Akmi Consul" still fails. The row then passes, counts the
accepted spellings in its detail, and prints the reason. If the voice is wrong, change the spelling the voice
reads and re-voice the line. The recogniser is not told the names in advance: a recogniser that expects a name
writes it even when the voice bends it, and that would hide the fault this row is for.

An `accept` row belongs to one model. Another model spells the same name another way, and the same model can
write a name one way in the film and another way on the narration track (both measured). Change the model and the
rows have to be listened for again.

**When the recogniser writes words nobody spoke.** A recogniser can write words that are not in the sound. On
finished films it happened twice in 23 transcriptions, both times after the last word of a film without music:
three digits once, a sentence of twelve words once. So before words heard where the script has none can fail (a
figure, or six words and more in a wordless stretch), the gate reads the film's level under them. It reads it also
for the words that run on from a scripted word into a wordless stretch (above), and for the few words of a
wordless stretch before the film fails on its overall match:

- The level is read in windows of 20 ms. The film's own speech level is the median over the words that were heard
  as written.
- The words sit in silence when every window from their start to half a second after their end is more than
  35 dB under that speech level. The sentence of twelve words sat in digital silence, 98 dB under the speech
  level. Of the three digits, the first and the start of the second lay on the tail of the last spoken word and
  the rest in the same silence. A music bed sat 1 to 16 dB under the speech level, which is not silence.
- The half second after the words is part of the rule because a recogniser times the first word of a line early
  (in one measured case it ended 0.14 s before the word's sound began). A spoken word is followed by its own
  sound.
- Words that follow a scripted word directly may start on the tail of that word: a recogniser ends the last word
  of a line early (up to 0.34 s on 60 line ends with the small model; the first of the three digits began 0.28 s
  before the last word's sound had ended). Up to 0.4 s of sound at their start is not counted, on one condition:
  the last of the words starts after that sound has ended. A recogniser that goes on writing ends up in silence
  (the third digit began 0.14 s after the sound had ended). One word that lies on sound was spoken, tail or not,
  and it fails if it is a figure.

Words that sit in silence never fail. They are a `warn:` that says the recogniser wrote them where the film is
silent, with how far under the speech level the film is there, and "after the tail of the word before it" when a
tail was taken out. They count neither as heard words of the film nor against a line, so they lower no match.
Words over sound fail as before, and so does a voice that is only quiet: a sentence 30 dB under the speech level
fails, one 40 dB under it is taken for silence. Listen at the time the row gives. If
nothing is said there, record what the recogniser wrote with an empty script wording:
`["", "Thank you for watching.", "listened 7 May: music only at 1:04"]`. Those words then count as accepted, in a
wordless stretch or anywhere else the script has nothing.

The recogniser has a speech filter of its own, which drops the stretches it takes for silence before it
transcribes. It is off by default. `"speech_filter": true` switches it on for the film and the track. It was tried
on four cases only, outside the gate: both inventions went away, a line the recogniser had dropped was heard in
full, and under a music bed one word fewer was heard (366 against 367 of 374) with the sync reading unchanged.
One of the four was then run through the gate with the key set, twice: both times the three invented digits went
away and one spoken word was no longer heard, and the sync reading was +10 ms once and 0 ms once (0 without the
filter). It was not tried on a quiet voice under a loud bed, where a filter of this kind can drop the voice.
Switch it on when a film keeps getting words written into a silence that the level rule does not cover, and read
the next report with that in mind.

**A second reading.** A recogniser reads the sound in windows of 30 seconds and can drop the words of a line that
lies across the end of one. Measured: 9 seconds of a line were dropped where a window ended a quarter of a second
into it, by a model that heard all 16 words of that line on the narration track. So before a phase fails on
missing words, its own window is transcribed once more on its own, and the better of the two readings counts
(fewer failing items first, then the higher match). A phase is read again when nothing was heard in it, when it is
under its limit and fewer words were heard in it than it has, or when a figure or a name of it was not heard at
all. A line from another take that has as many words as the script, only other ones, is not read again; a shorter
one is, and its second reading is no better. At most six phases are read again in one run. The second readings are
stored with the film's transcript. The row's detail names the phases whose second reading counted, and
`second_reading` in the report lists every phase that was read again.

Two readings of one line can disagree on more than the dropped words. When the first reading heard a figure or a
name as something else and the second heard it as written, the second counts, and the place is added to the list
of places worth your ear ("... was heard as ... in the first reading of the line, and as written when the line was
read again on its own"; `first_heard` in the report). The same model heard the same sound two ways there, so a
person's ear settles it.

**A second witness.** The sync row transcribes the narration track with the same model. That transcript is a
second hearing of the same words. A difference in the film that the track transcript hears as written is marked
"heard as written on the narration track" in the list of places worth your ear, and `on_track` in the report says
`as written` or `differs` for every difference. The verdict does not change: the mark tells you whether the model
slipped on this pass or writes that wording that way. On finished films the same model slipped in different places
on the two files: 3 of 19 differences with the small model, 8 of 26 with the base model and 11 of 38 with the
smallest were heard as written on the track.

## `voice sync`

Every word that matched carries two times: the word mark the speech provider wrote (phase start plus the mark) and
the time the recogniser heard it. The median of heard minus scripted over all of them is stable, because one word
scatters by a tenth of a second and the median does not.

That median is not the film's offset, though. A recogniser has a lag of its own, and it is larger than the limit.
Measured on narration that sat exactly on its word times:

| Model size | Sample film (neural voices) | Second film (system voices) | Finished films (neural voices) |
|---|---|---|---|
| smallest, English only | +121 ms | +80 ms | +111 to +126 ms |
| base, English only | -62 ms | -112 ms | -52 to -44 ms |
| base, many languages | -21 ms | -75 ms | not run |
| small, English only | +8 ms | not run | +9 to +14 ms |

The lag also differs by voice inside one film (by up to 77 ms between two voices) and by phase.

So the row measures twice. It transcribes the film, and it transcribes the narration track `vo_<name>.mp3`, the
file the word marks were written with. What the recogniser reads off the marks on the track is its lag for this
voice. The film's offset is what is left when that is taken out, word by word, over the words matched in both. On
the sample film the four models read the mastered mix +0 ms from its track, and the three smaller ones read +0 ms
again with a synthetic bed under the narration. The same mix with its sound laid in 80 ms late was read +80 ms by
all three.
On finished films the film read 0 ms against its track in 12 of 12 runs, every phase within 20 ms, the film with a
music bed included.

The recogniser's times sit on a grid of 20 ms, so the reading moves in steps of 20 ms. A delay of 30 ms put into a
finished film by hand read +40 ms and passed; 50 ms read +60 ms and failed; 70 ms read +80 ms. In practice the row
fails from a true offset of about 50 ms.

| The row | When |
|---|---|
| fails | the film's narration sits more than 50 ms (`offset_ms`) from where the track puts it: every cut, highlight and caption keyed to a word is that far off its word |
| fails, and names `lead_s` | the narration is heard more than 250 ms later than its clock says, by about the same in every phase: the film seems to have a lead-in (see below) |
| fails | the track itself reads more than 250 ms off its own word marks: no recogniser lags that far, so the timing files are not from this track |
| fails | the timing files are not there, or fewer than eight words (half of a very short script) matched |
| passes with `warn:` | `vo_<name>.mp3` is not in the project: the bare median is held to 250 ms and the detail says the 50 ms limit was not applied |
| passes with `warn:` | a phase with six or more matched words sits more than three times the limit (at least 150 ms) off the rest of the film: its timing may be older than its take |
| passes | the narration track itself was checked (`python gates/voice_gate.py . vo_film.mp3`): the detail gives the recogniser's lag, held to 250 ms |

The row is held to its limit with every model size: the offset against the track read the same with all three.

**A film with a lead-in.** The phase starts in `vo/<name>_phases.json` are narration times, and the narration
track starts at narration time zero. The plugin's builder lays the track at film time zero, so the two clocks are
one. A film that was assembled another way can start its narration later: two of the four finished films laid 1.5 s
of silence in front of the track and built their pictures on that later clock. `"lead_s": 1.5` tells the rows: it
is the film time at which the narration clock starts (0 by default). Every film time is then the lead plus the
narration time, the track's transcript is moved by the lead, and the times in the list of places worth your ear
are film times. The lead is not added when the narration track itself is checked.

Without the key such a film reads 1500 ms late (measured on one of the two: 1500 ms without the key, 0 ms with
it). The row cannot know whether the pictures were built on the later clock, so it fails, but it does not say that
every cut lands early: when the offset is more than 250 ms later and about the same in every phase (no phase with
six words or more is 150 ms off the rest), the detail says that the film seems to have a lead-in and names the key
with the value it measured. If the pictures were not built on the later clock, the narration really is that late
in the mix. The other rows that read the narration clock do not know the key.

What produces an offset against the track: the track was laid into the mix with a delay; a filter in the mix has
latency that was not trimmed; the film was mixed from another narration than the one in the project.

What the row cannot see: whether the provider's word marks sit on the true start of each word. The recogniser's
lag and an error of the marks are one number on the track, and that number is taken out.

## The tested pronunciation lexicon

`pronunciation.json` in the project keeps what was learned about each voice, so that the next line and the next
film do not learn it again:

```json
{
  "all":    {"say": {"SQL": "S Q L"}, "bad_initial": ["three"]},
  "voices": {"en-GB-AcmeOneNeural": {"say": {"Acme DX2": "Acme D X two"}, "bad_initial": ["gate"]}}
}
```

- `say` maps a written form to the spelling the voice reads right. A line may keep the form on the left: the
  generator sends the spelling on the right to the voice, and the word marks, the captions and the screens keep the
  form on the left.
- `bad_initial` lists words the engine clips or garbles when they are the first word of a line: a number word, a
  short word in front of a number. The remedy is another word in front, not another spelling.
- `all` holds for every voice of the film. An entry under `voices` holds for one voice. The id is the engine's
  voice name as written in `VOICES` of `vo_script.py`; the role name is accepted too.

There is no blanket rule, and "spell every abbreviation letter by letter" is not one. The same voice can read a
letter-spaced abbreviation well in one sentence and badly when a verb follows, and read the plain word correctly
throughout. So an entry goes into the lexicon after its test, for the voice that was tested:

1. Put the candidate spellings into lines of an audition scene in `vo_script.py`, in the sentences the film will
   use them in, one candidate per line.
2. Synthesise that scene (`python gen_vo_multivoice.py audition`). This sends the lines to the speech provider and
   needs the approval that narration needs.
3. `python gates/voice_gate.py . --scene audition --phases --model <local model folder>` prints what was heard for
   each line, in the recogniser's own wording.
4. Keep the spelling that was heard as intended. A word that came back wrong at the start of its line goes into
   `bad_initial`.

Who reads the file: `gen_vo_multivoice.py`, `narration_lint.py` before synthesis, and `voice heard` after the
build. The generator sends each whole-word use of a written form in `say` in its spoken spelling, keeps the
written form in the word marks, and refuses a phase that opens on a `bad_initial` word. The narration check reads
each line as the generator sends it: a written form that `say` lists for the voice of the line (the `all` block,
or the block of that voice) is not a finding, a form that only the glossary lists still is, and a line that opens
on a `bad_initial` word fails (`narration-writing.md`, `takes-and-revoice.md`). In the row, a `say` spelling and a
glossary `spoken` abbreviation are names: a use that is not heard as written fails. The report lists every lexicon
spelling the film used and how many of its uses were heard (`lexicon` in `out/qa/voice_check.json`), and a line
that opens on a `bad_initial` word is listed as a place worth your ear even when the recogniser wrote it
correctly, because a recogniser repairs a clipped first consonant from the context.

The template is `templates/pronunciation.example.json`. Its entries show the shape and are not test results.

## Places worth your ear

Every difference that is left after the formats, spellings and compounds are reconciled is a place where the
recogniser and the script disagree and only a listener can say who is right. The gate writes them with what was
scripted, what was heard and the words around it:

```
Narration transcribed from the finished film and compared with the script (measured, not heard by a person):
212 of 219 words heard as written, match 0.97, median offset -4 ms against the narration track over 207 words.
9 differences of number format, spelling or compounding were reconciled.
4 places are worth your ear:
- 0:21 "passed" was heard as "past" (in "Which carriers passed the colour")
- 0:47 "Depots report" was heard as "Depot support" (in "Depots report every night"), at the start of the line; heard as written on the narration track
- 1:12 the line starts on "three", a word pronunciation.json lists as garbled at the start of a line
- 0:09 "signed" was heard as "sign": only the ending differs (in "Crews signed the plan")
```

The list is in film order, with one exception: a difference that is only a final -s or -ed comes last and is named
as an ending. A recogniser drops or adds such an ending where fluent speech runs it into the next word; on finished
films 16 of 83 differences were of that kind, and none could be shown to be a fault. "Heard as written on the
narration track" is the second witness described above.

That paragraph is `out/qa/voice_check.txt`, and it belongs in the delivery notes as it stands. It says three
things a reader of the notes needs: that the words were checked by a machine and not by a person, how well they
matched, and where to put the cursor if there are five minutes to listen. When the list is empty the paragraph says
so, and adds that delivery, warmth and emphasis are not measured by a transcript. When the model was a tiny or a
base one, the paragraph says that its findings are listed and fail nothing.

The full record is `out/qa/voice_check.json`: every phase (words, match, what was heard in the recogniser's own
wording, its own offset), every difference with its time and verdict (and `rule`, `silent`, `on_tail`, `ending`,
`on_track`, and `held` for a finding of a model that does not decide), the accepted spellings, the offsets (the
bare median, the recogniser's lag on the track, the film against the track, the lead), the phases that were read a
second time (with what the first reading heard another way), the model's size, the lexicon spellings used, and the
sha256 of the audio that was checked. The delivery notes
quote the paragraph only when that sha256 is the film's: a check of the narration track, or of an earlier build,
is named there and not quoted.

## The sound sheet

`python audio/sound_sheet.py` writes `out/sound_sheet.txt` and `out/sound_sheet.json`, headed "measured, not
heard". It needs no recogniser. It reads the stems the build wrote (`out/stem_vo_<name>.wav`,
`out/stem_bed_<name>.wav`, `out/sfx_<name>.wav` with `out/cues_<name>.json`, `out/master_<name>.wav`) and the
narration's word times, and it has no clock time in it, so two runs give the same bytes.

| Section | One line per | What the line says |
|---|---|---|
| NARRATION | sentence | start, end, words, words a second and the difference from the film's mean, the voice's loudness, the bed's loudness under it, the margin |
| PAUSES | wordless stretch of 0.4 s or more | from, to, length, the words on either side, what plays through it |
| PHASE GAPS | gap between two phases | the numbers and the verdict of the `wordless hold` row |
| EFFECTS | effect | time, sound, peak, level over the bed in the second before it, tail |
| BED | part | where it enters, breaks, returns and goes out; its level between lines and under speech |
| FINDINGS | finding | a gap the `wordless hold` row fails; a sentence under the margin floor; a stem that should exist and does not, or cannot be read as audio; a voice or a mix that ends before the narration does; a voice that is silent at most word marks |

How each number is made:

- **Levels** are read in 20 ms windows on each stem in its own channel layout: the mean square over the channels,
  and the largest sample. They are levels before the master. The master applies one gain to the whole mix, so every
  difference on the sheet is the difference in the film, and the sheet prints that gain once.
- **A word's end** is the last 20 ms window in which the voice is still sounding before the next word's mark. A
  window counts as voice when it is within 35 dB of the voice's loud windows. A pause runs from there to the next
  word's mark. Without any voice audio the sheet uses the length the generator wrote into the mark, and without
  that an estimate, and it says which.
- **Sentence loudness** is momentary LUFS read through `gates/audio_gate.py`: the median over the sentence's voiced
  100 ms frames. The margin is therefore in the unit of the `voice over bed` row, and that row's number is the
  median of these over the film. A sentence under the row's floor (9 LU, `voice_over_bed_fail_lu`) is a finding; a
  sentence under its target (12 LU) is a note. If that module cannot be used the levels are dBFS, the sheet says so,
  and no sentence is held to the floor.
- **Through a pause**: the bed's mean level, every effect that sounds inside it, and the loudest 20 ms of the mix
  between the two words. A pause whose mix stays under -55 dBFS is `silent`.
- **Phase gaps** are computed by `gates/shot_edges_gate.py` itself (`gaps()` and `check_hold()` are imported), so
  the sheet and the `wordless hold` row cannot disagree on a number. If that module cannot be imported the sheet
  uses a mirror of `gaps()`, lists the gaps without verdicts and says so in its INPUTS. A gap is shorter than the
  pause it sits in, because the audio file of a phase ends after its last word: in the selftest's film the 3.00 s
  gap is a 3.49 s pause.
- **An effect** is read on the effects stem at its cue: its largest sample, its loudest 20 ms against the bed's mean
  level in the second before it, and its tail (until it is 40 dB under the window that holds its peak). On a
  hand-made stem the events are found on the stem (over -60 dBFS, at least 0.25 s apart) and `sfx_db` is added.
- **The bed** is read in 0.2 s blocks. It is in while a block is over -60 dBFS; a way out shorter than half a
  second is not a break. The sheet gives its median level outside and inside the spoken sentences, the first time
  it is within 6 dB of its level between lines, and where it is last within 6 dB before it goes out.

The sheet and the gate answer different questions about the same gap. The `wordless hold` row reads the narration
clock and judges the length. The sheet says what a listener gets during it: a bed at -31 dBFS, a tick, or nothing.
A gap with an effect in it is not silent and is still failed by the row until it is declared; the sheet shows both
facts on one line.

**A person listened.** After listening to a build, record it:

```
python audio/sound_sheet.py confirm --by "A. Reviewer" --note "whole film, on headphones"
```

This writes `out/review/sound_listened.json` with the name, the note and the sha256 of the film. A rebuilt film is
unconfirmed again. `sound_sheet.delivery_lines(project, film, level)` returns the "Sound" section for the delivery
notes: it opens with "The sound was measured, not auditioned" unless that record matches the film, then gives the
sheet's counts and findings and the paragraph of the voice rows. `film` is the file the notes are about; a
delivery passes the delivered file, which has the draft's bytes under another name, so a confirmation of the draft
holds for it. The sheet records the sha256 of the film it was made for. A sheet of an earlier build, like a
narration check of another file, is named in the section and not quoted, and a sheet the section cannot follow
counts as no sheet: the first sentence is always there.

Cost: 1.8 s on the selftest's film (24 s of sound: voice, bed, effects and master) and 0.9 s for narration only;
about 4 s on the plugin's sample film (54 s, voice, effects and master), measured on a busy laptop.

## qa.json

```json
{
  "voice_check": {"model": "models/speech-small", "per_phase": 0.75, "overall": 0.90, "offset_ms": 50,
                  "language": "en", "beam": 5, "lead_s": 0, "speech_filter": false, "trust_model": false,
                  "accept": [["Acme", "Akmi", "listened 7 May: the name is clear"],
                             ["", "Thank you for watching.", "listened 7 May: music only at 1:04"]]}
}
```

`model` is the path of a local model folder. `language` is the language the narration is spoken in: a code such
as `"en"`, a tag such as `"en-GB"` (the recogniser gets its first part), or `"auto"` (the recogniser decides, and
its answer selects the English or the as-written reading). `beam` is the recogniser's beam width. `lead_s` is the
film time, in seconds, at which the narration clock starts. `speech_filter` switches the recogniser's own speech
filter on. `trust_model` lets a tiny or a base model fail the `voice heard` row. An `accept` row is the script
wording, the recogniser's spelling of it and the reason; write the words that differ, with or without the words
around them, and leave the script wording empty for words the recogniser writes where nobody speaks. The sound
sheet reads `wordless_hold`, `voice_over_bed_lu` and `voice_over_bed_fail_lu`, the keys of the rows it mirrors, and
has no block of its own.

## Command line

```
python gates/voice_gate.py <project>                      both rows on the film
python gates/voice_gate.py <project> vo_film.mp3          the narration track, before any render
python gates/voice_gate.py <project> --scene audition --phases
python gates/voice_gate.py <project> --model <folder> --language en --fresh --json
python audio/sound_sheet.py [project] [--json] [--no-write] [--pause 0.4]
```

The narration track is on the narration clock, so checking it finds a wrong word before the render instead of
after it. There the sync row has nothing to hold the track against: it reports the recogniser's lag and fails only
past 250 ms. `--phases` lists what was heard for each phase as the recogniser wrote it, with the words the number
reader drops ("34 times out of 90", not "34 out of 90"). On the command line the rows run even when `qa.json` has
no block: they were asked for by name. Exit codes of both tools: 0 pass, 1 findings, 2 usage.

## Worked example (fictional)

The Acme Air film has two voices and no music bed. `qa.json` carries a `voice_check` block with no `accept` row
yet, the glossary lists "Acme Data Cloud" and "Acme Console", and the model is a small English one.

1. Before the render, `python gates/voice_gate.py . vo_film.mp3` fails: `0:00 'hook' the figure "Three" was heard
   as "free"`. The hook opened on "Three airports send their late bags ...". The line becomes "Every Monday, three
   airports send their late bags ...", the phase is re-voiced, and `"three"` goes into `bad_initial` for that voice.
2. The script needs "SQL" once. The audition scene gets two lines, "The S Q L runs on the Acme Console." and "The
   SQL runs on the Acme Console.". `--scene audition --phases` shows the first heard as "The SQL runs on the Acme
   Console." and the second as "The sequel runs on the Acme Console.". `"SQL": "S Q L"` goes into `say` for that
   voice.
3. After the build, `voice heard` fails: `0:24 'answer' the name "Acme Data Cloud" was heard as "Akmi data cloud"`
   and the same for "Acme Console" at 0:09. The author listens at both times. The name is clear, so one row,
   `["Acme", "Akmi", "listened 7 May: the name is clear"]`, goes into `accept`. The row passes: `212 of 219 words
   heard as written, match 0.97 ... 2 accepted in qa.json ... 2 worth your ear: 0:21 "passed" was heard as "past"
   ...`.
4. `voice sync` fails: `the narration is heard 120 ms later in the film than on its own track vo_film.mp3 (median
   over 205 words, limit 50 ms; the recogniser's own lag of +12 ms is taken out): every word-keyed cut, highlight
   and caption lands early`. The mix had been made by hand in an editor and the track sat three and a half frames
   late in it. The film is rebuilt with `build_film.py`, which lays the track at zero, and the row reads `median
   offset -4 ms against the narration track vo_film.mp3 over 207 words`.
5. A colleague runs the same project on a laptop that only has a base model. Both rows pass, and `voice heard`
   carries `warn: 1 finding of a base model, which lists and does not fail ...: 1:02 'route' the figure "fifteen"
   was heard as "50"`. The colleague listens at 1:02, hears "fifteen", and leaves the film as it is: the small
   model had heard it as written.
6. The sound sheet lists the pause `16.78  21.20  4.42  "Console" and "The" (title | nb)  silent (mix -71.2 dBFS,
   under -55)`, the phase gap `title  nb  17.20  21.10  3.90  fail` and, under FINDINGS, that gap again. Nothing
   plays for more than four seconds under the title. The pause after the title line is shortened to 1.7 s.
7. The delivery notes get the "Sound" section: measured, not auditioned; what the sheet counted; the two places
   worth an ear. A colleague listens to the film, runs `confirm`, and the section names the listener.

## What the rows do not hear

- Delivery. A flat, rushed or oddly stressed line transcribes perfectly.
- A wrong word that sounds like the right one. "four" and "for" are one sound to the row, by design, and so are
  "twenty-two" and "twenty to".
- A fault the recogniser repairs. It uses the words around a sound, so a slightly bent word can come back spelled
  correctly. The list of places worth your ear is where to start listening, not a proof that the rest is clean.
  Figures and names are worth one listen on a first delivery whatever the row says. Three models that agree do not
  prove the voice either: on one finished film all three wrote the same extra word where the level shows no
  syllable.
- A fault that only a small model would catch, when the model is a tiny or a base one: its findings are listed and
  the row passes.
- A figure the recogniser writes in a form the reader does not join. These were seen or tried and still differ,
  and each fails until an `accept` row records it: a duration written as a clock ("two minutes ten" as "2:10"); an
  hour written as a clock ("nine o'clock" as "9:00", "at seven" as "7:00"); a share written as a percentage
  ("forty times in a hundred" as "40% of the time"); a fraction or a half ("two and a half hours" as "2.5 hours",
  "three quarters" as "3/4", "hundreds of" as "100s of"); a spoken identifier that the recogniser runs into the
  next word ("a B two B endpoint" as "a B2BN point"); digits with a leading zero that the script writes as digits
  ("gate 09" as "0.09": the digit-by-digit reading is for a script that spells them, "gate zero nine"); a number
  with a capital B, M, K or T straight after it, which the reader takes for a scale ("item twelve B" as "12B" is
  twelve billion); a decimal with no whole part ("point five percent" as "0.5%"); a size said with "by" ("four by
  four" as "4x4"); a letter after a number word ("four K" as "4K", "ten K" as "10k"); "double oh seven" as "007";
  a century ("the eighteen hundreds" as "the 1800s"). An `accept` row for one of these reads
  `["four by four", "4x4", "listened 7 May: the voice is right"]`.
  After one of the reader's place and asset labels (Stand, Gate, Bay, Dock and nineteen more,
  `claims-and-wording.md`) the letter is part of a name, so "stand twelve B" heard as "Stand 12B" is the same.
  Pounds and pence are no longer in this list: the reader leaves the currency out and the digits said in groups
  join, so "five pounds fifty" heard as "£5.50" is one figure.
  A direction after digits written as its letter ("zero four left" as "04 L") and an "a.m." added to a time of day
  are listed, not failed.
- A dropped "times" after a number. The shared reader drops that word on both sides, so "thirty-four times" and
  "34" are one figure. The listing of `--phases` shows whether the word was heard.
- Number words in other languages. In another language a figure is compared only when the recogniser writes it in
  digits.
- Words under loud music or effects, and words in the music. The row hears the mix: a bed with a sung line adds
  words the script does not have. Measured on one finished film with a music bed (1 to 16 dB under the speech level
  between the lines): the models read the film as well as the clean narration track (367 against 368 of 374 words
  with the small model, 367 against 370 with the base model, 364 against 366 with the smallest), and no model wrote
  a word where only music plays, not between the lines, not in the three seconds of music after the last word, and
  not over 30 more seconds of the same bed added after it. A louder bed, a bed with a voice in it and a person who
  speaks in the picture were not measured.
- Words the recogniser writes into a stretch that is not silent. The level rule only clears words over silence.
  Words written over room tone or music still fail, and so do six or more words that start on a tail of sound
  longer than 0.4 s, and one figure that the recogniser writes onto the tail of a word: the level cannot tell it
  from a spoken one. The other way round, a short word spoken straight after a scripted word is cleared when the
  recogniser goes on to invent more words into the silence behind it.
- A few extra words that stand clear of the script. Up to five words heard in a wordless stretch, at least 0.15 s
  after the scripted word before them, are a `warn:` over sound too, a figure among them included: a recogniser
  invents that much, and the words are no failing item. Over sound they still count as heard words, so a film of
  about twenty words can fall under its overall limit on them; written into silence they do not count. The
  `warn:` names them with their time.
- A wrong day of the month that the recogniser writes as an ordinal. "The thirteenth of October" heard as "30
  October" fails; heard as "the 30th of October" it is listed, because an ordinal is a word to the shared reader.
- The same words on every pass. A second transcription of the same file can list other places (see "Which
  model"); the stored transcript keeps one film's verdict steady on one machine.
- Which of two readings was right. A line that is read a second time is judged on the better reading. Where the
  two disagree on a figure or a name the place is listed, and nobody but a listener knows which one the voice said.
- An offset of one phase under 150 ms, and any offset the whole film shares under 50 ms.
- Whether a film with a lead-in has its pictures on the later clock. `lead_s` says so; the rows take its word.
- Whether the word marks themselves are right. The sync row holds the film against its narration track; an error
  that the marks and the track share is the same in both and is taken out with the recogniser's lag.
- A second-language cut, in part. `python qa_film.py` checks the film `film.json` names against the main script.
  `python qa_film.py --variant <lang>` checks the variant: the rows then read the voice's own word times
  (`vo/<name>_<lang>_words.json`) and the variant's script, never the source cue words, and a variant with no
  words file fails `voice sync` as a missing input. The variant's `voice_check` block under `qa.json` `"variants":
  {"<lang>": {...}}` replaces the film's block whole: it names the language and repeats `model` and `accept`, or is
  `false`. The number words, homophones and spellings are English. In another language words are compared as
  written (kana, Han and Hangul character by character), and a number that the script writes in that language's
  numerals and the recogniser writes in digits fails as a figure: write digits in the variant script, add an
  `accept` row, or switch the rows off for that language. When the variant's script imports the source script, the
  rows read the source script's voice table, which matters only for per-voice `pronunciation.json` entries. None
  of this was run with a real recogniser (`second-language.md`).
- The sheet's levels are before the master and before bus chains declared in `film.json` `fx` for the voice and
  the effects. Differences hold; absolute levels move by the printed master gain.
- The sheet's pauses are found from the voice. A reverb tail or a breath that the voice stem carries is sound, so a
  pause starts after it.
- Without any voice audio the sheet's word ends come from the marks, or from an estimate of 0.35 s a word.

Selftest: `python gates/voice_gate.py --selftest` (synthetic projects and a test double for the recogniser, 187
checks, 5 to 25 s; add `--model <local model folder>` to send one line, spoken by the operating system's offline
voice, through the real recogniser as a narration track and as a film, with a second reading and the speech
filter: seven more checks, one to two minutes in all with the small English model) and `python
audio/sound_sheet.py --selftest` (synthetic stems, 47 checks, 11 to 41 s). The longer times were measured while
the machine was busy with other work.
