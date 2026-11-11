"""Shared helpers for the Faseeh data pipeline.

Every converter writes records with the SAME small set of fields.
Empty fields are left out, so each record only shows real data:

    id         unique stable id
    level      CEFR level (A1-C2), only when we have one
    type       word | sentence | passage | prompt | ...
    task       what the learner does (added by build_skill_files.py)
    topic      subject, only when known
    arabic     the Arabic text
    english    English meaning / translation
    word_type  noun, verb, ... (words only)
    question   comprehension question (passages only)
    answer     answer to that question (passages only)
    audio      path to an audio file, relative to data/
    source     where the record came from

Each output is written twice:
    name.jsonl  -> one record per line, what the agents load
    name.json   -> indented and easy to read by eye
"""

import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"              # downloaded files (never edited)
PROCESSED_DIR = DATA_DIR / "processed"  # one file per source
SKILLS_DIR = PROCESSED_DIR / "skills"   # final six files for the agents
AUDIO_DIR = DATA_DIR / "audio"          # audio clips

CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]
FIELD_ORDER = ["id", "level", "type", "task", "topic", "arabic", "english",
               "word_type", "question", "answer", "audio", "source"]

NOT_ARABIC = re.compile(r"[A-Za-z0-9]")
_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


# ---------- Arabic text helpers ----------

def strip_diacritics(text: str) -> str:
    """Remove vowel marks (tashkeel)."""
    return _DIACRITICS.sub("", text)


def normalize_for_compare(text: str) -> str:
    """Clean Arabic so two spellings of the same text compare equal."""
    t = unicodedata.normalize("NFKC", text)
    t = strip_diacritics(t)
    t = re.sub("[\u0625\u0623\u0622\u0671]", "\u0627", t)
    t = t.replace("\u0649", "\u064A").replace("\u0629", "\u0647")
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def stable_id(prefix: str, text: str) -> str:
    """Same text -> same id, every run."""
    digest = hashlib.sha1(normalize_for_compare(text).encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{digest}"


# ---------- difficulty (by length only; see note in NEXT_STEPS.md) ----------

LENGTH_STEPS = [(4, "A1"), (6, "A2"), (9, "B1"), (13, "B2"), (20, "C1")]


def level_from_length(word_count: int) -> str:
    for limit, level in LENGTH_STEPS:
        if word_count <= limit:
            return level
    return "C2"


def sentence_level(arabic: str, kelly_index: dict | None = None):
    n = len(normalize_for_compare(arabic).split())
    if n == 0:
        return None, "empty"
    return level_from_length(n), "length"


# ---------- records ----------

def make_record(*, id: str, type: str, source: str, arabic: str | None = None,
                level: str | None = None, english: str | None = None,
                word_type: str | None = None, topic: str | None = None,
                category: str | None = None, question: str | None = None,
                answer: str | None = None, audio: str | None = None,
                task: str | None = None, **extra):
    """Build one flat record. Empty values are dropped."""
    topic = topic or category
    if topic == "general":
        topic = None
    values = dict(id=id, level=level, type=type, task=task, topic=topic,
                  arabic=arabic, english=english, word_type=word_type,
                  question=question, answer=answer, audio=audio, source=source)
    values.update(extra)
    rec = {k: values[k] for k in FIELD_ORDER if values.get(k) not in (None, "", [])}
    rec.update({k: v for k, v in extra.items() if v not in (None, "", [])})
    return rec


def _ordered(rec: dict) -> dict:
    """Keep the standard fields first, in a readable order, extras after."""
    first = {k: rec[k] for k in FIELD_ORDER if k in rec}
    return {**first, **{k: v for k, v in rec.items() if k not in first}}


def write_jsonl(path: Path, records: list[dict], pretty: bool = True) -> None:
    """Write name.jsonl (for agents) and name.json (for humans)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [_ordered(r) for r in records]
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if pretty:
        path.with_suffix(".json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_tsv(path: Path):
    """Read a tab-separated file as a list of dicts."""
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def detect(columns, patterns):
    """Find the first column whose name matches one of the regex patterns."""
    for pattern in patterns:
        for col in columns:
            if re.fullmatch(pattern, str(col), re.I):
                return col
    return None


def first_answer(ans):
    """Get the first answer text from the different shapes QA datasets use."""
    if isinstance(ans, dict):
        text = ans.get("text")
        return text[0] if isinstance(text, list) and text else text
    if isinstance(ans, list) and ans:
        first = ans[0]
        return first.get("text") if isinstance(first, dict) else str(first)
    return None


def sample_per_level(records: list[dict], per_level: int | None, seed: int = 1) -> list[dict]:
    if not per_level:
        return records
    import random
    rng = random.Random(seed)
    by_level: dict[str, list[dict]] = {}
    for rec in records:
        by_level.setdefault(rec.get("level", "none"), []).append(rec)
    out = []
    for level in CEFR_ORDER + ["none"]:
        items = by_level.get(level, [])
        rng.shuffle(items)
        out.extend(items[:per_level])
    return out
