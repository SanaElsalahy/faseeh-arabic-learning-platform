"""Audio helpers for importers: decode any clip with PyAV, join clips, encode small mono MP3s."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional, Union

import numpy as np

MP3_BITRATE = 48_000
MP3_RATES = (8_000, 11_025, 12_000, 16_000, 22_050, 24_000, 32_000, 44_100, 48_000)
Source = Union[Path, str, bytes]


def _open(source: Source):
    import av
    return av.open(io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else str(source))


def decode(source: Source, rate: int = 24_000) -> np.ndarray:
    """Mono float32 samples at ``rate`` (works for WAV int16/float32, MP3, ...)."""
    import av
    with _open(source) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
        chunks = [f.to_ndarray().reshape(-1) for frame in container.decode(audio=0)
                  for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    return np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)


def duration(source: Source) -> Optional[float]:
    try:
        samples = decode(source, 16_000)
    except Exception:
        return None
    return round(len(samples) / 16_000, 2) if len(samples) else None


def clip_seconds(path: Path) -> Optional[float]:
    """Container duration without decoding (None when unreadable)."""
    try:
        with _open(path) as clip:
            return clip.duration / 1_000_000 if clip.duration else None
    except Exception:
        return None


def encode_samples(samples: np.ndarray, rate: int, target: Path, *, bitrate: int = MP3_BITRATE) -> float:
    """Write mono float samples as MP3. Returns the duration in seconds."""
    import av
    if rate not in MP3_RATES:
        raise ValueError(f"MP3 cannot store {rate} Hz")
    target.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16).reshape(1, -1)
    with av.open(str(target), "w", format="mp3") as out:
        stream = out.add_stream("mp3", rate=rate)
        stream.bit_rate = bitrate
        stream.layout = "mono"
        frame = av.AudioFrame.from_ndarray(pcm, format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in stream.encode(frame):
            out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return round(len(samples) / rate, 2)


def encode_mp3(source: Source, target: Path, *, bitrate: int = MP3_BITRATE, rate: int = 24_000) -> Optional[float]:
    """Re-encode a clip (path or bytes) to mono MP3. Returns the duration in seconds."""
    samples = decode(source, rate)
    if not len(samples):
        return None
    return encode_samples(trim_silence(samples, rate), rate, target, bitrate=bitrate)


def trim_silence(samples: np.ndarray, rate: int, *, threshold: float = 0.01, keep: float = 0.15) -> np.ndarray:
    """Drop long leading/trailing silence, keeping ``keep`` seconds of margin."""
    loud = np.flatnonzero(np.abs(samples) > threshold)
    if not len(loud):
        return samples
    margin = int(keep * rate)
    return samples[max(0, loud[0] - margin): min(len(samples), loud[-1] + margin)]


def join(clips: list[np.ndarray], rate: int, *, gap: float = 0.45) -> np.ndarray:
    """Concatenate clips with a short pause between them (for listening passages)."""
    pause = np.zeros(int(gap * rate), np.float32)
    parts: list[np.ndarray] = []
    for index, clip in enumerate(clips):
        if index:
            parts.append(pause)
        parts.append(trim_silence(clip, rate))
    return np.concatenate(parts) if parts else np.zeros(0, np.float32)
