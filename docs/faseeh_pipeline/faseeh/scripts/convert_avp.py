"""Convert the Arabic Vocabulary Profile (A1) into word JSONL.

Download the A1 file from the AVP site into data/raw/avp/ (csv or xlsx).
"""

import argparse
import sys
from pathlib import Path

from common import CEFR_ORDER, PROCESSED_DIR, RAW_DIR, detect, make_record, stable_id, write_jsonl
from convert_kelly import load_table


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(next(iter(sorted((RAW_DIR / "avp").glob("*.*"))), RAW_DIR / "avp" / "avp.csv")))
    ap.add_argument("--level", default="A1", choices=CEFR_ORDER)
    ap.add_argument("--word-col"); ap.add_argument("--english-col"); ap.add_argument("--pos-col")
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    df = load_table(Path(args.file))
    cols = list(df.columns)
    word = args.word_col or detect(cols, [r".*arabic.*", r"word", r"lemma", r"item"])
    en = args.english_col or detect(cols, [r".*english.*", r"translation.*", r"meaning"])
    pos = args.pos_col or detect(cols, [r"pos", r"part.*speech.*", r".*word.?type.*"])
    print("Columns:", cols, "| rows:", len(df), "| word:", word, "| english:", en, "| pos:", pos)
    if args.inspect:
        print(df.head())
        return 0
    if not word:
        print("Could not detect the Arabic column. Pass --word-col.")
        return 1

    records, seen = [], set()
    for _, row in df.iterrows():
        w = str(row[word]).strip()
        if not w or w == "nan" or w in seen:
            continue
        seen.add(w)
        records.append(make_record(
            id=stable_id("avp_ar", w), type="word", level=args.level, arabic=w,
            english=str(row[en]).strip() if en and str(row[en]) != "nan" else None,
            word_type=str(row[pos]).strip() if pos and str(row[pos]) != "nan" else None,
            source="Arabic Vocabulary Profile"))
    write_jsonl(PROCESSED_DIR / "words_avp.jsonl", records)
    print(f"Wrote {len(records)} word records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
