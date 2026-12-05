import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "allauth.usersessions",
    "simple_history",
    "characters",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "characters.middleware.SiteLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    "characters.middleware.AdminTwoFactorMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "characters.context_processors.data_release",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("DATABASE_HOST", "db"),
        "PORT": os.environ.get("DATABASE_PORT", "5432"),
        "NAME": os.environ.get("DATABASE_NAME", "fungalcharacters"),
        "USER": os.environ.get("DATABASE_USER", "fungalcharacters"),
        "PASSWORD": os.environ.get("DATABASE_PASSWORD", ""),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
# Interface languages (docs/I18N_PLAN.md, docs/TRANSLATING.md).
# LANGUAGES: every language being translated (translators can preview it from the "Help translate" page).
# PUBLISHED_LANGUAGES: the ones offered in the language menu and matched to visitors' browsers.
# Add a code to PUBLISHED_LANGUAGES when Will decides its translation is ready.
LANGUAGES = [
    ("en", "English"),
    ("es", "Español"),
    ("th", "ไทย"),
    ("pt-br", "Português (Brasil)"),
    ("fr", "Français"),
]
PUBLISHED_LANGUAGES = [c for c in os.environ.get("PUBLISHED_LANGUAGES", "en").split(",") if c]
# Where volunteers translate the website's words (e.g. a Weblate project). Empty until it is set up.
TRANSLATION_PLATFORM_URL = os.environ.get("TRANSLATION_PLATFORM_URL", "")
# The one official address, used for canonical links, the sitemap and structured data.
SITE_URL = "https://fungalcharacters.org"
# Bing Webmaster Tools ownership check (meta tag on every page; Will, 2026-11-27). Keep: Bing re-checks it.
BING_SITE_VERIFICATION = "0C05660B5F5CD5F88D6752F9599D14B0"
# Zenodo DOIs of the data releases (docs/RELEASING.md, step 6): version -> DOI.
RELEASE_DOIS = {"1.1.0": "10.5281/zenodo.24591614", "1.2.0": "10.5281/zenodo.24655972", "1.3.0": "10.5281/zenodo.24657256",
                "1.4.0": "10.5281/zenodo.24723877", "1.5.0": "10.5281/zenodo.24732736",
                "1.6.0": "10.5281/zenodo.24876542"}
# Zenodo concept DOI: always resolves to the newest release (cite this for "the dataset").
DATA_CONCEPT_DOI = "10.5281/zenodo.24591613"
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# ---------- accounts (django-allauth) ----------
# Sign-up needs a verified email address (used for password resets and notices).
ACCOUNT_LOGIN_METHODS = {"username", "email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
# Adds the required agreement to the contribution terms (CC0) and records it.
ACCOUNT_SIGNUP_FORM_CLASS = "characters.forms.SignupExtraForm"
ACCOUNT_FORMS = {"signup": "characters.signup_form.SiteSignupForm", "login": "characters.signup_form.SiteLoginForm"}  # agreement checkbox last
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_CONFIRM_EMAIL_ON_GET = False
ACCOUNT_EMAIL_NOTIFICATIONS = True          # tell users when their password or email changes
# Anti-bot (Will, 2026-11-26, after bots signed up with strangers' email addresses):
# - A honeypot field: bots fill it in and get a fake "check your email" page; no account is made and no email sent.
#   allauth only moves it off-screen; site.css hides it with display:none, so screen readers and keyboards never meet it.
# - Tighter rate limits (allauth defaults are per minute); nginx also limits POSTs to these pages
#   (deploy/nginx_fungalcharacters.conf).
ACCOUNT_SIGNUP_FORM_HONEYPOT_FIELD = "website"
ACCOUNT_RATE_LIMITS = {
    "signup": "5/h/ip",
    "reset_password": "5/h/ip,3/h/key",
}
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Fungal Characters] "
ACCOUNT_DEFAULT_HTTP_PROTOCOL = os.environ.get("SITE_PROTOCOL", "http")
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = False
ACCOUNT_LOGIN_ON_PASSWORD_RESET = True   # signed in right after setting a password (Will, 2026-12-01)
# Two-factor sign-in: authenticator app (TOTP) with one-time recovery codes.
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]
MFA_TOTP_ISSUER = "Fungal Characters"
USERSESSIONS_TRACK_ACTIVITY = True

# ---------- email ----------
# Development: Mailpit (docker compose service "mail"); its inbox is at http://localhost:8025/.
# Production: the sending service's SMTP settings, from environment variables.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "mail")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS") == "1"
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL") == "1"
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Fungal Characters <no-reply@fungalcharacters.org>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
ADMINS = [("Admin", a) for a in os.environ.get("DJANGO_ADMINS", "").split(",") if a]

# ---------- static files ----------
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# ---------- production security (on when DEBUG is off) ----------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "3600"))
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o]
    # One proxy (nginx) in front: allauth takes the visitor's address from the last X-Forwarded-For entry,
    # which nginx appends ($proxy_add_x_forwarded_for). Used for rate limits and the signed-in devices list.
    ALLAUTH_TRUSTED_PROXY_COUNT = 1

# Error reports never include passwords, codes or keys from submitted forms (characters/reporting.py).
DEFAULT_EXCEPTION_REPORTER_FILTER = "characters.reporting.HideSecretsFilter"

# Shared by all server processes: rate limits (allauth sign-in limits, "Needs review" limit) count correctly.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_table"}}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

# Photo descriptions (characters/describe.py): the API key is read from a file, never from the environment or git.
ANTHROPIC_KEY_FILE = os.environ.get("ANTHROPIC_KEY_FILE", "/run/secrets/anthropic_key")
UPLOADS_DIR = os.environ.get("UPLOADS_DIR", str(BASE_DIR / "uploads"))
DESCRIBE_ENABLED = os.environ.get("DESCRIBE_ENABLED", "0") == "1"
# Proposals (Will, 2026-11-30). The photo flag was approved on 2026-12-01 (RELEASE_PHOTO_FLAG_AND_SCHEMA on live):
# show the schema proposal on the Downloads and API pages (and the photo flag, marked as a proposal, on All on one
# page); RELEASE_PHOTO_FLAG_AND_SCHEMA: the flag is approved and public: releases carry it and the schema files, and
# All on one page and the live CSV/JSON show it.
# The site owner (Will): the only one who adds or removes site admins, and whose account other admins cannot change.
SITE_OWNER_USERNAME = os.environ.get("SITE_OWNER_USERNAME", "will")
RELEASE_PHOTO_FLAG_AND_SCHEMA = os.environ.get("RELEASE_PHOTO_FLAG_AND_SCHEMA", "0") == "1"
# Describe -> iNaturalist / Mushroom Observer (Will, 2026-11-30): built, switched off.
# Stage A: copy-and-paste notes after the collector has checked every value. Stage B: post to iNaturalist
# observation fields, one observation at a time, by the person pressing the button (needs Will's app registration).
INAT_NOTES_ENABLED = os.environ.get("INAT_NOTES_ENABLED", "0") == "1"
INAT_POSTING_ENABLED = os.environ.get("INAT_POSTING_ENABLED", "0") == "1"
INAT_CLIENT_ID = os.environ.get("INAT_CLIENT_ID", "")
INAT_CLIENT_SECRET_FILE = os.environ.get("INAT_CLIENT_SECRET_FILE", "/run/secrets/inat_client_secret")
# {character code: iNaturalist observation field id}; characters not listed are not posted.
INAT_FIELDS = {code: int(field) for code, field in
               (pair.split(":") for pair in os.environ.get("INAT_FIELDS", "").split(",") if ":" in pair)}
DESCRIBE_CREDIT_DAY = int(os.environ.get("DESCRIBE_CREDIT_DAY", "11"))           # the API credit renews on the 11th
DESCRIBE_MONTH_LIMIT_USD = float(os.environ.get("DESCRIBE_MONTH_LIMIT_USD", "95"))  # of the $100 monthly credit
