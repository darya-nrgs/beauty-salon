# Salons/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Business
from django.core.management import call_command


@receiver(post_save, sender=Business)
def create_services_for_new_business(sender, instance, created, **kwargs):
    """وقتی سالن جدید ایجاد شد، سرویس‌های پایه را برایش بساز"""
    if created:
        from Services.models import Service, ServiceCategory
        
        services_data = [
            # ... همان دیتاهای بالا ...
        ]
        
        # ایجاد دسته‌بندی‌ها و سرویس‌ها (همان منطق seed_services)
        # یا: call_command('seed_services', business_id=instance.id)