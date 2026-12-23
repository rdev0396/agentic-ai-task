from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _load_or_create_secret(data_dir: Path) -> str:
    env_val = os.getenv("SESSION_SECRET", "").strip()
    if env_val and env_val != "change-me-to-a-random-long-secret":
        return env_val
    secret_file = data_dir / ".session_secret"
    data_dir.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return generated


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", str(BASE_DIR / "data"))).resolve())
    host: str = field(default_factory=lambda: _env("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("PORT", "8000")))

    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-flash-latest"))
    gemini_api_base_url: str = field(default_factory=lambda: _env("GEMINI_API_BASE_URL"))
    groq_api_key: str = field(default_factory=lambda: _env("GROQ_API_KEY"))
    groq_llm_model: str = field(default_factory=lambda: _env("GROQ_LLM_MODEL", "openai/gpt-oss-120b"))
    groq_whisper_model: str = field(default_factory=lambda: _env("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo"))
    groq_chat_url: str = field(default_factory=lambda: _env("GROQ_CHAT_URL"))
    groq_whisper_url: str = field(default_factory=lambda: _env("GROQ_WHISPER_URL"))
    openrouter_api_key: str = field(default_factory=lambda: _env("OPENROUTER_API_KEY"))
    openrouter_model: str = field(default_factory=lambda: _env("OPENROUTER_MODEL", "google/gemma-4-31b-it:free"))
    openrouter_chat_url: str = field(default_factory=lambda: _env("OPENROUTER_CHAT_URL"))

    mock_shop_api_url: str = field(default_factory=lambda: _env("MOCK_SHOP_API_URL"))
    sample_csv_image_url: str = field(default_factory=lambda: _env("SAMPLE_CSV_IMAGE_URL"))

    hf_token: str = field(default_factory=lambda: _env("HF_TOKEN"))
    hf_i2v_primary_space: str = field(default_factory=lambda: _env("HF_I2V_PRIMARY_SPACE", "Lightricks/ltx-video-distilled"))
    hf_i2v_fallback_space: str = field(default_factory=lambda: _env("HF_I2V_FALLBACK_SPACE", "multimodalart/wan2-1-fast"))
    i2v_timeout_seconds: int = field(default_factory=lambda: int(_env("I2V_TIMEOUT_SECONDS", "150")))

    elevenlabs_api_key: str = field(default_factory=lambda: _env("ELEVENLABS_API_KEY"))
    elevenlabs_voice_id: str = field(default_factory=lambda: _env("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"))
    edge_tts_voice: str = field(default_factory=lambda: _env("EDGE_TTS_VOICE", "en-US-AriaNeural"))

    max_video_seconds: float = field(default_factory=lambda: float(_env("MAX_VIDEO_SECONDS", "9.0")))
    max_video_credits: int = field(default_factory=lambda: int(_env("MAX_VIDEO_CREDITS", "3")))
    shot_i2v_seconds: float = field(default_factory=lambda: float(_env("SHOT_I2V_SECONDS", "3.0")))
    shot_i2v_credits: int = field(default_factory=lambda: int(_env("SHOT_I2V_CREDITS", "1")))

    provider_max_retries: int = field(default_factory=lambda: int(_env("PROVIDER_MAX_RETRIES", "2")))
    provider_backoff_base_sec: float = field(default_factory=lambda: float(_env("PROVIDER_BACKOFF_BASE_SEC", "0.5")))
    session_secret: str = ""

    def __post_init__(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.session_secret:
            self.session_secret = _load_or_create_secret(self.data_dir)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "autopilot.db"

    def brand_dir(self, brand_id: str) -> Path:
        safe = "".join(c for c in brand_id if c.isalnum() or c in ("-", "_"))
        if not safe or safe != brand_id:
            raise ValueError(f"Invalid brand_id: {brand_id}")
        target = (self.data_dir / "brands" / safe).resolve()
        if not target.is_relative_to((self.data_dir / "brands").resolve()):
            raise ValueError("Path traversal rejected")
        target.mkdir(parents=True, exist_ok=True)
        return target


settings = Settings()
