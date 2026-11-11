"""Build the six final files the agents read from converted sources."""

import json
import sys
from collections import Counter
from pathlib import Path

from common import (CEFR_ORDER, stable_id, PROCESSED_DIR, SKILLS_DIR, normalize_for_compare, read_jsonl,
                    write_jsonl)

STAGING_DIR = PROCESSED_DIR.parent / "staging"

RULES = {
    "reading": [
        ("words_kelly.jsonl", "word_meaning", True, False),
        ("sentences_tatoeba.jsonl", "read_sentence", True, False),
        ("sentences_common_voice.jsonl", "read_sentence", True, False),
        ("sentences_barec.jsonl", "read_sentence", False, False),
        ("passages_wikireading.jsonl", "comprehension", False, False),
        ("passages_artydiqa.jsonl", "comprehension", False, False),
        ("passages_arabictext.jsonl", "read_passage", False, False),
    ],
    "writing": [
        ("words_kelly.jsonl", "type_the_word", True, False),
        ("sentences_tatoeba.jsonl", "translate_to_arabic", True, False),
        ("sentences_common_voice.jsonl", "dictation", False, True),
        ("sentences_nahwai.jsonl", "dictation", False, True),
        ("sentences_barec.jsonl", "dictation", False, True),
        ("sentences_padt.jsonl", "free_writing", False, False),
        ("prompts_team.jsonl", "free_writing", False, False),
    ],
    "listening": [
        ("sentences_common_voice.jsonl", "listen_and_understand", False, True),
        ("sentences_nahwai.jsonl", "listen_and_understand", False, True),
        ("sentences_barec.jsonl", "listen_and_understand", False, True),
        ("passages_wikireading.jsonl", "listen_and_answer", False, True),
        ("sentences_fleurs.jsonl", "listen_dialect_exposure", False, True),
    ],
    "speaking": [
        ("sentences_common_voice.jsonl", "repeat_after_audio", False, False),
        ("sentences_nahwai.jsonl", "repeat_after_audio", False, False),
        ("sentences_tatoeba.jsonl", "read_aloud", False, False),
        ("sentences_barec.jsonl", "read_aloud", False, False),
    ],
    "grammar": [
        ("sentences_padt.jsonl", "grammar_example", False, False),
    ],
}


def safe_str(val) -> str:
    """Safely convert any value into a clean string."""
    if val is None:
        return ""
    if isinstance(val, (list, tuple)):
        return " ".join(safe_str(x) for x in val if x is not None)
    return str(val).strip()


def load(name):
    """Load JSONL or JSON files from PROCESSED_DIR or STAGING_DIR."""
    p = PROCESSED_DIR / name
    if p.exists():
        return read_jsonl(p)
    
    staging_p = STAGING_DIR / name
    if staging_p.exists():
        if staging_p.suffix == ".json":
            with open(staging_p, "r", encoding="utf-8") as f:
                return json.load(f)
        return read_jsonl(staging_p)
    return []


def build_skill(skill):
    """Build dataset for reading, writing, listening, speaking, and grammar."""
    out = []
    for fname, task, needs_en, needs_audio in RULES[skill]:
        for rec in load(fname):
            is_prompt = rec.get("type") == "prompt"
            level = rec.get("level") or rec.get("cefr_level")
            if not level:
                continue
            if needs_en and not rec.get("english"):
                continue
            if needs_audio and not rec.get("audio"):
                continue
            
            raw_arabic = rec.get("arabic") or rec.get("word") or rec.get("sentence") or rec.get("text") or rec.get("passage")
            arabic = safe_str(raw_arabic)
            
            if not is_prompt and not arabic:
                continue
            
            new = dict(rec)
            new["level"] = str(level).upper()
            new["arabic"] = arabic
            new["task"] = task
            
            base_id = safe_str(rec.get('id'))
            if not base_id:
                base_id = stable_id("skill", arabic if arabic else f"{skill}_{task}")
            new["id"] = f"{base_id}:{task}"
            out.append(new)
    return out


def build_vocabulary():
    """Merge KELLY + AVP + Kaikki by Arabic word, preserving morphology levels."""
    freq = {}
    f = PROCESSED_DIR / "frequency_index.json"
    if f.exists():
        freq = json.loads(f.read_text(encoding="utf-8"))
        
    merged = {}
    sources = ("words_kelly.jsonl", "words_avp.jsonl", "words_kaikki.jsonl", "kaikki_vocab.json")
    
    for fname in sources:
        for rec in load(fname):
            raw_arabic = rec.get("arabic") or rec.get("word")
            arabic = safe_str(raw_arabic)
            if not arabic:
                continue
            
            key = normalize_for_compare(arabic)
            if not key:
                continue

            cur = merged.setdefault(key, {})
            cur["arabic"] = arabic
            
            level = rec.get("level") or rec.get("cefr_level")
            if level:
                cur["level"] = str(level).upper()
                
            for field in ("english", "word_type", "pos", "senses"):
                if not cur.get(field) and rec.get(field):
                    cur[field] = rec[field]
                    
            source_name = rec.get("source", fname.replace(".jsonl", "").replace(".json", ""))
            cur_sources = cur.get("source", "")
            if source_name not in cur_sources:
                cur["source"] = f"{cur_sources} + {source_name}" if cur_sources else source_name

    out = []
    for key, rec in merged.items():
        if key in freq:
            rec["frequency_rank"] = freq[key]
        rec["id"] = stable_id("vocab", rec["arabic"])
        rec["task"] = "vocabulary_entry"
        
        if not rec.get("level") or rec["level"] not in CEFR_ORDER:
            rec["level"] = "B1"
            
        out.append(rec)

    out.sort(key=lambda r: (CEFR_ORDER.index(r["level"]) if r.get("level") in CEFR_ORDER else 9,
                            r.get("frequency_rank", 10**9)))
    return out


def main() -> int:
    print(f"{'file':<12}{'total':>7}   " + "  ".join(f"{l:>4}" for l in CEFR_ORDER))
    for skill in ("reading", "writing", "listening", "speaking", "vocabulary", "grammar"):
        records = build_vocabulary() if skill == "vocabulary" else build_skill(skill)
        write_jsonl(SKILLS_DIR / f"{skill}.jsonl", records)
        
        with open(SKILLS_DIR / f"{skill}.json", "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
            
        by_level = Counter(r.get("level") for r in records)
        print(f"{skill:<12}{len(records):>7}   " + "  ".join(f"{by_level.get(l, 0):>4}" for l in CEFR_ORDER))
    print(f"\nWritten to {SKILLS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())