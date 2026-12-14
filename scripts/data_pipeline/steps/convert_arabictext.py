"""Cut a sample of ArabicText-Large into short reading passages.

The exact dataset id was not confirmed, so you must pass it: --dataset <hf-id>.
Source mix, Arabic variety and license are unknown, so treat the result as
low-trust until you have read a sample.
"""

import argparse
import re
import sys

from common import (CEFR_ORDER, NOT_ARABIC, PROCESSED_DIR, detect, make_record,
                    normalize_for_compare, stable_id, write_jsonl)


def text_to_passages(text: str, min_words=30, max_words=90):
    sentences = [s.strip() for s in re.split(r"(?<=[.!؟?\n])\s+", text) if s.strip()]
    chunk, passages = [], []
    for s in sentences:
        chunk.append(s)
        if len(" ".join(chunk).split()) >= min_words:
            p = " ".join(chunk)
            if len(p.split()) <= max_words and not NOT_ARABIC.search(p):
                passages.append(p)
            chunk = []
    return passages


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--config")
    ap.add_argument("--text-col")
    ap.add_argument("--level", default="C1", choices=CEFR_ORDER)
    ap.add_argument("--limit", type=int, default=500, help="how many passages to keep")
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import load_dataset
    data = load_dataset(args.dataset, args.config, split="train", streaming=True)
    first = next(iter(data))
    text_col = args.text_col or detect(list(first.keys()), [r"text", r"content", r"sentence", r"article"])
    print("Columns:", list(first.keys()), "| text:", text_col)
    if args.inspect:
        print(str(first)[:500])
        return 0

    records, seen = [], set()
    for row in data:
        for p in text_to_passages(str(row[text_col])):
            key = normalize_for_compare(p)
            if key in seen:
                continue
            seen.add(key)
            records.append(make_record(id=stable_id("atl_ar", p), type="passage", level=args.level,
                                       arabic=p, source="ArabicText-Large"))
        if len(records) >= args.limit:
            break
    write_jsonl(PROCESSED_DIR / "passages_arabictext.jsonl", records[: args.limit])
    print(f"Wrote {min(len(records), args.limit)} passages.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
