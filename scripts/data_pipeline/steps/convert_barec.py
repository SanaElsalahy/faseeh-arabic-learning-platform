"""Convert BAREC sentences into flat JSONL."""

import argparse
import sys

from common import (NOT_ARABIC, PROCESSED_DIR, detect, make_record,
                    normalize_for_compare, sample_per_level, stable_id, write_jsonl)

DATASET = "CAMeL-Lab/BAREC-Shared-Task-2025-sent"
BAREC_TO_CEFR = [(3, "A1"), (6, "A2"), (9, "B1"), (12, "B2"), (15, "C1"), (19, "C2")]


def barec_to_cefr(level19: int):
    for limit, cefr in BAREC_TO_CEFR:
        if level19 <= limit:
            return cefr
    return None


def rows_to_records(rows, text_col, level_col, max_words=25):
    records, seen = [], set()
    for row in rows:
        text = " ".join(str(row[text_col]).split())
        try:
            level19 = int(row[level_col])
        except (TypeError, ValueError):
            continue
        words = len(normalize_for_compare(text).split())
        cefr = barec_to_cefr(level19)
        key = normalize_for_compare(text)
        if not cefr or not (1 <= words <= max_words) or NOT_ARABIC.search(text) or key in seen:
            continue
        seen.add(key)
        records.append(make_record(id=stable_id("barec_ar", text), type="sentence",
                                   level=cefr, arabic=text, source="BAREC"))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-col")
    ap.add_argument("--level-col")
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--max-words", type=int, default=25)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import load_dataset
    ds = load_dataset(DATASET)
    data = ds["train"] if "train" in ds else ds[list(ds.keys())[0]]
    cols = data.column_names
    text_col = args.text_col or detect(cols, [r"sentence", r"sentences", r"text"])
    level_col = args.level_col or detect(cols, [r"Readability_Level_19", r"readability.*19"])
    print("Columns:", cols, "| rows:", len(data), "| text:", text_col, "| level:", level_col)
    if args.inspect:
        for row in data.select(range(min(5, len(data)))):
            print(row)
        return 0
    if not text_col or not level_col:
        print("Could not detect columns. Run --inspect, then pass --text-col and --level-col.")
        return 1

    records = sample_per_level(rows_to_records(data, text_col, level_col, args.max_words),
                               args.per_level)
    write_jsonl(PROCESSED_DIR / "sentences_barec.jsonl", records)
    print(f"Wrote {len(records)} records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
