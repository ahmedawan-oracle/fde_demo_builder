# vo_script.example.py (v5 film) — the narration that drives film.example.html. Copy to vo_script.py.
#
# Everything is FICTIONAL ("Acme", synthetic numbers) and matches make_sample_recording.py.
# One SCENE = the whole film: the phases play back-to-back and ARE the clock. Every cut, scroll step,
# highlight and typed word in the film is keyed to a word spoken here (wt(phase, word)).
#
# How the lines are written (references/narration-writing.md): one person telling a colleague what happened and
# what the product did. Whole sentences, the plain word for the fact, no slogan and no row of fragments. The
# film opens on who asks the question and how the work is done today (BRIEF.md "## Today"), the product's voice
# reads the answer card with its verbs, and the close says what changed for the operations lead. Check it before
# any speech is made:
#     python narration_lint.py                       # exit 0, or the findings with their lines
#     python narration_lint.py approve --by "<who read it aloud>"
#
# Voices: 3–4 is the sweet spot for a booth film (narrator + persona voices). Speak the question on screen
# EXACTLY as it is typed, so the glyph reveal can follow the voice word for word.
VOICES = {
    # the story, the turns, the close. The voice is chosen for its sentence ends: a narrator whose voice sinks on the last
    # words of a sentence loses them (`voices even` reads the speech of each take in 1.2 s windows and fails a spread over
    # 12 dB on a film with a v5.3 key). This one holds its level to the full stop. It speaks at its own rate: the title
    # line then fits a card beat of under nine seconds, and every narrator phase reads between 2.4 and 2.9 words a
    # second by the pace check
    "narrator":  ("en-US-GuyNeural",         "+0%"),
    "analyst":   ("en-US-AvaNeural",         "+5%"),   # first person: the notebook
    "lead":      ("en-US-ChristopherNeural", "+0%"),   # first person: the business question
    "assistant": ("en-US-BrianNeural",       "+2%"),   # the product's own voice (+8 % read 3.5 words/s — too fast for the text gate)
}

# With explicit cloud-TTS approval, a role may instead use OCI Speech while the other roles remain unchanged:
# "narrator": {"provider": "oci_speech", "voice": "Annabelle", "profile": "DEFAULT",
#                "language": "en-US", "model": "TTS_2_NATURAL", "tempo": 0.96},

# Optional keys on a phase (v5.3; the generator ignores the ones it does not know):
#   "from_take": "<clip id>"   the recorded take the line is spoken over (the wording sheet lists it beside the line)
#   "caption":   "<text>"      the display form of the line, where it differs from the spoken one (a figure in digits)
#   "rate":      "-8%"         the speed of this one line, in place of the rate of its voice
#   "pause":     seconds       extra silence after the phase, on top of the scene's gap
#   "silent":    "<reason>"    that silence is deliberate: QA accepts a wordless stretch over 2.0 s only when it is
#                              declared here (or in qa.json wordless_hold.allow)
#   "draft":     True          a line written before its take exists; a final build refuses it
SCENES = {
    "film": {
        "gap": 0.45,
        "pad": 0.10,
        "phases": [
            # the opening card stays up for two lines: who asks the question, then how it is answered today. Each line is
            # its own phase, so each is one storyboard beat of one sentence, and a cue on that card names the phase its
            # word is spoken in (wt('today', 'Today'))
            {"name": "hook", "voice": "narrator", "text":
             "Every Monday, the operations lead at Acme asks which regions missed their on-time delivery target."},
            # "rate" slows this one line: fifteen short words, which the narrator's own rate reads at just over three
            # words a second (the pace check counts the words of a phase against the length of its take)
            {"name": "today", "voice": "narrator", "rate": "-8%", "text":
             "Today an analyst works it out by hand, and the answer comes a day later."},
            {"name": "title", "voice": "narrator", "text":
             "Acme is a fictional company, and its data is synthetic. "
             "This is the same question, asked where the data already is."},
            {"name": "nb", "voice": "analyst", "from_take": "nb", "text":
             "This is my notebook. It loads the orders, filters the late deliveries and counts them by region. "
             "Last week, three regions were over target.",
             "caption":
             "This is my notebook. It loads the orders, filters the late deliveries and counts them by region. "
             "Last week, 3 regions were over target."},
            # the question is spoken exactly as it is typed. After it the send and the arriving answer play at the speed
            # they were recorded (1.75 s), and nobody speaks over them: the pause keeps the next line off until the
            # answer card has settled (scenes/shots.js stops the build if it has not). The gap between the two lines
            # is 0.45 + 0.7 + 0.1 = 1.25 s, under the 2.0 s at which a wordless stretch has to be declared
            {"name": "ask", "voice": "lead", "from_take": "q", "text":
             "Which regions missed their on-time delivery target last week?",
             "pause": 0.7},
            # the answer card read aloud: the same figure and the same names, in the order the card shows them
            {"name": "answer", "voice": "assistant", "from_take": "answer", "text":
             "Three regions missed their on-time delivery target last week: West, North and Central.",
             "caption":
             "3 regions missed their on-time delivery target last week: West, North and Central."},
            {"name": "close", "voice": "narrator", "text":
             "The answer comes from the same governed tables as the notebook. "
             "On Monday morning, the operations lead has it before the first meeting."},
        ],
    },
}

PLACED = {}
