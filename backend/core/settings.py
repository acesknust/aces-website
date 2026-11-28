"""
Django settings for core project.
"""

from pathlib import Path
import os
from datetime import timedelta

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get('DEBUG', 'False') == 'True'

SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY and not DEBUG:
    raise ValueError("SECRET_KEY environment variable is required in production.")
elif not SECRET_KEY:
    SECRET_KEY = 'django-insecure-3=n18lj@f2ae3sbuap&k=$1$)(mfu7o8#thg5)h^$v2!acwvqn'
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')]
# Always allow DigitalOcean app domains in production
if not DEBUG:
    ALLOWED_HOSTS += ['.ondigitalocean.app']
    if '*' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append('*')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Local Apps
    'users.apps.UsersConfig',
    'scholarship.apps.ScholarshipConfig',
    'event.apps.EventConfig',
    'shop.apps.ShopConfig',
    'executives.apps.ExecutivesConfig',
    'courses.apps.CoursesConfig',
    'staff.apps.StaffConfig',
    'payment_logs.apps.PaymentLogsConfig',  # Webhook audit trail
    'student_businesses.apps.StudentBusinessesConfig',
    'nominations.apps.NominationsConfig',

    # Celery Beat — scheduled tasks (auto-expire pending orders, etc.)
    'django_celery_beat',
    'django_celery_results',

    # Third party
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'storages',  # Required for DigitalOcean Spaces
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [ BASE_DIR / 'templates' ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

import dj_database_url
import sys

# Database Configuration
#
# Production runs SQLite on a Fly.io persistent volume, configured via
# SQLITE_DB_PATH (e.g. /data/db.sqlite3). The volume is what makes this safe:
# without it the database file disappears on every deploy.
#
# SQLite is workable here only because write volume is tiny. Keep every process
# that touches the DB (web, Celery worker, and Celery beat — beat uses the
# DB-backed scheduler and results are stored via django-db) on ONE machine with
# the volume attached. Do not scale to multiple Machines.
#
# PostgreSQL is still supported: set DATABASE_URL and it takes effect unless
# SQLITE_DB_PATH is also set.

IS_BUILD_PHASE = 'collectstatic' in sys.argv or 'migrate' in sys.argv

SQLITE_DB_PATH = os.environ.get('SQLITE_DB_PATH')
DATABASE_URL = os.environ.get('DATABASE_URL')

SQLITE_OPTIONS = {
    # Wait for the write lock instead of raising "database is locked".
    'timeout': 20,
    # WAL lets readers proceed while a writer holds the lock. Durability is left
    # at SQLite's default (synchronous=FULL) since write volume is negligible.
    'init_command': 'PRAGMA journal_mode=WAL;',
    # Take the write lock up front, otherwise two deferred transactions that
    # both try to upgrade deadlock and SQLite fails fast with "database is locked".
    'transaction_mode': 'IMMEDIATE',
}


def sqlite_database(name):
    db_path = Path(name).expanduser()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(db_path),
            'OPTIONS': dict(SQLITE_OPTIONS),
        }
    }


if SQLITE_DB_PATH:
    DATABASES = sqlite_database(SQLITE_DB_PATH)
    print(f"DATABASE MODE: SQLite ({SQLITE_DB_PATH})")
elif DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            ssl_require=True
        )
    }
    print("DATABASE MODE: PostgreSQL (DATABASE_URL)")
elif DEBUG or IS_BUILD_PHASE:
    # Local development and build phase keep using a repo-local file.
    DATABASES = sqlite_database(BASE_DIR / 'db.sqlite3')
    print("DATABASE MODE: Development (SQLite)")
else:
    raise Exception(
        "FATAL: no database configured. Set SQLITE_DB_PATH to a file on a "
        "persistent volume (e.g. /data/db.sqlite3), or set DATABASE_URL to "
        "use PostgreSQL."
    )

AUTH_PASSWORD_VALIDATORS = [
    { 'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator', },
    { 'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', },
    { 'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator', },
    { 'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator', },
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = (os.path.join(BASE_DIR, 'static'),)
# STATICFILES_STORAGE is deprecated in Django 4.2+, handled via STORAGES below

# =============================================================================
# Cloud Storage Configuration (S3-compatible: Cloudflare R2 / DO Spaces / AWS)
# =============================================================================
# Enable cloud storage in production by setting USE_CLOUD_STORAGE=True
# Supports Cloudflare R2 (recommended), DigitalOcean Spaces, or any S3-compatible service.
#
# Required env vars when enabled:
#   S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET_NAME, S3_ENDPOINT_URL
#   S3_PUBLIC_URL  (the public-facing URL for serving files)
#
# For Cloudflare R2:
#   S3_ENDPOINT_URL = https://<account-id>.r2.cloudflarestorage.com
#   S3_PUBLIC_URL   = https://pub-<hash>.r2.dev  (or your custom domain)
# =============================================================================

USE_CLOUD_STORAGE = (
    os.environ.get('USE_CLOUD_STORAGE', 
    os.environ.get('USE_SPACES', 'False'))  # backward compat
).strip().lower() in ['true', '1', 'yes']

if USE_CLOUD_STORAGE:
    # Credentials (with backward-compat fallbacks for old SPACES_* names)
    AWS_ACCESS_KEY_ID = os.environ.get('S3_ACCESS_KEY', os.environ.get('SPACES_ACCESS_KEY'))
    AWS_SECRET_ACCESS_KEY = os.environ.get('S3_SECRET_KEY', os.environ.get('SPACES_SECRET_KEY'))
    AWS_STORAGE_BUCKET_NAME = os.environ.get('S3_BUCKET_NAME', os.environ.get('SPACES_BUCKET_NAME', 'aces-media'))
    AWS_S3_ENDPOINT_URL = os.environ.get('S3_ENDPOINT_URL', '').rstrip('/')
    AWS_S3_REGION_NAME = os.environ.get('S3_REGION', 'us-east-1')  # us-east-1 is the safest fallback for boto3 signature v4

    # Public URL for serving files (R2 public domain or custom domain)
    S3_PUBLIC_URL = os.environ.get('S3_PUBLIC_URL', '')

    # S3 settings
    AWS_S3_OBJECT_PARAMETERS = {'CacheControl': 'max-age=86400'}
    AWS_DEFAULT_ACL = None  # R2 does not support ACLs
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = False
    AWS_S3_SIGNATURE_VERSION = 's3v4'  # Required for R2
    AWS_S3_ADDRESSING_STYLE = 'path'   # Highly recommended for R2 to prevent TLS/DNS issues

    # Use custom domain for serving files if provided
    if S3_PUBLIC_URL:
        AWS_S3_CUSTOM_DOMAIN = S3_PUBLIC_URL.replace('https://', '').rstrip('/')

    # Storage backend (Django 4.2+ uses STORAGES)
    STORAGES = {
        "default": {"BACKEND": "storages.backends.s3boto3.S3Boto3Storage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
    MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/" if S3_PUBLIC_URL else f"{AWS_S3_ENDPOINT_URL}/{AWS_STORAGE_BUCKET_NAME}/"
    print(f"MEDIA STORAGE: Cloud Storage ({AWS_STORAGE_BUCKET_NAME} via {AWS_S3_ENDPOINT_URL})")
else:
    # Local development: use filesystem
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
    MEDIA_URL = '/media/'
    MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
    print("MEDIA STORAGE: Local Filesystem")

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'users.CustomUser'

# File upload limits — allow product images up to 10MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024   # 10 MB (default 2.5 MB)
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024     # 5 MB before streaming to disk

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
    # Rate Limiting — prevents brute-force on login, coupon guessing, order spam
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '30/minute',     # Anonymous users: 30 requests/min
        'user': '60/minute',     # Authenticated users: 60 requests/min
    },
}

CORS_ALLOWED_ORIGINS = [origin.strip() for origin in os.environ.get('CORS_ALLOWED_ORIGINS', 'http://localhost:3000').split(',')]
CORS_ALLOW_ALL_ORIGINS = os.environ.get('CORS_ALLOW_ALL_ORIGINS', 'False') == 'True' or not DEBUG  # Allow all in production for public API
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', 'http://localhost:3000').split(',')]

# Public URL of the storefront, used for payment-provider redirects (e.g. Paystack callback)
FRONTEND_URL = os.environ.get(
    'FRONTEND_URL',
    CORS_ALLOWED_ORIGINS[0] if CORS_ALLOWED_ORIGINS else 'http://localhost:3000'
).rstrip('/')
# Always trust DigitalOcean app domains for CSRF
if not DEBUG:
    CSRF_TRUSTED_ORIGINS += ['https://*.ondigitalocean.app']

SIMPLE_JWT = {
     'ACCESS_TOKEN_LIFETIME': timedelta(minutes=10),
     'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
     'ROTATE_REFRESH_TOKENS': True,
     'BLACKLIST_AFTER_ROTATION': True
}

PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY')
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY')
# Local-only: simulate a successful Paystack checkout without keys or network.
# Never enabled in production (the view also requires DEBUG).
PAYSTACK_MOCK_MODE = os.environ.get('PAYSTACK_MOCK_MODE', 'False').lower() in ('1', 'true', 'yes')

# Email Configuration (SMTP)
# Override with EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend locally
# to test payment flows without real SMTP credentials.
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL') or EMAIL_HOST_USER or 'no-reply@localhost'
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL') or EMAIL_HOST_USER or 'no-reply@localhost'

# =============================================================================
# Logging Configuration — persistent error logs
# =============================================================================
LOG_DIR = os.path.join(BASE_DIR, 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': os.path.join(LOG_DIR, 'django.log'),
            'maxBytes': 5 * 1024 * 1024,  # 5 MB
            'backupCount': 3,
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'WARNING',
        },
        'shop': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'payment_logs': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'shop.tasks': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# =============================================================================
# Celery Configuration
# Uses Redis as broker and result backend (redis is already in requirements).
# REDIS_URL must be set in production environment variables.
# =============================================================================
import ssl as _ssl

REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = 'django-db'  # Stores results in DB via django-celery-results
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE  # Match Django's timezone (UTC)
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'

# redis 6.x changed SSL defaults: rediss:// URLs now require explicit cert config.
# Without this, the Celery worker crashes at startup with no logs on DigitalOcean.
# The connection is still fully TLS-encrypted; we only skip CA chain verification
# (acceptable for backend-to-managed-Redis traffic inside DigitalOcean's network).
if REDIS_URL.startswith('rediss://'):
    CELERY_BROKER_USE_SSL = {'ssl_cert_reqs': _ssl.CERT_NONE}
    CELERY_REDIS_BACKEND_USE_SSL = {'ssl_cert_reqs': _ssl.CERT_NONE}

# =============================================================================
# Celery Beat Schedule — Periodic Tasks
# NOTE: Uses timedelta (already imported at top) instead of crontab to avoid
# importing from Celery at settings-parse time, which can fail during builds.
# =============================================================================

CELERY_BEAT_SCHEDULE = {
    # Auto-expire PENDING orders older than 24 hours.
    # Runs every 60 minutes. Using timedelta avoids importing crontab at
    # module load time, which can cause startup failures if Celery is absent.
    'expire-pending-orders-hourly': {
        'task': 'shop.expire_pending_orders',
        'schedule': timedelta(hours=1),
    },
}

# =============================================================================
# Production Security Settings
# =============================================================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
