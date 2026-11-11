"""Read-only access to the approved learning content (``processed/<skill>.jsonl``).

Every line is validated again on load. Lines that fail validation are reported and skipped, and
``team_draft`` records are only returned when drafts are enabled, so nothing unvalidated or
quarantined can reach a learner through this store.
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any, Optional

from app.config import get_settings
from app.content.models import CEFR_LEVELS, SKILLS, ContentRecord, ReviewStatus, parse_record

logger = logging.getLogger(__name__)


@dataclass
class LoadIssue:
    file: str
    line: int
    message: str


@dataclass
class ContentStore:
    root: Path
    include_drafts: bool = True
    records: dict[str, list[ContentRecord]] = field(default_factory=dict)
    issues: list[LoadIssue] = field(default_factory=list)
    _by_id: dict[str, ContentRecord] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, root: Path, include_drafts: bool = True) -> "ContentStore":
        store = cls(root=root, include_drafts=include_drafts)
        for skill in SKILLS:
            store.records[skill] = []
            path = root / f"{skill}.jsonl"
            if not path.is_file():
                store.issues.append(LoadIssue(path.name, 0, "file not found"))
                continue
            with path.open(encoding="utf-8-sig") as handle:
                for number, line in enumerate(handle, start=1):
                    if not line.strip():
                        continue
                    try:
                        record = parse_record(json.loads(line))
                    except (ValueError, json.JSONDecodeError) as exc:
                        store.issues.append(LoadIssue(path.name, number, str(exc)[:300]))
                        continue
                    if record.skill != skill:
                        store.issues.append(LoadIssue(path.name, number,
                                                      f"skill {record.skill!r} in {skill} file"))
                        continue
                    if record.id in store._by_id:
                        store.issues.append(LoadIssue(path.name, number, f"duplicate id {record.id}"))
                        continue
                    store._by_id[record.id] = record
                    if record.review_status == ReviewStatus.team_draft and not include_drafts:
                        continue
                    store.records[skill].append(record)
        if store.issues:
            logger.warning("Content store %s: %d issue(s); first: %s", root, len(store.issues),
                           store.issues[0])
        return store

    # ------------------------------------------------------------------ queries

    def get(self, record_id: str) -> Optional[ContentRecord]:
        record = self._by_id.get(record_id)
        if record is None:
            return None
        if record.review_status == ReviewStatus.team_draft and not self.include_drafts:
            return None
        return record

    def query(self, skill: str, level: Optional[str] = None, task: Optional[str] = None
              ) -> list[ContentRecord]:
        return [r for r in self.records.get(skill, [])
                if (level is None or r.level == level) and (task is None or r.task == task)]

    def tasks(self, skill: str, level: Optional[str] = None) -> list[str]:
        seen: list[str] = []
        for record in self.query(skill, level):
            if record.task not in seen:
                seen.append(record.task)
        return seen

    def stats(self) -> dict[str, Any]:
        coverage: dict[str, dict[str, int]] = {}
        by_task: dict[str, dict[str, int]] = {}
        by_source: dict[str, dict[str, int]] = {}
        by_status: dict[str, dict[str, int]] = {}
        by_basis: dict[str, dict[str, int]] = {}
        for skill in SKILLS:
            records = self.records.get(skill, [])
            levels = Counter(r.level for r in records)
            coverage[skill] = {level: levels.get(level, 0) for level in CEFR_LEVELS}
            by_task[skill] = dict(Counter(r.task for r in records))
            by_source[skill] = dict(Counter(r.source for r in records))
            by_status[skill] = dict(Counter(r.review_status.value for r in records))
            by_basis[skill] = dict(Counter(r.level_basis.value for r in records))
        gaps = [f"{skill}:{level}" for skill in SKILLS for level in CEFR_LEVELS
                if not coverage[skill][level]]
        totals: dict[str, int] = defaultdict(int)
        for skill in SKILLS:
            for source, count in by_source[skill].items():
                totals[source] += count
        return {
            "root": str(self.root),
            "include_drafts": self.include_drafts,
            "total_records": sum(len(v) for v in self.records.values()),
            "per_skill": {skill: len(self.records.get(skill, [])) for skill in SKILLS},
            "coverage": coverage,
            "tasks": by_task,
            "sources": by_source,
            "source_totals": dict(totals),
            "review_status": by_status,
            "level_basis": by_basis,
            "coverage_gaps": gaps,
            "load_issues": [f"{i.file}:{i.line}: {i.message}" for i in self.issues[:50]],
        }


_CACHE: dict[tuple[Path, bool], tuple[tuple, ContentStore]] = {}
_LOCK = Lock()


def _signature(root: Path) -> tuple:
    parts = []
    for skill in SKILLS:
        path = root / f"{skill}.jsonl"
        try:
            stat = path.stat()
            parts.append((stat.st_mtime, stat.st_size))
        except FileNotFoundError:
            parts.append(None)
    return tuple(parts)


def get_content_store(root: Optional[Path | str] = None,
                      include_drafts: Optional[bool] = None) -> ContentStore:
    """Process-wide cached store; re-read only when a JSONL file changes on disk."""
    settings = get_settings()
    resolved = Path(root).resolve() if root is not None else settings.content_dir.resolve()
    drafts = settings.include_draft_content if include_drafts is None else include_drafts
    signature = _signature(resolved)
    with _LOCK:
        cached = _CACHE.get((resolved, drafts))
        if cached and cached[0] == signature:
            return cached[1]
        store = ContentStore.load(resolved, include_drafts=drafts)
        _CACHE[(resolved, drafts)] = (signature, store)
        return store


def clear_content_cache() -> None:
    with _LOCK:
        _CACHE.clear()
