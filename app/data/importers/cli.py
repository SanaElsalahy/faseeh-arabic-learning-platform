"""Content pipeline command line.

    python -m app.data.importers.cli import      # rebuild processed/*.jsonl from raw sources
    python -m app.data.importers.cli validate    # schema, licence, id and audio integrity checks
    python -m app.data.importers.cli stats       # coverage table
    python -m app.data.importers.cli schema      # regenerate schema/*.schema.json

``import`` is reproducible (fixed seed, stable ids). A source whose raw data is not on this
machine keeps the records it contributed to the committed ``processed/`` files, so teammates can
run the command without downloading every corpus.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import CONTENT_ROOT, PROJECT_ROOT
from app.content.leveling import LEXICON_FILENAME, LevelEstimator, load_lexicon
from app.content.models import (CEFR_LEVELS, RECORD_MODELS, SKILLS, ContentRecord, parse_record)
from app.content.store import ContentStore
from app.data.importers.barec_importer import BarecImporter
from app.data.importers.base import (BaseImporter, ImportContext, RawSourceUnavailable,
                                     load_sources, read_jsonl)
from app.data.importers.kaikki_importer import KaikkiImporter
from app.data.importers.nahwai_importer import NahwaiImporter
from app.data.importers.kalila_importer import KalilaImporter
from app.data.importers.msa_speech_importers import (ArabicSpeechCorpusImporter, CommonVoiceImporter,
                                                     IraqiMsaImporter)
from app.data.importers.restricted_importers import PadtImporter, WikiReadingImporter
from app.data.importers.tatoeba_importer import TatoebaImporter
from app.data.importers.team_importer import TeamImporter
from app.data.importers.tydiqa_importer import TydiqaImporter

# Order matters: BAREC builds the lexicon that the estimator and the Kaikki importer need.
IMPORTERS: list[type[BaseImporter]] = [BarecImporter, TatoebaImporter, TydiqaImporter,
                                       NahwaiImporter, ArabicSpeechCorpusImporter, IraqiMsaImporter,
                                       CommonVoiceImporter, KalilaImporter, KaikkiImporter, TeamImporter,
                                       WikiReadingImporter, PadtImporter]
# Earlier runs wrote FLEURS text here when it was kept out of the curriculum; removed on import.
STALE_EXPERIMENTAL_FILE = Path("experimental") / "fleurs_accent_exposure.jsonl"
AUDIO_SUFFIXES = (".wav", ".mp3")


def _dump(record: ContentRecord) -> str:
    return json.dumps(record.model_dump(mode="json", exclude_none=True), ensure_ascii=False)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _existing_by_source(processed: Path) -> dict[str, list[ContentRecord]]:
    """Valid records already in processed/, grouped by source (kept when raw data is absent)."""
    kept: dict[str, list[ContentRecord]] = defaultdict(list)
    for skill in SKILLS:
        path = processed / f"{skill}.jsonl"
        if not path.is_file():
            continue
        for raw in read_jsonl(path):
            try:
                record = parse_record(raw)
            except ValueError:
                continue
            kept[record.source].append(record)
    return kept


def run_import(content_root: Path = CONTENT_ROOT, only: Optional[set[str]] = None,
               online: bool = False, pipeline_dir: Optional[Path] = None) -> dict[str, Any]:
    processed = content_root / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    sources = load_sources(content_root)
    existing = _existing_by_source(processed)
    context = ImportContext(sources=sources, estimator=LevelEstimator({}),
                            content_root=content_root, hf_offline=not online)
    if pipeline_dir is not None:
        context.pipeline_dir = pipeline_dir

    reports: list[dict[str, Any]] = []
    records: list[ContentRecord] = []
    quarantine: dict[str, list[dict[str, Any]]] = {}

    for importer_cls in IMPORTERS:
        importer = importer_cls(context)
        selected = only is None or importer.name in only
        produced: list[ContentRecord] = []
        try:
            if not selected:
                raise RawSourceUnavailable("not selected in this run (--only)")
            if isinstance(importer, BarecImporter):
                importer.write_lexicon()
            produced = importer.run()
        except RawSourceUnavailable as exc:
            importer.report.raw_available = False
            produced = existing.get(importer.source, [])
            importer.report.notes.append(f"raw source unavailable ({exc}); kept "
                                         f"{len(produced)} previously imported record(s)")
            importer.report.imported = len(produced)
            importer.report.per_skill = Counter(r.skill for r in produced)
        # The estimator needs the lexicon as soon as BAREC has (re)built it.
        context.estimator = LevelEstimator(load_lexicon(processed / LEXICON_FILENAME))
        records.extend(produced)
        reports.append(importer.report.as_dict())
        if importer.quarantine or importer.report.quarantined:
            quarantine[importer.source] = [
                {k: v for k, v in entry.__dict__.items() if v not in (None, "")}
                for entry in importer.quarantine]

    # Cross-importer integrity: ids must be unique.
    seen: dict[str, ContentRecord] = {}
    for record in records:
        if record.id in seen:
            raise SystemExit(f"duplicate record id across importers: {record.id}")
        seen[record.id] = record

    order = {level: i for i, level in enumerate(CEFR_LEVELS)}
    files: dict[str, dict[str, Any]] = {}
    for skill in SKILLS:
        rows = sorted((r for r in records if r.skill == skill),
                      key=lambda r: (order[r.level], r.task, r.id))
        path = processed / f"{skill}.jsonl"
        path.write_text("".join(_dump(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
        files[path.name] = {"records": len(rows), "sha256": _sha256(path),
                            "per_level": dict(Counter(r.level for r in rows))}
    stale = processed / STALE_EXPERIMENTAL_FILE
    if stale.is_file():
        stale.unlink()
        if not any(stale.parent.iterdir()):
            stale.parent.rmdir()

    quarantine_dir = content_root / "quarantine"
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    for stale in quarantine_dir.glob("*.jsonl"):
        stale.unlink()
    for source, entries in quarantine.items():
        (quarantine_dir / f"{source}.jsonl").write_text(
            "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries),
            encoding="utf-8", newline="\n")

    # Audio referenced by records must exist; unreferenced clips are removed from audio/.
    referenced = {getattr(r, "audio", None) or getattr(r, "reference_audio", None) for r in records}
    referenced = {a for a in referenced if a and not a.startswith("tts:")}
    audio_root = content_root / "audio"
    removed = 0
    if audio_root.is_dir():
        for clip in audio_root.rglob("*"):
            if clip.suffix not in AUDIO_SUFFIXES:
                continue
            if clip.relative_to(audio_root).as_posix() not in referenced:
                clip.unlink()
                removed += 1

    from app.data.importers import clip_check
    clip_check.save()

    lexicon_path = processed / LEXICON_FILENAME
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m app.data.importers.cli import",
        "seed": "fixed (app.data.importers.base.SEED)",
        "total_records": len(records),
        "files": files,
        "lexicon": {"file": LEXICON_FILENAME,
                    "words": len(load_lexicon(lexicon_path)),
                    "sha256": _sha256(lexicon_path) if lexicon_path.is_file() else None},
        "audio_files": len(referenced),
        "unreferenced_audio_removed": removed,
        "importers": reports,
    }
    (content_root / "manifests" / "import_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def validate(content_root: Path = CONTENT_ROOT) -> dict[str, Any]:
    """Integrity checks over processed/. ``errors`` must be empty for the content to be served."""
    processed = content_root / "processed"
    sources = load_sources(content_root)
    store = ContentStore.load(processed, include_drafts=True)
    errors = [f"{i.file}:{i.line}: {i.message}" for i in store.issues]
    warnings: list[str] = []
    audio_root = content_root / "audio"
    for skill, records in store.records.items():
        for record in records:
            meta = sources.get(record.source)
            if meta is None:
                errors.append(f"{record.id}: source {record.source!r} is not in sources.json")
                continue
            if meta.get("redistribution") != "allowed":
                errors.append(f"{record.id}: source {record.source!r} may not be redistributed")
            if meta.get("status") != "imported":
                errors.append(f"{record.id}: source {record.source!r} has status {meta.get('status')}")
            if record.license != meta.get("license"):
                errors.append(f"{record.id}: licence {record.license!r} differs from sources.json")
            for attr in ("audio", "reference_audio"):
                ref = getattr(record, attr, None)
                if ref and not ref.startswith("tts:") and not (audio_root / ref).is_file():
                    errors.append(f"{record.id}: audio file missing: {ref}")
            for question in [*getattr(record, "questions", []), *getattr(record, "exercises", [])]:
                if question.choices and len(question.choices) < 2:
                    errors.append(f"{record.id}: a question has fewer than two choices")
    stats = store.stats()
    for gap in stats["coverage_gaps"]:
        warnings.append(f"no records for {gap}")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}


def write_schemas(content_root: Path = CONTENT_ROOT) -> list[str]:
    schema_dir = content_root / "schema"
    schema_dir.mkdir(parents=True, exist_ok=True)
    written = []
    models: dict[str, type] = {"common": ContentRecord, **RECORD_MODELS}
    for name, model in models.items():
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["title"] = f"Faseeh {name} content record"
        path = schema_dir / f"{name}.schema.json"
        path.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        written.append(path.name)
    return written


def print_stats(stats: dict[str, Any]) -> None:
    print(f"Content root: {stats['root']}")
    print(f"{'skill':<12}" + "".join(f"{level:>6}" for level in CEFR_LEVELS) + f"{'total':>8}")
    for skill in SKILLS:
        row = stats["coverage"][skill]
        print(f"{skill:<12}" + "".join(f"{row[level]:>6}" for level in CEFR_LEVELS)
              + f"{stats['per_skill'][skill]:>8}")
    print(f"total records: {stats['total_records']}")
    print("by source:", json.dumps(stats["source_totals"], ensure_ascii=False))
    for skill in SKILLS:
        print(f"  {skill}: tasks={stats['tasks'][skill]} status={stats['review_status'][skill]} "
              f"level_basis={stats['level_basis'][skill]}")
    if stats["coverage_gaps"]:
        print("coverage gaps:", ", ".join(stats["coverage_gaps"]))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Faseeh learning-content pipeline.")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="rebuild processed/*.jsonl from raw sources")
    imp.add_argument("--only", help="comma-separated importer names (others keep existing records)")
    imp.add_argument("--online", action="store_true",
                     help="allow Hugging Face downloads (default: local cache only)")
    sub.add_parser("validate", help="schema, licence, id and audio checks")
    sub.add_parser("stats", help="coverage per skill and level")
    sub.add_parser("schema", help="write JSON Schema files")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.command == "import":
        only = {name.strip() for name in args.only.split(",")} if args.only else None
        manifest = run_import(only=only, online=args.online)
        for report in manifest["importers"]:
            state = "ok" if report["raw_available"] else "raw unavailable"
            print(f"{report['importer']:<12} {state:<16} read={report['records_read']:<7} "
                  f"imported={report['records_imported']:<5} quarantined={sum(report['quarantined'].values())}"
                  f" {report['per_skill']}")
            for note in report["notes"]:
                print(f"    note: {note}")
        print(f"total records written: {manifest['total_records']}")
        write_schemas()
        result = validate()
        print("validation:", "OK" if result["ok"] else f"{len(result['errors'])} error(s)")
        for error in result["errors"][:20]:
            print("  ERROR", error)
        return 0 if result["ok"] else 1
    if args.command == "validate":
        result = validate()
        print_stats(result["stats"])
        for warning in result["warnings"]:
            print("WARNING", warning)
        for error in result["errors"]:
            print("ERROR", error)
        print("validation:", "OK" if result["ok"] else f"FAILED ({len(result['errors'])} error(s))")
        return 0 if result["ok"] else 1
    if args.command == "stats":
        print_stats(ContentStore.load(CONTENT_ROOT / "processed").stats())
        return 0
    if args.command == "schema":
        print("wrote", ", ".join(write_schemas()), "to",
              (CONTENT_ROOT / "schema").relative_to(PROJECT_ROOT))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
