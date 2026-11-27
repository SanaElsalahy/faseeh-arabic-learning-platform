"""Shared importer machinery: provenance, licence gate, validation, de-duplication, quarantine.

An importer turns one raw source into validated :class:`~app.content.models.ContentRecord`
objects. It never writes files itself; :mod:`app.data.importers.cli` merges the output of all
importers, writes ``processed/<skill>.jsonl`` and the manifests, and keeps the previously
imported records of any source whose raw data is not present on this machine.
"""

from __future__ import annotations

import hashlib
import json
import random
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Optional

from pydantic import ValidationError

from app.config import CONTENT_ROOT, get_settings
from app.content.level_review import adjusted_level
from app.content.leveling import LevelEstimator
from app.content.models import ContentRecord, ReviewStatus, parse_record
from app.content.topic_filter import record_topic
from app.services.arabic_text import (arabic_ratio, comparison_text, dialect_markers, display_text)

SEED = 20261111  # fixed seed: imports are reproducible
MAX_QUARANTINE_ROWS = 200


class RawSourceUnavailable(Exception):
    """The raw input for an importer is not on this machine (not an error for the CLI)."""


@dataclass
class QuarantineEntry:
    source: str
    source_id: str
    reason: str
    detail: str = ""
    text: Optional[str] = None  # only kept when the source may be redistributed


@dataclass
class ImportReport:
    importer: str
    source: str
    raw_available: bool = True
    raw_location: str = ""
    read: int = 0
    imported: int = 0
    quarantined: Counter = field(default_factory=Counter)
    skipped: Counter = field(default_factory=Counter)
    per_skill: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"importer": self.importer, "source": self.source,
                "raw_available": self.raw_available, "raw_location": self.raw_location,
                "records_read": self.read, "records_imported": self.imported,
                "quarantined": dict(self.quarantined), "skipped": dict(self.skipped),
                "per_skill": dict(self.per_skill), "notes": self.notes}


@dataclass
class ImportContext:
    sources: dict[str, dict[str, Any]]
    estimator: LevelEstimator
    today: str = field(default_factory=lambda: date.today().isoformat())
    content_root: Path = CONTENT_ROOT
    pipeline_dir: Path = field(default_factory=lambda: get_settings().pipeline_processed_dir)
    hf_offline: bool = True

    @property
    def audio_root(self) -> Path:
        return self.content_root / "audio"


def load_sources(content_root: Path = CONTENT_ROOT) -> dict[str, dict[str, Any]]:
    path = content_root / "manifests" / "sources.json"
    return json.loads(path.read_text(encoding="utf-8"))["sources"]


def stable_id(prefix: str, text: str) -> str:
    """Same normalized text -> same id on every run."""
    digest = hashlib.sha1(comparison_text(text).encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{digest}"


def stable_shuffle(items: list, salt: str = "") -> list:
    copy = list(items)
    random.Random(f"{SEED}:{salt}").shuffle(copy)
    return copy


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_hf_dataset(name: str, *args: str, offline: bool = True, **kwargs: Any):
    """Load a Hugging Face dataset, by default from the local cache only."""
    import os
    if offline:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise RawSourceUnavailable("the 'datasets' package is not installed") from exc
    try:
        return load_dataset(name, *args, **kwargs)
    except Exception as exc:  # cache miss, no network, gated dataset, ...
        raise RawSourceUnavailable(f"{name}: {type(exc).__name__}: {str(exc)[:160]}") from exc


class BaseImporter(ABC):
    """Template: ``collect`` yields candidate dicts; this class gates, validates and de-duplicates."""

    name: str = ""
    source: str = ""  # key in manifests/sources.json

    def __init__(self, context: ImportContext) -> None:
        self.ctx = context
        self.report = ImportReport(importer=self.name, source=self.source)
        self.quarantine: list[QuarantineEntry] = []
        self._seen: set[tuple[str, str]] = set()
        self.meta = context.sources.get(self.source, {})

    # ------------------------------------------------------------------ licence gate

    @property
    def redistributable(self) -> bool:
        return self.meta.get("redistribution") == "allowed"

    def base_fields(self, *, review_status: ReviewStatus = ReviewStatus.approved) -> dict[str, Any]:
        return {"source": self.source, "license": self.meta["license"],
                "attribution": self.meta["attribution"], "review_status": review_status.value,
                "created_at": self.ctx.today, "language": "ar", "variety": "MSA"}

    # ------------------------------------------------------------------ text checks

    def clean(self, text: Any) -> str:
        return display_text(text if isinstance(text, str) else "")

    def screen_arabic(self, text: str, source_id: str, *, min_ratio: float = 0.7) -> bool:
        """False (and quarantined) when the text is not clean MSA-looking Arabic."""
        if not text:
            self.reject(source_id, "empty_text")
            return False
        if arabic_ratio(text) < min_ratio:
            self.reject(source_id, "not_arabic_script", f"arabic ratio {arabic_ratio(text):.2f}", text)
            return False
        markers = dialect_markers(text)
        if markers:
            self.reject(source_id, "dialect_marker", " ".join(markers), text)
            return False
        return True

    def reject(self, source_id: str, reason: str, detail: str = "", text: Optional[str] = None) -> None:
        self.report.quarantined[reason] += 1
        if len(self.quarantine) < MAX_QUARANTINE_ROWS:
            self.quarantine.append(QuarantineEntry(self.source, str(source_id), reason, detail[:300],
                                                   text if self.redistributable else None))

    # ------------------------------------------------------------------ acceptance

    def accept(self, raw: dict[str, Any], *, dedupe_key: Optional[str] = None) -> Optional[ContentRecord]:
        """Validate one candidate. Returns the record, or ``None`` after quarantining it."""
        if not self.redistributable:
            self.reject(raw.get("source_id") or raw.get("id", "?"), "license_not_redistributable",
                        self.meta.get("license", "unknown"))
            return None
        topic = record_topic(raw)
        if topic:  # learner content stays away from religion and politics (team decision, Nov 2026)
            self.reject(raw.get("source_id") or raw.get("id", "?"), f"topic_{topic}",
                        "religious or political content", raw.get("content") or raw.get("prompt"))
            return None
        if raw.get("id") and raw.get("level") and "at natural speed" not in (raw.get("level_note") or ""):
            # (Listening levels set by clip length and speed are kept: the AI rater reads text only.)
            # Reviewed levels: learner calibration first, then the independent AI rater (see level_review).
            level, note = adjusted_level(raw["id"], raw["level"])
            if note:
                raw = {**raw, "level": level, "level_note": f"{raw.get('level_note') or ''}; {note}".lstrip("; ")}
        key = (raw.get("skill", ""), raw.get("task", "") + "|" +
               comparison_text(dedupe_key if dedupe_key is not None else raw.get("content", "")))
        if key in self._seen:
            self.report.skipped["duplicate"] += 1
            return None
        try:
            record = parse_record(raw)
        except (ValidationError, ValueError) as exc:
            message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()) \
                if isinstance(exc, ValidationError) else str(exc)
            self.reject(raw.get("source_id") or raw.get("id", "?"), "schema_validation", message,
                        raw.get("content"))
            return None
        self._seen.add(key)
        self.report.imported += 1
        self.report.per_skill[record.skill] += 1
        return record

    # ------------------------------------------------------------------ template

    def run(self) -> list[ContentRecord]:
        """Import everything. Raises :class:`RawSourceUnavailable` when raw data is missing."""
        records = [r for r in self.collect() if r is not None]
        return records

    @abstractmethod
    def collect(self) -> Iterable[Optional[ContentRecord]]:
        raise NotImplementedError


def take_per_level(items: Iterable[tuple[str, Any]], per_level: int, salt: str) -> dict[str, list]:
    """Deterministically sample up to ``per_level`` items for each level."""
    buckets: dict[str, list] = {}
    for level, item in items:
        buckets.setdefault(level, []).append(item)
    return {level: stable_shuffle(values, f"{salt}:{level}")[:per_level]
            for level, values in buckets.items()}
