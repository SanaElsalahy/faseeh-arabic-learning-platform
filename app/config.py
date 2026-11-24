"""Central runtime configuration, read from environment variables (``.env`` via python-dotenv).

Nothing here ever returns a secret value: use :func:`public_status` for anything shown in a UI,
log, or report.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTENT_ROOT = PROJECT_ROOT / "app" / "data" / "learning_content"

load_dotenv(PROJECT_ROOT / ".env")


def _path(value: str | None, default: Path) -> Path:
    if not value or not value.strip():
        return default
    path = Path(value.strip())
    return path if path.is_absolute() else PROJECT_ROOT / path


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # LLM
    llm_provider: str            # gemini | mock | off
    default_model: str
    gemini_key_present: bool
    openai_key_present: bool
    llm_max_retries: int
    # Speech
    stt_provider: str            # faster_whisper | openai | mock
    whisper_model: str
    whisper_device: str
    whisper_compute_type: str
    whisper_beam_size: int       # 5 = most accurate (default); 1 = greedy, faster, slightly less accurate
    whisper_cpu_threads: int     # 0 = choose from the machine's CPU count
    whisper_preload: bool        # load the model in the background when the app starts
    tts_provider: str            # browser
    max_audio_bytes: int
    # Content
    content_dir: Path            # approved, committed JSONL (learner-facing)
    audio_dir: Path              # approved audio files referenced by content records
    pipeline_processed_dir: Path  # team pipeline output (local only, importer input)
    include_draft_content: bool  # serve team-authored drafts (labelled) alongside approved records
    # Learner database
    database_path: Path
    # Orchestration
    max_revisions: int


def get_settings() -> Settings:
    """Read settings fresh from the environment (cheap; lets tests monkeypatch env vars)."""
    return Settings(
        llm_provider=(os.getenv("LLM_PROVIDER") or "gemini").strip().lower(),
        default_model=(os.getenv("GEMINI_MODEL") or os.getenv("DEFAULT_MODEL")
                       or "gemini-2.5-flash").strip(),
        gemini_key_present=bool((os.getenv("GEMINI_API_KEY") or "").strip()),
        openai_key_present=bool((os.getenv("OPENAI_API_KEY") or "").strip()),
        llm_max_retries=int(os.getenv("LLM_MAX_RETRIES") or 3),
        stt_provider=(os.getenv("SPEECH_TO_TEXT_PROVIDER") or "faster_whisper").strip().lower(),
        whisper_model=(os.getenv("WHISPER_MODEL") or "small").strip(),
        whisper_device=(os.getenv("WHISPER_DEVICE") or "cpu").strip(),
        whisper_compute_type=(os.getenv("WHISPER_COMPUTE_TYPE") or "int8").strip(),
        whisper_beam_size=max(1, int(os.getenv("WHISPER_BEAM_SIZE") or 5)),
        whisper_cpu_threads=max(0, int(os.getenv("WHISPER_CPU_THREADS") or 0)),
        whisper_preload=_flag("WHISPER_PRELOAD", True),
        tts_provider=(os.getenv("TEXT_TO_SPEECH_PROVIDER") or "browser").strip().lower(),
        max_audio_bytes=int(os.getenv("MAX_AUDIO_BYTES") or 15 * 1024 * 1024),
        content_dir=_path(os.getenv("CONTENT_DIR"), CONTENT_ROOT / "processed"),
        audio_dir=_path(os.getenv("CONTENT_AUDIO_DIR"), CONTENT_ROOT / "audio"),
        pipeline_processed_dir=_path(os.getenv("DATA_PROCESSED_DIR"),
                                     PROJECT_ROOT / "docs/faseeh_pipeline/faseeh/data/processed"),
        include_draft_content=_flag("CONTENT_INCLUDE_DRAFTS", True),
        database_path=_path(os.getenv("LEARNER_DB_PATH"), PROJECT_ROOT / "var" / "faseeh_learners.sqlite3"),
        max_revisions=int(os.getenv("CRITIC_MAX_REVISIONS") or 2),
    )


def public_status() -> dict:
    """Configuration summary that is safe to display (keys are reported as present/absent only)."""
    s = get_settings()
    return {
        "llm_provider": s.llm_provider,
        "default_model": s.default_model,
        "gemini_api_key": "configured" if s.gemini_key_present else "missing",
        "openai_api_key": "configured" if s.openai_key_present else "missing (optional)",
        "speech_to_text_provider": s.stt_provider,
        "whisper_model": s.whisper_model,
        "whisper_device": s.whisper_device,
        "whisper_compute_type": s.whisper_compute_type,
        "whisper_beam_size": s.whisper_beam_size,
        "text_to_speech_provider": s.tts_provider,
        "content_dir": str(s.content_dir.relative_to(PROJECT_ROOT)
                           if s.content_dir.is_relative_to(PROJECT_ROOT) else s.content_dir),
        "include_draft_content": s.include_draft_content,
        "database": s.database_path.name,
        "critic_max_revisions": s.max_revisions,
    }
