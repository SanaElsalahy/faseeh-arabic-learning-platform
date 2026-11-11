import json
import re
import argparse
from pathlib import Path

PREFIXES = r'^(?:وال|فال|بال|كال|لل|ال|وا|فا|با|كا|ست|سي|س|م|ت|ي|أ)'
SUFFIXES = r'(?:ا|ان|ين|ون|ات|ة|هم|هن|كم|كن|نا|ي|ه|ها|هما)$'

def extract_stem(word: str) -> str:
    cleaned = re.sub(r'[\u064B-\u0652]', '', word)
    stem = re.sub(PREFIXES, '', cleaned)
    stem = re.sub(SUFFIXES, '', stem)
    return stem if len(stem) >= 2 else cleaned

def get_morphological_cefr_level(word: str, pos: str = "") -> str:
    if not word or not isinstance(word, str):
        return "B1"
    cleaned = re.sub(r'[\u064B-\u0652]', '', word)
    stem = extract_stem(cleaned)
    length = len(cleaned)
    stem_len = len(stem)

    if pos in ['prep', 'conj', 'pron', 'part'] or length <= 2:
        return "A1"
    if stem_len <= 3:
        return "A1" if length <= 4 else "A2"
    elif stem_len == 4:
        return "B1" if length <= 5 else "B2"
    elif stem_len == 5:
        return "B2" if length <= 6 else "C1"
    elif stem_len == 6:
        return "C1"
    else:
        return "C2"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', required=True, help='Path to Kaikki JSONL file')
    parser.add_argument('--all', action='store_true', help='Keep all entries')
    args = parser.parse_args()

    input_path = Path(args.file)
    output_dir = Path("docs/faseeh_pipeline/faseeh/data/processed")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Save as words_kaikki.jsonl in PROCESSED_DIR so build_skill_files reads it directly
    output_file = output_dir / "words_kaikki.jsonl"

    records = []
    with input_path.open(encoding="utf-8") as f, output_file.open("w", encoding="utf-8") as out_f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            word = item.get("word", "")
            if not word:
                continue

            pos = item.get("pos", "noun")
            rec = {
                "id": f"vocab_{len(records) + 1:05d}",
                "arabic": word,
                "level": get_morphological_cefr_level(word, pos),
                "pos": pos,
                "source": "kaikki",
                "english": safe_glosses(item.get("senses", []))
            }
            records.append(rec)
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {len(records)} morphology-leveled vocabulary records to {output_file}.")

def safe_glosses(senses):
    glosses = []
    for s in senses:
        if "glosses" in s:
            glosses.extend(s["glosses"])
    return "; ".join(glosses[:2]) if glosses else ""

if __name__ == "__main__":
    main()