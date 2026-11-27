"""Pronunciation assessment for read-aloud speaking items (phoneme level).

Whisper is a word recogniser with a strong language model: it tends to "hear" the intended word
even when a sound was mispronounced, so its transcript cannot judge pronunciation. Here a separate
acoustic model that writes down the **sounds** it hears (no language model) is compared with the
sounds the target sentence should have:

1. ``phonemes_for_text`` turns fully vowelled MSA into phonemes (the Halabi phoneme set used by the
   Arabic Speech Corpus): consonants, short vowels a/u/i, long vowels aa/uu/ii, shadda as a doubled
   consonant, the definite article with sun/moon letters, hamzat al-wasl, tanween, long-vowel
   letters and silent alifs. Final case vowels and tanween are **optional** (readers often pause on
   them), so leaving them out is not an error. Written from the rules of MSA pronunciation; the
   phoneme symbols follow Halabi's convention so they match the model's output.
2. ``PhonemeRecognizer`` runs ``MostafaMaroof/wav2vec2-arabic-phoneme-asr`` (Apache-2.0, wav2vec2
   XLSR-53 fine-tuned on the Arabic Speech Corpus and IqraEval; ~3-9 % phoneme error on its test
   sets). The model is downloaded once (~1.3 GB) and runs on CPU.
3. ``assess`` aligns both sequences (weighted edit distance: consonants count more than vowels,
   omitted optional sounds cost nothing) and returns a 0-1 score plus word-level findings such as
   "ح sounded like ه in «حديقة»" or "check the short vowel in «كَتَبَ»".

Limits (shown to learners): it checks sounds, not stress or intonation; most model errors are short
vowels, so vowel findings are worded as "check"; it is automatic feedback, not a teacher's rating.
Texts that are not fully vowelled are compared on consonants only.
"""

from __future__ import annotations

import io
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

MODEL_ID = os.getenv("PRONUNCIATION_MODEL", "MostafaMaroof/wav2vec2-arabic-phoneme-asr")
PRONUNCIATION_TASKS = ("read_aloud", "repeat_after_audio")
# A reading passes pronunciation at >= 0.6. Validated on 30 human recordings (27 Nov 2026): correct
# readings scored 0.87-1.00 (median 0.97); a recording of a different sentence scored <= 0.27.
PASS_SCORE = 0.6
def enabled() -> bool:
    """PRONUNCIATION_ENABLED (default true), read at call time so tests and deployments can switch it off."""
    return os.getenv("PRONUNCIATION_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")

# ------------------------------------------------------------------ text -> phonemes

FATHA, DAMMA, KASRA, SUKUN, SHADDA = "َ", "ُ", "ِ", "ْ", "ّ"
FATHATAN, DAMMATAN, KASRATAN = "ً", "ٌ", "ٍ"
DAGGER_ALIF = "ٰ"
DIACRITICS = {FATHA, DAMMA, KASRA, SUKUN, SHADDA, FATHATAN, DAMMATAN, KASRATAN, DAGGER_ALIF}
SHORT = {FATHA: "a", DAMMA: "u", KASRA: "i"}
TANWEEN = {FATHATAN: "a", DAMMATAN: "u", KASRATAN: "i"}

CONSONANTS = {
    "ب": "b", "ت": "t", "ث": "^", "ج": "j", "ح": "H", "خ": "x", "د": "d", "ذ": "*", "ر": "r",
    "ز": "z", "س": "s", "ش": "$", "ص": "S", "ض": "D", "ط": "T", "ظ": "Z", "ع": "E", "غ": "g",
    "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h",
    "ء": "<", "أ": "<", "إ": "<", "ؤ": "<", "ئ": "<",
}
VOWELS = {"a", "u", "i", "aa", "uu", "ii"}
LETTER_FOR = {v: k for k, v in CONSONANTS.items() if k not in "أإؤئ"}
LETTER_FOR.update({"<": "ء", "w": "و", "y": "ي"})
VOWEL_NAME = {"a": "fatha (a)", "u": "damma (u)", "i": "kasra (i)", "aa": "long ā", "uu": "long ū", "ii": "long ī"}
PREFIXES = set("وفبكل")


@dataclass
class Phone:
    symbol: str
    word: int
    optional: bool = False


@dataclass
class Unit:
    letter: str
    marks: set = field(default_factory=set)


def _units(word: str) -> list[Unit]:
    units: list[Unit] = []
    for ch in word:
        if ch in DIACRITICS:
            if units:
                units[-1].marks.add(ch)
        elif ch == "ٱ":
            units.append(Unit("ا"))
        elif "ء" <= ch <= "ي":
            units.append(Unit(ch))
    return units


def vowelled_ratio(text: str) -> float:
    """Share of letters that carry a diacritic (a fully vowelled text is close to 1)."""
    units = [u for w in text.split() for u in _units(w)]
    letters = [u for u in units if u.letter not in "اىو ي"]
    if not letters:
        return 0.0
    return sum(1 for u in letters if u.marks) / len(letters)


def words_of(text: str) -> list[str]:
    return [w for w in re.split(r"[\s،؛؟.,!?:;«»\"'()\-]+", text) if _units(w)]


def phonemes_for_text(text: str) -> tuple[list[Phone], list[str]]:
    """Phonemes of a vowelled MSA sentence (connected reading) and the words they belong to."""
    words = words_of(text)
    phones: list[Phone] = []
    for wi, word in enumerate(words):
        units = _units(word)
        out: list[Phone] = []
        n = len(units)
        i = 0
        while i < n:
            u = units[i]
            nxt = units[i + 1] if i + 1 < n else None
            letter = u.letter
            # --- alif
            if letter in "اى":
                if letter == "ا" and (i == 0 or _article_after(units, i)):
                    # hamzat al-wasl (incl. the article): silent inside the sentence
                    if wi == 0 and i == 0:
                        vowel = "u" if n > 2 and DAMMA in units[2].marks else (
                            "a" if nxt is not None and nxt.letter == "ل" else "i")
                        out += [Phone("<", wi, True), Phone(vowel, wi, True)]
                    i += 1
                    continue
                if FATHATAN in u.marks:              # tanween written on the alif itself
                    out += [Phone("a", wi, True), Phone("n", wi, True)]
                    i += 1
                    continue
                if out and out[-1].symbol == "n" and out[-1].optional and i == n - 1:
                    i += 1                           # the alif that carries tanween al-fath
                    continue
                prev = units[i - 1] if i else None
                if prev is not None and prev.letter == "و" and i == n - 1:
                    i += 1          # alif after the plural waw: silent
                    continue
                out.append(Phone("aa", wi))
                i += 1
                continue
            if letter == "آ":
                out += [Phone("<", wi), Phone("aa", wi)]
                i += 1
                continue
            # --- taa marbuta
            if letter == "ة":
                vowel_marks = u.marks & (set(SHORT) | set(TANWEEN))
                final = wi == len(words) - 1
                if vowel_marks and not final:
                    out.append(Phone("t", wi))
                    out += _vowel(u, wi, last=i == n - 1)
                else:
                    out.append(Phone("t", wi, True))
                i += 1
                continue
            # --- lam of the article before a sun letter (written without sukun, next has shadda)
            if letter == "ل" and not (u.marks - {SUKUN}) and nxt is not None and SHADDA in nxt.marks \
                    and i <= 2 and SUKUN not in u.marks:
                i += 1
                continue
            # --- waw / ya as long vowels
            if letter in "وي" and not (u.marks - {SUKUN}) and out:
                last = out[-1].symbol
                if (letter == "و" and last == "u") or (letter == "ي" and last == "i"):
                    out[-1] = Phone(last * 2, wi)
                    i += 1
                    continue
                if not u.marks and i > 0 and last not in VOWELS:
                    # partly vowelled text (في، وحيد، يقول): a bare و/ي after an unvowelled
                    # consonant is the long vowel
                    out.append(Phone("ii" if letter == "ي" else "uu", wi))
                    i += 1
                    continue
            # --- -iyy- / -uww-: read (and transcribed by the model) as long vowel + y / w
            if letter in "وي" and SHADDA in u.marks and out and out[-1].symbol == ("i" if letter == "ي" else "u"):
                out[-1] = Phone(out[-1].symbol * 2, wi)
                out.append(Phone("y" if letter == "ي" else "w", wi))
                out += _vowel(u, wi, last=i == n - 1)
                i += 1
                continue
            sym = CONSONANTS.get(letter) or {"و": "w", "ي": "y"}.get(letter)
            if sym is None:
                i += 1
                continue
            out.append(Phone(sym, wi))
            if SHADDA in u.marks:
                out.append(Phone(sym, wi))
            # long vowel written with a following alif / alif maqsura
            if FATHA in u.marks and nxt is not None and nxt.letter in "اى" and not (nxt.marks - {SUKUN}) \
                    and not _article_after(units, i + 1):
                out.append(Phone("aa", wi))
                i += 2
                continue
            if DAGGER_ALIF in u.marks:               # هَٰذَا: the dagger alif is the (long) vowel
                out.append(Phone("aa", wi))
            else:
                out += _vowel(u, wi, last=i == n - 1)
            i += 1
        phones += out
    return phones, words


def _article_after(units: list[Unit], k: int) -> bool:
    """Is units[k] the alif of the definite article after a prefix (وَالْ / بِالْ / فَالشّ ...)?"""
    if k != 1 or units[0].letter not in PREFIXES or len(units) < 4 or units[2].letter != "ل":
        return False
    lam, after = units[2], units[3]
    return SUKUN in lam.marks or (not lam.marks and SHADDA in after.marks)


def _vowel(u: Unit, wi: int, *, last: bool) -> list[Phone]:
    for mark, v in SHORT.items():
        if mark in u.marks:
            return [Phone(v, wi, last)]           # case endings are optional
    for mark, v in TANWEEN.items():
        if mark in u.marks:
            return [Phone(v, wi, True), Phone("n", wi, True)]
    return []


# ------------------------------------------------------------------ model output -> phonemes

_EMPHATIC_VOWELS = {"A": "a", "AA": "aa", "U": "u", "UU": "uu", "I": "i", "II": "ii", "AH": "a"}
_ALIASES = {"sh": "$", "th": "^", "dh": "*"}


def normalise_model_phonemes(tokens: list[str]) -> list[str]:
    """Model tokens -> comparison symbols (emphatic vowel allophones folded, geminates doubled)."""
    out: list[str] = []
    for tok in tokens:
        if tok in ("sil", "|", "[PAD]", "[UNK]", "<s>", "</s>", ""):
            continue
        tok = _EMPHATIC_VOWELS.get(tok, tok)
        tok = _ALIASES.get(tok, tok)
        if tok in VOWELS:
            out.append(tok)
        elif len(tok) == 2 and tok[0] == tok[1]:
            out += [tok[0], tok[0]]               # geminate consonant
        else:
            out.append(tok)
    return out


# ------------------------------------------------------------------ alignment and scoring

# Sounds that learners of Arabic typically confuse (both directions). Only these substitutions are
# reported as "X sounded like Y"; other substitutions still lower the score.
CONFUSIONS = [{"H", "h"}, {"H", "x"}, {"x", "k"}, {"x", "h"}, {"E", "<"}, {"E", "a"}, {"q", "k"}, {"q", "<"},
              {"S", "s"}, {"T", "t"}, {"D", "d"}, {"Z", "*"}, {"Z", "z"}, {"*", "z"}, {"*", "d"},
              {"^", "s"}, {"^", "t"}, {"g", "r"}, {"g", "x"}, {"$", "s"}, {"j", "y"}, {"D", "Z"}]
VOWEL_REPORT_BELOW = 0.8


def _known_confusion(a: str, b: str) -> bool:
    return {a, b} in CONFUSIONS

def _weight(symbol: str) -> float:
    if symbol in ("a", "u", "i"):
        return 0.5
    if symbol in ("aa", "uu", "ii"):
        return 0.75
    return 1.0


def _sub_cost(ref: str, hyp: str) -> float:
    if ref == hyp:
        return 0.0
    if ref in VOWELS and hyp in VOWELS and ref[0] == hyp[0]:
        return 0.4                                # length only (a vs aa)
    return max(_weight(ref), _weight(hyp))


def align(ref: list[Phone], hyp: list[str], consonants_only: bool = False):
    """Weighted edit-distance alignment. Returns the list of (op, ref Phone|None, hyp str|None)."""
    if consonants_only:
        # Unvowelled text: vowels and the ambiguous glides و/ي (consonant or long vowel) are ignored.
        ref = [p for p in ref if p.symbol not in VOWELS | {"w", "y"}]
        hyp = [h for h in hyp if h not in VOWELS | {"w", "y"}]
    n, m = len(ref), len(hyp)
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            c = cost[i][j]
            if c == inf:
                continue
            if i < n:   # deletion (sound expected, not heard)
                d = 0.0 if ref[i].optional else _weight(ref[i].symbol)
                if c + d < cost[i + 1][j]:
                    cost[i + 1][j], back[i + 1][j] = c + d, ("del", i, j)
            if j < m:   # insertion (extra sound)
                ins = 0.3 if hyp[j] in ("a", "u", "i") else _weight(hyp[j]) * 0.8
                if c + ins < cost[i][j + 1]:
                    cost[i][j + 1], back[i][j + 1] = c + ins, ("ins", i, j)
            if i < n and j < m:
                s = _sub_cost(ref[i].symbol, hyp[j])
                if ref[i].optional and s:
                    s = min(s, 0.25)
                if c + s < cost[i + 1][j + 1]:
                    cost[i + 1][j + 1], back[i + 1][j + 1] = c + s, ("sub", i, j)
    ops = []
    i, j = n, m
    while (i, j) != (0, 0):
        op, pi, pj = back[i][j]
        if op == "sub":
            ops.append(("ok" if ref[pi].symbol == hyp[pj] else "sub", ref[pi], hyp[pj]))
        elif op == "del":
            ops.append(("del", ref[pi], None))
        else:
            ops.append(("ins", None, hyp[pj]))
        i, j = pi, pj
    ops.reverse()
    total = sum(_weight(p.symbol) for p in ref if not p.optional) or 1.0
    return ops, cost[n][m], total


@dataclass
class PronunciationResult:
    score: float
    consonant_accuracy: float
    vowel_accuracy: Optional[float]
    findings: list[dict[str, Any]]
    heard: list[str]
    expected: list[str]
    mode: str                         # "full" | "consonants_only"
    model: str = MODEL_ID

    def as_metrics(self) -> dict[str, Any]:
        return {"pronunciation_score": self.score, "consonant_accuracy": self.consonant_accuracy,
                "vowel_accuracy": self.vowel_accuracy, "pronunciation_findings": self.findings[:6],
                "pronunciation_mode": self.mode, "pronunciation_model": self.model,
                "phonemes_heard": " ".join(self.heard), "phonemes_expected": " ".join(self.expected)}


def assess(text: str, heard_tokens: list[str]) -> PronunciationResult:
    """Compare the sounds heard with the sounds the vowelled ``text`` should have."""
    ref, words = phonemes_for_text(text)
    hyp = normalise_model_phonemes(heard_tokens)
    mode = "full" if vowelled_ratio(text) >= 0.6 else "consonants_only"
    ops, cost, total = align(ref, hyp, consonants_only=mode == "consonants_only")
    score = round(max(0.0, 1.0 - cost / total), 3)
    cons = [op for op in ops if op[1] is not None and op[1].symbol not in VOWELS and not op[1].optional]
    vows = [op for op in ops if op[1] is not None and op[1].symbol in VOWELS and not op[1].optional]
    consonant_accuracy = round(sum(1 for op in cons if op[0] == "ok") / len(cons), 3) if cons else 1.0
    vowel_accuracy = (round(sum(1 for op in vows if op[0] == "ok" or (op[0] == "sub" and op[1].symbol[0] == (op[2] or " ")[0])) / len(vows), 3)
                      if vows and mode == "full" else None)
    findings: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    # Vowel findings only when vowels are clearly off overall: the model's own errors are mostly
    # short vowels, so isolated vowel differences in a good reading are not reported.
    report_vowels = vowel_accuracy is not None and vowel_accuracy < VOWEL_REPORT_BELOW
    for op, r, h in ops:
        if r is None or r.optional or op in ("ok", "ins"):
            continue
        word = words[r.word] if r.word < len(words) else ""
        if r.symbol not in VOWELS:
            if op == "sub" and h is not None and h not in VOWELS and not _known_confusion(r.symbol, h):
                continue                          # unusual swaps are mostly model noise
            if op == "del" and r.word == len(words) - 1:
                continue                          # sounds dropped at the final pause
            if op == "sub" and h is not None and h not in VOWELS:
                key = ("c", r.word, r.symbol, h)
                text_ = (f"In «{word}», {LETTER_FOR.get(r.symbol, r.symbol)} sounded like "
                         f"{LETTER_FOR.get(h, h)}.")
            else:
                key = ("m", r.word, r.symbol)
                text_ = f"In «{word}», the sound {LETTER_FOR.get(r.symbol, r.symbol)} was not clear or was missing."
            kind = "consonant"
        else:
            if not report_vowels:
                continue
            if op == "sub" and h in VOWELS and h[0] == r.symbol[0]:
                key = ("l", r.word, r.symbol)
                text_ = (f"In «{word}», check the vowel length: expected {VOWEL_NAME[r.symbol]}"
                         f" (heard {VOWEL_NAME.get(h, h)}).")
            else:
                key = ("v", r.word, r.symbol)
                heard = VOWEL_NAME.get(h, "no vowel") if h else "no vowel"
                text_ = f"In «{word}», check the vowel: expected {VOWEL_NAME[r.symbol]} (heard {heard})."
            kind = "vowel"
        if key in seen:
            continue
        seen.add(key)
        findings.append({"kind": kind, "word": word, "message": text_})
    findings.sort(key=lambda f: 0 if f["kind"] == "consonant" else 1)
    return PronunciationResult(score=score, consonant_accuracy=consonant_accuracy, vowel_accuracy=vowel_accuracy,
                               findings=findings, heard=hyp, expected=[p.symbol for p in ref], mode=mode)


# ------------------------------------------------------------------ acoustic model

def cpu_threads() -> int:
    """CPU threads for the phoneme model (PRONUNCIATION_CPU_THREADS, or what Whisper leaves free).

    It runs at the same time as Whisper (app/speech/recognition.py). By default torch would take
    every core and both models would slow each other down; measured on a 20-core machine with a
    17 s recording: 14 threads 4.65 s, 10 threads 4.25 s, 4 threads 4.69 s for both together.
    """
    configured = int(os.getenv("PRONUNCIATION_CPU_THREADS") or 0)
    if configured > 0:
        return configured
    cores = os.cpu_count() or 4
    whisper = int(os.getenv("WHISPER_CPU_THREADS") or 0) or max(1, min(8, cores - 1))
    return max(2, cores - whisper - 2)


class PhonemeRecognizer:
    """Lazy, process-wide wav2vec2 phoneme recogniser (CPU)."""

    _lock = threading.Lock()
    _instance: Optional["PhonemeRecognizer"] = None
    # After a failed load (missing weights, no network) requests skip the model for a while instead
    # of each one retrying a slow load or download and making the learner wait for it.
    _failed_until: float = 0.0
    RETRY_AFTER_SECONDS = 600

    def __init__(self) -> None:
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        self.torch = torch
        torch.set_num_threads(cpu_threads())
        self.processor = Wav2Vec2Processor.from_pretrained(MODEL_ID)
        self.model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID).eval()
        self.id2tok = {i: t for t, i in self.processor.tokenizer.get_vocab().items()}

    @classmethod
    def get(cls) -> "PhonemeRecognizer":
        with cls._lock:
            if cls._instance is None:
                if time.monotonic() < cls._failed_until:
                    raise RuntimeError("phoneme model failed to load recently; skipped")
                try:
                    cls._instance = cls()
                except Exception:
                    cls._failed_until = time.monotonic() + cls.RETRY_AFTER_SECONDS
                    raise
            return cls._instance

    @classmethod
    def is_loaded(cls) -> bool:
        return cls._instance is not None

    def phonemes(self, audio: bytes) -> list[str]:
        samples = decode_16k(audio)
        inputs = self.processor(samples, sampling_rate=16000, return_tensors="pt")
        with self.torch.no_grad():
            ids = self.model(**inputs).logits.argmax(-1)[0].tolist()
        tokens, prev = [], None
        for i in ids:
            tok = self.id2tok.get(i, "")
            if i != prev and tok not in ("|", "[UNK]", "[PAD]", "<s>", "</s>"):
                tokens.append(tok)
            prev = i
        return tokens


def decode_16k(audio: bytes):
    """Any browser/WAV/MP3 recording -> mono float32 samples at 16 kHz (PyAV, in memory)."""
    import av
    import numpy as np
    chunks = []
    with av.open(io.BytesIO(audio)) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype("float32") if chunks else np.zeros(1600, dtype="float32")


def model_available() -> tuple[bool, str]:
    """Is the phoneme model usable here (enabled, libraries installed, weights cached or downloadable)?"""
    if not enabled():
        return False, "pronunciation assessment is switched off (PRONUNCIATION_ENABLED=false)"
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as exc:
        return False, f"missing library: {exc.name}"
    return True, MODEL_ID


def model_is_cached() -> bool:
    """True when the phoneme model's weights are already on disk (loading needs no download)."""
    root = Path(os.getenv("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"
    return (root / ("models--" + MODEL_ID.replace("/", "--"))).is_dir()


def preload_in_background() -> Optional[threading.Thread]:
    """Load the phoneme model on a daemon thread at start-up (about 10 s on CPU).

    Without this the first read-aloud answer of every server run waits for the load. Only cached
    weights are loaded, so start-up never triggers a download; PRONUNCIATION_PRELOAD=false skips it.
    """
    if os.getenv("PRONUNCIATION_PRELOAD", "true").strip().lower() in ("0", "false", "no", "off"):
        return None
    if PhonemeRecognizer.is_loaded() or not model_available()[0] or not model_is_cached():
        return None

    def load() -> None:
        try:
            PhonemeRecognizer.get()
            logger.info("Pronunciation model %s preloaded", MODEL_ID)
        except Exception as exc:  # noqa: BLE001 - optional feature; requests fall back to words only
            logger.warning("Pronunciation model preload failed: %s", type(exc).__name__)

    thread = threading.Thread(target=load, name="pronunciation-preload", daemon=True)
    thread.start()
    return thread


def recognise(audio: bytes) -> Optional[list[str]]:
    """Phoneme tokens for a recording, or ``None`` when the model cannot be used (never raises)."""
    usable, reason = model_available()
    if not usable:
        return None
    try:
        return PhonemeRecognizer.get().phonemes(audio)
    except Exception as exc:  # noqa: BLE001 - optional feature: the answer is still scored by words
        logger.warning("Pronunciation model unavailable: %s", type(exc).__name__)
        return None
