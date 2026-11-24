"""Objective voice check for candidate clips.

accent  : badrex/mms-300m-arabic-dialect-identifier -> P(MSA) and top label (MSA/Egyptian/Gulf/Levantine/Maghrebi)
clarity : faster-whisper small -> mean word probability and WER against the dataset transcript
Usage: voice_check.py out.json clip1.mp3=transcript ... (or a JSON list of {"file","text","source"})
"""
import json, sys, pathlib
import av, numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(pathlib.Path(__file__).resolve().parents[2])  # repository root
sys.path.insert(0, ROOT)
from transformers import pipeline
from faster_whisper import WhisperModel
from app.speech.metrics import word_error_rate

items = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
out_path = pathlib.Path(sys.argv[1])


def load_16k(path: str) -> np.ndarray:
    with av.open(path) as c:
        res = av.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks = [f.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f in res.resample(fr)]
        chunks += [f.to_ndarray().reshape(-1) for f in res.resample(None)]
    return np.concatenate(chunks).astype(np.float32)


adi = pipeline("audio-classification", model="badrex/mms-300m-arabic-dialect-identifier", device=-1)
asr = WhisperModel("small", device="cpu", compute_type="int8")
results = []
for it in items:
    wav = load_16k(it["file"])
    scores = {d["label"]: round(d["score"], 3) for d in adi({"raw": wav, "sampling_rate": 16000}, top_k=5)}
    segs, _ = asr.transcribe(wav, language="ar", word_timestamps=True, beam_size=1, vad_filter=False)
    words = [w for s in segs for w in (s.words or [])]
    heard = " ".join(w.word.strip() for w in words)
    clarity = round(float(np.mean([w.probability for w in words])), 3) if words else 0.0
    wer = round(word_error_rate(it["text"], heard), 3) if it.get("text") else None
    top = max(scores, key=scores.get)
    row = {**{k: v for k, v in it.items() if k != "file"}, "file": pathlib.Path(it["file"]).name,
           "seconds": round(len(wav) / 16000, 2), "accent_top": top, "p_msa": scores.get("MSA", 0.0),
           "accent_scores": scores, "clarity": clarity, "wer": wer, "heard": heard}
    results.append(row)
    print(f"{row['source']:10} {row['file'][:28]:28} {top:9} MSA={row['p_msa']:.2f} clarity={clarity:.2f} wer={wer}", flush=True)
out_path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
