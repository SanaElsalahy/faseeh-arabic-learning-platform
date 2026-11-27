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
        # Reported as configured/missing and a count only: never the key or the usernames.
        "developer_key": "configured" if get_auth_settings().developer_key_configured else "missing",
        "developer_usernames": len(get_auth_settings().developer_usernames),
        "monitoring": "on" if get_monitoring_settings().enabled else "off",
    }


# ---------------------------------------------------------------------- accounts and security

LOCAL_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:4173", "http://localhost:4173")


def _int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int((os.getenv(name) or "").strip() or default))
    except ValueError:
        return default


def _csv(name: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in (os.getenv(name) or "").split(",") if part.strip())


@dataclass(frozen=True)
class AuthSettings:
    """Account, session and abuse-protection settings. Holds no secret values.

    The developer key itself is read only by :func:`developer_key` at the moment it is compared,
    so it never sits in a settings object that could be printed or logged.
    """
    developer_usernames: frozenset[str]
    developer_key_configured: bool
    learner_idle_seconds: int
    learner_max_seconds: int
    developer_idle_seconds: int
    developer_max_seconds: int
    secure_cookies: str              # auto | true | false
    allowed_origins: tuple[str, ...]
    trust_proxy_headers: bool
    failure_window_seconds: int
    max_failures_per_user: int
    max_failures_per_ip: int
    max_developer_failures: int
    lockout_base_seconds: int
    lockout_max_seconds: int


def developer_key() -> str:
    """The shared (legacy) developer key ('' when unset). Compare it with hmac.compare_digest only."""
    return (os.getenv("DEVELOPER_KEY") or "").strip()


MIN_DEVELOPER_KEY = 32


def developer_keys() -> dict[str, str]:
    """Personal developer keys from ``DEVELOPERS=name:key,name2:key2`` (keys of 32+ characters).

    A developer listed here signs in with their username and their own key only (no password);
    a key works only with its own username. Read at call time, never stored in a settings object.
    """
    keys: dict[str, str] = {}
    for entry in _csv("DEVELOPERS"):
        name, _, key = entry.partition(":")
        name, key = name.strip().lower(), key.strip()
        if name and len(key) >= MIN_DEVELOPER_KEY:
            keys[name] = key
    return keys


def developer_key_for(username: str) -> str:
    """The key that admits this developer: their personal key, else the shared legacy key."""
    return developer_keys().get(username.strip().lower()) or developer_key()


def get_auth_settings() -> AuthSettings:
    return AuthSettings(
        developer_usernames=frozenset([*(u.lower() for u in _csv("DEVELOPER_USERNAMES")), *developer_keys()]),
        developer_key_configured=len(developer_key()) >= MIN_DEVELOPER_KEY or bool(developer_keys()),
        learner_idle_seconds=_int("LEARNER_SESSION_IDLE_DAYS", 7, 1) * 86400,
        learner_max_seconds=_int("LEARNER_SESSION_MAX_DAYS", 30, 1) * 86400,
        developer_idle_seconds=_int("DEVELOPER_SESSION_IDLE_MINUTES", 30, 1) * 60,
        developer_max_seconds=_int("DEVELOPER_SESSION_MAX_HOURS", 8, 1) * 3600,
        secure_cookies=(os.getenv("SESSION_SECURE_COOKIES") or "auto").strip().lower(),
        allowed_origins=tuple(dict.fromkeys((*LOCAL_ORIGINS, *_csv("CORS_ORIGINS"), *_csv("ALLOWED_ORIGINS")))),
        trust_proxy_headers=_flag("TRUST_PROXY_HEADERS", False),
        failure_window_seconds=_int("AUTH_FAILURE_WINDOW_MINUTES", 15, 1) * 60,
        max_failures_per_user=_int("AUTH_MAX_FAILURES_PER_USER", 5, 1),
        max_failures_per_ip=_int("AUTH_MAX_FAILURES_PER_IP", 20, 1),
        max_developer_failures=_int("AUTH_MAX_DEVELOPER_FAILURES", 3, 1),
        lockout_base_seconds=_int("AUTH_LOCKOUT_BASE_SECONDS", 30, 1),
        lockout_max_seconds=_int("AUTH_LOCKOUT_MAX_SECONDS", 900, 1),
    )


@dataclass(frozen=True)
class MonitoringSettings:
    enabled: bool
    retention_days: int
    max_agent_events: int
    max_app_logs: int


def get_monitoring_settings() -> MonitoringSettings:
    return MonitoringSettings(
        enabled=_flag("MONITORING_ENABLED", True),
        retention_days=_int("MONITORING_RETENTION_DAYS", 30, 1),
        max_agent_events=_int("MONITORING_MAX_AGENT_EVENTS", 50000, 100),
        max_app_logs=_int("MONITORING_MAX_APP_LOGS", 20000, 100),
    )
