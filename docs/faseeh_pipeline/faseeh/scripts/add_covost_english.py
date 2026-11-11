"""Add CoVoST 2 English translations to the Common Voice records."""

import argparse
import sys
from pathlib import Path

from common import (PROCESSED_DIR, RAW_DIR, normalize_for_compare,
                    read_jsonl, read_tsv, write_jsonl)


def merge_translations(records, rows):
    by_path, by_text = {}, {}
    for row in rows:
        tr = (row.get("translation") or "").strip()
        if not tr:
            continue
        if row.get("path"):
            by_path[row["path"].strip()] = tr
        if row.get("sentence"):
            by_text[normalize_for_compare(row["sentence"])] = tr

    matched = 0
    for rec in records:
        if rec.get("english"):
            continue
        clip = Path(rec.get("audio", "")).name
        tr = by_path.get(clip) or by_text.get(normalize_for_compare(rec["arabic"]))
        if not tr:
            continue
        rec["english"] = tr
        rec["source"] = f"{rec['source']} + CoVoST 2"
        matched += 1
    return matched


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tsv", default=str(RAW_DIR / "covost" / "covost_v2.ar_en.tsv"))
    ap.add_argument("--records", default=str(PROCESSED_DIR / "sentences_common_voice.jsonl"))
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    rows = read_tsv(Path(args.tsv))
    if args.inspect:
        print("Columns:", list(rows[0].keys()) if rows else "empty file", "| rows:", len(rows))
        for row in rows[:5]:
            print(row)
        return 0

    records = read_jsonl(Path(args.records))
    matched = merge_translations(records, rows)
    write_jsonl(Path(args.records), records)
    print(f"Matched English for {matched} of {len(records)} sentences.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
