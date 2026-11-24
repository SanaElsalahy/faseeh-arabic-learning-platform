"""FLEURS (CC BY 4.0): written-standard Arabic sentences read aloud by native speakers.

FLEURS is a Google Research speech benchmark: the sentences come from FLoRes (Wikipedia-style
Modern Standard Arabic) and were **recorded by people**. The Arabic configuration (``ar_eg``)
was recorded by Egyptian speakers, so the text is MSA but the accent is Egyptian; every record
says so in ``speaker_note`` and ``level_note``.

The team pipeline (``docs/faseeh_pipeline``) has already downloaded the sentences and WAV clips.
Selected clips are re-encoded to mono MP3 (about a tenth of the WAV size) under
``audio/fleurs/`` and become ``listen_and_choose`` listening items.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Iterable, Optional

from app.content.leveling import CEFR_LEVELS, arabic_tokens
from app.content.models import ContentRecord, LevelBasis
from app.data.importers.base import (BaseImporter, RawSourceUnavailable, read_jsonl, stable_id,
                                     stable_shuffle)

PER_LEVEL = 14
MIN_SECONDS, MAX_SECONDS = 1.0, 25.0
MP3_BITRATE = 48_000
MP3_RATES = (8_000, 11_025, 12_000, 16_000, 22_050, 24_000, 32_000, 44_100, 48_000)
SPEAKER_NOTE = "Native speaker (Egyptian accent) reading Modern Standard Arabic"
# A long recording at natural speed in a regional accent is harder to follow than the same
# sentence is to read, so the listening level is one band above the text estimate for long clips.
LONG_CLIP_SECONDS = 14.0


def clip_seconds(path: Path) -> Optional[float]:
    """Container duration (FLEURS WAVs are 32-bit float, which the ``wave`` module cannot read)."""
    import av

    try:
        with av.open(str(path)) as clip:
            return clip.duration / 1_000_000 if clip.duration else None
    except Exception:  # unreadable clip: no adjustment, the encoder rejects it later
        return None


def encode_mp3(source: Path, target: Path, *, bitrate: int = MP3_BITRATE) -> Optional[float]:
    """Re-encode an audio file to mono MP3 with PyAV. Returns the duration in seconds."""
    import av

    target.parent.mkdir(parents=True, exist_ok=True)
    samples = 0
    rate = 16_000
    with av.open(str(source)) as inp, av.open(str(target), "w", format="mp3") as out:
        in_stream = inp.streams.audio[0]
        rate = in_stream.rate or rate
        if rate not in MP3_RATES:  # e.g. ClArTTS is 40.1 kHz: resample to a rate MP3 supports
            rate = min((r for r in MP3_RATES if r >= rate), default=48_000)
        stream = out.add_stream("mp3", rate=rate)
        stream.bit_rate = bitrate
        stream.layout = "mono"
        resampler = av.AudioResampler(format="s16p", layout="mono", rate=rate)
        for frame in inp.decode(in_stream):
            for converted in resampler.resample(frame):
                samples += converted.samples
                for packet in stream.encode(converted):
                    out.mux(packet)
        for converted in resampler.resample(None):
            samples += converted.samples
            for packet in stream.encode(converted):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return round(samples / float(rate), 2) if samples else None


class FleursImporter(BaseImporter):
    name = "fleurs"
    source = "fleurs"
    pipeline_file = "sentences_fleurs.jsonl"

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        path = self.ctx.pipeline_dir / self.pipeline_file
        if not path.is_file():
            raise RawSourceUnavailable(f"{path} not found")
        pipeline_root = self.ctx.pipeline_dir.parent
        self.report.raw_location = f"team pipeline output: {self.pipeline_file} + audio/fleurs/"

        by_level: dict[str, list[dict]] = defaultdict(list)
        seen: set[str] = set()
        for row in read_jsonl(path):
            self.report.read += 1
            text = self.clean(row.get("arabic"))
            clip = pipeline_root / str(row.get("audio") or "")
            if len(arabic_tokens(text)) < 2 or text in seen:
                self.report.skipped["too_short_or_duplicate"] += 1
                continue
            if not clip.is_file():
                self.report.skipped["audio_not_downloaded"] += 1
                continue
            seen.add(text)
            estimate = self.ctx.estimator.estimate_sentence(text)
            band, note = CEFR_LEVELS.index(estimate.level), estimate.note
            seconds = clip_seconds(clip)
            if seconds and seconds >= LONG_CLIP_SECONDS and band < len(CEFR_LEVELS) - 1:
                band += 1
                note += f"; raised one band for listening (a {seconds:.0f}-second recording)"
            by_level[CEFR_LEVELS[band]].append({"sentence": text, "clip": clip, "note": note,
                                                "pipeline_id": row.get("id")})

        audio_dir = self.ctx.audio_root / "fleurs"
        for level in CEFR_LEVELS:
            pool = stable_shuffle(by_level.get(level, []), f"fleurs:{level}")
            chosen: list[dict] = []
            for item in pool:
                if len(chosen) >= PER_LEVEL:
                    break
                rid = stable_id("fleurs", item["sentence"])
                if not self.screen_arabic(item["sentence"], rid, min_ratio=0.9):
                    continue
                target = audio_dir / f"{rid}.mp3"
                try:
                    duration = encode_mp3(item["clip"], target)
                except Exception as exc:  # corrupt or unreadable clip
                    self.reject(rid, "audio_unusable", f"{type(exc).__name__}: {exc}")
                    target.unlink(missing_ok=True)
                    continue
                if duration is None or not MIN_SECONDS <= duration <= MAX_SECONDS:
                    self.reject(rid, "audio_unusable", f"duration {duration}")
                    target.unlink(missing_ok=True)
                    continue
                chosen.append({**item, "rid": rid, "duration": duration,
                               "audio": f"fleurs/{rid}.mp3"})
            distractor_pool = [i["sentence"] for i in pool]
            for item in chosen:
                others = [s for s in distractor_pool if s != item["sentence"]]
                distractors = stable_shuffle(others, item["rid"])[:2]
                if len(distractors) == 2:
                    yield self.accept(self._listening(item, level, distractors))

    def _listening(self, item: dict, level: str, distractors: list[str]) -> dict:
        return {**self.base_fields(), "id": f"listening:{item['rid']}", "skill": "listening",
                "task": "listen_and_choose", "level": level,
                "level_basis": LevelBasis.estimated.value,
                "level_note": f"{item['note']}; recording by an Egyptian speaker (FLEURS ar_eg)",
                "content": item["sentence"], "audio": item["audio"],
                "duration_seconds": item["duration"], "audio_kind": "human_recording",
                "speaker_note": SPEAKER_NOTE, "source_id": str(item["pipeline_id"] or item["rid"]),
                "questions": [{"question": "Which sentence did you hear?",
                               "answer": item["sentence"],
                               "choices": sorted([item["sentence"], *distractors])}]}
