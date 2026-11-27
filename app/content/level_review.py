"""Second and third opinions on CEFR levels: an independent AI rater now, real learners later.

Corpus items get their level from statistics (word frequency bands from BAREC + sentence length).
That is a reasonable first estimate but it has never been checked. This module adds two checks
whose results are stored in ``manifests/`` and applied by the importers:

1. **AI rater** (``python -m app.content.level_review ai``): Gemini rates every corpus item's CEFR
   level independently (it never sees the corpus estimate). Where the two disagree by **two bands
   or more**, the item moves to the midpoint, rounded towards the harder level, so beginners are not
   given hard items. Agreement within one band keeps the corpus level. Ratings are cached in
   ``manifests/level_review.json`` (only new items are rated on later runs).
2. **Learner calibration** (``python -m app.content.level_review learners``): from real answers in
   the learner database (practice attempts + placement items) it compares how learners at each
   placed level did on each item. With at least ``MIN_RESPONSES`` answers from learners at or above
   the item's level, an item that fewer than 40 % of them get right moves one level up; an item that
   at least 85 % of learners one level *below* get right moves one level down. Written to
   ``manifests/learner_calibration.json``; it takes precedence over the AI rater.

Team-authored items (curriculum design) are not changed. ``adjusted_level`` is what importers call.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from app.config import PROJECT_ROOT
from app.content.leveling import CEFR_LEVELS

MANIFESTS = PROJECT_ROOT / "app" / "data" / "learning_content" / "manifests"
AI_FILE = MANIFESTS / "level_review.json"
LEARNER_FILE = MANIFESTS / "learner_calibration.json"
PROCESSED = PROJECT_ROOT / "app" / "data" / "learning_content" / "processed"
RATED_SKILLS = ("reading", "listening", "speaking", "writing")
SKIP_SOURCES = {"faseeh_team"}
MIN_RESPONSES = 8
BATCH = 20


# ------------------------------------------------------------------ applying the reviews

@lru_cache(maxsize=1)
def _load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("items", {})
    except (OSError, ValueError):
        return {}


def adjusted_level(record_id: str, level: str) -> tuple[str, Optional[str]]:
    """The level to use for a record, and a note explaining any change (None = unchanged)."""
    learners = _load(LEARNER_FILE).get(record_id)
    if learners and learners.get("suggested_level") and learners["suggested_level"] != level:
        return learners["suggested_level"], (f"learner calibration: {learners['correct']}/{learners['responses']} "
                                             f"correct; moved from {level}")
    ai = _load(AI_FILE).get(record_id)
    if not ai or ai.get("ai_level") not in CEFR_LEVELS or level not in CEFR_LEVELS:
        return level, None
    corpus, rated = CEFR_LEVELS.index(level), CEFR_LEVELS.index(ai["ai_level"])
    if abs(corpus - rated) < 2:
        return level, None
    middle = CEFR_LEVELS[math.ceil((corpus + rated) / 2)]
    return middle, f"AI rater said {ai['ai_level']}, corpus estimate {level}: moved to {middle}"


def reset_cache() -> None:
    _load.cache_clear()


# ------------------------------------------------------------------ AI rater

class Rating(BaseModel):
    id: str
    level: str
    reason: str = ""


class Ratings(BaseModel):
    ratings: list[Rating]


RATER_SYSTEM = ("You are an experienced examiner of Modern Standard Arabic for adult non-native learners. "
                "You assign CEFR levels (A1, A2, B1, B2, C1, C2) to learning items based on vocabulary, "
                "grammar, sentence length and topic, the way a teacher would choose material for a class. "
                "Reply with JSON only.")


def _item_text(record: dict[str, Any]) -> str:
    task = record.get("task", "")
    if record["skill"] == "writing":
        return f"[{task}] {record.get('prompt', '')} | target: {(record.get('reference_answers') or [''])[0]}"
    question = (record.get("questions") or [{}])[0].get("question", "")
    return f"[{record['skill']}/{task}] {record.get('content', '')}" + (f" | question: {question}" if question else "")


def rate_with_ai(limit: Optional[int] = None, force: bool = False) -> dict[str, Any]:
    from app.integrations.llm import get_llm
    llm = get_llm()
    if not llm.available():
        raise SystemExit("No LLM configured (GEMINI_API_KEY missing).")
    existing = {} if force else json.loads(AI_FILE.read_text(encoding="utf-8")).get("items", {}) if AI_FILE.exists() else {}
    todo = []
    for skill in RATED_SKILLS:
        for line in (PROCESSED / f"{skill}.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("source") in SKIP_SOURCES or record["id"] in existing:
                continue
            todo.append(record)
    todo = todo[:limit] if limit else todo
    print(f"rating {len(todo)} item(s) ({len(existing)} already rated)")
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        # Items are numbered: models copy short numbers back reliably, long ids less so.
        listing = "\n".join(f"{n}. {_item_text(r)}" for n, r in enumerate(batch, start=1))
        prompt = ("Rate the CEFR level a learner needs to understand (reading/listening) or produce "
                  "(speaking/writing) each item. For listening items, the text is what is heard.\n"
                  f"{listing}\n\nReturn JSON {{\"ratings\": [{{\"id\": \"<item number>\", \"level\": \"A1\"..\"C2\", \"reason\": str (max 12 words)}}]}} "
                  "with one rating per numbered item.")
        try:
            ratings = llm.generate_json(prompt, Ratings, system=RATER_SYSTEM, temperature=0.0)
        except Exception as exc:  # noqa: BLE001 - keep what was rated so far
            print(f"  batch {start // BATCH + 1}: failed ({type(exc).__name__}); continuing")
            continue
        by_key = {str(n): r for n, r in enumerate(batch, start=1)} | {r["id"]: r for r in batch}
        for rating in ratings.ratings:
            record = by_key.get(rating.id.strip().rstrip("."))
            if record is not None and rating.level in CEFR_LEVELS:
                existing[record["id"]] = {"ai_level": rating.level, "corpus_level": record["level"],
                                          "reason": rating.reason[:120], "skill": record["skill"]}
        print(f"  batch {start // BATCH + 1}/{math.ceil(len(todo) / BATCH)} done")
        _save(AI_FILE, existing, "Independent AI CEFR ratings (Gemini). Applied when they differ from the "
                                 "corpus estimate by two bands or more (midpoint, rounded towards harder).")
    return existing


def _save(path: Path, items: dict[str, Any], note: str) -> None:
    path.write_text(json.dumps({"note": note, "items": items}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    reset_cache()


def summary() -> dict[str, Any]:
    items = _load(AI_FILE)
    agree = sum(1 for v in items.values() if v["ai_level"] == v["corpus_level"])
    within = sum(1 for v in items.values() if abs(CEFR_LEVELS.index(v["ai_level"]) - CEFR_LEVELS.index(v["corpus_level"])) <= 1)
    moved = sum(1 for k, v in items.items() if adjusted_level(k, v["corpus_level"])[1])
    return {"rated": len(items), "exact_agreement": agree, "within_one_band": within, "moved": moved}


# ------------------------------------------------------------------ learner calibration

def calibrate_from_learners(db_path: Path) -> dict[str, Any]:
    """Item statistics from real learners' answers; suggests level moves where the evidence is clear."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    # Each learner's ability per skill: their newest placement result.
    ability: dict[tuple[str, str], int] = {}
    for row in con.execute("SELECT learner_id, skill_levels FROM placements ORDER BY id"):
        for skill, level in json.loads(row["skill_levels"]).items():
            if level in CEFR_LEVELS:
                ability[(row["learner_id"], skill)] = CEFR_LEVELS.index(level)
    responses: list[tuple[str, str, int, bool]] = []   # item id, skill, learner ability, correct
    for row in con.execute("SELECT learner_id, skill, activity_id, correct FROM attempts "
                           "WHERE critic_approved = 1 AND correct IS NOT NULL"):
        a = ability.get((row["learner_id"], row["skill"]))
        if a is not None:
            responses.append((row["activity_id"].split("#")[0], row["skill"], a, bool(row["correct"])))
    for row in con.execute("SELECT learner_id, payload FROM placement_sessions WHERE status != 'in_progress'"):
        payload = json.loads(row["payload"])
        for skill, progress in payload.get("skills", {}).items():
            a = ability.get((row["learner_id"], skill))
            for item in progress.get("items", []):
                if a is not None and item.get("correct") is not None:
                    responses.append((item["activity_id"].split("#")[0], skill, a, bool(item["correct"])))
    con.close()
    levels = {}
    for skill in RATED_SKILLS + ("vocabulary",):
        path = PROCESSED / f"{skill}.jsonl"
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                levels[record["id"]] = (record["level"], record.get("source"))
    by_item: dict[str, list[tuple[int, bool]]] = defaultdict(list)
    for item, _skill, a, correct in responses:
        by_item[item].append((a, correct))
    out: dict[str, Any] = {}
    for item, answers in by_item.items():
        if item not in levels or levels[item][1] in SKIP_SOURCES:
            continue
        level = CEFR_LEVELS.index(levels[item][0])
        at_or_above = [c for a, c in answers if a >= level]
        below = [c for a, c in answers if a == level - 1]
        entry = {"responses": len(answers), "correct": sum(c for _, c in answers),
                 "at_or_above": len(at_or_above), "below": len(below), "suggested_level": None}
        if len(at_or_above) >= MIN_RESPONSES and sum(at_or_above) / len(at_or_above) < 0.4 and level < 5:
            entry["suggested_level"] = CEFR_LEVELS[level + 1]
        elif len(below) >= MIN_RESPONSES and sum(below) / len(below) >= 0.85 and level > 0:
            entry["suggested_level"] = CEFR_LEVELS[level - 1]
        out[item] = entry
    _save(LEARNER_FILE, out, f"Item statistics from real learners (>= {MIN_RESPONSES} answers needed to move an item).")
    moved = sum(1 for e in out.values() if e["suggested_level"])
    print(f"{len(responses)} answers from {len({k[0] for k in ability})} placed learner(s); "
          f"{len(out)} item(s) with data; {moved} level change(s) suggested -> {LEARNER_FILE.name}")
    return out


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.content.level_review", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    ai = sub.add_parser("ai", help="rate corpus items with Gemini (cached)")
    ai.add_argument("--limit", type=int); ai.add_argument("--force", action="store_true")
    learners = sub.add_parser("learners", help="calibrate item levels from real learners' answers")
    learners.add_argument("--db", type=Path, default=PROJECT_ROOT / "var" / "faseeh_learners.sqlite3")
    sub.add_parser("summary", help="agreement between the AI rater and the corpus estimates")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.command == "ai":
        rate_with_ai(args.limit, args.force)
        print(summary())
    elif args.command == "learners":
        calibrate_from_learners(args.db)
    else:
        print(summary())
    print("Run `python -m app.data.importers.cli import` to apply the reviewed levels.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
