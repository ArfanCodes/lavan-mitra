"""Settings loaded from environment variables (and .env locally). Secrets never live in code."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"Missing required setting {name}. Add it to .env or the app settings.")
    return value


APP_ENV = os.environ.get("APP_ENV", "development")
IS_PROD = APP_ENV == "production"
DATA_GOV_API_KEY = os.environ.get("DATA_GOV_API_KEY", "")
SARVAM_API_KEY = os.environ.get("SARVAM_API_KEY", "")
SESSION_SECRET = _required("SESSION_SECRET")
FIELD_ENCRYPTION_KEY = _required("FIELD_ENCRYPTION_KEY")
DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "saltsense.db")))
AUDIO_CACHE_DIR = Path(os.environ.get("AUDIO_CACHE_DIR", str(BASE_DIR / "audio_cache")))
SESSION_MAX_AGE = 60 * 60 * 8  # 8 hours
