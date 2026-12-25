import os, sys
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
_local = BASE_DIR / ".env.local"  # ishga_tushir.py yozadi, faqat kompyuterda sinash uchun
if _local.exists() and "test" not in sys.argv:
    for _line in _local.read_text().splitlines():
        if "=" in _line and not _line.startswith("#"):
            os.environ.setdefault(*_line.split("=", 1))
env = os.environ.get
flag = lambda k, d="0": env(k, d).lower() in ("1", "true", "yes")

DEBUG = flag("DEBUG")
SECRET_KEY = env("SECRET_KEY", "")
FIELD_KEY = env("FIELD_KEY", "")  # 2FA sirlarini shifrlash uchun, SECRET_KEY dan alohida
if not SECRET_KEY or not FIELD_KEY:
    if not (DEBUG or "test" in sys.argv):
        raise ImproperlyConfigured("SECRET_KEY va FIELD_KEY muhit o'zgaruvchilari shart")
    SECRET_KEY = SECRET_KEY or "dev-only-not-for-production-dev-only-not-for-production"
    FIELD_KEY = FIELD_KEY or "dev-only-field-key"

BOT_TOKEN, BOT_USERNAME = env("BOT_TOKEN", ""), env("BOT_USERNAME", "").lstrip("@")
BOT_SECRET = env("BOT_SECRET", "")  # webhook haqiqatan Telegramdan kelganini tekshiradi
BOT_API = env("BOT_API", "https://api.telegram.org")
if not DEBUG and "test" not in sys.argv and not (BOT_TOKEN and BOT_USERNAME and len(BOT_SECRET) >= 24):
    raise ImproperlyConfigured("BOT_TOKEN, BOT_USERNAME va BOT_SECRET (kamida 24 belgi) shart")

ALLOWED_HOSTS = [h for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
CSRF_TRUSTED_ORIGINS = [o for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "accounts", "bounty",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.IndexRedirect",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.middleware.CSPMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

if env("DB_NAME"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "NAME": env("DB_NAME"), "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"), "HOST": env("DB_HOST", "db"), "PORT": env("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Cheklovlar barcha gunicorn jarayonlari uchun umumiy bo'lishi kerak, shuning uchun bazada
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_table"}}

AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.StrictSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_RATES": {"register": "30/hour", "code": "30/hour", "login_ip": "30/hour", "login_email": "10/hour", "mail": "10/hour", "identity": "10/hour", "write": "200/hour", "staff": "1000/hour", "cert": "15/hour"},
    "NUM_PROXIES": int(env("NUM_PROXIES", "0")),  # Caddy/Nginx ortida: 1, Cloudflare + Caddy: 2
}

DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024  # hisobotdagi 3 ta rasm

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_TZ = True
# Pasport va yuz rasmlari: shifrlangan, veb orqali ochilmaydigan papkada
PRIVATE_ROOT = Path(env("PRIVATE_ROOT", str(BASE_DIR / "private")))
CYBER_API = env("CYBER_API", "")  # SHATS CYBER ichki manzili, masalan http://shats-cyber:3000/partner
CYBER_KEY = env("CYBER_KEY", "")
CYBER_URL = env("CYBER_URL", "https://cyber.shats.uz")  # odamlar ochadigan manzil
IDENTITY_KEEP_DAYS = int(env("IDENTITY_KEEP_DAYS", "30"))  # tasdiqdan keyin rasmlar shuncha kun saqlanadi

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_ROOT = BASE_DIR / "web"
WHITENOISE_MAX_AGE = 86400

SITE_NAME = "SHATS Bug Bounty"
DEFAULT_FROM_EMAIL = env("EMAIL_FROM", "SHATS <noreply@localhost>")
if env("EMAIL_HOST"):
    EMAIL_HOST, EMAIL_PORT = env("EMAIL_HOST"), int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER, EMAIL_HOST_PASSWORD = env("EMAIL_USER", ""), env("EMAIL_PASSWORD", "")
    EMAIL_USE_TLS, EMAIL_TIMEOUT = True, 10
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG and "test" not in sys.argv:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = flag("SSL_REDIRECT", "1")
    SECURE_HSTS_SECONDS = int(env("HSTS_SECONDS", "3600"))
    if flag("BEHIND_PROXY"):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
