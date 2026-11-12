"""Unified content schema, store, importer gate and pipeline validation."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.content.glosses import gloss_alternatives
from app.content.leveling import LevelEstimator, barec_band, length_band
from app.content.models import (CEFR_LEVELS, SKILLS, GrammarRecord, ListeningRecord, ReadingRecord,
                                VocabularyRecord, WritingRecord, parse_record)
from app.content.store import ContentStore, get_content_store
from app.data.importers.base import (BaseImporter, ImportContext, QuarantineEntry, load_sources,
                                     stable_id, stable_shuffle)
from app.data.importers.cli import validate, write_schemas
from app.config import CONTENT_ROOT

BASE = {"level": "A1", "level_basis": "estimated", "source": "tatoeba", "license": "CC BY 2.0 FR",
        "attribution": "Tatoeba", "review_status": "approved", "created_at": "2026-11-11"}


def reading(**over):
    return {**BASE, "id": "reading:t1", "skill": "reading", "task": "read_sentence", "text_type": "sentence",
            "content": "هذا كتاب", "english_translation": "This is a book",
            "questions": [{"question": "Translate.", "answer": "This is a book"}], **over}


class TestSchema:
    def test_reading_record_round_trip(self):
        record = parse_record(reading())
        assert isinstance(record, ReadingRecord) and record.level == "A1"
        assert record.questions[0].keys() == ["This is a book"]

    def test_content_must_be_arabic(self):
        with pytest.raises(ValidationError, match="Arabic script"):
            parse_record(reading(content="hello"))

    def test_quarantined_records_cannot_be_stored(self):
        with pytest.raises(ValidationError, match="quarantined"):
            parse_record(reading(review_status="quarantined"))

    def test_unknown_skill_and_extra_fields_rejected(self):
        with pytest.raises(ValueError, match="unknown skill"):
            parse_record({**reading(), "skill": "dancing"})
        with pytest.raises(ValidationError):
            parse_record(reading(unexpected="x"))

    def test_choices_must_contain_answer(self):
        with pytest.raises(ValidationError, match="one of the choices"):
            parse_record(reading(questions=[{"question": "q", "answer": "a", "choices": ["b", "c"]}]))

    def test_skill_specific_requirements(self):
        with pytest.raises(ValidationError, match="reference answer"):
            WritingRecord(**BASE, id="writing:x", task="translate_to_arabic", prompt="p", objective="o")
        with pytest.raises(ValidationError, match="rubric"):
            WritingRecord(**BASE, id="writing:x", task="free_writing", prompt="p", objective="o")
        with pytest.raises(ValidationError):
            ListeningRecord(**BASE, id="listening:x", task="listen_and_choose", content="نص", audio="a.wav",
                            questions=[])
        with pytest.raises(ValidationError):
            GrammarRecord(**BASE, id="grammar:x", topic="t", title="T", explanation_en="short", explanation_ar="قصير",
                          rules=["r"], examples=[], exercises=[], cefr_justification="because")

    def test_vocabulary_requires_gloss_and_lemma(self):
        record = VocabularyRecord(**BASE, id="vocabulary:x", content="كتاب", lemma="كِتَاب",
                                  english_translation="book", part_of_speech="noun")
        assert record.task == "vocabulary_entry"

    def test_json_schema_files_match_models(self, tmp_path):
        names = write_schemas(tmp_path)
        assert set(names) == {f"{s}.schema.json" for s in (*SKILLS, "common")}
        schema = json.loads((tmp_path / "schema" / "reading.schema.json").read_text(encoding="utf-8"))
        assert "questions" in schema["properties"] and schema["$schema"].startswith("https://json-schema.org")


class TestStore:
    def test_store_loads_committed_content_without_issues(self):
        store = get_content_store()
        stats = store.stats()
        assert stats["total_records"] > 500
        assert not stats["load_issues"]
        for skill in SKILLS:
            assert stats["per_skill"][skill] > 0
        assert set(stats["coverage"]["reading"]) == set(CEFR_LEVELS)

    def test_invalid_lines_are_reported_not_served(self, tmp_path):
        rows = [json.dumps(reading(), ensure_ascii=False), "{bad json", json.dumps(reading(id="reading:t1"), ensure_ascii=False),
                json.dumps({**reading(id="writing:w"), "skill": "writing"}, ensure_ascii=False)]
        for skill in SKILLS:
            (tmp_path / f"{skill}.jsonl").write_text("", encoding="utf-8")
        (tmp_path / "reading.jsonl").write_text("\n".join(rows), encoding="utf-8")
        store = ContentStore.load(tmp_path)
        assert len(store.records["reading"]) == 1
        messages = " ".join(i.message for i in store.issues)
        assert "duplicate id" in messages and "writing" in messages

    def test_drafts_can_be_hidden(self, tmp_path):
        for skill in SKILLS:
            (tmp_path / f"{skill}.jsonl").write_text("", encoding="utf-8")
        (tmp_path / "reading.jsonl").write_text(
            json.dumps(reading(review_status="team_draft", source="faseeh_team", license="CC BY-SA 4.0",
                               attribution="team"), ensure_ascii=False), encoding="utf-8")
        assert len(ContentStore.load(tmp_path, include_drafts=True).records["reading"]) == 1
        hidden = ContentStore.load(tmp_path, include_drafts=False)
        assert hidden.records["reading"] == [] and hidden.get("reading:t1") is None


class TestImporterGate:
    def test_licence_gate_rejects_non_redistributable_sources(self):
        sources = load_sources()
        ctx = ImportContext(sources=sources, estimator=LevelEstimator({}))

        class Dummy(BaseImporter):
            name = "dummy"
            source = "padt"  # CC BY-NC-SA: not redistributable

            def collect(self):
                return [self.accept({**reading(), "source": "padt"})]

        importer = Dummy(ctx)
        assert importer.run() == []
        assert importer.report.quarantined["license_not_redistributable"] == 1

    def test_dialect_and_non_arabic_text_are_quarantined(self):
        ctx = ImportContext(sources=load_sources(), estimator=LevelEstimator({}))

        class Dummy(BaseImporter):
            name = "dummy"
            source = "tatoeba"

            def collect(self):
                return []

        importer = Dummy(ctx)
        assert not importer.screen_arabic("أنا مش عايز", "x")
        assert not importer.screen_arabic("hello world", "y")
        assert importer.screen_arabic("ذهب الولد إلى المدرسة", "z")
        assert {e.reason for e in importer.quarantine} == {"dialect_marker", "not_arabic_script"}

    def test_duplicates_are_skipped_and_ids_stable(self):
        ctx = ImportContext(sources=load_sources(), estimator=LevelEstimator({}))

        class Dummy(BaseImporter):
            name = "dummy"
            source = "tatoeba"

            def collect(self):
                return [self.accept(reading()), self.accept(reading(id="reading:t2"))]

        importer = Dummy(ctx)
        assert len(importer.run()) == 1 and importer.report.skipped["duplicate"] == 1
        assert stable_id("tt", "كِتَاب") == stable_id("tt", "كتاب")
        assert stable_shuffle([1, 2, 3, 4], "a") == stable_shuffle([1, 2, 3, 4], "a")

    def test_committed_content_passes_validation(self):
        result = validate(CONTENT_ROOT)
        assert result["ok"], result["errors"][:5]
        manifest = json.loads((CONTENT_ROOT / "manifests" / "import_manifest.json").read_text(encoding="utf-8"))
        assert manifest["total_records"] == result["stats"]["total_records"]
        sources = load_sources()
        used = {s for per in result["stats"]["sources"].values() for s in per}
        assert all(sources[s]["status"] == "imported" and sources[s]["redistribution"] == "allowed" for s in used)
        assert sources["wikireading"]["status"] == "quarantined" and sources["padt"]["status"] == "quarantined"


class TestLeveling:
    def test_barec_and_length_bands(self):
        assert barec_band(1) == "A1" and barec_band(7) == "B1" and barec_band(19) == "C2" and barec_band(20) is None
        assert length_band(3) == 0 and length_band(10) == 3 and length_band(40) == 5

    def test_estimator_uses_lexicon_and_length(self):
        est = LevelEstimator({"هذا": 0, "كتاب": 0, "جديد": 1, "استدامة": 4})
        easy = est.estimate_sentence("هذا كتاب جديد")
        hard = est.estimate_sentence("استدامة استدامة استدامة استدامة استدامة استدامة استدامة استدامة استدامة استدامة")
        assert easy.level in ("A1", "A2") and CEFR_LEVELS.index(hard.level) > CEFR_LEVELS.index(easy.level)
        assert "estimated" in easy.note and 0 <= easy.known_ratio <= 1

    def test_gloss_alternatives(self):
        assert gloss_alternatives("to write") == ["write"]
        assert "house" in gloss_alternatives("house, home") and "home" in gloss_alternatives("house, home")
        assert gloss_alternatives("(concrete) activity") == ["activity"]
