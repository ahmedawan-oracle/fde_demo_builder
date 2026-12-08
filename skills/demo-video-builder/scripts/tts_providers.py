#!/usr/bin/env python3
"""Voice-provider adapters for FDE multi-voice narration.

render_voice() asks the provider a voice names (Edge read-aloud or OCI Speech) for one take of one spoken line,
checks that the take is the whole line, and returns its word marks.

Word marks     [{"t": seconds from the start of the take, "d": seconds the word lasts, "w": the word}]. "d" is
               the engine's own figure (Edge: the duration of the word boundary; OCI: endTime - startTime, scaled
               by the tempo). It is left out when the engine gives none.
Whole takes    check_take(): the word marks hold at least 80 percent of the line's letters and digits and, when
               they follow the line letter for letter, reach its last word, however long the line is; the audio
               does not end more than 0.2 s before the last mark does; the audio is not shorter than 0.12 s a
               word (0.05 s a character of a script written without spaces), which is about half the time a
               fast read takes. A take that is not whole is asked for again, four tries in all. After the last
               try TakeIncomplete is raised and the file at the target path is left as it was, so a cut-off
               line never becomes the film clock.
Take cache     take_signature() is the sha256 of the text sent, the provider, the voice, the model, the language,
               the rate or tempo and the radio flag. cache_store() and cache_load() keep one take per signature
               as <signature>.mp3 with its word marks in <signature>.json, so a line that did not change is not
               sent to the provider again. A profile name, a config path, a region or an auth mode is never
               part of a signature or of a cache record.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import json
import os
import subprocess
import tempfile
import re
from difflib import SequenceMatcher
from pathlib import Path

_speech_verifiers = {}

RETRY_BACKOFF_S = 2.0     # seconds, times the number of the try, between two tries of one take
COVERAGE_MIN = 0.80       # share of the line's letters and digits that its word marks must hold
MARK_SLACK_S = 0.20       # the audio may end this long before the last word mark does
MIN_S_PER_WORD = 0.12     # no voice says a word in less: about half the time a fast read takes
MIN_S_PER_CHAR = 0.05     # the same for one character of a script written without spaces
# scripts written without spaces between words: kana, CJK ideographs, Thai and Lao, Myanmar, Khmer
_UNSPACED = ((0x3040, 0x30FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x0E00, 0x0EFF),
             (0x1000, 0x109F), (0x1780, 0x17FF))
_WORD = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")


class TakeIncomplete(RuntimeError):
    """A take that is not the whole line: marks that stop early, audio that ends early, or audio too short."""


def speech_verifier(language: str):
    model_path = os.environ.get("FDE_WHISPER_MODEL_PATH")
    if model_path and not Path(model_path).is_dir():
        raise ValueError("FDE_WHISPER_MODEL_PATH must be an existing local model directory")
    model_name = model_path or ("small.en" if language.startswith("en") else "small")
    if model_name not in _speech_verifiers:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ImportError("Narration verification requires faster-whisper") from exc
        _speech_verifiers[model_name] = WhisperModel(model_name, device="cpu", compute_type="int8")
    return _speech_verifiers[model_name]


def verify_audio_content(text: str, path: str, language: str = "en-US") -> None:
    """Reject valid audio containers that contain garbled synthesis."""
    verifier = speech_verifier(language)
    segments, _ = verifier.transcribe(path, beam_size=5, vad_filter=False,
                                     language=language.split("-")[0])
    recognized = " ".join(segment.text.strip() for segment in segments)
    normalize = lambda value: re.sub(r"[^\w]+", " ", value.casefold()).strip()
    score = SequenceMatcher(None, normalize(text), normalize(recognized), autojunk=False).ratio()
    if score < 0.80:
        raise RuntimeError(f"Narration contains unintelligible or mismatched audio (content score {score:.2f})")


def normalize_voice(raw: object) -> dict[str, object]:
    """Accept the original Edge tuple or an explicit provider dictionary."""
    if isinstance(raw, (tuple, list)) and len(raw) == 2:
        return {"provider": "edge", "voice": str(raw[0]), "speed": str(raw[1])}
    if not isinstance(raw, dict):
        raise ValueError("voice must be an Edge (voice, rate) pair or a provider dictionary")
    provider = str(raw.get("provider", "edge")).lower()
    if provider == "edge":
        return {
            "provider": provider,
            "voice": str(raw["voice"]),
            "speed": str(raw.get("rate", "+0%")),
        }
    if provider == "oci_speech":
        tempo = float(raw.get("tempo", 1.0))
        if not 0.75 <= tempo <= 1.25:
            raise ValueError("OCI Speech tempo must be between 0.75 and 1.25")
        return {
            "provider": provider,
            "voice": str(raw["voice"]),
            "speed": tempo,
            "profile": str(raw.get("profile", os.environ.get("OCI_CLI_PROFILE", "DEFAULT"))),
            "config_file": raw.get("config_file", os.environ.get("OCI_CLI_CONFIG_FILE")),
            "region": raw.get("region"),
            "auth": raw.get("auth"),
            "language": str(raw.get("language", "en-US")),
            "model": str(raw.get("model", "TTS_2_NATURAL")),
        }
    raise ValueError(f"unsupported voice provider: {provider}")


def bump_speed(provider: str, speed: object, percent: int) -> object:
    if provider == "edge":
        return f"{int(str(speed).rstrip('%')) + percent:+d}%"
    return min(1.25, round(float(speed) * (1 + percent / 100), 4))


# ---------------------------------------------------------------------------------------------- whole takes
def _letters(value: object) -> str:
    """The letters and digits of a text, case folded: what a line and its word marks are compared by."""
    return "".join(ch for ch in str(value).casefold() if ch.isalnum())


def _is_unspaced(ch: str) -> bool:
    return any(low <= ord(ch) <= high for low, high in _UNSPACED)


def min_seconds(text: str) -> float:
    """The shortest time any voice needs for a line. A floor, far below a normal read."""
    characters = sum(1 for ch in str(text) if ch.isalnum() and _is_unspaced(ch))
    words = sum(1 for word in _WORD.findall(str(text)) if any(ch.isalnum() and not _is_unspaced(ch) for ch in word))
    return round(MIN_S_PER_WORD * words + MIN_S_PER_CHAR * characters, 3)


def _marked_until(body: str, marked: list[str]) -> int | None:
    """How far into a line its word marks reach when they follow it letter for letter; None when they do not
    (an engine that writes its marks another way than the line is written cannot be judged by them)."""
    cursor = 0
    for token in marked:
        at = body.find(token, cursor)
        if at < 0:
            return None
        cursor = at + len(token)
    return cursor


def check_take(text: str, words: list[dict[str, object]], duration: float) -> None:
    """Raise TakeIncomplete unless the take is the whole line: see the module docstring for the three tests."""
    body = _letters(text)
    marked = [token for token in (_letters(word.get("w", "")) for word in words) if token]
    if body:
        held = sum(len(token) for token in marked)
        if held < COVERAGE_MIN * len(body):
            raise TakeIncomplete(f"the word marks hold {held} of the line's {len(body)} letters and digits")
        # a long line that loses one short last word still holds nearly all of its letters: the share alone cannot tell
        reach = _marked_until(body, marked)
        if reach is not None and reach < len(body):
            raise TakeIncomplete(f"the word marks stop at \"{words[-1].get('w', '')}\", before the last word of the line")
    if words:
        last = words[-1]
        end = float(last["t"]) + float(last.get("d") or 0.0)
        if duration < end - MARK_SLACK_S:
            raise TakeIncomplete(f"{duration:.2f} s of audio for word marks that run to {end:.2f} s")
    floor = min_seconds(text)
    if duration < floor:
        raise TakeIncomplete(f"{duration:.2f} s of audio for a line that no voice says in under {floor:.2f} s")


def audio_duration(path: str) -> float:
    """Seconds of audio in a file, as ffprobe reads it."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True,
        )
    except FileNotFoundError as exc:
        raise FileNotFoundError("ffprobe was not found: a take is measured with it. Install ffmpeg and put it on the PATH.") from exc
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"ffprobe could not measure {Path(path).name}") from exc


# ---------------------------------------------------------------------------------------------- the take cache
def take_signature(text: str, voice: dict[str, object], speed: object, radio: bool = False) -> str:
    """Everything that decides how a line sounds, as one sha256. White space in the text does not count."""
    provider = str(voice["provider"])
    key = {
        "format": 1,
        "text": " ".join(str(text).split()),
        "provider": provider,
        "voice": str(voice["voice"]),
        "model": str(voice.get("model") or ""),
        "language": str(voice.get("language") or ""),
        "speed": f"{float(speed):.4f}" if provider == "oci_speech" else str(speed).strip(),
        "radio": bool(radio),
    }
    packed = json.dumps(key, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(packed.encode("utf-8")).hexdigest()


def cache_files(cache_dir: str, signature: str) -> tuple[str, str]:
    """(the MP3 of a cached take, the JSON file with its word marks)."""
    return os.path.join(cache_dir, signature + ".mp3"), os.path.join(cache_dir, signature + ".json")


def cache_load(cache_dir: str, signature: str) -> tuple[str, list[dict[str, object]]] | None:
    """The cached take of a signature as (its MP3, its word marks), or None when there is none to trust."""
    audio, marks = cache_files(cache_dir, signature)
    if not (os.path.isfile(audio) and os.path.isfile(marks)):
        return None
    try:
        with open(marks, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return None
    words = record.get("words") if isinstance(record, dict) else None
    if not isinstance(words, list) or not words or record.get("signature") != signature:
        return None
    for word in words:
        if not isinstance(word, dict) or "w" not in word or isinstance(word.get("t"), bool) \
                or not isinstance(word.get("t"), (int, float)):
            return None
    return audio, words


def cache_store(cache_dir: str, signature: str, words: list[dict[str, object]],
                voice: dict[str, object] | None = None, speed: object = None, radio: bool = False) -> None:
    """Record the word marks of the take that sits at cache_files()[0]. The take counts as cached from here on."""
    voice = voice or {}
    record = {
        "signature": signature,
        "provider": str(voice.get("provider") or ""),
        "voice": str(voice.get("voice") or ""),
        "model": str(voice.get("model") or ""),
        "speed": "" if speed is None else str(speed),
        "radio": bool(radio),
        "words": words,
    }
    target = cache_files(cache_dir, signature)[1]
    with open(target + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1)
    os.replace(target + ".tmp", target)


def cache_drop(cache_dir: str, signature: str) -> None:
    """Forget a cached take: without its word marks the MP3 is not read again."""
    try:
        os.remove(cache_files(cache_dir, signature)[1])
    except FileNotFoundError:
        pass


# ---------------------------------------------------------------------------------------------- providers
def parse_oci_response(payload: dict[str, object], tempo: float = 1.0) -> tuple[bytes, list[dict[str, object]]]:
    """Decode OCI's JSON audio stream and normalize its word marks."""
    encoded = payload.get("audioStream")
    if not isinstance(encoded, (str, bytes)):
        raise RuntimeError("OCI Speech response has no audioStream")
    if isinstance(encoded, str) and encoded.startswith(("b'", 'b"')):
        encoded = ast.literal_eval(encoded)
    if isinstance(encoded, str):
        encoded = encoded.encode("ascii")
    audio = base64.b64decode(encoded, validate=True)
    sentences = payload.get("markers", {}).get("sentences", [])  # type: ignore[union-attr]
    words = []
    for sentence in sentences:
        for word in sentence.get("words", []):
            start = float(word["startTime"])
            mark: dict[str, object] = {"t": round(start / tempo, 3)}
            try:
                length = round((float(word["endTime"]) - start) / tempo, 3)
            except (KeyError, TypeError, ValueError):
                length = 0.0
            if length > 0:
                mark["d"] = length
            mark["w"] = str(word["value"])
            words.append(mark)
    if not audio or not words:
        raise RuntimeError("OCI Speech response is missing audio or word marks")
    return audio, words


def _render_oci(text: str, voice: dict[str, object], speed: float, path: str) -> list[dict[str, object]]:
    config = {
        "modelFamily": "ORACLE",
        "modelDetails": {
            "modelName": voice["model"],
            "voiceId": voice["voice"],
            "languageCode": voice["language"],
        },
        "speechSettings": {
            "outputFormat": "JSON",
            "sampleRateInHz": 24000,
            "speechMarkTypes": ["WORD", "SENTENCE"],
            "textType": "TEXT",
        },
    }
    with tempfile.TemporaryDirectory(prefix="fde-oci-speech-") as work:
        response = Path(work) / "response.json"
        source = Path(work) / "voice.ogg"
        cmd = [
            "oci", "speech", "synthesize-speech",
            "--profile", str(voice["profile"]),
            "--text", text,
            "--file", str(response),
            "--configuration", json.dumps(config, separators=(",", ":")),
        ]
        if voice.get("config_file"):
            cmd += ["--config-file", str(voice["config_file"])]
        if voice.get("region"):
            cmd += ["--region", str(voice["region"])]
        if voice.get("auth"):
            cmd += ["--auth", str(voice["auth"])]
        response_call = subprocess.run(cmd, capture_output=True, text=True)
        if response_call.returncode:
            try:
                error = json.loads(response_call.stderr.split("ServiceError:", 1)[-1].strip())
                code = str(error.get("code", "RequestFailed"))
            except (ValueError, TypeError):
                code = "RequestFailed"
            detail = (response_call.stderr or "").strip().replace("\n", " ")[-300:]
            raise RuntimeError(f"OCI Speech failed: {code}; verify the selected profile, region and voice"
                               + (f" ({detail})" if detail else ""))
        audio, words = parse_oci_response(json.loads(response.read_text(encoding="utf-8")), speed)
        source.write_bytes(audio)
        ffmpeg = ["ffmpeg", "-y", "-i", str(source)]
        if abs(speed - 1.0) > 1e-6:
            ffmpeg += ["-af", f"atempo={speed:.4f}"]
        ffmpeg += ["-c:a", "libmp3lame", "-q:a", "2", path]
        subprocess.run(ffmpeg, check=True, capture_output=True)
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            check=True, capture_output=True, text=True,
        )
        duration = float(result.stdout.strip())
        if any(float(word["t"]) < 0 or float(word["t"]) >= duration for word in words):
            raise RuntimeError("OCI Speech word offsets fall outside the decoded audio duration")
        verify_audio_content(text, path, str(voice["language"]))
    return words


async def _render_edge(text: str, voice: dict[str, object], speed: object, path: str) -> list[dict[str, object]]:
    import edge_tts

    words: list[dict[str, object]] = []
    audio = b""
    communicate = edge_tts.Communicate(text, str(voice["voice"]), rate=str(speed), boundary="WordBoundary")
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            mark: dict[str, object] = {"t": round(chunk["offset"] / 1e7, 3)}
            length = chunk.get("duration")
            if isinstance(length, (int, float)) and not isinstance(length, bool) and round(length / 1e7, 3) > 0:
                mark["d"] = round(length / 1e7, 3)
            mark["w"] = chunk["text"]
            words.append(mark)
    if not audio or not words:
        raise RuntimeError("Edge TTS returned no audio or word marks")
    Path(path).write_bytes(audio)
    return words


async def render_voice(
    text: str,
    voice: dict[str, object],
    speed: object,
    path: str,
    tries: int = 4,
) -> list[dict[str, object]]:
    """Render a phrase and return word offsets relative to that phrase.

    Every try is written beside `path` and moved there only when check_take() finds the whole line in it. A take
    that is not whole is asked for again; after the last try the error is raised and `path` is left as it was."""
    if voice["provider"] == "oci_speech":
        await asyncio.to_thread(speech_verifier, str(voice["language"]))
    root, extension = os.path.splitext(str(path))
    part = f"{root}.part{extension or '.mp3'}"
    try:
        for attempt in range(tries):
            try:
                if voice["provider"] == "oci_speech":
                    words = await asyncio.to_thread(_render_oci, text, voice, float(speed), part)
                else:
                    words = await _render_edge(text, voice, speed, part)
            except ImportError:                      # the client package is not installed: asking again cannot help
                raise
            except Exception as error:               # the provider or the network: asked again
                failure: Exception = error
            else:
                try:
                    # ffprobe missing is an OSError: raised at once, because asking the provider again cannot help
                    check_take(text, words, audio_duration(part))
                except RuntimeError as error:        # audio that cannot be measured, or a take that is not whole
                    failure = error if isinstance(error, TakeIncomplete) else TakeIncomplete(str(error))
                else:
                    os.replace(part, path)
                    return words
            if attempt == tries - 1:
                raise failure
            reason = str(failure) if isinstance(failure, TakeIncomplete) else f"{type(failure).__name__}: {failure}"
            print(f"  retry {attempt + 1} for {Path(path).name}: {reason[:200]}")
            await asyncio.sleep(RETRY_BACKOFF_S * (attempt + 1))
    finally:
        if os.path.exists(part):
            os.remove(part)

    raise AssertionError("unreachable")
