"""Human MSA recordings for listening (and dictation), approved in the November 2026 data review.

Sources (see ``docs/data/audio-source-review.md``):

* ``asc``          Arabic Speech Corpus, one professional studio voice (CC BY 4.0)
* ``iraqi_msa``    Iraqi TTS Corpus, MSA folder only, one studio voice (CC BY 4.0); its consecutive
                   sentences also become C2 listening passages
* ``common_voice`` Mozilla Common Voice 18, only volunteers who passed the voice check (CC0)

Every sentence passes the same gates: Arabic script and no dialect markers, no religious or
political topic (:mod:`app.content.topic_filter`), real MSA spelling (:mod:`.spelling`, with the
Arabic Speech Corpus's phonetic spellings repaired), approved speaker
(``manifests/speaker_screening.json``), and a clip of 1.2–20 s. Levels come from Faseeh's
estimator; C2 uses multi-sentence passages.

Raw data is read over HTTP once (``python -m app.data.importers.cli import --online``) and the
transcripts and selected clips are cached in ``data/raw_cache/<source>/`` (not committed), so later
offline runs reproduce the same selection.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional

from app.config import CONTENT_ROOT, PROJECT_ROOT
from app.content.leveling import CEFR_LEVELS, arabic_tokens
from app.content.models import ContentRecord, LevelBasis
from app.content.topic_filter import sensitive_topic, tokens as topic_tokens
from app.data.importers import audio_utils, clip_check
from app.data.importers.base import BaseImporter, RawSourceUnavailable, stable_id, stable_shuffle
from app.data.importers.spelling import check as check_spelling

RAW_CACHE = PROJECT_ROOT / "data" / "raw_cache"
SCREENING = CONTENT_ROOT / "manifests" / "speaker_screening.json"
MIN_SECONDS, MAX_SECONDS = 1.2, 20.0
DICTATION_MAX_WORDS = 12
MIN_KNOWN_WORDS = 0.5   # share of words found in the corpus lexicon (drills have almost none)


def approved_speakers(source: str) -> Optional[set[str]]:
    """Speakers that passed the voice check (``None`` = no screening entry for this source)."""
    if not SCREENING.is_file():
        return None
    entry = json.loads(SCREENING.read_text(encoding="utf-8"))["sources"].get(source)
    return set(entry["allowed"]) if entry else None


class SpeechCorpusImporter(BaseImporter):
    """Template: subclasses provide transcripts and audio; this class screens, levels and builds records."""

    speaker_note = ""
    listening_quota: dict[str, int] = {}
    dictation_quota = 4
    phonetic_transcripts = False
    max_unknown_listening = 1
    screening_key = ""
    long_c2_seconds: Optional[float] = None   # C1 clips at least this long are offered as C2
    long_c2_quota = 0

    # -------------------------------------------------------------- subclass hooks

    def fetch_rows(self) -> list[dict[str, Any]]:
        """Online: transcripts with a unique ``key`` (+ ``speaker``) and whatever locates the audio."""
        raise NotImplementedError

    def fetch_audio(self, rows: list[dict[str, Any]]) -> dict[str, bytes]:
        """Online: audio bytes for the given rows, keyed by row ``key``."""
        raise NotImplementedError

    # -------------------------------------------------------------- caching

    @property
    def cache_dir(self) -> Path:
        return RAW_CACHE / self.source

    def rows(self) -> list[dict[str, Any]]:
        path = self.cache_dir / "rows.jsonl"
        if path.is_file():
            with path.open(encoding="utf-8") as handle:
                return [json.loads(line) for line in handle if line.strip()]
        if self.ctx.hf_offline:
            raise RawSourceUnavailable(f"{path} not found (run the import once with --online)")
        rows = self.fetch_rows()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        return rows

    def audio(self, rows: list[dict[str, Any]]) -> dict[str, bytes]:
        folder = self.cache_dir / "audio"
        found: dict[str, bytes] = {}
        missing = []
        for row in rows:
            path = folder / f"{row['key']}.bin"
            if path.is_file():
                found[row["key"]] = path.read_bytes()
            else:
                missing.append(row)
        if missing and not self.ctx.hf_offline:
            folder.mkdir(parents=True, exist_ok=True)
            for key, data in self.fetch_audio(missing).items():
                (folder / f"{key}.bin").write_bytes(data)
                found[key] = data
        return found

    # -------------------------------------------------------------- screening

    def screen(self, rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        allowed = approved_speakers(self.screening_key or self.source)
        by_level: dict[str, list[dict[str, Any]]] = defaultdict(list)
        seen: set[str] = set()
        for row in rows:
            self.report.read += 1
            if allowed is not None and "all" not in allowed and row.get("speaker") not in allowed:
                self.report.skipped["speaker_not_approved"] += 1
                continue
            text = self.clean(row["text"])
            if len(arabic_tokens(text)) < 2 or text in seen:
                self.report.skipped["too_short_or_duplicate"] += 1
                continue
            seen.add(text)
            topic = sensitive_topic(text)
            if topic:
                self.report.skipped[f"topic_{topic}"] += 1
                continue
            fixed, repairs, unknown = check_spelling(text, phonetic=self.phonetic_transcripts)
            if unknown > self.max_unknown_listening:
                self.report.skipped["spelling_not_verified"] += 1
                continue
            rid = stable_id(self.source, fixed)
            if not self.screen_arabic(fixed, rid, min_ratio=0.9):
                continue
            estimate = self.ctx.estimator.estimate_sentence(fixed)
            if estimate.known_ratio < MIN_KNOWN_WORDS:
                self.report.skipped["not_real_words"] += 1  # pronunciation drills of the TTS corpora
                continue
            note = estimate.note + (f"; {repairs} pronunciation spelling(s) repaired" if repairs else "")
            by_level[estimate.level].append({**row, "sentence": fixed, "rid": rid, "unknown": unknown,
                                             "words": len(arabic_tokens(fixed)), "note": note})
        return by_level

    # -------------------------------------------------------------- template

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        rows = self.rows()
        self.report.raw_location = f"cached transcripts: data/raw_cache/{self.source}/rows.jsonl"
        by_level = self.screen(rows)
        for level in CEFR_LEVELS:
            pool = stable_shuffle(by_level.get(level, []), f"{self.source}:{level}")
            quota = self.listening_quota.get(level, 0)
            if not quota or not pool:
                continue
            shortlist = pool[: quota * 3]
            clips = self.audio(shortlist)
            chosen = []
            for item in shortlist:
                if len(chosen) >= quota:
                    break
                data = clips.get(item["key"])
                if not data:
                    self.report.skipped["audio_not_available"] += 1
                    continue
                target = self.ctx.audio_root / self.source / f"{item['rid']}.mp3"
                try:
                    seconds = audio_utils.encode_mp3(data, target)
                except Exception as exc:
                    self.reject(item["rid"], "audio_unusable", f"{type(exc).__name__}: {exc}")
                    continue
                if seconds is None or not MIN_SECONDS <= seconds <= MAX_SECONDS:
                    target.unlink(missing_ok=True)
                    self.reject(item["rid"], "audio_unusable", f"duration {seconds}")
                    continue
                review = clip_check.check(f"listening:{item['rid']}", target, item["sentence"])
                if review is not None and not review["ok"]:
                    target.unlink(missing_ok=True)
                    self.reject(item["rid"], "audio_transcript_mismatch",
                                f"wer {review['wer']}, length ratio {review['length_ratio']}: heard «{review['heard'][:120]}»")
                    continue
                chosen.append({**item, "seconds": seconds, "audio": f"{self.source}/{item['rid']}.mp3"})
            others = [i["sentence"] for i in pool]
            if self.long_c2_seconds and level == "C1":
                # A long sentence at natural speed is harder to follow than to read: offer it as C2.
                long_items = [i for i in chosen if i["seconds"] >= self.long_c2_seconds][: self.long_c2_quota]
                for item in long_items:
                    item["level_override"] = "C2"
                    item["note"] += f"; offered as C2: a {item['seconds']:.0f}-second sentence at natural speed"
            dictations = 0
            for item in sorted(chosen, key=lambda i: i["words"]):
                distractors = stable_shuffle([s for s in others if s != item["sentence"]], item["rid"])[:2]
                item_level = item.get("level_override", level)
                if len(distractors) == 2:
                    yield self.accept(self.listening(item, item_level, distractors))
                if item_level != level:
                    continue
                if dictations < self.dictation_quota and item["unknown"] == 0 and item["words"] <= DICTATION_MAX_WORDS:
                    record = self.accept(self.dictation(item, level), dedupe_key=item["sentence"])
                    dictations += record is not None
                    yield record

    # -------------------------------------------------------------- records

    def common(self, item: dict[str, Any], level: str) -> dict[str, Any]:
        return {**self.base_fields(), "level": level, "level_basis": LevelBasis.estimated.value,
                "level_note": item["note"], "source_id": str(item.get("source_id") or item["key"])}

    def listening(self, item: dict[str, Any], level: str, distractors: list[str]) -> dict[str, Any]:
        return {**self.common(item, level), "id": f"listening:{item['rid']}", "skill": "listening",
                "task": "listen_and_choose", "content": item["sentence"], "audio": item["audio"],
                "duration_seconds": item["seconds"], "speaker": item.get("speaker") if item.get("speaker") != "all" else None,
                "speaker_note": self.speaker_note, "audio_kind": "human_recording",
                "questions": [{"question": "Which sentence did you hear?", "answer": item["sentence"],
                               "choices": sorted([item["sentence"], *distractors])}]}

    def dictation(self, item: dict[str, Any], level: str) -> dict[str, Any]:
        return {**self.common(item, level), "id": f"writing:{item['rid']}", "skill": "writing",
                "task": "dictation", "prompt": "Listen to the recording and write exactly what you hear.",
                "objective": "Spell a spoken MSA sentence correctly.",
                "reference_answers": [item["sentence"]], "audio": item["audio"],
                "rubric": ["Every word is written", "Spelling"]}


LINKING_STARTS = ("كما", "وكما", "اضافه", "مما", "حيث", "الذي", "التي", "الذين", "ثم", "بل", "وذلك", "ومنها", "ومن")


def continues(previous: str, sentence: str) -> bool:
    """True when ``sentence`` reads as the continuation of ``previous`` (same article)."""
    toks = topic_tokens(sentence)
    if not toks:
        return False
    if toks[0] in LINKING_STARTS:
        return True
    content = lambda ws: {w[2:] if w.startswith("ال") else w for w in ws if len(w) >= 5}
    return bool(content(topic_tokens(previous)) & content(toks))


# ------------------------------------------------------------------ parquet helpers (online only)

def _hf_parquet(dataset: str, splits: tuple[str, ...]) -> list[str]:
    import httpx
    files = httpx.get("https://datasets-server.huggingface.co/parquet", params={"dataset": dataset},
                      timeout=60).json()["parquet_files"]
    return [f["url"] for f in files if f["split"] in splits]


def _parquet_audio(rows: list[dict[str, Any]]) -> dict[str, bytes]:
    """Audio bytes for rows that carry ``url`` and ``index``; each row group is read once."""
    import fsspec
    import pyarrow.parquet as pq
    fs = fsspec.filesystem("http", block_size=4 * 1024 * 1024)
    out: dict[str, bytes] = {}
    for url in sorted({r["url"] for r in rows}):
        wanted = sorted((r["index"], r["key"]) for r in rows if r["url"] == url)
        with fs.open(url) as handle:
            pf = pq.ParquetFile(handle)
            starts, total = [], 0
            for g in range(pf.metadata.num_row_groups):
                starts.append(total)
                total += pf.metadata.row_group(g).num_rows
            groups: dict[int, list[tuple[int, str]]] = defaultdict(list)
            for index, key in wanted:
                g = max(i for i, s in enumerate(starts) if s <= index)
                groups[g].append((index - starts[g], key))
            for g, items in groups.items():
                column = pf.read_row_group(g, columns=["audio"]).column("audio")
                for offset, key in items:
                    value = column[offset].as_py() or {}
                    if value.get("bytes"):
                        out[key] = value["bytes"]
    return out


def _parquet_rows(urls: list[str], columns: list[str]) -> Iterable[tuple[str, int, dict[str, Any]]]:
    import fsspec
    import pyarrow.parquet as pq
    fs = fsspec.filesystem("http", block_size=4 * 1024 * 1024)
    for url in urls:
        with fs.open(url) as handle:
            for index, row in enumerate(pq.ParquetFile(handle).read(columns=columns).to_pylist()):
                yield url, index, row


# ------------------------------------------------------------------ sources

class ArabicSpeechCorpusImporter(SpeechCorpusImporter):
    name = source = "asc"
    speaker_note = "Professional voice reading Modern Standard Arabic (studio recording)"
    # No A2: the corpus is formal/technical prose, and its short clips are sentence fragments
    # ("dual- and quad-core processors") that only look easy by length. C1 includes the long C2 clips.
    listening_quota = {"B1": 14, "B2": 16, "C1": 36}
    long_c2_seconds = 16.0
    long_c2_quota = 20
    phonetic_transcripts = True
    DATASET = "tunis-ai/arabic_speech_corpus"

    def fetch_rows(self) -> list[dict[str, Any]]:
        from camel_tools.utils.charmap import CharMapper
        bw = CharMapper.builtin_mapper("bw2ar")
        rows = []
        for url, index, row in _parquet_rows(_hf_parquet(self.DATASET, ("train", "test")), ["orthographic", "file"]):
            raw = row["orthographic"] or ""
            parts = [p for p in raw.split(" - ") if p.strip()]
            if len(parts) >= 3 and max(len(p.split()) for p in parts) <= 2:
                continue  # nonsense pronunciation drill
            text = " ".join(bw.map_string(raw.replace("^", "v")).split()).replace(" - ", "، ")
            name = (row.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1]
            rows.append({"key": f"{Path(url).parent.name}_{Path(url).stem}_{index}", "text": text, "speaker": "all",
                         "source_id": name or None, "url": url, "index": index})
        return rows

    def fetch_audio(self, rows):
        return _parquet_audio(rows)


class IraqiMsaImporter(SpeechCorpusImporter):
    name = source = "iraqi_msa"
    speaker_note = "Native speaker reading Modern Standard Arabic (studio recording)"
    listening_quota = {"A2": 8, "B1": 10, "B2": 12, "C1": 12}
    ZIP_URL = "https://drive.usercontent.google.com/download?id=1iQ-ueye2pLFavy-2HWDEOhscD_wn_7ie&export=download&confirm=t"
    ZIP_SIZE = 2217513883
    FOLDER = "ar_hayder"
    PASSAGES = 16
    PASSAGE_SENTENCES = (3, 5)
    PASSAGE_SECONDS = (22.0, 55.0)

    def _zip(self):
        import fsspec
        import zipfile
        handle = fsspec.filesystem("http", block_size=1024 * 1024).open(self.ZIP_URL, size=self.ZIP_SIZE)
        return zipfile.ZipFile(handle)

    def fetch_rows(self) -> list[dict[str, Any]]:
        archive = self._zip()
        rows = []
        for order, line in enumerate(archive.read(f"{self.FOLDER}/metadata.txt").decode("utf-8").splitlines()):
            parts = line.split("|")
            if len(parts) >= 2 and parts[0].endswith(".wav"):
                rows.append({"key": parts[0][:-4], "text": parts[1], "speaker": "all", "order": order,
                             "source_id": parts[0]})
        return rows

    def fetch_audio(self, rows):
        archive = self._zip()
        names = set(archive.namelist())
        out = {}
        for row in rows:
            for name in (f"{self.FOLDER}/audio_files/{row['key']}.wav", f"{self.FOLDER}/{row['key']}.wav"):
                if name in names:
                    out[row["key"]] = archive.read(name)
                    break
        return out

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        yield from super().collect()
        yield from self.passages()

    def passages(self) -> Iterable[Optional[ContentRecord]]:
        """C2: 3–5 consecutive sentences joined into one 22–55 s recording."""
        rows = sorted(self.rows(), key=lambda r: r["order"])
        usable = []
        for row in rows:
            text = self.clean(row["text"])
            fixed, _, unknown = check_spelling(text)
            ok = (len(arabic_tokens(text)) >= 4 and not sensitive_topic(text) and unknown == 0
                  and self.ctx.estimator.estimate_sentence(fixed).known_ratio >= MIN_KNOWN_WORDS)
            usable.append((row, fixed if ok else None))
        groups, current = [], []
        for row, fixed in usable:
            if fixed is None or (current and not continues(current[-1][1], fixed)):
                if len(current) >= self.PASSAGE_SENTENCES[0]:
                    groups.append(current)
                current = [] if fixed is None else [(row, fixed)]
                continue
            current.append((row, fixed))
            if len(current) == self.PASSAGE_SENTENCES[1]:
                groups.append(current)
                current = []
        if len(current) >= self.PASSAGE_SENTENCES[0]:
            groups.append(current)
        groups = stable_shuffle(groups, "iraqi_msa:passages")[: self.PASSAGES * 2]
        all_sentences = [fixed for _, fixed in usable if fixed]
        made = 0
        for group in groups:
            if made >= self.PASSAGES:
                break
            clips = self.audio([row for row, _ in group])
            if any(row["key"] not in clips for row, _ in group):
                continue
            samples = [audio_utils.decode(clips[row["key"]], 24_000) for row, _ in group]
            # Use as many sentences as fit the length window (at least three).
            for count in range(len(group), self.PASSAGE_SENTENCES[0] - 1, -1):
                joined = audio_utils.join(samples[:count], 24_000)
                seconds = len(joined) / 24_000
                if self.PASSAGE_SECONDS[0] <= seconds <= self.PASSAGE_SECONDS[1]:
                    break
            else:
                continue
            sentences = [fixed for _, fixed in group[:count]]
            content = " ".join(sentences)
            rid = stable_id("iraqi_msa_passage", content)
            target = self.ctx.audio_root / self.source / f"{rid}.mp3"
            audio_utils.encode_samples(joined, 24_000, target)
            review = clip_check.check(f"listening:{rid}", target, content)
            if review is not None and not review["ok"]:
                target.unlink(missing_ok=True)
                self.reject(rid, "audio_transcript_mismatch", f"wer {review['wer']}, length ratio {review['length_ratio']}")
                continue
            answer = stable_shuffle(sentences, rid)[0]
            outside = [s for s in all_sentences if s not in sentences]
            distractors = stable_shuffle(outside, rid)[:2]
            made += 1
            yield self.accept({
                **self.base_fields(), "id": f"listening:{rid}", "skill": "listening", "task": "listen_and_answer",
                "level": "C2", "level_basis": LevelBasis.estimated.value,
                "level_note": f"passage of {count} consecutive news sentences, {seconds:.0f} s at natural speed "
                              "(C2 by passage length; single sentences are levelled by the estimator)",
                "content": content, "audio": f"{self.source}/{rid}.mp3", "duration_seconds": round(seconds, 2),
                "speaker_note": self.speaker_note, "audio_kind": "human_recording",
                "source_id": ",".join(row["source_id"] for row, _ in group[:count]),
                "questions": [{"question": "Which of these sentences was in the recording?", "answer": answer,
                               "choices": sorted([answer, *distractors])}]})


class CommonVoiceImporter(SpeechCorpusImporter):
    name = source = "common_voice"
    speaker_note = "Volunteer native speaker reading Modern Standard Arabic (voice-checked)"
    listening_quota = {"A1": 16, "A2": 10, "B1": 8, "B2": 6}
    max_unknown_listening = 0
    DATASET = "MohamedRashad/common-voice-18-arabic"

    def fetch_rows(self) -> list[dict[str, Any]]:
        allowed = approved_speakers(self.source) or set()
        rows = []
        for url, index, row in _parquet_rows(_hf_parquet(self.DATASET, ("train", "validation")),
                                             ["sentence", "client_id", "up_votes", "down_votes", "path"]):
            speaker = (row["client_id"] or "")[:10]
            if speaker not in allowed or (row["down_votes"] or 0) > 0 or (row["up_votes"] or 0) < 2:
                continue
            rows.append({"key": f"{Path(url).parent.name}_{Path(url).stem}_{index}", "text": row["sentence"],
                         "speaker": speaker, "source_id": row.get("path"), "url": url, "index": index})
        return rows

    def fetch_audio(self, rows):
        return _parquet_audio(rows)
