# Services/management/commands/send_service_reminders.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from Services.models import CustomerServiceReminder
from core.services import SmsVoiceService
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'ارسال یادآوری سرویس‌های دوره‌ای به مشتریان'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='فقط نمایش یادآوری‌ها بدون ارسال پیامک'
        )
        parser.add_argument(
            '--reminder-id',
            type=int,
            help='فقط برای یک یادآوری خاص ارسال کن (اختیاری)'
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='اجبار به ارسال حتی اگر قبلاً ارسال شده باشد'
        )

    def handle(self, *args, **options):
        dry_run = options.get('dry_run')
        reminder_id = options.get('reminder_id')
        force = options.get('force')
        
        self.stdout.write("🔍 بررسی یادآوری‌های نیازمند ارسال...")
        
        now = timezone.now()
        
        # پیدا کردن یادآوری‌هایی که زمانشان رسیده
        if reminder_id:
            reminders = CustomerServiceReminder.objects.filter(id=reminder_id)
            if not reminders.exists():
                self.stdout.write(self.style.ERROR(f"❌ یادآوری با ID {reminder_id} یافت نشد"))
                return
        else:
            reminders = CustomerServiceReminder.objects.filter(
                next_reminder_date__lte=now,
                reminder_sent=False,
                status='pending'
            ).select_related('customer', 'service', 'service__business')
        
        if force:
            reminders = CustomerServiceReminder.objects.filter(
                next_reminder_date__lte=now,
                status='pending'
            ).select_related('customer', 'service', 'service__business')
            self.stdout.write(self.style.WARNING("⚠️ حالت FORCE: همه یادآوری‌ها (حتی ارسال شده‌ها) دوباره ارسال می‌شوند"))
        
        self.stdout.write(f"📋 تعداد یادآوری‌های نیازمند ارسال: {reminders.count()}")
        
        if dry_run:
            self.stdout.write(self.style.WARNING("⚠️ حالت DRY RUN - پیامکی ارسال نخواهد شد"))
            for reminder in reminders:
                self.stdout.write(f"  🔍 [DRY RUN] ارسال به {reminder.customer.phone_number} - {reminder.service.name}")
            return
        
        sms_service = SmsVoiceService()
        success_count = 0
        fail_count = 0
        skipped_count = 0
        
        for reminder in reminders:
            # بررسی اگر قبلاً ارسال شده و force نبوده، رد کن
            if reminder.reminder_sent and not force:
                skipped_count += 1
                continue
            
            try:
                # آماده سازی متن پیامک
                customer_name = reminder.customer.get_full_name() or reminder.customer.phone_number
                service_name = reminder.service.name
                business_name = reminder.service.business.name
                reminder_date = reminder.next_reminder_date.strftime('%Y/%m/%d')
                
                # استفاده از متن سفارشی یا پیش‌فرض
                if reminder.service.reminder_text:
                    message = reminder.service.reminder_text
                else:
                    message = "سلام {customer_name}، زمان ترمیم سرویس {service_name} شما فرا رسیده است. لطفاً برای نوبت‌گیری با سالن {business_name} تماس بگیرید."
                
                # جایگزینی متغیرها
                message = message.format(
                    customer_name=customer_name,
                    service_name=service_name,
                    business_name=business_name,
                    reminder_date=reminder_date
                )
                
                if not dry_run:
                    # ارسال پیامک
                    result = sms_service.send_sms(reminder.customer.phone_number, message)
                    
                    if result:
                        reminder.mark_reminder_sent()
                        success_count += 1
                        self.stdout.write(f"  ✅ یادآوری برای {reminder.customer.phone_number} ارسال شد")
                        
                        # برنامه‌ریزی یادآوری بعدی (اگر سرویس دوره‌ای است)
                        if reminder.service.is_periodic and reminder.service.reminder_days:
                            reminder.reschedule()
                            self.stdout.write(f"     📅 یادآوری بعدی: {reminder.next_reminder_date}")
                    else:
                        fail_count += 1
                        self.stdout.write(self.style.ERROR(f"  ❌ خطا در ارسال به {reminder.customer.phone_number}"))
                else:
                    success_count += 1
                    self.stdout.write(f"  ✅ [DRY RUN] ارسال به {reminder.customer.phone_number}")
                    
            except Exception as e:
                fail_count += 1
                logger.error(f"Error sending reminder {reminder.id}: {str(e)}")
                self.stdout.write(self.style.ERROR(f"  ❌ خطا: {str(e)}"))
        
        # گزارش نهایی
        self.stdout.write(self.style.SUCCESS("\n" + "="*50))
        self.stdout.write(self.style.SUCCESS("📊 گزارش نهایی:"))
        self.stdout.write(self.style.SUCCESS(f"   ✅ موفق: {success_count}"))
        self.stdout.write(self.style.ERROR(f"   ❌ ناموفق: {fail_count}"))
        if skipped_count > 0:
            self.stdout.write(self.style.WARNING(f"   ⏭️ رد شده (قبلاً ارسال شده): {skipped_count}"))
        self.stdout.write(self.style.SUCCESS("="*50))