# accounting/__init__.py
import os
from django.conf import settings

# فقط در صورتی که settings مقداردهی شده باشد و در محیط production باشیم
if settings.configured and getattr(settings, 'IS_PRODUCTION', False):
    try:
        from .celery import app as celery_app
        __all__ = ('celery_app',)
    except (ImportError, ModuleNotFoundError):
        __all__ = []
else:
    __all__ = []