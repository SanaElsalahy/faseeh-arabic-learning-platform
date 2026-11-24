"""Screen MSA speech sources for Faseeh: neutral topics, A1-C2 levels, clear and neutral voices.

For each source:
  1. read transcripts (+ speaker ids), drop religious / political sentences (keyword screen)
  2. estimate CEFR band with Faseeh's estimator
  3. pick evaluation clips per speaker (>= 3 s where possible) and save them as WAV
Writes screen_pool.json (counts + examples) and vc_items2.json (clips for voice_check.py).
"""
import collections, io, json, pathlib, random, re, sys, wave, zipfile
import fsspec, httpx, numpy as np, pyarrow.parquet as pq

sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(pathlib.Path(__file__).resolve().parents[2])  # repository root
sys.path.insert(0, ROOT)
from camel_tools.utils.charmap import CharMapper
from app.config import CONTENT_ROOT
from app.content.leveling import LevelEstimator, load_lexicon, LEXICON_FILENAME, CEFR_LEVELS, arabic_tokens
from app.services.arabic_text import comparison_text

OUT = pathlib.Path(sys.argv[1]); CLIPS = OUT / "clips"; CLIPS.mkdir(parents=True, exist_ok=True)
fs = fsspec.filesystem("http", block_size=4 * 1024 * 1024)
est = LevelEstimator(load_lexicon(CONTENT_ROOT / "processed" / LEXICON_FILENAME))
BW = CharMapper.builtin_mapper("bw2ar")
fs = fsspec.filesystem("http", block_size=4 * 1024 * 1024)
random.seed(7)

RELIGION = """الله لله بالله والله تالله اللهم القران قران سوره ايه ايات النبي نبي الانبياء رسول الرسول صلي صلاه الصلاه
يصلي الاسلام اسلام الاسلاميه اسلامي مسلم المسلمين مسلمون المسجد مسجد مساجد الكنيسه كنيسه المسيح المسيحي مسيحي
الدين دين ديني الدينيه ايمان الايمان مومن المومنين الجنه الاخره تعالي سبحان الرب ربه ربك ربي ربنا عباده العباده
القراان قراان قرءان القرءان الحج رمضان الصيام الصوم ملائكه الملائكه الشيطان شيطان الفقه الشريعه شرعي حلال حرام الحرام الاله اليهود يهود يهودي
البابا الفاتيكان القس الشيخ الامام الصحابه الخليفه الوحي التوبه الذنوب الدعاء دعاء الزكاه الكعبه مكه المكرمه""".split()
POLITICS = """الرئيس رئيس الحكومه حكومه الحكومي البرلمان برلمان النواب مجلس الانتخابات انتخابات الانتخابيه انتخاب حزب الحزب
الاحزاب وزير الوزير وزراء الوزراء سياسي السياسي السياسيه السياسه سياسه المعارضه معارضه احتجاج احتجاجات مظاهرات تظاهرات
الجيش جيش عسكري العسكريه القوات قوات الحرب حرب حروب هجوم هجمات قتلي قتل مقتل ارهاب الارهاب ارهابي اغتيال انقلاب
الامم المتحده دبلوماسي سفير السفاره عقوبات الاحتلال احتلال مسلح مسلحين المسلحين صاروخ صواريخ قصف اشتباكات الثوره ثوره
النظام الانفصاليين المتمردين الشرطه الامن الامنيه السجن معتقل اسري اسرائيل الاسرائيلي الفلسطيني فلسطين غزه سوريا العراق
ليبيا اليمن ايران الكونغرس البيت الابيض ترامب اوباما بوتين الناتو المفاوضات الاستبداد السلطان الملك الامير""".split()
RELIGION_SET, POLITICS_SET = set(RELIGION), set(POLITICS)
PREFIXES = ("وال", "فال", "بال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def norm_tokens(text: str) -> list[str]:
    t = comparison_text(text)
    t = re.sub(r"[إأآا]", "ا", t).replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    return re.findall(r"[\u0621-\u064A]+", t)


def _ngrams(tokens, n=3):
    return {" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


RELIGIOUS_NGRAMS: set = set()
_quran = OUT / "ref" / "quran.txt"
if not _quran.exists():  # Tanzil simple-clean text, used only to recognise Qur'an verses
    _quran.parent.mkdir(parents=True, exist_ok=True)
    _quran.write_bytes(httpx.get("https://tanzil.net/pub/download/index.php", params={
        "quranType": "simple-clean", "outType": "txt-2", "agree": "true"}, timeout=120, follow_redirects=True).content)
for line in (OUT / "ref" / "quran.txt").read_text(encoding="utf-8").splitlines():
    if line.count("|") >= 2:
        RELIGIOUS_NGRAMS |= _ngrams(norm_tokens(line.split("|", 2)[2]))
_clartts_cache = OUT / "ref" / "clartts_text.txt"
if not _clartts_cache.exists():
    texts = []
    for url in [f["url"] for f in httpx.get("https://datasets-server.huggingface.co/parquet", params={"dataset": "MBZUAI/ClArTTS"}, timeout=60).json()["parquet_files"]]:
        with fs.open(url) as fh:
            texts += pq.ParquetFile(fh).read(columns=["text"]).column("text").to_pylist()
    _clartts_cache.write_text(chr(10).join(texts), encoding="utf-8")
for line in _clartts_cache.read_text(encoding="utf-8").splitlines():
    RELIGIOUS_NGRAMS |= _ngrams(norm_tokens(line))
print("religious reference n-grams:", len(RELIGIOUS_NGRAMS), flush=True)


def topic(text: str) -> str | None:
    toks = norm_tokens(text)
    if len(toks) >= 3 and _ngrams(toks) & RELIGIOUS_NGRAMS:
        return "religion"
    if len(toks) < 3 and " ".join(toks) in {g for g in ()}:
        return "religion"
    for tok in toks:
        forms = {tok} | {tok[len(p):] for p in PREFIXES if tok.startswith(p) and len(tok) - len(p) >= 2}
        forms |= {"ال" + f for f in list(forms)}
        if forms & RELIGION_SET:
            return "religion"
        if forms & POLITICS_SET:
            return "politics"
    return None


def wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


pool_report, vc_items = {}, []


def record(source, rows, *, speaker_key=None, eval_per_speaker=6, max_speakers=30, audio_fn=None, min_words=5):
    """rows: dicts with 'text' (+ speaker). Returns kept rows by level and queues eval clips."""
    removed = collections.Counter(); by_level = collections.defaultdict(list); seen = set()
    for r in rows:
        text = (r["text"] or "").strip()
        if len(arabic_tokens(text)) < 2 or text in seen:
            continue
        seen.add(text)
        why = topic(text)
        if why:
            removed[why] += 1
            if len(r.setdefault("_ex", [])) < 0: pass
            continue
        r["level"] = est.estimate_sentence(text).level
        by_level[r["level"]].append(r)
    kept = [r for lv in CEFR_LEVELS for r in by_level[lv]]
    speakers = collections.Counter(r.get(speaker_key) for r in kept) if speaker_key else collections.Counter({None: len(kept)})
    pool_report[source] = {"unique": len(seen), "removed": dict(removed), "kept": len(kept),
                           "levels": {lv: len(by_level[lv]) for lv in CEFR_LEVELS},
                           "speakers": len(speakers), "examples_removed": []}
    # evaluation clips: longest sentences per speaker (longer clips = more reliable accent scores).
    # Choose first, then fetch audio in storage order so each parquet row group is read once.
    chosen = []
    for spk, _ in speakers.most_common(max_speakers):
        mine = [r for r in kept if (r.get(speaker_key) if speaker_key else None) == spk
                and len(arabic_tokens(r["text"])) >= min_words]
        mine = sorted(mine, key=lambda r: -len(arabic_tokens(r["text"])))[:40]
        random.shuffle(mine)
        chosen += [(spk, r) for r in mine[:eval_per_speaker]]
    chosen.sort(key=lambda x: (x[1].get("url", ""), x[1].get("i", 0)))
    for spk, r in chosen:
        data = audio_fn(r)
        if not data:
            continue
        path = CLIPS / f"{source}_{len(vc_items)}.wav"
        path.write_bytes(data)
        vc_items.append({"source": source, "speaker": str(spk), "file": str(path), "text": r["text"], "level": r["level"]})
    (OUT / "screen_pool.json").write_text(json.dumps(pool_report, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "vc_items2.json").write_text(json.dumps(vc_items, ensure_ascii=False), encoding="utf-8")
    print(source, json.dumps(pool_report[source], ensure_ascii=False), flush=True)
    return by_level


def hf_parquet(dataset, split=None):
    files = httpx.get("https://datasets-server.huggingface.co/parquet", params={"dataset": dataset}, timeout=60).json()["parquet_files"]
    return [f["url"] for f in files if split is None or f["split"] == split]


_rg_cache = {}


def parquet_audio(url, index):
    with fs.open(url) as fh:
        pf = pq.ParquetFile(fh); g = 0
        while index >= pf.metadata.row_group(g).num_rows:
            index -= pf.metadata.row_group(g).num_rows; g += 1
        if (url, g) not in _rg_cache:
            _rg_cache.clear()  # keep one row group in memory
            _rg_cache[(url, g)] = pf.read_row_group(g, columns=["audio"]).column("audio")
        return _rg_cache[(url, g)][index].as_py()


# 1. Arabic Speech Corpus (one studio speaker; drop nonsense drills)
rows = []
for url in hf_parquet("tunis-ai/arabic_speech_corpus"):
    with fs.open(url) as fh:
        for i, r in enumerate(pq.ParquetFile(fh).read(columns=["orthographic"]).to_pylist()):
            parts = [p for p in r["orthographic"].split(" - ") if p.strip()]
            text = re.sub(r"\s+", " ", BW.map_string(r["orthographic"].replace("^", "v"))).replace(" - ", "، ").strip()
            if (len(parts) >= 3 and max(len(p.split()) for p in parts) <= 2) or est.estimate_sentence(text).known_ratio < 0.4:
                continue
            rows.append({"text": text, "url": url, "i": i})
asc_levels = record("asc", rows, audio_fn=lambda r: (parquet_audio(r["url"], r["i"]) or {}).get("bytes"), eval_per_speaker=10)

# 2. Iraqi TTS corpus, MSA part (one speaker)
IQ = "https://drive.usercontent.google.com/download?id=1iQ-ueye2pLFavy-2HWDEOhscD_wn_7ie&export=download&confirm=t"
iqf = fs.open(IQ, size=2217513883); iqz = zipfile.ZipFile(iqf)
rows = []
for line in iqz.read("ar_hayder/metadata.txt").decode("utf-8").splitlines():
    parts = line.split("|")
    if len(parts) >= 2:
        rows.append({"text": parts[1], "wav": parts[0]})
record("iraqi_msa", rows, audio_fn=lambda r: iqz.read(f"ar_hayder/{r['wav']}") if f"ar_hayder/{r['wav']}" in iqz.namelist()
       else next((iqz.read(n) for n in iqz.namelist() if n.endswith("/" + r["wav"]) and n.startswith("ar_hayder")), None),
       eval_per_speaker=10)

# 3. Common Voice 18 (many speakers: score each speaker)
rows = []
for url in hf_parquet("MohamedRashad/common-voice-18-arabic", "train") + hf_parquet("MohamedRashad/common-voice-18-arabic", "validation"):
    with fs.open(url) as fh:
        t = pq.ParquetFile(fh).read(columns=["sentence", "client_id", "up_votes", "down_votes"]).to_pylist()
    for i, r in enumerate(t):
        if (r["down_votes"] or 0) == 0 and (r["up_votes"] or 0) >= 2:
            rows.append({"text": r["sentence"], "speaker": r["client_id"][:10], "url": url, "i": i})
record("cv18", rows, speaker_key="speaker", eval_per_speaker=5, max_speakers=40,
       audio_fn=lambda r: (parquet_audio(r["url"], r["i"]) or {}).get("bytes"), min_words=4)

# 4. Nahw.ai (local HF cache; several speakers)
from datasets import load_dataset, Audio
ds = load_dataset("NahwAI/arabic-tashkeel-speech")["train"].cast_column("audio", Audio(decode=False))
rows = [{"text": s, "speaker": str(sp), "i": i} for i, (s, sp) in enumerate(zip(ds["sentence"], ds["speaker_id"]))]
record("nahwai", rows, speaker_key="speaker", eval_per_speaker=5, max_speakers=20,
       audio_fn=lambda r: (ds[r["i"]]["audio"] or {}).get("bytes"), min_words=3)

# 5. Kalila wa Dimna (LibriVox, public domain): volunteer readers per chapter -> 3 windows of 9 s per track
meta = httpx.get("https://archive.org/metadata/kalilawadimna_2608_librivox", timeout=60).json()
tracks = sorted(f["name"] for f in meta["files"] if f["name"].endswith("_64kb.mp3"))
import av
for n, name in enumerate(tracks):
    url = f"https://archive.org/download/kalilawadimna_2608_librivox/{name}"
    head = httpx.get(url, headers={"Range": "bytes=0-2400000"}, timeout=120, follow_redirects=True).content
    try:
        with av.open(io.BytesIO(head)) as c:
            res = av.AudioResampler(format="flt", layout="mono", rate=16000)
            pcm = np.concatenate([f.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f in res.resample(fr)])
    except Exception as exc:
        print("kalila decode", name, exc); continue
    for k, start in enumerate((40, 120, 200)):
        seg = pcm[start * 16000:(start + 9) * 16000]
        if len(seg) < 8 * 16000:
            continue
        path = CLIPS / f"kalila_{n}_{k}.wav"; path.write_bytes(wav_bytes(seg, 16000))
        vc_items.append({"source": "kalila", "speaker": name.split("_")[1] if "_" in name else name, "file": str(path), "text": "", "level": "C1"})
pool_report["kalila"] = {"tracks": len(tracks), "note": "transcripts need alignment with the public-domain text"}
print("kalila tracks", len(tracks), flush=True)

(OUT / "screen_pool.json").write_text(json.dumps(pool_report, ensure_ascii=False, indent=1), encoding="utf-8")
(OUT / "vc_items2.json").write_text(json.dumps(vc_items, ensure_ascii=False), encoding="utf-8")
print("eval clips", len(vc_items), collections.Counter(i["source"] for i in vc_items))
