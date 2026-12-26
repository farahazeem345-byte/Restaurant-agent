"""Settings from environment variables / .env."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    model: str
    base_url: str | None
    data_dir: Path


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    return Settings(
        api_key=os.getenv("GROQ_API_KEY", "").strip(),
        model=os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b",
        base_url=os.getenv("GROQ_BASE_URL", "").strip() or None,
        data_dir=Path(os.getenv("DATA_DIR", "").strip() or ROOT / "data"),
    )
