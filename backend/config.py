import os
import secrets
from pathlib import Path
from dotenv import dotenv_values, load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_DIR / ".env"
DOTENV_VALUES = dotenv_values(ENV_FILE)
load_dotenv(dotenv_path=ENV_FILE, override=False)


def _setting(name, default=""):
    process_value = os.environ.get(name, "").strip()
    if process_value:
        return process_value
    file_value = DOTENV_VALUES.get(name)
    return str(file_value).strip() if file_value is not None else default


class Config:
    ENVIRONMENT = _setting("ENVIRONMENT", "development").lower()
    SECRET_KEY = _setting("SECRET_KEY")
    if ENVIRONMENT == "production" and len(SECRET_KEY) < 32:
        raise RuntimeError("SECRET_KEY must be set to a secure value of at least 32 characters in production.")
    if not SECRET_KEY:
        SECRET_KEY = secrets.token_hex(32)

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ENVIRONMENT == "production"
    WTF_CSRF_TIME_LIMIT = int(_setting("WTF_CSRF_TIME_LIMIT", "3600"))
    RATELIMIT_STORAGE_URI = _setting("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_DEFAULT = ["200 per day", "60 per hour"]
    DATABASE_PATH = _setting("DATABASE_PATH", str(PROJECT_DIR / "persona_ai.db"))
    if not os.path.isabs(DATABASE_PATH):
        DATABASE_PATH = str(PROJECT_DIR / DATABASE_PATH)
    OPENAI_API_KEY = _setting("OPENAI_API_KEY")
    OPENAI_MODEL = _setting("OPENAI_MODEL", "gpt-4o-mini")
    OPENAI_BASE_URL = _setting("OPENAI_BASE_URL", "https://api.openai.com/v1")

    GEMINI_API_KEY = _setting("GEMINI_API_KEY")
    GEMINI_MODEL = _setting("GEMINI_MODEL", "gemini-2.0-flash")
    GEMINI_BASE_URL = _setting(
        "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    )

    @classmethod
    def get_ai_mode(cls):
        if cls.OPENAI_API_KEY:
            return {"mode": "live", "provider": "OpenAI", "model": cls.OPENAI_MODEL}
        if cls.GEMINI_API_KEY:
            return {"mode": "live", "provider": "Gemini", "model": cls.GEMINI_MODEL}
        return {"mode": "demo", "provider": "StudyMate-AI Demo Engine", "model": "Rule + Memory Engine"}
