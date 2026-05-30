# Communications/management/commands/cleanup_old_notifications.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from Communications.models import Notification

class Command(BaseCommand):
    help = 'حذف نوتیفیکیشن‌های قدیمی'

    def handle(self, *args, **options):
        # حذف نوتیف‌های خوانده شده قدیمی‌تر از 30 روز
        cutoff_date = timezone.now() - timedelta(days=30)
        deleted, _ = Notification.objects.filter(
            is_read=True,
            created_at__lt=cutoff_date
        ).delete()
        
        self.stdout.write(self.style.SUCCESS(f"{deleted} نوتیفیکیشن قدیمی حذف شد"))