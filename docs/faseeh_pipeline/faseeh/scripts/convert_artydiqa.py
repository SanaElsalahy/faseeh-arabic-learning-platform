"""Convert ArTyDi-QA (Arabic part of TyDi QA) into passage JSONL with question + answer.

Also usable for other QA sets (e.g. Arabic Natural Questions): pass --dataset,
--config and the column flags once you have confirmed the exact dataset.
"""

import argparse
import sys

from common import (CEFR_ORDER, PROCESSED_DIR, first_answer, make_record,
                    sample_per_level, stable_id, write_jsonl)


def rows_to_records(rows, level="C1", max_chars=900, id_prefix="arabic", source="ArTyDi-QA"):
    seen, records = set(), []
    for row in rows:
        if id_prefix and not str(row.get("id", "")).startswith(id_prefix):
            continue                                   # keep Arabic rows only
        context = str(row["context"]).strip()
        question = str(row["question"]).strip()
        answer = first_answer(row["answers"])
        if not context or len(context) > max_chars or not question or not answer or context in seen:
            continue
        seen.add(context)
        records.append(make_record(id=stable_id("tydi_ar", context), type="passage", level=level,
                                   arabic=context, question=question, answer=str(answer).strip(),
                                   source=source))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="google-research-datasets/tydiqa")
    ap.add_argument("--config", default="secondary_task")
    ap.add_argument("--id-prefix", default="arabic", help="use '' to keep every row")
    ap.add_argument("--level", default="C1", choices=CEFR_ORDER)
    ap.add_argument("--max-chars", type=int, default=900)
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import load_dataset
    data = load_dataset(args.dataset, args.config, split="train")
    print("Columns:", data.column_names, "| rows:", len(data))
    if args.inspect:
        for row in data.select(range(min(3, len(data)))):
            print(row)
        return 0
    records = sample_per_level(rows_to_records(data, args.level, args.max_chars, args.id_prefix), args.per_level)
    write_jsonl(PROCESSED_DIR / "passages_artydiqa.jsonl", records)
    print(f"Wrote {len(records)} passage records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
