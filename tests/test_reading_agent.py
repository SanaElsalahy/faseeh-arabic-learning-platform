"""Reading Agent tests: dataset validation, six-level/four-task coverage, Gemini (mocked),
assessment, and integration with the Supervisor, Critic, shared state, and API.

No test needs a real Gemini key or network access. Records built in this file are unit-test
fixtures written to temporary files; the real processed dataset is never modified.
"""

import json
from types import SimpleNamespace

import pytest

import app.integrations.gemini_client as gemini_client
from app.agents.base import SkillAgent
from app.agents.reading_agent import (
    CRITERION_KEYED,
    FEEDBACK_CORRECT,
    SYSTEM_IDENTITY,
    GeneratedLessonContent,
    ReadingAgent,
    ReadingLesson,
    evaluate_answer,
    main,
)
from app.agents.supervisor import Supervisor
from app.data.reading_dataset import (
    CEFR_LEVELS,
    READING_TASKS,
    NoMatchingRecordsError,
    ReadingDatasetError,
    ReadingRecord,
    default_dataset_path,
    get_reading_dataset,
    get_reading_exercise,
    load_reading_records,
    parse_reading_file,
    reading_dataset_stats,
)
from app.integrations.gemini_client import (
    GEMINI_MODEL,
    GeminiResponseError,
    GeminiUnavailableError,
    generate_text,
    get_gemini_client,
)
from app.schemas.responses import (HIDDEN_ACTIVITY_FIELDS, ActivityType, CriticDecision,
                                   ProficiencyLevel, Skill)
from app.services.arabic_text import normalize_answer, same_base_text
from app.services.critic import Critic

REAL_DATASET = default_dataset_path()
needs_real_dataset = pytest.mark.skipif(not REAL_DATASET.is_file(),
                                        reason=f"processed dataset not present at {REAL_DATASET}")

SECRET = "SECRETANSWERKEY"


@pytest.fixture(autouse=True)
def no_real_gemini(monkeypatch):
    """Guarantee no test reaches the real API: no key, no .env loading, fresh client cache."""
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "DEFAULT_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(gemini_client, "load_dotenv", lambda *a, **k: False)
    gemini_client.reset_gemini_client()
    yield
    gemini_client.reset_gemini_client()


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(row if isinstance(row, str) else json.dumps(row, ensure_ascii=False))
            handle.write("\n")
    return path


def record(task="read_sentence", level="A1", **overrides):
    base = {"id": f"test_{task}_{level}", "level": level, "task": task, "arabic": "ذهب الولد إلى المدرسة.",
            "source": "unit-test fixture"}
    base.update(overrides)
    return ReadingRecord.from_source(base)


TASK_FIXTURES = {
    "word_meaning": dict(arabic="كِتَاب", english="book"),
    "read_sentence": dict(arabic="ذهب الولد إلى المدرسة.", english="The boy went to school."),
    "read_passage": dict(arabic="ذهبت ليلى إلى المكتبة بعد الدرس. قرأت كتابا عن المدينة.",
                         question="إلى أين ذهبت ليلى؟", answer="إلى المكتبة"),
    "comprehension": dict(arabic="بيت لحم مدينة فلسطينية تقع على بعد 10 كم جنوب القدس.",
                          question="كم تبعد بيت لحم عن القدس؟", answer="10 كم"),
}


@pytest.fixture
def small_dataset(tmp_path):
    rows = [
        {"id": "a1_s1", "level": "A1", "type": "sentence", "task": "read_sentence",
         "arabic": "هل تريد أن تستمع؟", "english": "Would you like to listen?", "source": "Tatoeba EN-AR"},
        {"id": "a1_s2", "level": "a1", "type": "sentence", "task": "READ_SENTENCE",
         "arabic": "أريد بعض المال.", "english": "I want some money.", "source": "Tatoeba EN-AR"},
        {"id": "a1_s3", "level": "A1", "task": "read_sentence", "arabic": "ماجد", "source": "BAREC"},
        {"id": "c1_c1", "level": "C1", "type": "passage", "task": "comprehension", "topic": "بيت لحم",
         "arabic": TASK_FIXTURES["comprehension"]["arabic"], "question": "كم تبعد بيت لحم عن القدس؟",
         "answer": "10 كم", "source": "ArTyDi-QA"},
        "{this is not json",
        {"id": "bad_level", "level": "D1", "task": "read_sentence", "arabic": "كتاب"},
        {"id": "bad_task", "level": "A1", "task": "dance", "arabic": "كتاب"},
        {"id": "no_arabic_field", "level": "A1", "task": "read_sentence"},
        {"id": "empty_arabic", "level": "A1", "task": "read_sentence", "arabic": "   "},
        {"id": "latin_only", "level": "A1", "task": "read_sentence", "arabic": "hello"},
        {"id": "wrong_type", "level": "A1", "task": "read_sentence", "arabic": 123},
        {"level": "A1", "task": "read_sentence", "arabic": "كتاب"},
        "[1, 2, 3]",
        "",
    ]
    return write_jsonl(tmp_path / "reading.jsonl", rows)


def mock_client(payload=None, *, text=None, error=None):
    calls = []

    def generate_content(*, model, contents, config):
        calls.append({"model": model, "contents": contents, "config": config})
        if error is not None:
            raise error
        return SimpleNamespace(text=text if text is not None else json.dumps(payload, ensure_ascii=False))

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content), calls=calls)


def lesson_payload(**overrides):
    payload = {
        "diacritized_arabic": None,
        "vocabulary": [{"arabic": "المدرسة", "english": "the school", "note": "definite noun"}],
        "explanation": "This is a verbal sentence: verb, subject, then a prepositional phrase.",
        "structure_notes": "ذهب (verb) + الولد (subject) + إلى المدرسة (destination).",
        "contextual_examples": ["ذهبت البنت إلى السوق."],
        "questions": [{"question": "Who went somewhere in this sentence?", "focus": "detail"}],
        "encouragement": "Great effort - try it yourself first!",
    }
    payload.update(overrides)
    return payload


# =============================================================================== A. dataset

class TestDatasetLoading:
    def test_valid_records_load_and_arabic_unicode_is_preserved(self, small_dataset):
        dataset = parse_reading_file(small_dataset)
        assert [r.id for r in dataset.records] == ["a1_s1", "a1_s2", "a1_s3", "c1_c1"]
        assert dataset.records[0].arabic == "هل تريد أن تستمع؟"
        assert dataset.records[3].arabic.startswith("بيت لحم")

    def test_invalid_lines_are_reported_with_line_numbers(self, small_dataset):
        errors = {e.line_number: e for e in parse_reading_file(small_dataset).errors}
        assert set(errors) == {5, 6, 7, 8, 9, 10, 11, 12, 13}
        assert "invalid JSON" in errors[5].message
        assert errors[6].record_id == "bad_level" and "level" in errors[6].message
        assert "task" in errors[7].message
        assert "arabic" in errors[8].message  # missing required field
        assert "arabic" in errors[9].message  # blank
        assert "Arabic-script" in errors[10].message
        assert "arabic" in errors[11].message  # wrong type
        assert "id" in errors[12].message
        assert "JSON object" in errors[13].message
        assert "line 6 (id=bad_level)" in str(errors[6])

    def test_level_and_task_are_normalized_case_insensitively(self, small_dataset):
        rec = parse_reading_file(small_dataset).records[1]
        assert (rec.level, rec.task) == ("A1", "read_sentence")
        assert len(load_reading_records("a1", "Read_Sentence", path=small_dataset)) == 3

    def test_filter_by_level_and_task(self, small_dataset):
        assert [r.id for r in load_reading_records("C1", path=small_dataset)] == ["c1_c1"]
        assert [r.id for r in load_reading_records("C1", "comprehension", path=small_dataset)] == ["c1_c1"]
        assert load_reading_records("A2", path=small_dataset) == []
        assert load_reading_records("A1", "comprehension", path=small_dataset) == []

    def test_unknown_filter_values_raise(self, small_dataset):
        with pytest.raises(ValueError, match="CEFR level"):
            load_reading_records("Z9", path=small_dataset)
        with pytest.raises(ValueError, match="reading task"):
            load_reading_records("A1", "grammar", path=small_dataset)

    def test_missing_file_has_meaningful_error(self, tmp_path):
        with pytest.raises(ReadingDatasetError, match="not found"):
            load_reading_records("A1", path=tmp_path / "missing.jsonl")

    def test_field_mapping_preserves_source_metadata(self):
        rec = ReadingRecord.from_source({"id": "x", "cefr_level": "b2", "task": "comprehension",
                                         "text": "نص عربي", "translation": "Arabic text",
                                         "type": "passage", "topic": "موضوع", "difficulty": 3,
                                         "answer": "نص", "alternatives": ["النص"]})
        assert (rec.level, rec.arabic, rec.english) == ("B2", "نص عربي", "Arabic text")
        assert rec.content_type == "passage" and rec.topic == "موضوع"
        assert rec.extra == {"difficulty": 3}
        assert rec.answer_keys() == ["نص", "النص"]

    def test_student_view_hides_answer_keys(self):
        rec = record("comprehension", "C1", question="س؟", answer=SECRET, accepted_answers=[SECRET + "2"])
        view = rec.student_view()
        assert "answer" not in view and "accepted_answers" not in view
        assert SECRET not in json.dumps(view)

    def test_stats_report_coverage(self, small_dataset):
        stats = reading_dataset_stats(small_dataset)
        assert stats["total_valid"] == 4 and stats["total_invalid"] == 9
        assert stats["per_level"]["A1"] == 3 and stats["per_level"]["C1"] == 1
        assert stats["by_level_task"]["C1"]["comprehension"] == 1
        assert stats["with_english"] == 2 and stats["with_question_answer"] == 1
        assert stats["unavailable_levels"] == ["A2", "B1", "B2", "C2"]
        assert stats["unavailable_tasks"] == ["word_meaning", "read_passage"]

    def test_dataset_is_cached_and_reloaded_when_file_changes(self, small_dataset):
        first = get_reading_dataset(small_dataset)
        assert get_reading_dataset(small_dataset) is first
        with small_dataset.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": "new", "level": "A2", "task": "read_sentence",
                                     "arabic": "جملة جديدة"}, ensure_ascii=False) + "\n")
        assert len(get_reading_dataset(small_dataset).filter("A2")) == 1

    def test_duplicate_ids_are_kept_and_disambiguated(self, tmp_path):
        row = {"id": "dup", "level": "C1", "task": "comprehension", "arabic": "نص", "question": "س؟",
               "answer": "نص"}
        path = write_jsonl(tmp_path / "dup.jsonl", [row, {**row, "arabic": "نص آخر"}])
        dataset = get_reading_dataset(path)
        assert dataset.duplicate_ids == {"dup": [1, 2]}
        agent = ReadingAgent(dataset_path=path)
        ids = [agent.activity_id_for(r) for r in dataset.records]
        assert ids == ["reading:dup@L1", "reading:dup@L2"]
        assert agent.find_activity(ids[1]).content == "نص آخر"
        assert agent.find_activity("reading:dup") is None  # ambiguous without line


class TestExerciseRetrieval:
    def test_deterministic_selection_and_history_exclusion(self, small_dataset):
        assert get_reading_exercise("A1", path=small_dataset).id == "a1_s1"
        assert get_reading_exercise("A1", exclude_ids={"a1_s1"}, path=small_dataset).id == "a1_s2"
        everything = {"a1_s1", "a1_s2", "a1_s3"}
        assert get_reading_exercise("A1", exclude_ids=everything, path=small_dataset).id == "a1_s1"

    def test_random_selection_is_reproducible_with_seed(self, small_dataset):
        picks = {get_reading_exercise("A1", randomize=True, seed=7, path=small_dataset).id for _ in range(3)}
        assert len(picks) == 1

    def test_missing_level_or_task_is_a_clear_error_without_substitution(self, small_dataset):
        with pytest.raises(NoMatchingRecordsError, match="Level A2 has no reading records"):
            get_reading_exercise("A2", path=small_dataset)
        with pytest.raises(NoMatchingRecordsError, match="Available tasks at A1: read_sentence"):
            get_reading_exercise("A1", "comprehension", path=small_dataset)


# =============================================================================== B. six levels

@needs_real_dataset
class TestSixLevelCoverage:
    @pytest.mark.parametrize("level", CEFR_LEVELS)
    def test_level_coverage_report_and_retrieval(self, level):
        dataset = get_reading_dataset()
        records = load_reading_records(level)
        per_task = {t: len(load_reading_records(level, t)) for t in READING_TASKS}
        english = sum(1 for r in records if r.english)
        qa = sum(1 for r in records if r.question and r.answer)
        print(f"\n{level}: records={len(records)} tasks={per_task} english={english} qa={qa}")
        assert len(records) == sum(per_task.values()) == dataset.stats()["per_level"][level]
        assert all(r.level == level for r in records)
        if not records:
            with pytest.raises(NoMatchingRecordsError):
                get_reading_exercise(level)
            return
        for task, count in per_task.items():
            if count:
                rec = get_reading_exercise(level, task)
                assert (rec.level, rec.task) == (level, task)
            else:
                with pytest.raises(NoMatchingRecordsError, match=level):
                    get_reading_exercise(level, task)

    def test_overall_statistics_are_consistent(self):
        stats = reading_dataset_stats()
        assert stats["total_valid"] == sum(stats["per_level"].values()) == sum(stats["per_task"].values())
        for level in CEFR_LEVELS:
            assert sum(stats["by_level_task"][level].values()) == stats["per_level"][level]
        assert stats["with_question_answer"] <= stats["per_task"]["comprehension"] + stats["per_task"]["read_passage"]

    @pytest.mark.parametrize("level", CEFR_LEVELS)
    def test_agent_builds_valid_activity_for_each_available_level(self, level):
        agent = ReadingAgent()
        dataset = get_reading_dataset()
        if not dataset.available_tasks(level):
            pytest.skip(f"{level} unavailable in dataset")
        activity = agent.generate_activity(ProficiencyLevel(level), None, [])
        assert activity.level.value == level and activity.source != "synthetic"
        assert activity.activity_id.startswith("reading:")


# =============================================================================== C. four tasks

class TestFourTaskLessons:
    @pytest.mark.parametrize("task", READING_TASKS)
    def test_offline_lesson_structure_per_task(self, task):
        rec = record(task, "B1", **TASK_FIXTURES[task])
        lesson = ReadingAgent().offline_lesson(rec)
        assert isinstance(lesson, ReadingLesson)
        assert lesson.task == task and lesson.level == "B1"
        assert lesson.arabic_text == rec.arabic and lesson.questions
        assert lesson.generated_by == "offline-template"
        dumped = lesson.model_dump_json()
        if rec.answer:
            assert rec.answer not in dumped.replace(rec.arabic, "")
        if rec.english:
            assert lesson.source_translation_withheld and rec.english not in dumped

    @pytest.mark.parametrize("task,expected_type,focus", [
        ("word_meaning", ActivityType.word, "meaning"),
        ("read_sentence", ActivityType.sentence, "translation"),
        ("read_passage", ActivityType.passage, "main_idea"),
        ("comprehension", ActivityType.passage, "source_question"),
    ])
    def test_task_specific_treatment(self, task, expected_type, focus):
        rec = record(task, "A2", **TASK_FIXTURES[task])
        agent = ReadingAgent()
        activity = agent.record_to_activity(rec)
        assert activity.activity_type == expected_type and activity.task == task
        assert focus in [q.focus for q in agent.offline_lesson(rec).questions]
        prompt = agent.build_lesson_prompt(rec)
        assert f"Task type: {task}" in prompt
        assert {"word_meaning": "English meaning", "read_sentence": "structure",
                "read_passage": "main idea", "comprehension": "comprehension questions"}[task] in prompt

    @pytest.mark.parametrize("task", READING_TASKS)
    def test_mocked_gemini_lesson_per_task(self, task):
        rec = record(task, "B2", **TASK_FIXTURES[task])
        client = mock_client(lesson_payload())
        lesson = ReadingAgent(client=client).generate_lesson(rec)
        assert lesson.generated_by == GEMINI_MODEL and not lesson.warnings
        assert lesson.vocabulary[0].english == "the school"
        if rec.question:
            assert lesson.questions[0].focus == "source_question" and lesson.questions[0].assessed
        assert all(not q.assessed for q in lesson.questions[1:])

    @needs_real_dataset
    @pytest.mark.parametrize("task", READING_TASKS)
    def test_real_dataset_task_availability(self, task):
        stats = reading_dataset_stats()
        levels = [lvl for lvl in CEFR_LEVELS if stats["by_level_task"][lvl][task]]
        print(f"\n{task}: total={stats['per_task'][task]} levels={levels}")
        if not levels:
            assert task in stats["unavailable_tasks"]
            return
        rec = get_reading_exercise(levels[0], task)
        lesson = ReadingAgent().offline_lesson(rec)
        assert lesson.task == task and lesson.arabic_text == rec.arabic


# =============================================================================== D. Gemini

class TestGemini:
    def test_missing_api_key(self):
        with pytest.raises(GeminiUnavailableError, match="GEMINI_API_KEY"):
            get_gemini_client()

    def test_missing_key_falls_back_to_offline_lesson(self):
        lesson = ReadingAgent().generate_lesson(record(**TASK_FIXTURES["read_sentence"]))
        assert lesson.generated_by == "offline-template"
        assert "GEMINI_API_KEY" in lesson.warnings[0]
        with pytest.raises(GeminiUnavailableError):
            ReadingAgent().generate_lesson(record(), on_error="raise")

    def test_client_initialization_is_reused(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
        client = get_gemini_client()
        assert type(client).__name__ == "Client"
        assert get_gemini_client() is client

    def test_successful_mocked_response_and_request_shape(self):
        client = mock_client(lesson_payload())
        lesson = ReadingAgent(client=client).generate_lesson(record(**TASK_FIXTURES["read_sentence"]))
        assert lesson.explanation.startswith("This is a verbal sentence")
        call = client.calls[0]
        assert call["model"] == "gemini-2.5-flash"
        assert SYSTEM_IDENTITY in call["config"]["system_instruction"]
        assert call["config"]["response_mime_type"] == "application/json"

    def test_api_failure_is_handled_and_key_redacted(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "super-secret-key")
        client = mock_client(error=RuntimeError("boom with super-secret-key"))
        lesson = ReadingAgent(client=client).generate_lesson(record())
        assert lesson.generated_by == "offline-template"
        assert "RuntimeError" in lesson.warnings[0] and "super-secret-key" not in lesson.warnings[0]
        with pytest.raises(GeminiResponseError):
            ReadingAgent(client=client).generate_lesson(record(), on_error="raise")

    def test_model_defaults_to_2_5_flash_and_is_configurable(self, monkeypatch):
        client = mock_client(lesson_payload())
        assert ReadingAgent(client=client).generate_lesson(record()).generated_by == "gemini-2.5-flash"
        monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
        lesson = ReadingAgent(client=client).generate_lesson(record())
        assert client.calls[-1]["model"] == "gemini-test-model" == lesson.generated_by

    def test_timeout_is_handled(self):
        client = mock_client(error=TimeoutError("read timed out"))
        with pytest.raises(GeminiResponseError, match="TimeoutError"):
            generate_text("x", system_instruction="y", client=client)

    @pytest.mark.parametrize("text", ["", "   ", "not json", "[1, 2]", json.dumps({"explanation": "x"}),
                                      json.dumps(lesson_payload(questions=[]))])
    def test_empty_or_malformed_response(self, text):
        client = mock_client(text=text)
        lesson = ReadingAgent(client=client).generate_lesson(record())
        assert lesson.generated_by == "offline-template" and lesson.warnings
        with pytest.raises(GeminiResponseError):
            ReadingAgent(client=client).generate_lesson(record(), on_error="raise")

    def test_code_fenced_json_is_accepted(self):
        client = mock_client(text="```json\n" + json.dumps(lesson_payload()) + "\n```")
        assert ReadingAgent(client=client).generate_lesson(record()).generated_by == GEMINI_MODEL

    def test_prompt_construction(self):
        agent = ReadingAgent()
        rec = record("comprehension", "C1", topic="بيت لحم", **TASK_FIXTURES["comprehension"])
        prompt = agent.build_lesson_prompt(rec)
        assert "C1 - Advanced" in prompt and rec.arabic in prompt
        assert "do not answer it" in prompt and "كم تبعد بيت لحم عن القدس؟" in prompt
        assert "diacritized_arabic to null" in prompt  # no full diacritics at C1
        assert "fully diacritized" in agent.build_lesson_prompt(record(level="A1"))
        assert "MSA" in agent.system_instruction() or "Modern Standard Arabic" in agent.system_instruction()

    @pytest.mark.parametrize("task", READING_TASKS)
    def test_answer_keys_never_reach_student_facing_prompt(self, task):
        rec = record(task, "B1", arabic="نص عربي للقراءة", english=f"{SECRET}EN", question="سؤال؟",
                     answer=SECRET, accepted_answers=[f"{SECRET}ALT"])
        client = mock_client(lesson_payload())
        agent = ReadingAgent(client=client)
        agent.generate_lesson(rec)
        sent = client.calls[0]["contents"] + client.calls[0]["config"]["system_instruction"]
        assert SECRET not in sent
        assert SECRET not in agent.record_to_activity(rec).model_dump_json(exclude=HIDDEN_ACTIVITY_FIELDS)

    def test_generated_content_revealing_answer_is_removed(self):
        rec = record("read_sentence", "A1", **TASK_FIXTURES["read_sentence"])
        payload = lesson_payload(explanation="It means: The boy went to school.",
                                 questions=[{"question": "Is it 'the boy went to school'?", "focus": "x"}])
        lesson = ReadingAgent(client=mock_client(payload)).generate_lesson(rec)
        assert "went to school" not in lesson.model_dump_json().lower()
        assert lesson.questions and any("revealed the answer" in w for w in lesson.warnings)

    def test_diacritics_validated_against_original_letters(self):
        rec = record(level="A1", arabic="ذهب الولد إلى المدرسة.")
        good = "ذَهَبَ الْوَلَدُ إِلَى الْمَدْرَسَةِ."
        lesson = ReadingAgent(client=mock_client(lesson_payload(diacritized_arabic=good))).generate_lesson(rec)
        assert lesson.diacritized_arabic == good and lesson.arabic_text == rec.arabic
        altered = "ذَهَبَتِ الْبِنْتُ إِلَى الْمَدْرَسَةِ."
        lesson = ReadingAgent(client=mock_client(lesson_payload(diacritized_arabic=altered))).generate_lesson(rec)
        assert lesson.diacritized_arabic is None and "discarded" in lesson.warnings[0]

    def test_generated_schema_requires_questions(self):
        with pytest.raises(Exception):
            GeneratedLessonContent.model_validate({"explanation": "x", "questions": []})


# =============================================================================== assessment

class TestAssessment:
    def test_normalization_rules(self):
        assert normalize_answer("  The Boy, went!  ") == "the boy went"
        assert normalize_answer("إِلَى المكتبــة") == normalize_answer("الى المكتبة")
        assert normalize_answer("١٠ كم") == "10 كم"
        assert normalize_answer("مدينة") != normalize_answer("مدينه")  # ة/ه kept distinct
        assert normalize_answer("على") != normalize_answer("علي")  # ى/ي kept distinct
        assert same_base_text("كتاب", "كِتَابٌ") and not same_base_text("كتاب", "كاتب")

    @pytest.mark.parametrize("answer,status,match", [
        ("10 كم", "correct", "exact"),
        (" ١٠ كم ", "correct", "normalized"),
        ("10كم", "review", None),
        ("10", "partial", None),
        ("20 كم", "review", None),
        ("", "incorrect", None),
        (None, "incorrect", None),
    ])
    def test_arabic_comprehension_matching(self, answer, status, match):
        rec = record("comprehension", "C1", **TASK_FIXTURES["comprehension"])
        outcome = evaluate_answer(rec, answer)
        assert (outcome.status, outcome.match) == (status, match)

    def test_english_case_punctuation_and_alternatives(self):
        rec = record("word_meaning", english="book", accepted_answers=["a book"])
        assert evaluate_answer(rec, "BOOK.").status == "correct"
        assert evaluate_answer(rec, "A Book").status == "correct"
        assert evaluate_answer(rec, "books").status == "review"  # no fuzzy acceptance
        sentence = record(**TASK_FIXTURES["read_sentence"])
        assert evaluate_answer(sentence, "the boy went to school").status == "correct"

    def test_different_arabic_words_are_not_equivalent(self):
        rec = record("comprehension", "C1", arabic="نص", question="ما هي؟", answer="مدينة")
        assert evaluate_answer(rec, "مدينه").status == "review"
        assert evaluate_answer(rec, "قرية").status == "review"

    def test_record_without_key(self):
        assert evaluate_answer(record(arabic="ماجد"), "Majid").status == "no_answer_key"

    def test_assess_results_follow_critic(self):
        agent, critic = ReadingAgent(), Critic()
        rec = record("comprehension", "C1", **TASK_FIXTURES["comprehension"])
        activity = agent.record_to_activity(rec)
        state = Supervisor().get_state("x")
        correct = agent.assess(activity, "10 كم", None, None, state)
        assert correct.correct is True and correct.feedback == FEEDBACK_CORRECT
        assert correct.explanation is None and CRITERION_KEYED in activity.assessment_criteria
        assert critic.review(correct, activity).decision == CriticDecision.approved
        wrong = agent.assess(activity, "", None, None, state)
        assert wrong.correct is False and wrong.correction == "10 كم"
        assert critic.review(wrong, activity).decision == CriticDecision.approved
        review = agent.assess(activity, "20 كم", None, None, state)
        assert review.correct is None and review.error_tags == ["review_needed"]
        assert critic.review(review, activity).decision == CriticDecision.requires_review

    def test_llm_verdict_is_advisory_only(self):
        client = mock_client({"verdict": "correct", "rationale": "Same distance."})
        agent = ReadingAgent(client=client, llm_assessment=True)
        rec = record("comprehension", "C1", **TASK_FIXTURES["comprehension"])
        activity = agent.record_to_activity(rec)
        result = agent.assess(activity, "عشرة كيلومترات", None, None, Supervisor().get_state("x"))
        assert result.correct is None and result.needs_external_review
        assert "llm_verdict:correct" in result.error_tags and "advisory" in result.evidence
        assert Critic().review(result, activity).decision == CriticDecision.requires_review
        assert "10 كم" in client.calls[0]["contents"]  # grounded in the source answer

    def test_llm_verdict_failure_still_returns_review(self):
        agent = ReadingAgent(client=mock_client(text="garbage"), llm_assessment=True)
        rec = record("comprehension", "C1", **TASK_FIXTURES["comprehension"])
        result = agent.assess(agent.record_to_activity(rec), "x", None, None, Supervisor().get_state("x"))
        assert result.correct is None and "unavailable" in result.evidence


# =============================================================================== E. integration

@pytest.fixture
def dataset_supervisor(small_dataset):
    supervisor = Supervisor()
    supervisor.agents[Skill.reading] = ReadingAgent(dataset_path=small_dataset)
    return supervisor


class TestIntegration:
    def test_reading_agent_implements_skill_agent(self):
        agent = Supervisor().agents[Skill.reading]
        assert isinstance(agent, ReadingAgent) and isinstance(agent, SkillAgent)
        assert agent.skill == Skill.reading

    def test_supervisor_selects_dataset_activity_and_avoids_repeats(self, dataset_supervisor):
        first = dataset_supervisor.select_activity("u", Skill.reading, ProficiencyLevel.a1, ActivityType.sentence)
        assert first.activity_id == "reading:a1_s1" and first.source == "Tatoeba EN-AR"
        dataset_supervisor.submit("u", first.activity_id, "Would you like to listen?")
        second = dataset_supervisor.select_activity("u", Skill.reading, ProficiencyLevel.a1, ActivityType.sentence)
        assert second.activity_id == "reading:a1_s2"

    def test_correct_submission_is_critic_approved_and_updates_shared_state(self, dataset_supervisor):
        state = dataset_supervisor.get_state("u")
        prior = state.mastery[Skill.reading]
        activity = dataset_supervisor.select_activity("u", Skill.reading, ProficiencyLevel.c1, ActivityType.passage)
        assert activity.task == "comprehension"
        response = dataset_supervisor.submit("u", activity.activity_id, "10 كم")
        assert response["critic"].decision == CriticDecision.approved and response["state_updated"]
        assert state.mastery[Skill.reading] > prior
        assert dataset_supervisor.memory.get("u") is state

    @pytest.mark.parametrize("answer", ["20 كم", "عشرة"])
    def test_review_needed_submission_does_not_update_mastery(self, dataset_supervisor, answer):
        state = dataset_supervisor.get_state("u")
        prior = dict(state.mastery)
        activity = dataset_supervisor.select_activity("u", Skill.reading, ProficiencyLevel.c1, ActivityType.passage)
        response = dataset_supervisor.submit("u", activity.activity_id, answer)
        assert response["critic"].decision == CriticDecision.requires_review
        assert not response["state_updated"] and response["fallback"]
        assert state.mastery == prior
        assert state.history[-1]["approved"] is False

    def test_unkeyed_sentence_goes_to_review(self, dataset_supervisor):
        response = dataset_supervisor.submit("u", "reading:a1_s3", "Majid (a name)")
        assert response["critic"].decision == CriticDecision.requires_review
        assert not response["state_updated"]

    def test_missing_level_type_strict_mode_raises(self, small_dataset):
        supervisor = Supervisor()
        supervisor.agents[Skill.reading] = ReadingAgent(dataset_path=small_dataset,
                                                         allow_synthetic_fallback=False)
        with pytest.raises(NoMatchingRecordsError, match="level A1 with activity type 'word'"):
            supervisor.select_activity("u", Skill.reading, ProficiencyLevel.a1, ActivityType.word)

    def test_synthetic_fallback_is_labelled(self, dataset_supervisor):
        activity = dataset_supervisor.select_activity("u", Skill.reading, ProficiencyLevel.a1, ActivityType.word)
        assert activity.activity_id == "reading_a1_word" and "synthetic" in activity.source

    def test_api_create_and_submit_dataset_activity(self, client, small_dataset):
        import app.main as main_module
        main_module.supervisor.agents[Skill.reading] = ReadingAgent(dataset_path=small_dataset)
        response = client.post("/learners/api/activities",
                               json={"skill": "reading", "level": "C1", "activity_type": "passage"})
        assert response.status_code == 200
        activity = response.json()["activity"]
        assert activity["task"] == "comprehension" and activity["source"] == "ArTyDi-QA"
        assert "expected_answer" not in activity
        submitted = client.post("/learners/api/submit", json={"activity_id": activity["activity_id"],
                                                              "answer": "١٠ كم"}).json()
        assert submitted["critic"]["decision"] == "approved" and submitted["state_updated"]

    def test_api_returns_404_when_no_records(self, client, small_dataset):
        import app.main as main_module
        main_module.supervisor.agents[Skill.reading] = ReadingAgent(dataset_path=small_dataset,
                                                                     allow_synthetic_fallback=False)
        response = client.post("/learners/api/activities",
                               json={"skill": "reading", "level": "B2", "activity_type": "passage"})
        assert response.status_code == 404 and "B2" in response.json()["detail"]


# =============================================================================== manual CLI

class TestManualCli:
    def test_offline_run_reports_unavailable_levels_without_api_calls(self, small_dataset, capsys, monkeypatch):
        calls = []
        monkeypatch.setattr("app.agents.reading_agent.generate_text",
                            lambda *a, **k: calls.append(1) or json.dumps(lesson_payload()))
        assert main(["--offline", "--dataset", str(small_dataset)]) == 0
        out = capsys.readouterr().out
        assert "Valid records: 4   Invalid records: 9" in out
        assert "Level A2 is UNAVAILABLE" in out and "UNAVAILABLE levels" in out
        assert not calls

    def test_gemini_run_calls_api_once_per_available_level(self, small_dataset, capsys, monkeypatch):
        calls = []
        monkeypatch.setattr("app.agents.reading_agent.generate_text",
                            lambda *a, **k: calls.append(1) or json.dumps(lesson_payload()))
        assert main(["--dataset", str(small_dataset)]) == 0
        assert len(calls) == 2  # A1 and C1 only
        assert "Gemini lessons generated: 2" in capsys.readouterr().out

    def test_specific_level_and_task(self, small_dataset, capsys):
        assert main(["--offline", "--level", "c1", "--task", "comprehension", "--dataset", str(small_dataset)]) == 0
        assert "id=c1_c1" in capsys.readouterr().out
        assert main(["--offline", "--level", "A1", "--task", "read_passage", "--dataset", str(small_dataset)]) == 0
        assert "[read_passage] UNAVAILABLE" in capsys.readouterr().out

    def test_invalid_arguments(self, small_dataset):
        with pytest.raises(SystemExit):
            main(["--level", "Z1", "--dataset", str(small_dataset)])

    def test_interactive_session_as_a_learner(self, small_dataset, capsys, monkeypatch):
        answers = iter(["10 كم", "q"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        assert main(["--interactive", "--offline", "--level", "C1", "--task", "comprehension",
                     "--dataset", str(small_dataset)]) == 0
        out = capsys.readouterr().out
        assert ">>> CORRECT" in out and "Critic: approved" in out
        assert "Reference answer: 10 كم" in out and "1 correct" in out

    def test_interactive_review_skip_and_level_change(self, small_dataset, capsys, monkeypatch):
        # A1: skip first, answer second with a non-matching translation, switch to B2 (no data), quit.
        answers = iter(["s", "Give me money", "l", "B2", "q"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        assert main(["-i", "--offline", "--level", "A1", "--dataset", str(small_dataset)]) == 0
        out = capsys.readouterr().out
        assert "id: a1_s2" in out  # skipped a1_s1 is not served again
        assert ">>> SAVED FOR TEACHER REVIEW" in out and "unchanged: not Critic-approved" in out
        assert "Reference answer: I want some money." in out
        assert "No reading records for level B2" in out
        assert "1 awaiting review, 1 skipped" in out

    def test_missing_dataset(self, tmp_path, capsys):
        assert main(["--offline", "--dataset", str(tmp_path / "none.jsonl")]) == 2
        assert "not found" in capsys.readouterr().out
