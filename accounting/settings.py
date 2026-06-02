# accounting/settings.py
from pathlib import Path
from decouple import config
import sys
import os

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # اینها فقط برای type checking IDE هستند
    import django_redis  # noqa
    import celery  # noqa
    import django_celery_beat  # noqa
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ============================================
# تنظیمات پایه
# ============================================
SECRET_KEY = config('SECRET_KEY', default='django-insecure-default-key-for-dev')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='localhost,127.0.0.1').split(',')

# تشخیص محیط (محلی vs لیارا)
IS_PRODUCTION = config('IS_PRODUCTION', default=False, cast=bool)

# ============================================
# Internationalization (تعریف TIME_ZONE قبل از استفاده)
# ============================================
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True
LANGUAGE_CODE = 'fa-ir'

# ============================================
# Application definition
# ============================================
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'drf_dynamic_fields',
    
    'core',
    'Users',
    'Salons',
    'Services',
    'Staff',
    'Customers.apps.CustomersConfig',
    'Communications',
    'Subscriptions',
    
    'django_filters',
    'django_extensions',
    ]

# ✅ اضافه کردن اپ‌های celery فقط در صورتی که پکیج نصب شده باشد
try:
    import django_celery_beat  # noqa
    INSTALLED_APPS.append('django_celery_beat')
except ImportError:
    pass

# ============================================
# REST Framework
# ============================================
REST_FRAMEWORK = {
    'EXCEPTION_HANDLER': 'core.views.custom_exception_handler',
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'Users.authentication.JWTAuthentication',
        'Users.authentication.TemporaryTokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

# تنظیمات JWT
JWT_SETTINGS = {
    'ACCESS_TOKEN_LIFETIME': config('JWT_ACCESS_TOKEN_LIFETIME', default=1440, cast=int),
    'REFRESH_TOKEN_LIFETIME': config('JWT_REFRESH_TOKEN_LIFETIME', default=43200, cast=int),
}

# OTP و SMS Settings
SMS_API_KEY = config('SMS_API_KEY', default='')
ZARINPAL_MERCHANT_ID = config('ZARINPAL_MERCHANT_ID', default='')

# ============================================
# Middleware
# ============================================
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

CORS_ALLOWED_ORIGINS = config('CORS_ALLOWED_ORIGINS', default='http://localhost:3000').split(',')
CORS_ALLOW_CREDENTIALS = True

ROOT_URLCONF = 'accounting.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'accounting.wsgi.application'
AUTH_USER_MODEL = 'Users.User'

# ============================================
# Password validation
# ============================================
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ============================================
# Database
# ============================================
# accounting/settings.py - قسمت Database

if DEBUG:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': config('DATABASE_ENGINE', default='django.db.backends.postgresql'),
            'NAME': config('DATABASE_NAME', default='postgres'),
            'USER': config('DATABASE_USER', default='postgres'),
            'PASSWORD': config('DATABASE_PASSWORD', default=''),
            'HOST': config('DATABASE_HOST', default='localhost'),
            'PORT': config('DATABASE_PORT', default='5432'),
        }
    }

# ============================================
# Static & Media files
# ============================================
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

MEDIA_URL = '/media/'
if DEBUG:
    MEDIA_ROOT = BASE_DIR / 'media'
else:
    MEDIA_ROOT = '/code/media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ============================================
# Redis Configuration (یک بار تعریف شود)
# ============================================
if IS_PRODUCTION or not DEBUG:
    REDIS_URL = config('REDIS_URL', default='redis://localhost:6379/0')
else:
    REDIS_URL = None

# ============================================
# Cache & Redis (شرطی - فقط در صورت نصب بودن)
# ============================================
try:
    import django_redis  # noqa
    if IS_PRODUCTION or not DEBUG:
        CACHES = {
            'default': {
                'BACKEND': 'django_redis.cache.RedisCache',
                'LOCATION': REDIS_URL,
                'OPTIONS': {'CLIENT_CLASS': 'django_redis.client.DefaultClient'},
            }
        }
    else:
        CACHES = {
            'default': {
                'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            }
        }
except ImportError:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }

# ============================================
# Celery (شرطی - فقط در صورت نصب بودن)
# ============================================
try:
    import celery  # noqa
    
    if IS_PRODUCTION or not DEBUG:
        CELERY_BROKER_URL = REDIS_URL
        CELERY_RESULT_BACKEND = REDIS_URL
        CELERY_ACCEPT_CONTENT = ['application/json']
        CELERY_TASK_SERIALIZER = 'json'
        CELERY_RESULT_SERIALIZER = 'json'
        CELERY_TIMEZONE = TIME_ZONE
        
        try:
            import django_celery_beat  # noqa
            CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'
        except ImportError:
            pass
    else:
        CELERY_TASK_ALWAYS_EAGER = True
        CELERY_BROKER_URL = 'memory://'
        CELERY_RESULT_BACKEND = 'cache'
except ImportError:
    # اگر celery نصب نیست، تنظیمات دامی برای جلوگیری از خطا
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_BROKER_URL = 'memory://'
    CELERY_RESULT_BACKEND = 'cache'
# ============================================
# Shaparak & SMS
# ============================================
SHAPARAK_USE_MOCK = config('SHAPARAK_USE_MOCK', default=True, cast=bool)
SMS_IR_API_KEY = config('SMS_IR_API_KEY', default='')
SMS_IR_LINE_NUMBER = config('SMS_IR_LINE_NUMBER', default='')
FRONTEND_URL = config('FRONTEND_URL', default='http://localhost:3000')

# ============================================
# Security (فقط در production)
# ============================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# ============================================
# Logging
# ============================================
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
    'loggers': {
        'Users.authentication': {
            'handlers': ['console'], 'level': 'INFO', 'propagate': False
        },
    },
}

# ============================================
# Testing
# ============================================
if 'test' in sys.argv:
    APPEND_SLASH = False
    REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'] = []
    REST_FRAMEWORK['DEFAULT_PERMISSION_CLASSES'] = []
    
APPOINTMENT_BREAK_TIME = 15