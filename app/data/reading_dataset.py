"""Reading dataset access: validation, cached loading, statistics, and exercise retrieval.

The processed Faseeh pipeline file (``reading.jsonl``) is the only source of reading records.
Nothing in this module generates, relabels, or substitutes records: CEFR levels and task types
come from the dataset as-is, and invalid lines are reported instead of being silently accepted.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any, Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SKILLS_DIR = Path("docs/faseeh_pipeline/faseeh/data/processed/skills")
READING_FILENAME = "reading.jsonl"

CEFRLevel = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
ReadingTask = Literal["word_meaning", "read_sentence", "read_passage", "comprehension"]
CEFR_LEVELS: tuple[str, ...] = get_args(CEFRLevel)
READING_TASKS: tuple[str, ...] = get_args(ReadingTask)

_ARABIC_CHAR = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")

# Alternative source field names mapped onto ReadingRecord fields (first match wins).
_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "level": ("cefr_level", "cefr"),
    "arabic": ("text", "content", "ar"),
    "english": ("translation", "en"),
    "accepted_answers": ("alternative_answers", "answers", "alternatives"),
}
# Known source fields kept as named attributes rather than lumped into ``extra``.
_KNOWN_FIELDS = {"id", "level", "task", "arabic", "english", "source", "question", "answer",
                 "type", "topic", "accepted_answers"}


class ReadingDatasetError(Exception):
    """Raised when the reading dataset cannot be loaded or queried."""


class NoMatchingRecordsError(ReadingDatasetError, LookupError):
    """Raised when no record exists for a requested level/task combination."""


class ReadingRecord(BaseModel):
    """One validated record from ``reading.jsonl``.

    ``answer`` and ``accepted_answers`` are backend-only assessment data; use
    :meth:`student_view` for anything shown to a learner or sent to a lesson generator.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1)
    level: CEFRLevel
    task: ReadingTask
    arabic: str = Field(min_length=1)
    english: Optional[str] = None
    source: Optional[str] = None
    question: Optional[str] = None
    answer: Optional[str] = None
    # Preserved source metadata (not part of the minimal spec, but never discarded).
    content_type: Optional[str] = None  # the source "type" field, e.g. "sentence" / "passage"
    topic: Optional[str] = None
    accepted_answers: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)
    line_number: Optional[int] = None

    @field_validator("level", mode="before")
    @classmethod
    def _normalize_level(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("task", mode="before")
    @classmethod
    def _normalize_task(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("english", "source", "question", "answer", "content_type", "topic",
                     mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("arabic")
    @classmethod
    def _require_arabic_script(cls, value: str) -> str:
        if not _ARABIC_CHAR.search(value):
            raise ValueError("arabic field contains no Arabic-script characters")
        return value

    @field_validator("accepted_answers", mode="before")
    @classmethod
    def _coerce_answers(cls, value: Any) -> Any:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        return value

    @model_validator(mode="after")
    def _clean_answers(self) -> "ReadingRecord":
        cleaned = [a.strip() for a in self.accepted_answers if a and a.strip()]
        if cleaned != self.accepted_answers:
            object.__setattr__(self, "accepted_answers", cleaned)
        return self

    @classmethod
    def from_source(cls, raw: dict[str, Any], line_number: Optional[int] = None) -> "ReadingRecord":
        """Normalize a raw JSONL object (alias mapping, metadata preservation) and validate it."""
        if not isinstance(raw, dict):
            raise ValueError(f"expected a JSON object, got {type(raw).__name__}")
        data = dict(raw)
        for target, aliases in _FIELD_ALIASES.items():
            if data.get(target) in (None, "", []):
                for alias in aliases:
                    if data.get(alias) not in (None, "", []):
                        data[target] = data.pop(alias)
                        break
        values = {key: data[key] for key in _KNOWN_FIELDS - {"type"} if key in data}
        if "type" in data:
            values["content_type"] = data["type"]
        values["extra"] = {key: value for key, value in data.items() if key not in _KNOWN_FIELDS}
        values["line_number"] = line_number
        return cls.model_validate(values)

    @property
    def has_answer_key(self) -> bool:
        return bool(self.answer or self.accepted_answers)

    def answer_keys(self) -> list[str]:
        """All source-provided acceptable answers (backend assessment only)."""
        keys = [self.answer] if self.answer else []
        return keys + [a for a in self.accepted_answers if a not in keys]

    def student_view(self) -> dict[str, Any]:
        """Learner-safe representation: no answer key or hidden assessment metadata."""
        return self.model_dump(exclude={"answer", "accepted_answers", "extra", "line_number"},
                               exclude_none=True)


@dataclass(frozen=True)
class RecordError:
    line_number: int
    record_id: Optional[str]
    message: str

    def __str__(self) -> str:
        where = f"line {self.line_number}" + (f" (id={self.record_id})" if self.record_id else "")
        return f"{where}: {self.message}"


@dataclass
class ReadingDataset:
    """Validated, indexed contents of one reading JSONL file."""

    path: Path
    records: list[ReadingRecord] = field(default_factory=list)
    errors: list[RecordError] = field(default_factory=list)
    duplicate_ids: dict[str, list[int]] = field(default_factory=dict)
    _index: dict[tuple[str, str], list[ReadingRecord]] = field(default_factory=dict, repr=False)
    _by_id: dict[str, list[ReadingRecord]] = field(default_factory=dict, repr=False)

    def get(self, record_id: str, line_number: Optional[int] = None) -> Optional[ReadingRecord]:
        """Look up a record by its source id (``line_number`` disambiguates duplicated ids)."""
        matches = self._by_id.get(record_id, [])
        if line_number is not None:
            matches = [r for r in matches if r.line_number == line_number]
        return matches[0] if len(matches) == 1 else None

    def is_duplicate(self, record_id: str) -> bool:
        return len(self._by_id.get(record_id, [])) > 1

    def filter(self, level: Optional[str] = None, task: Optional[str] = None) -> list[ReadingRecord]:
        lvl = _normalize_level_arg(level) if level is not None else None
        tsk = _normalize_task_arg(task) if task is not None else None
        if lvl and tsk:
            return list(self._index.get((lvl, tsk), []))
        return [r for r in self.records
                if (lvl is None or r.level == lvl) and (tsk is None or r.task == tsk)]

    def available_tasks(self, level: str) -> list[str]:
        lvl = _normalize_level_arg(level)
        return [t for t in READING_TASKS if self._index.get((lvl, t))]

    def available_levels(self) -> list[str]:
        return [lvl for lvl in CEFR_LEVELS if any(self._index.get((lvl, t)) for t in READING_TASKS)]

    def stats(self) -> dict[str, Any]:
        per_level = Counter(r.level for r in self.records)
        per_task = Counter(r.task for r in self.records)
        by_level_task: dict[str, dict[str, int]] = {
            lvl: {t: len(self._index.get((lvl, t), [])) for t in READING_TASKS} for lvl in CEFR_LEVELS
        }
        with_english = Counter(r.level for r in self.records if r.english)
        with_qa = Counter(r.level for r in self.records if r.question and r.answer)
        return {
            "path": str(self.path),
            "total_valid": len(self.records),
            "total_invalid": len(self.errors),
            "per_level": {lvl: per_level.get(lvl, 0) for lvl in CEFR_LEVELS},
            "per_task": {t: per_task.get(t, 0) for t in READING_TASKS},
            "by_level_task": by_level_task,
            "with_english": sum(with_english.values()),
            "with_english_per_level": {lvl: with_english.get(lvl, 0) for lvl in CEFR_LEVELS},
            "with_question_answer": sum(with_qa.values()),
            "with_question_answer_per_level": {lvl: with_qa.get(lvl, 0) for lvl in CEFR_LEVELS},
            "per_source": dict(Counter(r.source or "unknown" for r in self.records)),
            "unavailable_levels": [lvl for lvl in CEFR_LEVELS if not per_level.get(lvl)],
            "unavailable_tasks": [t for t in READING_TASKS if not per_task.get(t)],
            "duplicate_ids": {k: v for k, v in self.duplicate_ids.items()},
            "invalid_examples": [str(e) for e in self.errors[:20]],
        }


def _normalize_level_arg(level: str) -> str:
    value = str(level).strip().upper()
    if value not in CEFR_LEVELS:
        raise ValueError(f"Unknown CEFR level {level!r}. Expected one of {', '.join(CEFR_LEVELS)}.")
    return value


def _normalize_task_arg(task: str) -> str:
    value = str(task).strip().lower()
    if value not in READING_TASKS:
        raise ValueError(f"Unknown reading task {task!r}. Expected one of {', '.join(READING_TASKS)}.")
    return value


def default_dataset_path() -> Path:
    """Resolve reading.jsonl: READING_DATASET_PATH, else SKILLS_DIR, else the pipeline default.

    Relative paths are resolved against the project root so the result does not depend on the
    current working directory.
    """
    explicit = os.getenv("READING_DATASET_PATH")
    if explicit:
        path = Path(explicit)
    else:
        path = Path(os.getenv("SKILLS_DIR") or DEFAULT_SKILLS_DIR) / READING_FILENAME
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_reading_file(path: Path) -> ReadingDataset:
    """Parse and validate every line of ``path`` (UTF-8). Invalid lines are collected, not raised."""
    if not path.is_file():
        raise ReadingDatasetError(
            f"Reading dataset not found at {path}. Set READING_DATASET_PATH (or SKILLS_DIR) to the "
            "directory/file produced by the Faseeh pipeline (build_skill_files.py)."
        )
    dataset = ReadingDataset(path=path)
    by_id: dict[str, list[ReadingRecord]] = defaultdict(list)
    index: dict[tuple[str, str], list[ReadingRecord]] = defaultdict(list)
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            raw_id: Optional[str] = None
            try:
                raw = json.loads(line)
                raw_id = raw.get("id") if isinstance(raw, dict) else None
                record = ReadingRecord.from_source(raw, line_number=line_number)
            except json.JSONDecodeError as exc:
                dataset.errors.append(RecordError(line_number, None, f"invalid JSON: {exc.msg}"))
                continue
            except ValidationError as exc:
                problems = "; ".join(
                    f"{'.'.join(str(p) for p in err['loc']) or 'record'}: {err['msg']}"
                    for err in exc.errors()
                )
                dataset.errors.append(RecordError(line_number, raw_id, problems))
                continue
            except ValueError as exc:
                dataset.errors.append(RecordError(line_number, raw_id, str(exc)))
                continue
            by_id[record.id].append(record)
            dataset.records.append(record)
            index[(record.level, record.task)].append(record)
    dataset.duplicate_ids = {rid: [r.line_number for r in recs]
                             for rid, recs in by_id.items() if len(recs) > 1}
    dataset._index = dict(index)
    dataset._by_id = dict(by_id)
    if dataset.errors:
        logger.warning("Reading dataset %s: %d invalid line(s); first: %s",
                       path, len(dataset.errors), dataset.errors[0])
    if dataset.duplicate_ids:
        logger.warning("Reading dataset %s: %d duplicated record id(s)", path, len(dataset.duplicate_ids))
    return dataset


_CACHE: dict[Path, tuple[tuple[float, int], ReadingDataset]] = {}
_CACHE_LOCK = Lock()


def get_reading_dataset(path: Optional[Path | str] = None) -> ReadingDataset:
    """Return the parsed dataset, re-parsing only when the file's mtime or size changes."""
    resolved = Path(path).resolve() if path is not None else default_dataset_path().resolve()
    try:
        stat = resolved.stat()
    except FileNotFoundError:
        parse_reading_file(resolved)  # raises a descriptive ReadingDatasetError
        raise
    signature = (stat.st_mtime, stat.st_size)
    with _CACHE_LOCK:
        cached = _CACHE.get(resolved)
        if cached and cached[0] == signature:
            return cached[1]
        dataset = parse_reading_file(resolved)
        _CACHE[resolved] = (signature, dataset)
        return dataset


def clear_reading_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def load_reading_records(level: str = "A1", task: Optional[str] = None, *,
                         path: Optional[Path | str] = None) -> list[ReadingRecord]:
    """Return validated records for a CEFR level, optionally filtered by task (case-insensitive).

    An empty list means the dataset has no such records; invalid lines are excluded and
    reported via :func:`reading_dataset_stats`.
    """
    return get_reading_dataset(path).filter(level=level, task=task)


def reading_dataset_stats(path: Optional[Path | str] = None) -> dict[str, Any]:
    """Coverage report: valid/invalid counts, per-level/task distribution, translations, QA."""
    return get_reading_dataset(path).stats()


def get_reading_exercise(level: str = "A1", task: Optional[str] = None, *,
                         exclude_ids: Collection[str] = (), randomize: bool = False,
                         seed: Optional[int] = None,
                         path: Optional[Path | str] = None) -> ReadingRecord:
    """Pick one record for ``level`` (and ``task`` if given). Never substitutes another level.

    Selection is deterministic (first record not in ``exclude_ids``) unless ``randomize`` is set.
    When every candidate has been seen, previously seen records are allowed again rather than
    failing. The returned record still holds the answer key; present it via ``student_view()``.
    """
    dataset = get_reading_dataset(path)
    lvl = _normalize_level_arg(level)
    candidates = dataset.filter(level=lvl, task=task)
    if not candidates:
        available = dataset.available_tasks(lvl)
        detail = f"task '{task}' at level {lvl}" if task else f"level {lvl}"
        hint = (f" Available tasks at {lvl}: {', '.join(available)}." if available
                else f" Level {lvl} has no reading records in the dataset.")
        raise NoMatchingRecordsError(f"No reading records for {detail}.{hint}")
    excluded = set(exclude_ids)
    fresh = [r for r in candidates if r.id not in excluded] or candidates
    if randomize:
        return random.Random(seed).choice(fresh)
    return fresh[0]
