"""Convert Arabic WikiReading into flat passage JSONL (question + answer fields)."""

import argparse
import sys

from common import (CEFR_ORDER, PROCESSED_DIR, first_answer, make_record,
                    sample_per_level, stable_id, write_jsonl)

DATASET = "ealbilali/ArabiaWikiReading"


def rows_to_records(rows, level="C1", max_chars=700):
    passages = {}
    for row in rows:
        context = str(row["context"]).strip()
        if not context or len(context) > max_chars:
            continue
        answer = first_answer(row["answers"])
        question = str(row["question"]).strip()
        if not answer or not question or context in passages:
            continue
        passages[context] = {"title": str(row.get("title", "")),
                             "question": question, "answer": str(answer).strip()}

    return [make_record(id=stable_id("wikiread_ar", ctx), type="passage", level=level,
                        topic=p["title"][:60], arabic=ctx, question=p["question"],
                        answer=p["answer"], source="Arabic WikiReading")
            for ctx, p in passages.items()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default="C1", choices=CEFR_ORDER)
    ap.add_argument("--max-chars", type=int, default=700)
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import load_dataset
    ds = load_dataset(DATASET)
    data = ds["train"] if "train" in ds else ds[list(ds.keys())[0]]
    print("Columns:", data.column_names, "| rows:", len(data))
    if args.inspect:
        for row in data.select(range(min(3, len(data)))):
            print(row)
        return 0

    records = sample_per_level(rows_to_records(data, args.level, args.max_chars), args.per_level)
    write_jsonl(PROCESSED_DIR / "passages_wikireading.jsonl", records)
    print(f"Wrote {len(records)} passage records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
