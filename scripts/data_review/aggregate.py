"""Aggregate voice-check results per speaker, decide which speakers pass, and pick review samples."""
import json, pathlib, statistics, sys, collections

sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(pathlib.Path(__file__).resolve().parents[2])  # repository root
sys.path.insert(0, ROOT)
from app.data.importers.fleurs_importer import encode_mp3

SP = pathlib.Path(sys.argv[1])
MSA_MIN, CLARITY_MIN = 0.80, 0.75          # speaker-level thresholds (medians over their clips)
results = []
for name in ("vc_results_a.json", "vc_results_b.json", "vc_results1.json"):
    p = SP / name
    if p.exists():
        rows = json.loads(p.read_text(encoding="utf-8"))
        if name == "vc_results1.json":     # calibration set: keep only the FLEURS control clips
            rows = [dict(r, speaker=r["file"]) for r in rows if r["source"] == "fleurs"]
        results += rows

speakers = collections.defaultdict(list)
for r in results:
    speakers[(r["source"], r.get("speaker", ""))].append(r)

summary = collections.defaultdict(lambda: {"speakers": 0, "passed": 0, "clips": 0, "msa": [], "clarity": [], "accents": collections.Counter()})
verdicts = {}
for (src, spk), rows in speakers.items():
    long_rows = [r for r in rows if r["seconds"] >= 3.0] or rows
    p_msa = statistics.median(r["p_msa"] for r in long_rows)
    clarity = statistics.median(r["clarity"] for r in long_rows)
    ok = p_msa >= MSA_MIN and clarity >= CLARITY_MIN
    verdicts[(src, spk)] = {"p_msa": round(p_msa, 3), "clarity": round(clarity, 3), "passed": ok, "n": len(rows),
                            "top": collections.Counter(r["accent_top"] for r in long_rows).most_common(1)[0][0]}
    s = summary[src]
    s["speakers"] += 1; s["passed"] += ok; s["clips"] += len(rows)
    s["msa"].append(p_msa); s["clarity"].append(clarity)
    for r in long_rows:
        s["accents"][r["accent_top"]] += 1

out = {}
for src, s in summary.items():
    out[src] = {"speakers": s["speakers"], "passed": s["passed"], "clips": s["clips"],
                "median_msa": round(statistics.median(s["msa"]), 3), "median_clarity": round(statistics.median(s["clarity"]), 3),
                "accents": dict(s["accents"].most_common())}
    print(src, json.dumps(out[src], ensure_ascii=False))

# Review samples: clips from passing speakers, up to 2 per level per source (Kalila: 3 tracks).
SAMPLES = SP / "review_samples"; SAMPLES.mkdir(exist_ok=True)
picked = collections.defaultdict(list)
for r in sorted(results, key=lambda r: (-r["p_msa"], -r["clarity"])):
    v = verdicts[(r["source"], r.get("speaker", ""))]
    if r["source"] == "fleurs":
        continue
    if not v["passed"] or r["seconds"] < 2.5:
        continue
    lv = r.get("level", "")
    same = [x for x in picked[r["source"]] if x["level"] == lv]
    limit = 3 if r["source"] == "kalila" else 2
    single = r["source"] in ("asc", "iraqi_msa")
    if len(same) >= limit or (not single and any(x["speaker"] == r.get("speaker") for x in same)):
        continue
    src_file = next(SP.glob(f"clips/{r['file']}"), None)
    if src_file is None:
        continue
    mp3 = SAMPLES / (pathlib.Path(r["file"]).stem + ".mp3")
    encode_mp3(src_file, mp3, bitrate=40_000)
    picked[r["source"]].append({"level": lv, "text": r.get("text") or "", "file": mp3.name, "speaker": r.get("speaker"),
                                "p_msa": r["p_msa"], "clarity": r["clarity"], "seconds": r["seconds"]})
# Rejected examples, so the reviewer can hear why a voice was excluded.
rejected = []
for r in sorted(results, key=lambda r: r["p_msa"]):
    v = verdicts[(r["source"], r.get("speaker", ""))]
    if r["source"] in ("cv18", "nahwai", "kalila") and not v["passed"] and r["seconds"] >= 3 and len(rejected) < 3 \
            and all(x["source"] != r["source"] for x in rejected):
        src_file = next(SP.glob(f"clips/{r['file']}"), None)
        if src_file is None:
            continue
        mp3 = SAMPLES / ("rej_" + pathlib.Path(r["file"]).stem + ".mp3")
        encode_mp3(src_file, mp3, bitrate=40_000)
        rejected.append({"source": r["source"], "file": mp3.name, "text": r.get("text") or "", "accent": r["accent_top"],
                         "p_msa": r["p_msa"], "clarity": r["clarity"]})
fleurs = [dict(r, verdict=verdicts[(r["source"], r["speaker"])]) for r in results if r["source"] == "fleurs"]
(SP / "aggregate.json").write_text(json.dumps({"sources": out, "samples": picked, "rejected": rejected,
                                               "fleurs": fleurs, "thresholds": [MSA_MIN, CLARITY_MIN],
                                               "speakers": {f"{k[0]}|{k[1]}": v for k, v in verdicts.items()}},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(v) for k, v in picked.items()}, "rejected", len(rejected))
