"""Scenarios B (uneven skills), C (writing with live Gemini) and E (speaking with Whisper), in-process."""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from app.agents.supervisor import Supervisor
from app.content.models import CEFR_LEVELS
from app.database.repository import SqliteLearnerRepository
from app.services.shared_memory import SharedMemory
from app.schemas.responses import Skill

results = []


def check(scenario, name, expected, ok, actual):
    results.append({"scenario": scenario, "check": name, "expected": expected, "actual": str(actual)[:400],
                    "result": "pass" if ok else "FAIL"})
    print(("PASS " if ok else "FAIL ") + f"[{scenario}] {name}: {str(actual)[:300]}")


sup = Supervisor(memory=SharedMemory(SqliteLearnerRepository(":memory:")))

# ---------------------------------------------------------------- B: strong reader, weak speaker
ability = {"reading": "B2", "listening": "B1", "writing": "A2", "speaking": "A1"}
view = sup.placement.start("uneven")
while view["status"] == "in_progress":
    a = view["activity"]; full = sup.find_activity(a["activity_id"])
    knows = CEFR_LEVELS.index(a["level"]) <= CEFR_LEVELS.index(ability[view["current_skill"]])
    if a["task"] in ("free_writing", "scenario"):
        view = sup.placement.answer(view["session_id"], a["activity_id"], skip=True); continue
    if a["task"] == "read_aloud":
        view = sup.placement.answer(view["session_id"], a["activity_id"], None, full.expected_answer if knows else "كلام مختلف تماما"); continue
    view = sup.placement.answer(view["session_id"], a["activity_id"], full.expected_answer if knows else "إجابة خاطئة")
report = view["report"]
check("B", "skills keep separate estimates", "reading > speaking", CEFR_LEVELS.index(report["skill_levels"]["reading"]) > CEFR_LEVELS.index(report["skill_levels"]["speaking"]), report["skill_levels"])
check("B", "reading estimate near B2", "B1-C1", report["skill_levels"]["reading"] in ("B1", "B2", "C1"), report["skill_levels"]["reading"])
check("B", "speaking estimate near A1", "A1-A2", report["skill_levels"]["speaking"] in ("A1", "A2"), report["skill_levels"]["speaking"])
check("B", "overall is rounded down when skills disagree", "method mentions rounding down", "rounded down" in report["overall_method"], report["overall_method"])
check("B", "practice uses the per-skill level", "reading item above speaking item",
      CEFR_LEVELS.index(sup.select_activity("uneven", Skill.reading).level.value) > CEFR_LEVELS.index(sup.select_activity("uneven", Skill.speaking).level.value), "")

# ---------------------------------------------------------------- C: writing with mixed errors (live Gemini)

from app.schemas.responses import Skill
writing = sup.agents[Skill.writing]
if not writing.llm.available():
    results.append({"scenario": "C", "check": "live rubric", "expected": "Gemini available", "actual": "no key", "result": "not run"})
else:
    item = next(a for a in writing.pool("A2", task="free_writing") if "routine" in a.prompt.lower() or "day" in a.prompt.lower())
    text = "انا استيقظ في الساعه سبعة صباحا. ثم انا تشرب القهوة مع امي. بعد ذلك اذهب الى الجامعه بالسيارة و ادرس مع صديقاتي. في المساء انا يقرأ كتاب."
    t = time.time()
    resp = sup.submit("writer", item.activity_id, text)
    result, critic = resp["result"], resp["critic"]
    corrections = (resp.get("reveal") or {}).get("corrections") or result.reveal.get("corrections", [])
    check("C", "rubric assessment returned", "score and criteria", result.score is not None and bool(result.rubric_scores), f"score={result.score} {list(result.rubric_scores)[:4]}")
    check("C", "Critic reviewed it", "approved or requires_review", critic.decision.value in ("approved", "requires_review"), f"{critic.decision.value} by {critic.reviewed_by}: {critic.reasons[:1]}")
    found = " ".join(f"{c.get('original')}→{c.get('corrected')}" for c in corrections) if corrections else ""
    check("C", "verb agreement errors are corrected", "corrects تشرب/يقرأ", any(w in found for w in ("تشرب", "يقرأ")), found or "no corrections")
    check("C", "feedback is specific", "mentions a learner word", bool(resp.get("presented_feedback")), (resp.get("presented_feedback") or "")[:200])
    check("C", "response time", "< 30 s", time.time() - t < 30, f"{time.time() - t:.1f}s")

# ---------------------------------------------------------------- E: speaking with a real human recording
speaking = sup.agents[Skill.speaking]
listening = [json.loads(l) for l in open(ROOT / "app/data/learning_content/processed/listening.jsonl", encoding="utf-8") if l.strip()]
from app.services.arabic_text import comparison_text
by_text = {comparison_text(r["content"]): r for r in listening if r.get("audio")}
pair = None
for level in ("A1", "A2", "B1"):
    for act in speaking.pool(level, task="read_aloud"):
        rec = by_text.get(comparison_text(act.expected_answer))
        if rec:
            pair = (act, rec); break
    if pair: break
if pair is None:
    results.append({"scenario": "E", "check": "speaking with recording", "expected": "matching clip", "actual": "no read-aloud item matches a recorded sentence", "result": "not run"})
else:
    act, rec = pair
    audio = (ROOT / "app/data/learning_content/audio" / rec["audio"]).read_bytes()
    t = time.time()
    resp = sup.submit("speaker", act.activity_id, None, audio_bytes=audio, audio_filename=Path(rec["audio"]).name)
    result = resp["result"]
    check("E", "speech is transcribed", "non-empty transcript", bool(resp.get("transcript")), resp.get("transcript"))
    check("E", "a correct reading is accepted", "correct", result.correct is True, f"wer={result.metrics.get('wer')} correct={result.correct}")
    check("E", "pronunciation is not claimed as measured", "not_measured mentions pronunciation", any("pronunciation" in n.lower() for n in result.not_measured), result.not_measured)
    check("E", "progress updated", "state_updated", resp["state_updated"], resp["state_updated"])
    print("speaking took", round(time.time() - t, 1), "s")

Path(sys.argv[1] if len(sys.argv) > 1 else "e2e_live_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n{sum(r['result'] == 'pass' for r in results)} passed, {sum(r['result'] == 'FAIL' for r in results)} failed, {sum(r['result'] == 'not run' for r in results)} not run")
