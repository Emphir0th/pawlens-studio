from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path


def _resolve_binary(env_key: str, default_name: str) -> str:
    configured = os.getenv(env_key, "").strip()
    if configured:
        return configured
    found = shutil.which(default_name)
    return found or default_name


def _resolve_tmp_dir() -> Path:
    configured = os.getenv("PAWLENS_TMP_DIR", "").strip()
    if configured:
        return Path(configured)
    return Path(tempfile.gettempdir()) / "pawlens_tmp"


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    ffmpeg_bin: str
    ffprobe_bin: str
    tmp_dir: Path
    ai_mode: str
    enable_ollama: bool
    ollama_url: str
    ollama_model: str
    ollama_health_timeout_s: float
    ollama_chat_timeout_s: float
    openai_api_key: str
    openai_base_url: str
    openai_model: str
    openai_timeout_s: float
    max_upload_bytes: int = 150 * 1024 * 1024
    max_video_duration_s: float = 60.5
    max_audio_duration_s: float = 120.0
    max_image_pixels: int = 40_000_000
    min_image_dim: int = 64
    working_max_dim: int = 960
    ffprobe_timeout_s: float = 15.0
    ffmpeg_timeout_s: float = 45.0
    video_sample_fps: float = 3.0
    video_max_frames: int = 36
    upload_chunk_bytes: int = 1024 * 1024


def load_settings() -> Settings:
    return Settings(
        host=os.getenv("PAWLENS_HOST", "127.0.0.1"),
        port=int(os.getenv("PAWLENS_PORT", "8765")),
        ffmpeg_bin=_resolve_binary("PAWLENS_FFMPEG_BIN", "ffmpeg"),
        ffprobe_bin=_resolve_binary("PAWLENS_FFPROBE_BIN", "ffprobe"),
        tmp_dir=_resolve_tmp_dir(),
        ai_mode=os.getenv("PAWLENS_AI_MODE", "auto").strip().lower() or "auto",
        enable_ollama=os.getenv("PAWLENS_ENABLE_OLLAMA", "1").strip().lower() not in {"0", "false", "no"},
        ollama_url=os.getenv("PAWLENS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
        ollama_model=os.getenv("PAWLENS_OLLAMA_MODEL", "qwen3:30b-a3b").strip(),
        ollama_health_timeout_s=float(os.getenv("PAWLENS_OLLAMA_HEALTH_TIMEOUT_S", "2.0")),
        ollama_chat_timeout_s=float(os.getenv("PAWLENS_OLLAMA_CHAT_TIMEOUT_S", "20.0")),
        openai_api_key=os.getenv("PAWLENS_OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("PAWLENS_OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        openai_model=os.getenv("PAWLENS_OPENAI_MODEL", "gpt-4o-mini").strip(),
        openai_timeout_s=float(os.getenv("PAWLENS_OPENAI_TIMEOUT_S", "15.0")),
    )


def ensure_runtime_dirs(settings: Settings | None = None) -> Path:
    cfg = settings or load_settings()
    cfg.tmp_dir.mkdir(parents=True, exist_ok=True)
    return cfg.tmp_dir


def is_c_storage_clean() -> bool:
    """Verify no heavy AI caches/weights/playwright binaries pollute the repo or pinned system drive."""
    project_root = Path(__file__).resolve().parent.parent
    forbidden_project_dirs = [
        project_root / "hf_cache",
        project_root / "ollama_models",
        project_root / "pw_browsers",
    ]
    if any(p.exists() for p in forbidden_project_dirs):
        return False

    if os.name == "nt":
        c_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
        if c_pw.exists() and any(c_pw.iterdir()):
            return False

        for env_key in ("HF_HOME", "OLLAMA_MODELS", "PIP_CACHE_DIR", "PLAYWRIGHT_BROWSERS_PATH", "PAWLENS_TMP_DIR"):
            val = os.getenv(env_key, "").strip()
            if val and val.upper().startswith("C:"):
                return False

    return True


IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "bmp", "avif", "heic", "heif"}
VIDEO_EXTENSIONS = {"mp4", "mov", "webm", "avi", "mkv", "m4v"}
AUDIO_EXTENSIONS = {"wav", "mp3", "ogg", "m4a", "webm", "flac", "aac"}
SUPPORTED_MEDIA_FORMATS = sorted(IMAGE_EXTENSIONS | VIDEO_EXTENSIONS)
SUPPORTED_AUDIO_FORMATS = sorted(AUDIO_EXTENSIONS | VIDEO_EXTENSIONS)
