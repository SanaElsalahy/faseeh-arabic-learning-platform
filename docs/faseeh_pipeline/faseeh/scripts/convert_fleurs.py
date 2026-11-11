"""Convert Google FLEURS Arabic into sentence + audio JSONL (OPTIONAL).

WARNING: FLEURS Arabic is Egyptian Arabic (ar_eg), NOT Modern Standard Arabic.
This script refuses to run unless you pass --accept-dialect, and every record
is labelled variety="Egyptian Arabic" so it can be kept out of the MSA lessons.
"""

import argparse
import sys

from common import AUDIO_DIR, PROCESSED_DIR, make_record, sentence_level, stable_id, write_jsonl


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="ar_eg")
    ap.add_argument("--accept-dialect", action="store_true")
    ap.add_argument("--limit", type=int, default=500)
    args = ap.parse_args()
    if not args.accept_dialect:
        print("FLEURS Arabic is Egyptian dialect, not MSA. Re-run with --accept-dialect to keep it as labelled dialect exposure.")
        return 1

    from datasets import Audio, load_dataset
    data = load_dataset("google/fleurs", args.config, split="train")
    data = data.cast_column("audio", Audio(decode=False))
    out_dir = AUDIO_DIR / "fleurs"
    out_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for row in data:
        text = " ".join(str(row["transcription"]).split())
        audio = row["audio"]
        if not text or not audio or not audio.get("bytes"):
            continue
        rid = stable_id("fleurs_ar", text)
        (out_dir / f"{rid}.wav").write_bytes(audio["bytes"])
        level, _ = sentence_level(text)
        records.append(make_record(id=rid, type="sentence", level=level, arabic=text,
                                   audio=f"audio/fleurs/{rid}.wav", source="FLEURS",
                                   variety="Egyptian Arabic"))
        if len(records) >= args.limit:
            break
    write_jsonl(PROCESSED_DIR / "sentences_fleurs.jsonl", records)
    print(f"Wrote {len(records)} records (dialect-labelled).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
