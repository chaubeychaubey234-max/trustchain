"""
TrustChain settings.

Every secret and environment-specific value comes from environment variables
(loaded from backend/.env when present). See .env.example for the full list.
"""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
import os
import sys

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

TESTING = "test" in sys.argv[1:2] or os.getenv("TRUSTCHAIN_TESTING") == "1"


def env(name, default=None):
    return os.getenv(name, default)


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or TESTING:
        # Development-only fallback so the project runs out of the box.
        SECRET_KEY = "dev-only-insecure-key-change-me-in-backend-env-file"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "accounts",
    "wallet",
    "transactions",
    "blockchain",
    "explorer",
    "smartcontracts",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "trustchain.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "trustchain.wsgi.application"

# --- Database -------------------------------------------------------------
# SQLite by default (zero setup). Set DB_ENGINE=postgresql to use PostgreSQL.
if env("DB_ENGINE", "sqlite").lower() in {"postgres", "postgresql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("POSTGRES_DB", "trustchain"),
            "USER": env("POSTGRES_USER", "postgres"),
            "PASSWORD": env("POSTGRES_PASSWORD", ""),
            "HOST": env("POSTGRES_HOST", "127.0.0.1"),
            "PORT": env("POSTGRES_PORT", "5432"),
            "ATOMIC_REQUESTS": False,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / env("SQLITE_PATH", "db.sqlite3"),
            # IMMEDIATE takes the write lock when a transaction starts, so concurrent
            # writers wait (up to "timeout" seconds) instead of failing with
            # "database is locked" when a read-then-write transaction upgrades its lock.
            "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE"},
            # File-based test database: an in-memory shared-cache database uses
            # table-level locks that fail instantly, so concurrency tests would not
            # exercise the same locking behaviour as the real db.sqlite3 file.
            "TEST": {"NAME": BASE_DIR / "test_db.sqlite3"},
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- REST framework / JWT -------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("accounts.authentication.TrustChainJWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "api.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "api.exceptions.exception_handler",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/min",
        "user": "1200/min",
        "auth": "20/min",
        "faucet": "10/min",
        "heavy": "60/min",
    },
}
if TESTING:
    REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = ()

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(env("JWT_ACCESS_MINUTES", "30"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(env("JWT_REFRESH_DAYS", "1"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

# --- TrustChain simulation ledger -----------------------------------------
SIM_CHAIN_ID = env("SIM_CHAIN_ID", "trustchain-sim-1")
# Proof-of-Work difficulty in leading zero bits (hash <= target). 22 bits is about
# 4 million hashes per block (a few seconds); each +1 doubles the work.
MINING_DIFFICULTY = min(max(int(env("MINING_DIFFICULTY", "22")), 1), 64)
BLOCK_REWARD = Decimal(env("BLOCK_REWARD", "50"))
MAX_TRANSACTIONS_PER_BLOCK = int(env("MAX_TRANSACTIONS_PER_BLOCK", "10"))
# scrypt cost parameters used to encrypt wallet private keys with the user's password.
WALLET_SCRYPT_N = int(env("WALLET_SCRYPT_N", str(2**15)))
WALLET_KEY_PEPPER = env("WALLET_KEY_PEPPER", "")

# --- Ethereum (Ganache) integration ---------------------------------------
ETH_RPC_URL = env("ETH_RPC_URL", "http://127.0.0.1:8545")
ETH_RPC_TIMEOUT = float(env("ETH_RPC_TIMEOUT", "5"))
ETH_EXPECTED_CHAIN_ID = int(env("ETH_EXPECTED_CHAIN_ID", "1337"))
# Optional: sign backend transactions locally. When empty, the first unlocked
# Ganache account is used (development only).
ETH_OPERATOR_PRIVATE_KEY = env("ETH_OPERATOR_PRIVATE_KEY", "")
MYCOIN_CONTRACT_ADDRESS = env("MYCOIN_CONTRACT_ADDRESS", "")
REGISTRY_CONTRACT_ADDRESS = env("REGISTRY_CONTRACT_ADDRESS", "")
MYCOIN_INITIAL_SUPPLY = int(env("MYCOIN_INITIAL_SUPPLY", "1000000"))
TOKEN_FAUCET_AMOUNT = int(env("TOKEN_FAUCET_AMOUNT", "100"))
TOKEN_FAUCET_COOLDOWN_SECONDS = int(env("TOKEN_FAUCET_COOLDOWN_SECONDS", "300"))
ETH_RECEIPT_TIMEOUT = float(env("ETH_RECEIPT_TIMEOUT", "15"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "trustchain": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    },
}

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

if TESTING:
    # Fast, deterministic settings for the automated test suite.
    WALLET_SCRYPT_N = 2**10
    MINING_DIFFICULTY = 8
    ETH_RPC_URL = "tester://"
    MYCOIN_CONTRACT_ADDRESS = ""
    REGISTRY_CONTRACT_ADDRESS = ""
    ETH_OPERATOR_PRIVATE_KEY = ""
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    LOGGING["loggers"]["trustchain"]["level"] = "WARNING"
