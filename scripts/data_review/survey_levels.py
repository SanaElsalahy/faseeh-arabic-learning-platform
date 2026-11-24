"""Survey MSA speech candidates from their parquet files: read only the text (and metadata)
columns over HTTP, estimate CEFR bands with Faseeh's estimator, then pull audio for a few rows
per level and save them as small MP3 samples for review."""
import io, json, sys, random, collections, pathlib, re
import fsspec, pyarrow.parquet as pq, httpx, wave, numpy as np
from camel_tools.utils.charmap import CharMapper
BW = CharMapper.builtin_mapper("bw2ar")

sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(pathlib.Path(__file__).resolve().parents[2])  # repository root
sys.path.insert(0, ROOT)
from app.config import CONTENT_ROOT
from app.content.leveling import LevelEstimator, load_lexicon, LEXICON_FILENAME, arabic_tokens, CEFR_LEVELS
from app.data.importers.fleurs_importer import encode_mp3

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
est = LevelEstimator(load_lexicon(CONTENT_ROOT / "processed" / LEXICON_FILENAME))
DIALECT = re.compile(r"(^|\s)(مش|عايز|ازاي|ليش|شو|وين|هيك|كده|دلوقتي|بدي|إيش|ايش)(\s|$)")

def shards(dataset):
    j = httpx.get("https://datasets-server.huggingface.co/parquet", params={"dataset": dataset}, timeout=60).json()
    return j["parquet_files"]

SETS = {
    "clartts": dict(dataset="MBZUAI/ClArTTS", text="text", meta=[], splits=("train", "test")),
    "asc": dict(dataset="tunis-ai/arabic_speech_corpus", text="text", meta=[], splits=("train", "test")),
    "cv18": dict(dataset="MohamedRashad/common-voice-18-arabic", text="sentence",
                 meta=["accent", "variant", "client_id", "up_votes", "down_votes", "gender"], splits=("train",)),
}
fs = fsspec.filesystem("http", block_size=2 * 1024 * 1024)
summary = {}
for name, spec in SETS.items():
    files = [f for f in shards(spec["dataset"]) if f["split"] in spec["splits"]]
    rows = []
    for f in files:
        with fs.open(f["url"]) as fh:
            pf = pq.ParquetFile(fh)
            cols = [spec["text"], *[m for m in spec["meta"] if m in pf.schema_arrow.names]]
            t = pf.read(columns=cols).to_pylist()
            for i, r in enumerate(t):
                r["_url"], r["_index"] = f["url"], i
            rows += t
        print(name, f["split"], len(rows), flush=True)
    seen, by_level, levels, dialect = set(), collections.defaultdict(list), collections.Counter(), 0
    accents, speakers = collections.Counter(), set()
    for r in rows:
        text = (r.get(spec["text"]) or "").strip()
        if name == "asc":
            text = BW.map_string(text.replace(" sil ", " ").replace("sil", "")).strip()
            r[spec["text"]] = text
        if len(arabic_tokens(text)) < 2 or text in seen:
            continue
        seen.add(text)
        if DIALECT.search(text):
            dialect += 1
        e = est.estimate_sentence(text)
        levels[e.level] += 1
        by_level[e.level].append(r)
        if name == "cv18":
            accents[(r.get("accent") or "(not given)").strip()[:50]] += 1
            speakers.add(r.get("client_id"))
    summary[name] = {"dataset": spec["dataset"], "rows": len(rows), "unique_sentences": len(seen),
                     "levels": {l: levels.get(l, 0) for l in CEFR_LEVELS}, "dialect_marker_sentences": dialect,
                     "speakers": len(speakers) or None, "accents_top": accents.most_common(20) or None}
    print(json.dumps({k: v for k, v in summary[name].items()}, ensure_ascii=False)[:1500], flush=True)

    # Samples: 2 per level, audio read from the row's row group only.
    random.seed(name)
    samples = []
    for level in CEFR_LEVELS:
        pool = by_level.get(level, [])
        for r in random.sample(pool, min(2, len(pool))):
            with fs.open(r["_url"]) as fh:
                pf = pq.ParquetFile(fh)
                idx, group = r["_index"], 0
                while idx >= pf.metadata.row_group(group).num_rows:
                    idx -= pf.metadata.row_group(group).num_rows; group += 1
                audio = pf.read_row_group(group, columns=["audio"]).column("audio")[idx].as_py()
            src = OUT / f"_tmp_{name}.wav"
            if isinstance(audio, dict) and audio.get("bytes"):
                src.write_bytes(audio["bytes"])
            elif isinstance(audio, list):  # raw float samples (ClArTTS, 40.1 kHz)
                pcm = (np.clip(np.asarray(audio), -1, 1) * 32767).astype("<i2")
                with wave.open(str(src), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(40100); w.writeframes(pcm.tobytes())
            else:
                continue
            mp3 = OUT / f"{name}_{level}_{len(samples)}.mp3"
            try:
                seconds = encode_mp3(src, mp3, bitrate=40_000)
            except Exception as exc:
                print("encode failed", exc); continue
            samples.append({"level": level, "text": r[spec["text"]], "file": mp3.name, "seconds": seconds,
                            "accent": r.get("accent"), "votes": [r.get("up_votes"), r.get("down_votes")]})
    (OUT / f"_tmp_{name}.wav").unlink(missing_ok=True)
    summary[name]["samples"] = samples
    print(name, "samples", len(samples), flush=True)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
