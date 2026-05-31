# Services/tasks.py
from celery import shared_task
from django.core.management import call_command
from django.utils import timezone
from Services.models import CustomerServiceReminder
from core.services import SmsVoiceService
import logging

logger = logging.getLogger(__name__)


@shared_task
def create_periodic_services_for_business(business_id=None):
    """ایجاد سرویس‌های دوره‌ای برای سالن‌ها"""
    if business_id:
        call_command('create_periodic_services', business_id=business_id)
    else:
        call_command('create_periodic_services')
    return {"status": "completed", "business_id": business_id}


@shared_task
def send_due_reminders():
    """ارسال یادآوری‌های سررسید شده"""
    now = timezone.now()
    
    # ✅ اضافه کردن debug برای بررسی
    print(f"⏰ زمان فعلی: {now}")
    
    reminders = CustomerServiceReminder.objects.filter(
        next_reminder_date__lte=now,
        reminder_sent=False,
        status='pending'
    ).select_related('customer', 'service', 'service__business')
    
    print(f"📋 تعداد یادآوری‌های یافت شده: {reminders.count()}")
    
    sms_service = SmsVoiceService()
    results = []
    
    for reminder in reminders:
        try:
            customer_name = reminder.customer.get_full_name() or reminder.customer.phone_number
            message = reminder.service.reminder_text.format(
                customer_name=customer_name,
                service_name=reminder.service.name,
                business_name=reminder.service.business.name,
                reminder_date=reminder.next_reminder_date.strftime('%Y/%m/%d %H:%M')
            )
            
            result = sms_service.send_sms(reminder.customer.phone_number, message)
            
            if result:
                reminder.mark_reminder_sent()
                results.append({"id": reminder.id, "status": "sent"})
                
                if reminder.service.is_periodic and reminder.service.reminder_days:
                    reminder.reschedule()
            else:
                results.append({"id": reminder.id, "status": "failed"})
                
        except Exception as e:
            logger.error(f"Error: {str(e)}")
            results.append({"id": reminder.id, "status": "error", "error": str(e)})
    
    return {"sent": len([r for r in results if r['status'] == 'sent']), "results": results}


@shared_task
def check_and_send_reminders_hourly():
    """بررسی ساعتی و ارسال یادآوری‌ها"""
    return send_due_reminders()