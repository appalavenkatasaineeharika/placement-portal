"""Application configuration.

All secrets and environment-specific values are read from environment
variables (loaded from the .env file). Nothing secret is hard-coded here.
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _database_uri() -> str:
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        db_path = BASE_DIR / "instance" / "placement.db"
        return "sqlite:///" + db_path.as_posix()
    # Some hosts still hand out the old "postgres://" scheme.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    """Settings shared by every environment."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or None

    # Database
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Uploads (stored outside /static so files are never publicly reachable)
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "uploads")
    MAX_UPLOAD_MB = _env_int("MAX_UPLOAD_MB", 5)
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_RESUME_EXTENSIONS = {"pdf", "docx"}
    MAX_RESUME_VERSIONS = 5  # newest versions kept per student; older ones are removed

    # Sessions and cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = False
    REMEMBER_COOKIE_DURATION = timedelta(days=7)

    # Authentication
    REQUIRE_EMAIL_VERIFICATION = _env_bool("REQUIRE_EMAIL_VERIFICATION", True)
    MAX_FAILED_LOGINS = 5
    LOCKOUT_MINUTES = 15
    VERIFY_TOKEN_MAX_AGE = 60 * 60 * 24  # seconds (24 hours)
    RESET_TOKEN_MAX_AGE = 60 * 60  # seconds (1 hour)

    # CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Email (SMTP)
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp-relay.brevo.com")
    MAIL_PORT = _env_int("MAIL_PORT", 587)
    MAIL_USE_TLS = _env_bool("MAIL_USE_TLS", True)
    MAIL_USE_SSL = _env_bool("MAIL_USE_SSL", False)
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME") or None
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD") or None
    MAIL_DEFAULT_SENDER_ADDRESS = os.environ.get("MAIL_DEFAULT_SENDER") or None
    MAIL_DEFAULT_SENDER_NAME = os.environ.get("MAIL_DEFAULT_SENDER_NAME", "Placement Cell")

    # AI providers
    AI_PROVIDER = (os.environ.get("AI_PROVIDER") or "gemini").strip().lower()
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY") or None
    ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or None
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    # Phase 6 AI behaviour. Every value can be changed in .env without touching code.
    AI_FEATURES_ENABLED = _env_bool("AI_FEATURES_ENABLED", True)
    AI_REQUEST_TIMEOUT = _env_int("AI_REQUEST_TIMEOUT", 60)        # seconds per provider call
    AI_MAX_RETRIES = _env_int("AI_MAX_RETRIES", 2)                 # extra tries for rate-limit / outage errors
    AI_MAX_INPUT_LENGTH = _env_int("AI_MAX_INPUT_LENGTH", 20000)   # characters of student text sent per request
    AI_MAX_OUTPUT_TOKENS = _env_int("AI_MAX_OUTPUT_TOKENS", 4000)  # upper bound on any single reply
    AI_MAX_RESPONSE_CHARS = _env_int("AI_MAX_RESPONSE_CHARS", 60000)
    AI_DAILY_LIMIT_PER_USER = _env_int("AI_DAILY_LIMIT_PER_USER", 30)    # administrator can change this on screen
    AI_HOURLY_LIMIT_PER_USER = _env_int("AI_HOURLY_LIMIT_PER_USER", 15)
    AI_MOCK_INTERVIEW_QUESTIONS = _env_int("AI_MOCK_INTERVIEW_QUESTIONS", 5)

    # Rate limiting
    RATELIMIT_DEFAULT = os.environ.get("RATELIMIT_DEFAULT", "200 per day;60 per hour")
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_ENABLED = True

    # Public address used in links inside notification emails (set this when deployed)
    SITE_URL = (os.environ.get("SITE_URL") or "http://127.0.0.1:5000").rstrip("/")
    ITEMS_PER_PAGE = _env_int("ITEMS_PER_PAGE", 10)

    # Logging
    LOG_DIR = str(BASE_DIR / "logs")
    BACKUP_DIR = str(BASE_DIR / "backups")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    # Requires the site to be served over HTTPS.
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key-not-for-real-use"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    # Tests must not depend on the developer's .env file.
    REQUIRE_EMAIL_VERIFICATION = True
    MAIL_USERNAME = None
    MAIL_PASSWORD = None
    MAIL_DEFAULT_SENDER_ADDRESS = None
    # Tests never talk to a real AI provider and never read the developer's keys.
    AI_PROVIDER = "anthropic"
    ANTHROPIC_API_KEY = None
    GEMINI_API_KEY = None
    AI_FEATURES_ENABLED = True
    AI_DAILY_LIMIT_PER_USER = 30
    AI_HOURLY_LIMIT_PER_USER = 15


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
