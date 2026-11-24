"""Kalila wa Dimna (LibriVox, public domain): C2 listening passages from classical fables.

The LibriVox recording has no transcripts, so each passage is checked against the public-domain
book text on Arabic Wikisource:

1. only chapters whose volunteer reader passed the voice check are used
   (``manifests/speaker_screening.json``);
2. Whisper transcribes part of each chapter with word timings (cached);
3. a 25–40 s window is matched against the book; it is used only when what Whisper heard is at
   least 85% similar (letter level) to a book span, and the **book's wording** becomes the transcript;
4. the usual topic filter removes religious or political passages.

Raw data (MP3 chapters, Whisper output, book text) is cached in ``data/raw_cache/kalila/``.
"""

from __future__ import annotations

import difflib
import json
import re
from collections import defaultdict
from typing import Any, Iterable, Optional

from app.content.models import ContentRecord, LevelBasis
from app.content.topic_filter import sensitive_topic, tokens as norm_tokens
from app.data.importers import audio_utils, clip_check
from app.data.importers.base import BaseImporter, RawSourceUnavailable, stable_id, stable_shuffle
from app.data.importers.msa_speech_importers import RAW_CACHE, approved_speakers

ITEM = "kalilawadimna_2608_librivox"
WIKISOURCE_PREFIXES = ("كليلة ودمنة (الأميرية، 1937)/", "كليلة ودمنة/")
TRANSCRIBE_SECONDS = 540        # first 9 minutes of each long chapter (after the LibriVox intro)
SKIP_INTRO_SECONDS = 20
WINDOW_SECONDS = (25.0, 40.0)
MIN_MATCH = 0.85     # letter-level similarity between what Whisper heard and the book span
PER_CHAPTER, TOTAL = 3, 12
USER_AGENT = ("FaseehContentImporter/1.0 (https://github.com/arabic-ai-learning-platform/arabic-ai-learning-platform; "
              "educational, non-commercial) python-httpx")
SPEAKER_NOTE = "Volunteer reader, classical Arabic prose (LibriVox, voice-checked)"


def _clean_wikitext(text: str) -> str:
    text = re.sub(r"\{\{[^{}]*\}\}", " ", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"'{2,}|={2,}|__\w+__", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class KalilaImporter(BaseImporter):
    name = source = "kalila"

    @property
    def cache(self):
        return RAW_CACHE / self.source

    # ------------------------------------------------------------------ raw data

    def book_words(self) -> list[str]:
        path = self.cache / "book.json"
        if not path.is_file():
            if self.ctx.hf_offline:
                raise RawSourceUnavailable(f"{path} not found (run the import once with --online)")
            import httpx
            api = "https://ar.wikisource.org/w/api.php"
            client = httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
            titles: list[str] = []
            try:
                for prefix in WIKISOURCE_PREFIXES:
                    found = client.get(api, params={"action": "query", "list": "prefixsearch", "pssearch": prefix,
                                                    "pslimit": 100, "format": "json"}).json()
                    titles += [t["title"] for t in found["query"]["prefixsearch"] if t["title"].startswith(prefix)]
                texts = []
                for title in sorted(set(titles)):
                    page = client.get(api, params={"action": "parse", "page": title, "prop": "wikitext",
                                                   "format": "json", "formatversion": 2}).json()
                    texts.append(_clean_wikitext(page.get("parse", {}).get("wikitext", "")))
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                raise RawSourceUnavailable(f"Wikisource text not available: {type(exc).__name__}") from exc
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"titles": sorted(set(titles)), "text": "\n".join(texts)}, ensure_ascii=False),
                            encoding="utf-8")
        return json.loads(path.read_text(encoding="utf-8"))["text"].split()

    def chapter(self, number: str) -> Optional[bytes]:
        path = self.cache / f"chapter_{number}.mp3"
        if not path.is_file():
            if self.ctx.hf_offline:
                return None
            import httpx
            url = f"https://archive.org/download/{ITEM}/kalilawadimna_{number}_ibnalmuqaffa_64kb.mp3"
            data = httpx.get(url, timeout=600, follow_redirects=True, headers={"User-Agent": USER_AGENT}).content
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return path.read_bytes()

    def words(self, number: str, samples, rate: int) -> list[dict[str, Any]]:
        """Whisper words with timings for the transcribed part of a chapter (cached)."""
        path = self.cache / f"whisper_{number}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        if self.ctx.hf_offline:
            return []
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        start = SKIP_INTRO_SECONDS if len(samples) / rate > 120 else 0
        window = samples[start * rate:(start + TRANSCRIBE_SECONDS) * rate]
        segments, _ = model.transcribe(window, language="ar", word_timestamps=True, vad_filter=True, beam_size=1)
        out = [{"w": w.word.strip(), "s": round(w.start + start, 2), "e": round(w.end + start, 2)}
               for seg in segments for w in (seg.words or []) if w.word.strip()]
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out

    # ------------------------------------------------------------------ alignment

    @staticmethod
    def _norm(word: str) -> str:
        toks = norm_tokens(word)
        return toks[0] if toks else ""

    def align(self, heard: list[str], book: list[str], book_norm: list[str], index: dict) -> Optional[tuple[int, int, float]]:
        """Best matching book span for the recognised words: (start, end, letter-level similarity).

        Whisper mishears classical words slightly («تبرب» for «اضرب»), so the span is located by
        votes from distinctive words and scored on letters rather than on exact words.
        """
        hn = [self._norm(w) for w in heard]
        votes: dict[int, int] = defaultdict(int)
        for i, tok in enumerate(hn):
            for pos in index.get(tok, ()):
                votes[(pos - i) // 4] += 1
        if not votes:
            return None
        bucket = max(votes, key=votes.get)
        if votes[bucket] < 3:
            return None
        said = " ".join(hn)
        best = None
        for start in range(max(0, bucket * 4 - 6), bucket * 4 + 10):
            for extra in range(-4, 6):
                end = min(len(book_norm), start + len(hn) + extra)
                if end <= start:
                    continue
                ratio = difflib.SequenceMatcher(None, said, " ".join(book_norm[start:end]), autojunk=False).ratio()
                if best is None or ratio > best[2]:
                    best = (start, end, ratio)
        return best

    # ------------------------------------------------------------------ template

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        allowed = approved_speakers(self.source) or set()
        if not allowed:
            raise RawSourceUnavailable("no approved Kalila chapters in speaker_screening.json")
        book = self.book_words()
        book_norm = [self._norm(w) for w in book]
        index: dict[str, list[int]] = defaultdict(list)
        for i, tok in enumerate(book_norm):
            if len(tok) >= 4:
                index[tok].append(i)
        index = {tok: pos for tok, pos in index.items() if len(pos) <= 40}  # distinctive words only
        self.report.raw_location = "LibriVox MP3 + Arabic Wikisource text (cached in data/raw_cache/kalila/)"
        rate = 24_000
        passages = []
        for number in sorted(allowed):
            data = self.chapter(number)
            if data is None:
                self.report.skipped["chapter_not_cached"] += 1
                continue
            samples = audio_utils.decode(data, rate)
            words = self.words(number, samples, rate)
            if not words:
                self.report.skipped["chapter_not_transcribed"] += 1
                continue
            made, i = 0, 0
            while i < len(words) and made < PER_CHAPTER * 3:
                j = i
                while j < len(words) and words[j]["e"] - words[i]["s"] < WINDOW_SECONDS[0]:
                    j += 1
                # extend to a natural pause (gap > 0.35 s) without exceeding the maximum length
                while j + 1 < len(words) and words[j + 1]["s"] - words[j]["e"] < 0.35 \
                        and words[j + 1]["e"] - words[i]["s"] < WINDOW_SECONDS[1]:
                    j += 1
                if j >= len(words):
                    break
                self.report.read += 1
                span = self.align([w["w"] for w in words[i:j + 1]], book, book_norm, index)
                if span and span[2] >= MIN_MATCH:
                    text = " ".join(book[span[0]:span[1]])
                    topic = sensitive_topic(text)
                    if topic:
                        self.report.skipped[f"topic_{topic}"] += 1
                    else:
                        start, end = words[i]["s"], words[j]["e"]
                        seg = samples[int(max(0, start - 0.2) * rate): int((end + 0.35) * rate)].copy()
                        passages.append({"chapter": number, "start": start, "end": end,
                                         "text": text, "match": span[2], "seg": seg})
                        made += 1
                else:
                    self.report.skipped["transcript_not_matched"] += 1
                i = j + 1
        chosen, per_chapter = [], defaultdict(int)
        for p in stable_shuffle(passages, "kalila"):
            if len(chosen) < TOTAL and per_chapter[p["chapter"]] < PER_CHAPTER:
                chosen.append(p)
                per_chapter[p["chapter"]] += 1
        clauses = [c for p in passages for c in self.clauses(p["text"])]
        for p in chosen:
            rid = stable_id("kalila", p["text"])
            seg = p["seg"]
            target = self.ctx.audio_root / self.source / f"{rid}.mp3"
            seconds = audio_utils.encode_samples(audio_utils.trim_silence(seg, rate), rate, target)
            review = clip_check.check(f"listening:{rid}", target, p["text"])
            if review is not None and not review["ok"]:
                target.unlink(missing_ok=True)
                self.reject(rid, "audio_transcript_mismatch", f"wer {review['wer']}, length ratio {review['length_ratio']}")
                continue
            own = self.clauses(p["text"])
            if not own:
                target.unlink(missing_ok=True)
                continue
            answer = stable_shuffle(own, rid)[0]
            distractors = stable_shuffle([c for c in clauses if c not in own], rid)[:2]
            if len(distractors) < 2:
                target.unlink(missing_ok=True)
                continue
            yield self.accept({
                **self.base_fields(), "id": f"listening:{rid}", "skill": "listening", "task": "listen_and_answer",
                "level": "C2", "level_basis": LevelBasis.estimated.value,
                "level_note": f"classical prose passage, {seconds:.0f} s (C2 by passage length and register); "
                              f"transcript taken from the Wikisource text ({p['match']:.0%} letter-level match with the recording)",
                "content": p["text"], "audio": f"{self.source}/{rid}.mp3", "duration_seconds": seconds,
                "speaker": f"chapter_{p['chapter']}", "speaker_note": SPEAKER_NOTE, "audio_kind": "human_recording",
                "source_id": f"{ITEM}#{p['chapter']}@{p['start']:.0f}s",
                "questions": [{"question": "Which of these phrases was in the recording?", "answer": answer,
                               "choices": sorted([answer, *distractors])}]})

    @staticmethod
    def clauses(text: str) -> list[str]:
        """Phrases of 5–14 words between punctuation marks (answer options)."""
        parts = [p.strip() for p in re.split(r"[،,.؛:!?؟]", text)]
        out = [p for p in parts if 5 <= len(p.split()) <= 14]
        if not out:
            words = text.split()
            if len(words) >= 10:
                mid = len(words) // 2
                out = [" ".join(words[mid - 4: mid + 4])]
        return out
