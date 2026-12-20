import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


def read_env():
    if not ENV_FILE.exists():
        ENV_FILE.write_text(f"SECRET_KEY={secrets.token_urlsafe(50)}\nBOT_TOKEN=\n", encoding="utf-8")
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    return {k.strip(): v.strip() for k, _, v in (line.partition("=") for line in lines if "=" in line and not line.startswith("#"))}


def option(name, default=""):
    return os.environ.get(name) or ENV.get(name) or default


ENV = read_env()
SECRET_KEY = option("SECRET_KEY")
BOT_TOKEN = option("BOT_TOKEN")
TELEGRAM_API = option("TELEGRAM_API", "https://api.telegram.org")
DEBUG = option("DEBUG") == "1"
ON_RENDER = bool(os.environ.get("RENDER"))
SITE = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
ADMIN_HOST = option("ADMIN_HOST", "0.0.0.0" if ON_RENDER else "127.0.0.1")
ADMIN_PORT = int(option("ADMIN_PORT", os.environ.get("PORT", "8000")))
ALLOWED_HOSTS = option("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") + ([SITE] if SITE else [])
CSRF_TRUSTED_ORIGINS = [o for o in option("CSRF_TRUSTED_ORIGINS").split(",") if o] + ([f"https://{SITE}"] if SITE else [])
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = ON_RENDER

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "django.contrib.humanize", "shop",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

DATA_DIR = Path(option("DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": DATA_DIR / "shop.sqlite3",
    # IMMEDIATE: a transaction that touches money takes the write lock before it reads the balance
    "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20, "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;"},
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [{"NAME": f"django.contrib.auth.password_validation.{n}"} for n in
                            ("MinimumLengthValidator", "CommonPasswordValidator", "NumericPasswordValidator")]

LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Tashkent"
USE_TZ = True
USE_THOUSAND_SEPARATOR = True
STATIC_URL = "static/"
WHITENOISE_USE_FINDERS = True
MEDIA_URL = "files/"
MEDIA_ROOT = Path(option("MEDIA_DIR", str(DATA_DIR / "media" if ON_RENDER else BASE_DIR / "media")))
FILE_UPLOAD_PERMISSIONS = None

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"line": {"format": "%(asctime)s %(levelname)s %(message)s"}},
    "handlers": {
        "screen": {"class": "logging.StreamHandler", "formatter": "line"},
        "file": {"class": "logging.handlers.RotatingFileHandler", "filename": DATA_DIR / "bot.log", "maxBytes": 2_000_000,
                 "backupCount": 3, "encoding": "utf-8", "formatter": "line", "delay": True},
    },
    "loggers": {"shop": {"handlers": ["screen", "file"], "level": "INFO"}, "django.request": {"handlers": ["file"], "level": "ERROR"}},
}
