#!/usr/bin/env python3
"""Deterministic checks for the voice-provider adapters: word marks with their lengths, whole takes, the take
cache, the retry of a cut-off take, and the optional OCI Speech adapter. No speech is made and nothing is sent."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import io
import json
import os
import sys
import tempfile
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "skills" / "demo-video-builder" / "scripts"))

from tts_providers import bump_speed, normalize_voice, parse_oci_response  # noqa: E402
import tts_providers

LINE = "Acme Freight moves nine hundred loads a day."


def refused(text: str, words: list[dict[str, object]], seconds: float) -> str:
    """The reason check_take() gives for a take that is not whole; '' when it passes."""
    try:
        tts_providers.check_take(text, words, seconds)
    except tts_providers.TakeIncomplete as error:
        return str(error)
    return ""


def whole_takes() -> None:
    marks = [{"t": round(0.4 * i, 3), "d": 0.3, "w": word.strip(".")} for i, word in enumerate(LINE.split())]
    bare = [{"t": mark["t"], "w": mark["w"]} for mark in marks]
    # takes that are whole
    assert not refused(LINE, marks, 3.6)
    assert not refused(LINE, bare, 3.3), "marks without a length are judged by where the last word starts"
    assert not refused("Watch.", [{"t": 0.05, "d": 0.3, "w": "Watch"}], 0.6), "a one-word line"
    assert not refused("Check-in opens at six, and it's quiet.", [
        {"t": 0.0, "d": 0.3, "w": "Check"}, {"t": 0.3, "d": 0.2, "w": "in"}, {"t": 0.6, "d": 0.3, "w": "opens"},
        {"t": 1.0, "d": 0.1, "w": "at"}, {"t": 1.2, "d": 0.3, "w": "six"}, {"t": 1.5, "d": 0.0, "w": ","},
        {"t": 1.7, "d": 0.2, "w": "and"}, {"t": 1.9, "d": 0.2, "w": "it's"}, {"t": 2.2, "d": 0.4, "w": "quiet"},
    ], 3.0), "an engine that splits a hyphenated word and marks a comma"
    assert not refused(LINE, [m for m in marks if m["w"] != "a"], 3.6), "a small word without a mark, the last word marked"
    assert not refused(LINE, marks, 2.95) and refused(LINE, marks, 2.85), "audio may end 0.2 s before the last mark does, not more"
    spoken = "The truck leaves the depot before nine."
    as_digits = [{"t": round(0.4 * i, 3), "d": 0.3, "w": word} for i, word in enumerate("The truck leaves the depot before 9".split())]
    assert not refused(spoken, as_digits, 3.2), "an engine that writes a mark another way than the line is not judged by its last mark"
    assert "before the last word" in refused(spoken, as_digits[:-1], 3.2), "the same marks, one word short, are"
    again = "The planner checks every row of the long list, the list."
    short = [{"t": round(0.3 * i, 3), "d": 0.2, "w": w} for i, w in enumerate("The planner checks every row of the long list,".split())]
    assert "before the last word" in refused(again, short, 3.6), "marks that stop on a word the line also ends with are still found short"
    # a long line that loses its short last word still holds 98 percent of its letters: the last word decides
    long_line = ("The notebook counts the late loads for each depot, and the planner reads the list before the first truck "
                 "leaves the yard in the morning, so nobody waits at the gate for it.")
    long_marks = [{"t": round(0.3 * i, 3), "d": 0.24, "w": w.strip(".,")} for i, w in enumerate(long_line.split())]
    assert len(long_marks) == 33 and not refused(long_line, long_marks, 10.4), "the whole long line"
    assert 'stop at "for", before the last word' in refused(long_line, long_marks[:-1], 9.6), \
        "marks and audio that both stop one short word early on a long line"
    assert 'stop at "for", before the last word' in refused(long_line, long_marks[:-1], 10.4), "the same marks under audio of full length"
    assert not refused(long_line, [m for m in long_marks if m["w"] != "in"], 10.4), "a small word in the middle without a mark still passes"
    # takes that are not
    assert "hold 16 of the line's 36" in refused(LINE, marks[:3], 3.6), "marks that stop half way"
    assert "before the last word" in refused(LINE, marks[:-1], 3.6), "marks that stop one word early"
    assert "word marks that run to 3.10 s" in refused(LINE, marks, 2.0), "audio that ends before the marks do"
    assert "no voice says in under 0.96 s" in refused(LINE, [{"t": 0.0, "w": m["w"]} for m in marks], 0.2), "a 0.2 s take of an eight-word line"
    assert "hold 0 of" in refused(LINE, [], 3.6), "no word mark at all"
    # the floor: 0.12 s a word; 0.05 s a character of a script written without spaces
    assert tts_providers.min_seconds(LINE) == 0.96 and tts_providers.min_seconds("twenty-three point five") == 0.36
    assert tts_providers.min_seconds("\u5148\u9031\u306f\u4e5d\u53f0\u3067\u3057\u305f\u3002") == 0.4
    assert tts_providers.min_seconds("\u5148\u9031\u306f Acme \u3067\u3057\u305f") == 0.42


def signatures_and_cache() -> None:
    sign = tts_providers.take_signature
    edge = normalize_voice(("en-GB-AcmeOneNeural", "+3%"))
    base = sign("Acme moves freight.", edge, "+3%")
    assert len(base) == 64 and base == sign("Acme  moves\n freight. ", edge, "+3%"), "white space does not make a new take"
    others = [
        sign("Acme moves freight!", edge, "+3%"), sign("Acme moves freight.", edge, "+4%"),
        sign("Acme moves freight.", edge, "+3%", radio=True),
        sign("Acme moves freight.", normalize_voice(("en-GB-AcmeTwoNeural", "+3%")), "+3%"),
    ]
    assert len({base, *others}) == 5, "the text, the rate, the radio flag and the voice each make a new take"
    here = normalize_voice({"provider": "oci_speech", "voice": "Annabelle", "profile": "TEAM", "config_file": "one"})
    there = normalize_voice({"provider": "oci_speech", "voice": "Annabelle", "profile": "OTHER", "config_file": "two",
                             "region": "example", "auth": "security_token"})
    assert sign("Acme moves freight.", here, 1.0) == sign("Acme moves freight.", there, 1), \
        "the profile, the config file, the region and the auth mode are not part of a take; 1 and 1.0 are one tempo"
    assert sign("Acme moves freight.", here, 1.0) != sign("Acme moves freight.", here, 1.05)
    assert sign("Acme moves freight.", here, 1.0) != sign("Acme moves freight.", dict(here, model="OTHER_MODEL"), 1.0)
    assert sign("Acme moves freight.", here, 1.0) != sign("Acme moves freight.", dict(here, language="en-GB"), 1.0)
    assert sign("Acme moves freight.", here, 1.0) != base, "the provider is part of a take"

    words = [{"t": 0.0, "d": 0.3, "w": "Acme"}, {"t": 0.4, "d": 0.3, "w": "moves"}, {"t": 0.8, "d": 0.4, "w": "freight"}]
    with tempfile.TemporaryDirectory() as work:
        audio, marks = tts_providers.cache_files(work, base)
        assert tts_providers.cache_load(work, base) is None
        Path(audio).write_bytes(b"a take")
        assert tts_providers.cache_load(work, base) is None, "an MP3 without its word marks is not a cached take"
        tts_providers.cache_store(work, base, words, here, 1.0, radio=False)
        assert tts_providers.cache_load(work, base) == (audio, words)
        text = Path(marks).read_text(encoding="utf-8")
        assert "TEAM" not in text and '"one"' not in text, "a cache record holds no profile name and no config path"
        assert not os.path.exists(marks + ".tmp")
        for damaged in ("{", json.dumps({"signature": "another", "words": words}), json.dumps({"signature": base, "words": []}),
                        json.dumps({"signature": base, "words": [{"w": "Acme"}]}), json.dumps([1, 2])):
            Path(marks).write_text(damaged, encoding="utf-8")
            assert tts_providers.cache_load(work, base) is None, damaged
        tts_providers.cache_store(work, base, words)
        assert tts_providers.cache_load(work, base) == (audio, words)
        tts_providers.cache_drop(work, base)
        tts_providers.cache_drop(work, base)
        assert tts_providers.cache_load(work, base) is None and os.path.exists(audio)


class FakeCommunicate:
    """The read-aloud client, replaced: hands out the takes queued in `takes`, one per request."""

    takes: list[object] = []
    requests: list[tuple[str, str, str, str]] = []

    def __init__(self, text, voice, rate="+0%", boundary="SentenceBoundary"):
        FakeCommunicate.requests.append((text, voice, rate, boundary))

    async def stream(self):
        take = FakeCommunicate.takes.pop(0)
        if isinstance(take, Exception):
            raise take
        seconds, marks = take
        for offset, length, word in marks:
            yield {"type": "WordBoundary", "offset": int(offset * 1e7), "duration": int(length * 1e7), "text": word}
        yield {"type": "audio", "data": b"%.3f" % seconds}


def rendering() -> None:
    whole = (3.6, [(0.4 * i, 0.3, word.strip(".")) for i, word in enumerate(LINE.split())])
    cut = (3.6, whole[1][:3])
    short = (0.2, [(0.0, 0.0, word.strip(".")) for word in LINE.split()])
    voice = normalize_voice(("en-GB-AcmeOneNeural", "+3%"))

    def render(*takes, path):
        FakeCommunicate.takes, FakeCommunicate.requests = list(takes), []
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                words = asyncio.run(tts_providers.render_voice(LINE, voice, "+3%", path))
            except Exception as error:
                return error, out.getvalue(), len(FakeCommunicate.requests)
        return words, out.getvalue(), len(FakeCommunicate.requests)

    with tempfile.TemporaryDirectory() as work, patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}), \
            patch.object(tts_providers, "audio_duration", side_effect=lambda path: float(Path(path).read_bytes())), \
            patch.object(tts_providers, "RETRY_BACKOFF_S", 0):
        path = str(Path(work) / "film_hook.mp3")
        words, said, asked = render(whole, path=path)
        assert asked == 1 and FakeCommunicate.requests[0] == (LINE, "en-GB-AcmeOneNeural", "+3%", "WordBoundary")
        assert words[0] == {"t": 0.0, "d": 0.3, "w": "Acme"} and words[-1] == {"t": 2.8, "d": 0.3, "w": "day"}, words
        assert list(words[0]) == ["t", "d", "w"] and Path(path).read_bytes() == b"3.600" and os.listdir(work) == ["film_hook.mp3"]
        words, said, asked = render((3.6, [(0.0, 0.0, "Acme")] + whole[1][1:]), path=path)
        assert "d" not in words[0] and words[1]["d"] == 0.3, "a mark the engine gives no length has no d"

        Path(path).write_bytes(b"the take in place")
        words, said, asked = render(cut, whole, path=path)
        assert asked == 2 and len(words) == 8 and "retry 1 for film_hook.mp3: the word marks hold 16" in said, said
        assert Path(path).read_bytes() == b"3.600", "the whole take replaced the one in place"

        Path(path).write_bytes(b"the take in place")
        error, said, asked = render(cut, short, cut, short, path=path)
        assert isinstance(error, tts_providers.TakeIncomplete) and asked == 4 and said.count("retry") == 3, (error, said)
        assert Path(path).read_bytes() == b"the take in place" and os.listdir(work) == ["film_hook.mp3"], \
            "a take that never came whole leaves the file as it was, and nothing beside it"

        words, said, asked = render(RuntimeError("no audio was received"), ConnectionError("reset"), whole, path=path)
        assert asked == 3 and len(words) == 8 and "retry 2 for film_hook.mp3: ConnectionError: reset" in said, said

        with patch.object(tts_providers, "audio_duration", side_effect=FileNotFoundError("ffprobe")):
            error, said, asked = render(whole, whole, path=path)
        assert isinstance(error, FileNotFoundError) and asked == 1, "a missing ffprobe is not a reason to send the line again"
        with patch.dict(sys.modules, {"edge_tts": None}):
            error, said, asked = render(whole, path=path)
        assert isinstance(error, ImportError) and asked == 0 and "retry" not in said, "a client package that is not installed is not asked again"
        with patch.object(tts_providers, "audio_duration", side_effect=RuntimeError("ffprobe could not measure film_hook.part.mp3")):
            error, said, asked = render(whole, whole, whole, whole, path=path)
        assert isinstance(error, tts_providers.TakeIncomplete) and asked == 4, "audio that cannot be measured is asked for again"
    with patch.object(tts_providers.subprocess, "run", side_effect=FileNotFoundError("the system cannot find the file")):
        try:
            tts_providers.audio_duration("take.mp3")
        except FileNotFoundError as error:
            assert "ffprobe was not found" in str(error), "a missing ffprobe is named, not left as a bare system error"
        else:
            raise AssertionError("a missing ffprobe was not reported")


def main() -> None:
    edge = normalize_voice(("en-US-AvaNeural", "+3%"))
    assert edge == {"provider": "edge", "voice": "en-US-AvaNeural", "speed": "+3%"}
    oci = normalize_voice({"provider": "oci_speech", "voice": "Annabelle", "tempo": 0.96, "profile": "DEFAULT"})
    assert oci["provider"] == "oci_speech" and oci["profile"] == "DEFAULT" and oci["speed"] == 0.96
    assert bump_speed("edge", "+3%", 7) == "+10%"
    assert bump_speed("oci_speech", 1.0, 7) == 1.07

    audio = b"OggS-test-audio"
    payload = {
        "audioStream": repr(base64.b64encode(audio)),
        "markers": {
            "sentences": [
                {"words": [{"startTime": 0.96, "endTime": 1.2, "value": "Acme"}]}
            ]
        },
    }
    decoded, words = parse_oci_response(payload, tempo=0.96)
    assert decoded == audio
    assert words == [{"t": 1.0, "d": 0.25, "w": "Acme"}] and list(words[0]) == ["t", "d", "w"]
    for end in ({}, {"endTime": 0.96}, {"endTime": None}, {"endTime": "soon"}):
        bare = {"audioStream": payload["audioStream"],
                "markers": {"sentences": [{"words": [dict({"startTime": 0.96, "value": "Acme"}, **end)]}]}}
        assert parse_oci_response(bare, tempo=0.96)[1] == [{"t": 1.0, "w": "Acme"}], "a word with no usable end time has no d"
    tts_providers._speech_verifiers["small.en"] = SimpleNamespace(
        transcribe=lambda path, **options: ([SimpleNamespace(text="Acme service teams act sooner.")], None)
    )
    with patch.dict(os.environ, {"FDE_WHISPER_MODEL_PATH": ""}):
        tts_providers.verify_audio_content("Acme service teams act sooner.", "unused.mp3")
        try:
            tts_providers.verify_audio_content("Our notebook builds a scored district summary.", "unused.mp3")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Mismatched speech was accepted")
    tts_providers._speech_verifiers.clear()

    loaded = []
    def model_factory(name, **options):
        loaded.append((name, options))
        return object()

    with tempfile.TemporaryDirectory() as work:
        with patch.dict(os.environ, {"FDE_WHISPER_MODEL_PATH": work}), patch.dict(
            sys.modules, {"faster_whisper": SimpleNamespace(WhisperModel=model_factory)}
        ):
            assert tts_providers.speech_verifier("en-US") is tts_providers.speech_verifier("en-US")
            assert loaded == [(work, {"device": "cpu", "compute_type": "int8"})]
        with patch.dict(os.environ, {"FDE_WHISPER_MODEL_PATH": str(Path(work) / "missing")}):
            try:
                tts_providers.speech_verifier("en-US")
            except ValueError:
                pass
            else:
                raise AssertionError("Missing pinned ASR directory silently fell back")

        commands = []
        def run(command, **options):
            commands.append(command)
            if command[0] == "oci":
                Path(command[command.index("--file") + 1]).write_text(json.dumps(payload))
            return SimpleNamespace(returncode=0, stdout="2.0", stderr="")

        with patch.dict(os.environ, {"OCI_CLI_CONFIG_FILE": "env config", "OCI_CLI_PROFILE": "TEAM"}):
            inherited = normalize_voice({"provider": "oci_speech", "voice": "Brian"})
            assert inherited["config_file"] == "env config" and inherited["profile"] == "TEAM"
            explicit = normalize_voice({"provider": "oci_speech", "voice": "Brian", "profile": "DEMO",
                                        "config_file": "custom config", "auth": "security_token", "region": "example"})
        with patch.object(tts_providers.subprocess, "run", side_effect=run), patch.object(
            tts_providers, "verify_audio_content"
        ) as verify:
            tts_providers._render_oci("A verified result", explicit, 1.0, str(Path(work) / "audio.mp3"))
            verify.assert_called_once()
        for flag, value in (("--config-file", "custom config"), ("--profile", "DEMO"),
                            ("--auth", "security_token"), ("--region", "example")):
            assert commands[0][commands[0].index(flag) + 1] == value
    tts_providers._speech_verifiers.clear()
    whole_takes()
    signatures_and_cache()
    rendering()
    print("Voice provider adapters are valid.")


if __name__ == "__main__":
    main()
