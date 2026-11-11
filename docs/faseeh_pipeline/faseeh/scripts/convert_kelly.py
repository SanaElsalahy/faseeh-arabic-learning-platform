"""Convert the KELLY Arabic list (CEFR vocabulary) into word JSONL.

KELLY is distributed as .xls. Put it in data/raw/kelly/ (or pass --file).
Run with --inspect first to see the real column names.
"""

import argparse
import sys
from pathlib import Path

from common import (CEFR_ORDER, PROCESSED_DIR, RAW_DIR, detect, make_record,
                    sample_per_level, stable_id, write_jsonl)


def load_table(path: Path):
    import pandas as pd
    if path.suffix.lower() in (".xls", ".xlsx"):
        return pd.read_excel(path)
    return pd.read_csv(path, sep=None, engine="python")


def rows_to_records(df, word_col, level_col, pos_col=None, en_col=None, freq_col=None):
    records, seen = [], set()
    for _, row in df.iterrows():
        word = str(row[word_col]).strip()
        level = str(row[level_col]).strip().upper()
        if not word or word == "nan" or level not in CEFR_ORDER or word in seen:
            continue          # only keep levels KELLY itself provides
        seen.add(word)
        extra = {}
        if freq_col and str(row[freq_col]) != "nan":
            extra["frequency"] = float(row[freq_col])
        records.append(make_record(
            id=stable_id("kelly_ar", word), type="word", level=level, arabic=word,
            english=str(row[en_col]).strip() if en_col and str(row[en_col]) != "nan" else None,
            word_type=str(row[pos_col]).strip() if pos_col and str(row[pos_col]) != "nan" else None,
            source="KELLY", **extra))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(next((RAW_DIR / "kelly").glob("*.*"), RAW_DIR / "kelly" / "kelly.xls")))
    ap.add_argument("--word-col"); ap.add_argument("--level-col")
    ap.add_argument("--pos-col"); ap.add_argument("--english-col"); ap.add_argument("--freq-col")
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    df = load_table(Path(args.file))
    cols = list(df.columns)
    word = args.word_col or detect(cols, [r"lemma", r"word", r"arabic", r"lexeme", r"item"])
    level = args.level_col or detect(cols, [r"cefr", r"cefr.*level.*", r"level"])
    pos = args.pos_col or detect(cols, [r"pos", r"part.*speech.*"])
    en = args.english_col or detect(cols, [r".*english.*", r"translation.*", r"gloss"])
    freq = args.freq_col or detect(cols, [r"ipm", r"wpm", r"freq.*", r"raw.*freq.*"])
    print("Columns:", cols, "| rows:", len(df))
    print("Using -> word:", word, "| level:", level, "| pos:", pos, "| english:", en, "| freq:", freq)
    if args.inspect:
        print(df.head())
        return 0
    if not word or not level:
        print("Could not detect word/level columns. Pass --word-col and --level-col.")
        return 1

    records = sample_per_level(rows_to_records(df, word, level, pos, en, freq), args.per_level)
    write_jsonl(PROCESSED_DIR / "words_kelly.jsonl", records)
    print(f"Wrote {len(records)} word records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
