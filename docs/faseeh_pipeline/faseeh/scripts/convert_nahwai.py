"""Convert NahwAI Arabic Tashkeel Speech into sentence + audio JSONL.

Keeps the fully diacritized text (good for pronunciation) and saves the audio
files to data/audio/nahwai/. Run --inspect first: column names are unverified.
"""

import argparse
import sys

from common import (AUDIO_DIR, PROCESSED_DIR, detect, make_record, sample_per_level,
                    sentence_level, stable_id, write_jsonl)

DATASET = "NahwAI/arabic-tashkeel-speech"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-col"); ap.add_argument("--text-col")
    ap.add_argument("--per-level", type=int, default=None)
    ap.add_argument("--inspect", action="store_true")
    args = ap.parse_args()

    from datasets import Audio, load_dataset
    ds = load_dataset(DATASET)
    data = ds["train"] if "train" in ds else ds[list(ds.keys())[0]]
    cols = data.column_names
    audio_col = args.audio_col or detect(cols, [r"audio", r"speech", r"wav"])
    text_col = args.text_col or detect(cols, [r".*tashkeel.*", r".*diacritiz.*", r".*vocali.*",
                                              r"text", r"sentence", r"transcript.*"])
    print("Columns:", cols, "| rows:", len(data), "| audio:", audio_col, "| text:", text_col)
    if args.inspect:
        for row in data.select(range(min(3, len(data)))):
            print({k: (str(v)[:80]) for k, v in row.items()})
        return 0
    if not audio_col or not text_col:
        print("Could not detect columns. Run --inspect, then pass --audio-col and --text-col.")
        return 1

    data = data.cast_column(audio_col, Audio(decode=False))   # keep the original bytes
    out_dir = AUDIO_DIR / "nahwai"
    out_dir.mkdir(parents=True, exist_ok=True)
    records, seen = [], set()
    for row in data:
        text = " ".join(str(row[text_col]).split())
        rid = stable_id("nahwai_ar", text)
        audio = row[audio_col]
        if not text or rid in seen or not audio or not audio.get("bytes"):
            continue
        seen.add(rid)
        ext = (audio.get("path") or "x.wav").rsplit(".", 1)[-1]
        (out_dir / f"{rid}.{ext}").write_bytes(audio["bytes"])
        level, _ = sentence_level(text)
        records.append(make_record(id=rid, type="sentence", level=level, arabic=text,
                                   audio=f"audio/nahwai/{rid}.{ext}", source="NahwAI"))
    records = sample_per_level(records, args.per_level)
    write_jsonl(PROCESSED_DIR / "sentences_nahwai.jsonl", records)
    print(f"Wrote {len(records)} records and audio files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
