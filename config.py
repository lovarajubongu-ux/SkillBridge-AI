import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def normalize_database_url(value):
    if not value:
        return f"sqlite:///{BASE_DIR / 'instance' / 'skillbridge.db'}"

    value = value.strip()
    if value.startswith("postgres://"):
        value = "postgresql://" + value[len("postgres://"):]
    url = make_url(value)
    if url.get_backend_name() == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
        if url.host not in {"localhost", "127.0.0.1", "::1"} and "sslmode" not in url.query:
            url = url.update_query_dict({"sslmode": "require"})
    return url.render_as_string(hide_password=False)


def database_engine_options(database_uri, base_options=None):
    options = dict(base_options or {})
    options.setdefault("pool_pre_ping", True)
    options.setdefault("pool_recycle", 300)
    connect_args = dict(options.get("connect_args", {}))
    if make_url(database_uri).get_backend_name() == "postgresql":
        connect_args.setdefault("connect_timeout", 10)
    else:
        connect_args.pop("connect_timeout", None)
    if connect_args:
        options["connect_args"] = connect_args
    else:
        options.pop("connect_args", None)
    return options


class Config:
    APP_ENV = os.getenv("APP_ENV", "development")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    MIN_PASSWORD_LENGTH = 7
    SQLALCHEMY_DATABASE_URI = normalize_database_url(os.getenv("DATABASE_URL", ""))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 5 * 1024 * 1024))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    LLM_PROVIDER = os.getenv(
        "LLM_PROVIDER",
        "ollama" if os.getenv("AI_PROVIDER", "").strip().lower() == "ollama" else "gemini",
    ).strip().lower()
    LLM_FALLBACK_PROVIDERS = os.getenv("LLM_FALLBACK_PROVIDERS", "")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-helium")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    HUGGINGFACE_API_KEY = os.getenv("HUGGINGFACE_API_KEY", "")
    HUGGINGFACE_MODEL = os.getenv("HUGGINGFACE_MODEL", "")
    HUGGINGFACE_BASE_URL = os.getenv(
        "HUGGINGFACE_BASE_URL", "https://router.huggingface.co/v1"
    ).rstrip("/")
    HUGGINGFACE_ENABLED = os.getenv("HUGGINGFACE_ENABLED", "false").lower() == "true"
    HUGGINGFACE_ALLOW_PAID = os.getenv("HUGGINGFACE_ALLOW_PAID", "false").lower() == "true"
    AI_PROVIDER = LLM_PROVIDER
    AI_API_KEY = os.getenv("OPENAI_API_KEY", os.getenv("AI_API_KEY", ""))
    AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    AI_MODEL = os.getenv("AI_MODEL", "gpt-4.1-mini")
    SMTP_SERVER = os.getenv("SMTP_SERVER", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE", str(APP_ENV == "production")
    ).lower() == "true"
    RATELIMIT_DEFAULT = "200 per day;50 per hour"
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
