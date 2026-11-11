"""Convert Mozilla Common Voice Arabic into sentence + audio JSONL.

Put the downloaded release in data/raw/common_voice/ (validated.tsv + clips/).
Speaker info (client_id, age, gender) is never copied.
Common Voice is not guaranteed to be MSA, so check a sample by ear/eye.
"""

import argparse
import sys
from pathlib import Path

from common import (NOT_ARABIC, PROCESSED_DIR, RAW_DIR, make_record, normalize_for_compare,
                    read_tsv, sample_per_level, sentence_level, stable_id, write_jsonl)


def rows_to_records(rows, max_words=14, min_up=2, clips_dir: Path | None = None):
    records, seen = [], set()
    for row in rows:
        text = " ".join((row.get("sentence") or "").split())
        clip = (row.get("path") or "").strip()
        try:
            up, down = int(row.get("up_votes") or 0), int(row.get("down_votes") or 0)
        except ValueError:
            continue
        key = normalize_for_compare(text)
        n = len(key.split())
        if (not text or not clip or NOT_ARABIC.search(text) or not (1 <= n <= max_words)
                or up < min_up or down > 0 or key in seen):
            continue
        if clips_dir and not (clips_dir / clip).exists():
            continue                           # skip rows whose audio we do not have
        seen.add(key)
        level, _ = sentence_level(text)
        records.append(make_record(id=stable_id("cv_ar", text), type="sentence", level=level,
                                   arabic=text, audio=f"audio/common_voice/{clip}",
                                   source="Common Voice"))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tsv", default=str(RAW_DIR / "common_voice" / "validated.tsv"))
    ap.add_argument("--clips-dir", default=str(RAW_DIR / "common_voice" / "clips"))
    ap.add_argument("--no-check-clips", action="store_true")
    ap.add_argument("--max-words", type=int, default=14)
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    rows = read_tsv(Path(args.tsv))
    print("Columns:", list(rows[0].keys()) if rows else "empty", "| rows:", len(rows))
    if args.inspect:
        for row in rows[:3]:
            print({k: row[k] for k in ("path", "sentence", "up_votes", "down_votes") if k in row})
        return 0
    clips = None if args.no_check_clips else Path(args.clips_dir)
    records = sample_per_level(rows_to_records(rows, args.max_words, clips_dir=clips), args.per_level)
    write_jsonl(PROCESSED_DIR / "sentences_common_voice.jsonl", records)
    print(f"Wrote {len(records)} records. Copy the used clips to data/audio/common_voice/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
