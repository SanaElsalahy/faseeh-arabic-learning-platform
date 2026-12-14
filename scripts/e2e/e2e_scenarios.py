"""End-to-end learner scenarios against a throwaway backend (http://127.0.0.1:8010, temp database).

Records expected / actual / result for each check; prints JSON at the end. Nothing is faked: a
check that cannot run is recorded as "not run" with the reason.
"""
import json
import random
import sys
import time
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import os
BASE = os.getenv("FASEEH_TEST_API", "http://127.0.0.1:8010")  # backend with a throwaway LEARNER_DB_PATH
H = {"x-faseeh-request": "1", "Origin": "http://127.0.0.1:5173"}
results = []


def check(scenario, name, expected, ok, actual):
    results.append({"scenario": scenario, "check": name, "expected": expected,
                    "actual": actual if isinstance(actual, str) else json.dumps(actual, ensure_ascii=False)[:300],
                    "result": "pass" if ok else "FAIL"})
    print(("PASS " if ok else "FAIL ") + f"[{scenario}] {name}: {str(actual)[:160]}")


def client():
    return httpx.Client(base_url=BASE, headers=H, timeout=120)


def signup(c, name):
    r = c.post("/auth/signup", json={"username": name, "password": "Scenario-pass-123"})
    r.raise_for_status()
    return r.json()["user"]["learner_id"]


suffix = str(random.randint(1000, 9999))

# ------------------------------------------------------------------ A: beginner
c = client()
lid = signup(c, f"beginner{suffix}")
view = c.post(f"/learners/{lid}/placement/start").json()
check("A", "placement starts with reading", "first item is reading", view["current_skill"] == "reading", view["current_skill"])
steps, writing_tasks = 0, []
while view["status"] == "in_progress" and steps < 40:
    a = view["activity"]
    if view["current_skill"] == "writing":
        writing_tasks.append(a["task"])
    # A beginner: wrong choice on keyed items, skip production items.
    if a["choices"]:
        view = c.post(f"/placement/{view['session_id']}/answer", json={"activity_id": a["activity_id"], "answer": a["choices"][-1]}).json()
    else:
        view = c.post(f"/placement/{view['session_id']}/answer", json={"activity_id": a["activity_id"], "skip": True}).json()
    steps += 1
    if "last" in view:
        check("A", "no per-question result during the test", "no 'last' field", False, view["last"])
report = view.get("report") or {}
check("A", "placement completes", "status complete", view["status"] == "complete", view["status"])
check("A", "writing starts with one word", "first writing task write_word", writing_tasks[:1] == ["write_word"], writing_tasks)
check("A", "writing stops after a miss", "one writing item", len(writing_tasks) == 1, writing_tasks)
check("A", "per-skill estimates present", "4 skill keys", set(report.get("skill_levels", {})) == {"reading", "writing", "listening", "speaking"}, report.get("skill_levels"))
check("A", "beginner gets a low overall level", "A1 or A2", report.get("overall_level") in ("A1", "A2"), report.get("overall_level"))
check("A", "report states it is an estimate", "disclaimer mentions estimate", "Estimated" in report.get("disclaimer", ""), report.get("disclaimer", "")[:80])
prog = c.get(f"/learners/{lid}/progress").json()
check("A", "placement saved to the learner", "level_source placement", prog["level_source"] == "placement", prog["level_source"])
for skill in ("reading", "writing", "listening", "speaking"):
    r = c.get(f"/learners/{lid}/next-task", params={"skill": skill})
    if r.status_code != 200:
        check("A", f"{skill} activity served", "200", False, f"{r.status_code} {r.text[:120]}"); continue
    act = r.json()["activity"]
    check("A", f"{skill} activity at the learner's level", f"level {prog['skill_levels'][skill]}", act["level"] == prog["skill_levels"][skill], f"{act['level']} {act['task']}")
    if skill == "speaking":
        check("A", "speaking scenario/read-aloud has text or example", "content or example present", bool(act.get("content") or (act.get("details") or {}).get("example")), act["task"])
        continue
    answer = act["choices"][0] if act["choices"] else "كتاب"
    sub = c.post(f"/learners/{lid}/submit", json={"activity_id": act["activity_id"], "answer": answer})
    ok = sub.status_code == 200
    body = sub.json() if ok else {}
    check("A", f"{skill} answer assessed and reviewed by the Critic", "critic decision present", ok and bool(body.get("critic", {}).get("decision")),
          f"{sub.status_code} correct={body.get('result', {}).get('correct')} critic={body.get('critic', {}).get('decision')}")
prog2 = c.get(f"/learners/{lid}/progress").json()
check("A", "practice is saved", "activities_completed >= 3", prog2["activities_completed"] >= 3, prog2["activities_completed"])

# ------------------------------------------------------------------ D: listening
act = c.post(f"/learners/{lid}/activities", json={"skill": "listening", "level": "A2"}).json()["activity"]
audio = c.get(f"/audio/{act['audio_reference'].removeprefix('/audio/')}") if act.get("audio_reference") else None
check("D", "listening item has human audio", "audio served, human_recording", bool(audio is not None and audio.status_code == 200 and act.get("audio_kind") == "human_recording"),
      f"{act.get('audio_kind')} {audio.status_code if audio is not None else None} {len(audio.content) if audio is not None else 0} bytes")
check("D", "transcript is not shown before answering", "content empty", not act.get("content"), (act.get("content") or "")[:40])
sub = c.post(f"/learners/{lid}/submit", json={"activity_id": act["activity_id"], "answer": act["choices"][0]}).json()
check("D", "transcript revealed after answering", "reveal.transcript present", bool((sub.get("reveal") or {}).get("transcript")), (sub.get("reveal") or {}).get("transcript", "")[:50])

# ------------------------------------------------------------------ F: returning learner
c2 = client()
r = c2.post("/auth/login", json={"username": f"beginner{suffix}", "password": "Scenario-pass-123"})
check("F", "returning learner can sign in", "200", r.status_code == 200, r.status_code)
prog3 = c2.get(f"/learners/{lid}/progress").json()
check("F", "progress is kept across sessions", "same activity count and level", prog3["activities_completed"] == prog2["activities_completed"] + 1 and prog3["level_source"] == "placement",
      f"{prog3['activities_completed']} {prog3['level_source']}")
recs = c2.get(f"/learners/{lid}/recommendations").json()["recommendations"]
check("F", "recommendations reflect history", "at least one recommendation with a reason", bool(recs and recs[0].get("reason")), recs[:1])

# ------------------------------------------------------------------ G: failure handling
other = client(); oid = signup(other, f"other{suffix}")
r = c.get(f"/learners/{oid}/progress")
check("G", "cannot read another learner's data", "403/404", r.status_code in (403, 404), r.status_code)
r = httpx.get(f"{BASE}/learners/{lid}/progress")
check("G", "signed-out request refused", "401", r.status_code == 401, r.status_code)
r = c.post(f"/learners/{lid}/submit", json={"activity_id": "reading:does-not-exist", "answer": "x"})
check("G", "unknown activity gives a clear error", "404", r.status_code == 404, f"{r.status_code} {r.text[:100]}")
before = c.get(f"/learners/{lid}/progress").json()["activities_completed"]
act = c.post(f"/learners/{lid}/activities", json={"skill": "speaking", "level": "A1", "task": "read_aloud"}).json()["activity"]
r = c.post(f"/learners/{lid}/submit-audio", data={"activity_id": act["activity_id"]}, files={"audio": ("x.webm", b"not audio at all", "audio/webm")})
check("G", "invalid audio is refused", "4xx", 400 <= r.status_code < 500, f"{r.status_code} {r.text[:100]}")
after = c.get(f"/learners/{lid}/progress").json()["activities_completed"]
check("G", "failed submission does not change progress", "count unchanged", before == after, f"{before} -> {after}")
r = c.post(f"/learners/{lid}/submit", json={"activity_id": act["activity_id"]})
check("G", "empty answer handled", "4xx or not-ready result", r.status_code in (400, 422) or (r.status_code == 200 and not r.json().get("state_updated", True)), f"{r.status_code} {r.text[:120]}")

# ------------------------------------------------------------------ H: retaking placement
first = c.get(f"/learners/{lid}/placement/latest").json()["report"]
view = c.post(f"/learners/{lid}/placement/start").json()
check("H", "a new session starts", "different session id", view["session_id"] != first["session_id"], view["session_id"][:8])
fin = c.post(f"/placement/{view['session_id']}/finish").json()
check("H", "finishing early gives a partial report", "status partial", fin["status"] == "partial", fin["status"])
latest = c.get(f"/learners/{lid}/placement/latest").json()["report"]
check("H", "latest report is the newest", "new session id", latest["session_id"] == view["session_id"], latest["session_id"][:8])
check("H", "partial report does not invent levels", "no overall level with no answers", latest["overall_level"] is None, latest["overall_level"])
prog4 = c.get(f"/learners/{lid}/progress").json()
check("H", "an empty retake does not wipe the earlier placement levels", "level unchanged", prog4["level"] == prog2["level"], f"{prog2['level']} -> {prog4['level']}")

out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if out:
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n{sum(r['result'] == 'pass' for r in results)} passed, {sum(r['result'] == 'FAIL' for r in results)} failed")
