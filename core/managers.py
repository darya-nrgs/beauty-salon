# core/managers.py

from django.db import models

class ActiveManager(models.Manager):
    """
    مدیریتی که فقط رکوردهای فعال (is_active=True) را برمی‌گرداند.
    """
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

class BaseManager(models.Manager):
    """
    مدیریتی که تمام رکوردها را برمی‌گرداند (برای زمانی که می‌خواهید همه را ببینید).
    """
    pass