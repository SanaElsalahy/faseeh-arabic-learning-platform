"""Nahw Arabic Tashkeel Speech (CC BY 4.0): human-read, fully diacritized sentences with audio.

One clip feeds three activities: listening (choose what you heard), writing (dictation) and
speaking (repeat after the recording). Selected clips are copied to ``audio/nahwai/``. Only
speakers who passed the November 2026 voice check are used, and religious or political sentences
are skipped.
"""

from __future__ import annotations

import io
import wave
from collections import defaultdict
from typing import Iterable, Optional

from app.content.leveling import CEFR_LEVELS, arabic_tokens
from app.content.models import ContentRecord, LevelBasis
from app.content.topic_filter import sensitive_topic
from app.data.importers.base import (BaseImporter, RawSourceUnavailable, load_hf_dataset,
                                     stable_id, stable_shuffle)

DATASET = "NahwAI/arabic-tashkeel-speech"
PER_LEVEL = 20
MAX_CLIP_BYTES = 600_000


def wav_duration(data: bytes) -> Optional[float]:
    """Duration from the payload size (streamed WAV headers often carry a bogus frame count)."""
    try:
        with wave.open(io.BytesIO(data)) as clip:
            byte_rate = clip.getframerate() * clip.getnchannels() * clip.getsampwidth()
            frames = clip.getnframes()
            header_seconds = frames / float(clip.getframerate())
    except (wave.Error, EOFError):
        return None
    if not byte_rate:
        return None
    payload_seconds = max(0, len(data) - 44) / float(byte_rate)
    return round(min(header_seconds, payload_seconds) if header_seconds > 0 else payload_seconds, 2)


class NahwaiImporter(BaseImporter):
    name = "nahwai"
    source = "nahwai"

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        dataset = load_hf_dataset(DATASET, offline=self.ctx.hf_offline)
        try:
            from datasets import Audio
        except ImportError as exc:  # pragma: no cover
            raise RawSourceUnavailable("the 'datasets' package is not installed") from exc
        split = dataset["train"].cast_column("audio", Audio(decode=False))
        self.report.raw_location = f"Hugging Face cache: {DATASET} (train split)"
        sentences, diacritized, speakers = split["sentence"], split["transcription"], split["speaker_id"]

        from app.data.importers.msa_speech_importers import approved_speakers
        allowed = approved_speakers("nahwai")  # voice check, November 2026 data review
        by_level: dict[str, list[dict]] = defaultdict(list)
        seen: set[str] = set()
        for index, sentence in enumerate(sentences):
            self.report.read += 1
            text = self.clean(sentence)
            if allowed is not None and str(speakers[index]) not in allowed:
                self.report.skipped["speaker_not_approved"] += 1
                continue
            if len(arabic_tokens(text)) < 2 or text in seen:
                self.report.skipped["too_short_or_duplicate"] += 1
                continue
            topic = sensitive_topic(text)
            if topic:
                self.report.skipped[f"topic_{topic}"] += 1
                continue
            seen.add(text)
            estimate = self.ctx.estimator.estimate_sentence(text)
            by_level[estimate.level].append({
                "index": index, "sentence": text, "diacritized": self.clean(diacritized[index]),
                "speaker": speakers[index], "note": estimate.note})

        audio_dir = self.ctx.audio_root / "nahwai"
        audio_dir.mkdir(parents=True, exist_ok=True)
        for level in CEFR_LEVELS:
            pool = stable_shuffle(by_level.get(level, []), f"nahwai:{level}")
            chosen: list[dict] = []
            for item in pool:
                if len(chosen) >= PER_LEVEL:
                    break
                rid = stable_id("nahwai", item["sentence"])
                if not self.screen_arabic(item["sentence"], rid, min_ratio=0.9):
                    continue
                payload = split[item["index"]]["audio"]
                data = payload.get("bytes") if payload else None
                if not data or data[:4] != b"RIFF" or len(data) > MAX_CLIP_BYTES:
                    self.reject(rid, "audio_unusable", "missing, not WAV, or too large")
                    continue
                duration = wav_duration(data)
                if duration is None or not 0.5 <= duration <= 20:
                    self.reject(rid, "audio_unusable", f"duration {duration}")
                    continue
                (audio_dir / f"{rid}.wav").write_bytes(data)
                from app.data.importers import clip_check
                review = clip_check.check(f"listening:{rid}", audio_dir / f"{rid}.wav", item["sentence"])
                if review is not None and not review["ok"]:
                    (audio_dir / f"{rid}.wav").unlink(missing_ok=True)
                    self.reject(rid, "audio_transcript_mismatch", f"wer {review['wer']}, length ratio {review['length_ratio']}")
                    continue
                chosen.append({**item, "rid": rid, "duration": duration,
                               "audio": f"nahwai/{rid}.wav"})
            distractor_pool = [i["sentence"] for i in pool]
            for item in chosen:
                others = [s for s in distractor_pool if s != item["sentence"]]
                distractors = stable_shuffle(others, item["rid"])[:2]
                if len(distractors) == 2:
                    yield self.accept(self._listening(item, level, distractors))
                yield self.accept(self._dictation(item, level), dedupe_key=item["sentence"])
                yield self.accept(self._repeat(item, level))

    def _common(self, item: dict, level: str) -> dict:
        return {**self.base_fields(), "level": level, "level_basis": LevelBasis.estimated.value,
                "level_note": item["note"], "source_id": item["rid"]}

    def _listening(self, item: dict, level: str, distractors: list[str]) -> dict:
        return {**self._common(item, level), "id": f"listening:{item['rid']}", "skill": "listening",
                "task": "listen_and_choose", "content": item["diacritized"],
                "audio": item["audio"], "duration_seconds": item["duration"],
                "speaker": item["speaker"], "audio_kind": "human_recording",
                "speaker_note": "Native speaker reading fully vowelled Modern Standard Arabic (voice-checked)",
                "questions": [{"question": "Which sentence did you hear?",
                               "answer": item["sentence"],
                               "choices": sorted([item["sentence"], *distractors])}]}

    def _dictation(self, item: dict, level: str) -> dict:
        return {**self._common(item, level), "id": f"writing:{item['rid']}", "skill": "writing",
                "task": "dictation", "prompt": "Listen to the recording and write exactly what you hear.",
                "objective": "Spell a spoken MSA sentence correctly.",
                "reference_answers": [item["sentence"]], "audio": item["audio"],
                "rubric": ["Every word is written", "Spelling"]}

    def _repeat(self, item: dict, level: str) -> dict:
        return {**self._common(item, level), "id": f"speaking:{item['rid']}", "skill": "speaking",
                "task": "repeat_after_audio", "content": item["diacritized"],
                "prompt": "Listen to the recording, then repeat the sentence aloud.",
                "reference_audio": item["audio"],
                "language_objectives": ["accurate repetition of a spoken MSA sentence"]}
