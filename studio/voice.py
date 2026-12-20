"""Speaks the script with Kokoro, an open voice model that runs on the server. It also tells when each word is spoken."""

import contextlib
import ctypes
import functools
import gc
import logging
import re
import threading
from typing import Any

import numpy as np

from . import config

BREATH = 0.18  # seconds between two sentences
RATE = 24000
FRAME = 600  # the model counts time in steps of 600 samples
LONGEST = 500
LANGUAGES = {"British English": "en-gb", "American English": "en-us"}
logging.getLogger("phonemizer").setLevel(logging.ERROR)
one_at_a_time = threading.Lock()
Word = tuple[str, float, float]


@functools.cache
def reader(lang: str) -> Any:
    from phonemizer.backend import EspeakBackend
    engine()  # tells the library where espeak is
    return EspeakBackend(lang, preserve_punctuation=True, with_stress=True)


def sounds(texts: list[str], lang: str) -> list[list[int]]:
    """Each text as the numbers of its sounds."""
    tokenizer = engine()[1]
    return [tokenizer.tokenize("".join(c for c in t if c in tokenizer.vocab).strip()) for t in reader(lang).phonemize(texts)]


@functools.cache
def engine() -> tuple[Any, Any, Any]:
    """Loaded once, at the first video."""
    import onnxruntime as rt
    from kokoro_onnx.tokenizer import Tokenizer
    return rt.InferenceSession(config.VOICE_MODEL, providers=["CPUExecutionProvider"]), Tokenizer(), np.load(config.VOICES)


def rest() -> None:
    """Gives the memory of the voice back. FFmpeg needs it next, and small servers do not have room for both."""
    with one_at_a_time:
        engine.cache_clear()
        gc.collect()
        with contextlib.suppress(OSError, AttributeError):  # only Linux has this
            ctypes.CDLL("libc.so.6").malloc_trim(0)


def speak(text: str, voice: str = "bf_emma", language: str = "British English", speed: float = 1.0) -> tuple[np.ndarray, list[Word]]:
    """Returns the sound and the words as (word, start, end) in seconds."""
    parts: list[np.ndarray] = []
    words: list[Word] = []
    at = 0.0
    for piece in re.split(r"(?<=[a-z][.!?])\s+(?=[A-Z])", text.strip()):  # sentence by sentence: long texts need much more memory
        if parts:
            parts.append(np.zeros(int(RATE * BREATH), dtype=np.float32))
            at += BREATH
        wave, said = sentence(piece, voice, language, speed)
        parts.append(wave)
        words += [(w, a + at, b + at) for w, a, b in said]
        at += len(wave) / RATE
    return np.concatenate(parts), words


def sentence(text: str, voice: str, language: str, speed: float) -> tuple[np.ndarray, list[Word]]:
    with one_at_a_time:
        session, _, voices = engine()
        lang = LANGUAGES.get(language, "en-gb")
        words = text.split()
        ids, *alone = sounds([text, *(re.sub(r"[^\w'’%£$€°.,-]", "", w) or "-" for w in words)], lang)
        if not ids or len(ids) > LONGEST:
            raise ValueError(f"This sentence can not be spoken in one go ({len(ids)} sounds): {text[:80]}")
        style = voices[voice if voice in voices else "bf_emma"][len(ids)].astype(np.float32)
        wave, steps = session.run(None, {"input_ids": np.array([[0, *ids, 0]], dtype=np.int64), "style": style, "speed": np.array([speed], dtype=np.float32)})
        # How long each word is in sounds when spoken alone. In a sentence some words melt together, so only the share counts.
        size = [max(1, len(a)) if re.search(r"\w", w) else 0 for a, w in zip(alone, words, strict=True)]
    wave, steps = wave.reshape(-1), steps.reshape(-1)
    clock = np.concatenate([[0], np.cumsum(steps)]) * FRAME / RATE  # when each sound starts
    edge = np.concatenate([[0], np.cumsum(np.array(size) + 1)]) / (sum(size) + len(size)) * len(ids) + 1
    at = np.interp(edge, np.arange(len(clock)), clock)
    loud = np.flatnonzero(np.abs(wave) > 0.01)
    first, last = (max(0, int(loud[0]) - 600), min(len(wave), int(loud[-1]) + 1800)) if len(loud) else (0, len(wave))
    cut, end = first / RATE, (last - first) / RATE
    return wave[first:last], [(w, float(np.clip(at[i] - cut, 0, end)), float(np.clip(at[i + 1] - cut, 0, end))) for i, w in enumerate(words)]
