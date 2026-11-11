"""Convert Tatoeba EN-AR into flat sentence JSONL."""

import argparse
import sys

from common import (NOT_ARABIC, PROCESSED_DIR, make_record, normalize_for_compare,
                    sample_per_level, sentence_level, stable_id, write_jsonl)

DATASET = "ymoslem/Tatoeba-EN-AR"
COL_EN, COL_AR = "English", "Arabic"


def rows_to_records(rows, max_words=14):
    groups = {}
    for row in rows:
        en = str(row[COL_EN]).strip()
        ar = str(row[COL_AR]).strip()
        if not en or not ar or NOT_ARABIC.search(ar):
            continue
        n = len(normalize_for_compare(ar).split())
        if n < 1 or n > max_words:
            continue
        group = groups.setdefault(en.casefold(), {"english": en, "arabic": []})
        seen = {normalize_for_compare(x) for x in group["arabic"]}
        if normalize_for_compare(ar) not in seen:
            group["arabic"].append(ar)

    records = []
    for g in groups.values():
        main = g["arabic"][0]
        level, _ = sentence_level(main)
        if level is None:
            continue
        records.append(make_record(id=stable_id("tt_ar", g["english"]), type="sentence",
                                   level=level, arabic=main, english=g["english"],
                                   source="Tatoeba EN-AR"))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--max-words", type=int, default=14)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import load_dataset
    ds = load_dataset(DATASET)
    data = ds["train"] if "train" in ds else ds[list(ds.keys())[0]]
    print("Columns:", data.column_names, "| rows:", len(data))
    if args.inspect:
        for row in data.select(range(min(5, len(data)))):
            print(row)
        return 0

    records = sample_per_level(rows_to_records(data, args.max_words), args.per_level)
    write_jsonl(PROCESSED_DIR / "sentences_tatoeba.jsonl", records)
    print(f"Wrote {len(records)} records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
