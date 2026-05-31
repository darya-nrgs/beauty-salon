# Customers/signals.py
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from django.utils import timezone
from datetime import datetime, timedelta, time
from .models import Appointment
from Salons.models import Business
from Services.models import Service, ServiceCategory, CustomerServiceReminder
from Customers.models import Customer, Appointment
# ============================================
# داده‌های سرویس‌های دوره‌ای
# ============================================
PERIODIC_SERVICES_DATA = [
    {"name": "کاشت ناخن", "category": "ناخن", "price": 500000, "duration_minutes": 60, "reminder_days": 20},
    {"name": "ژلیش ناخن", "category": "ناخن", "price": 400000, "duration_minutes": 45, "reminder_days": 21},
    {"name": "لمینت ناخن", "category": "ناخن", "price": 350000, "duration_minutes": 45, "reminder_days": 21},
    {"name": "طراحی ناخن", "category": "ناخن", "price": 300000, "duration_minutes": 30, "reminder_days": None},
    {"name": "رنگ مو", "category": "مو", "price": 800000, "duration_minutes": 120, "reminder_days": 56},
    {"name": "دکلره مو", "category": "مو", "price": 900000, "duration_minutes": 120, "reminder_days": 56},
    {"name": "هایلایت مو", "category": "مو", "price": 1200000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "آمبره مو", "category": "مو", "price": 1300000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "بالیاژ مو", "category": "مو", "price": 1300000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "کراتین مو", "category": "مو", "price": 1500000, "duration_minutes": 180, "reminder_days": 180},
    {"name": "بوتاکس مو", "category": "مو", "price": 1200000, "duration_minutes": 120, "reminder_days": 120},
    {"name": "صافی مو", "category": "مو", "price": 1000000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "احیای مو", "category": "مو", "price": 1000000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "اکستنشن مو", "category": "مو", "price": 2000000, "duration_minutes": 180, "reminder_days": 56},
    {"name": "بافت مو", "category": "مو", "price": 500000, "duration_minutes": 60, "reminder_days": None},
    {"name": "پروتز مو", "category": "مو", "price": 3000000, "duration_minutes": 240, "reminder_days": None},
    {"name": "فر دائم مو", "category": "مو", "price": 800000, "duration_minutes": 120, "reminder_days": None},
    {"name": "اکستنشن مژه", "category": "مژه", "price": 600000, "duration_minutes": 90, "reminder_days": 21},
    {"name": "لیفت مژه", "category": "مژه", "price": 300000, "duration_minutes": 60, "reminder_days": 42},
    {"name": "لمینت مژه", "category": "مژه", "price": 350000, "duration_minutes": 60, "reminder_days": 42},
    {"name": "لیفت ابرو", "category": "ابرو", "price": 250000, "duration_minutes": 45, "reminder_days": 35},
    {"name": "لمینت ابرو", "category": "ابرو", "price": 250000, "duration_minutes": 45, "reminder_days": 35},
    {"name": "میکروبلیدینگ ابرو", "category": "آرایش دائم", "price": 2500000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "میکروپیگمنتیشن ابرو", "category": "آرایش دائم", "price": 2500000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "خط چشم دائم", "category": "آرایش دائم", "price": 2000000, "duration_minutes": 90, "reminder_days": 365},
    {"name": "خط لب دائم", "category": "آرایش دائم", "price": 2000000, "duration_minutes": 90, "reminder_days": 365},
    {"name": "پاکسازی پوست", "category": "پوست", "price": 500000, "duration_minutes": 60, "reminder_days": 28},
    {"name": "میکرونیدلینگ", "category": "پوست", "price": 800000, "duration_minutes": 60, "reminder_days": None},
    {"name": "مزوتراپی", "category": "پوست", "price": 600000, "duration_minutes": 45, "reminder_days": None},
    {"name": "لایه‌برداری پوست", "category": "پوست", "price": 400000, "duration_minutes": 45, "reminder_days": None},
    {"name": "وکس بدن", "category": "از بین بردن مو", "price": 300000, "duration_minutes": 45, "reminder_days": 28},
    {"name": "اپیلاسیون", "category": "از بین بردن مو", "price": 350000, "duration_minutes": 45, "reminder_days": 28},
    {"name": "بند صورت", "category": "از بین بردن مو", "price": 150000, "duration_minutes": 20, "reminder_days": 28},
    {"name": "بند ابرو", "category": "از بین بردن مو", "price": 80000, "duration_minutes": 15, "reminder_days": 28},
]


# ============================================
# تابع ایجاد سرویس‌های دوره‌ای برای یک سالن
# ============================================
def create_periodic_services_for_business(business):
    """ایجاد سرویس‌های دوره‌ای برای یک سالن خاص"""
    
    # ایجاد دسته‌بندی‌ها
    categories = {}
    category_names = set([s["category"] for s in PERIODIC_SERVICES_DATA])
    
    for cat_name in category_names:
        cat, _ = ServiceCategory.objects.get_or_create(
            name=cat_name,
            business=business
        )
        categories[cat_name] = cat
    
    # ایجاد سرویس‌ها
    for service_data in PERIODIC_SERVICES_DATA:
        category = categories.get(service_data["category"])
        if not category:
            continue
        
        defaults = {
            "category": category,
            "price": service_data["price"],
            "duration_minutes": service_data["duration_minutes"],
            "is_periodic": service_data["reminder_days"] is not None,
            "reminder_days": service_data["reminder_days"] or 0,
            "is_active": True
        }
        
        Service.objects.get_or_create(
            name=service_data["name"],
            business=business,
            defaults=defaults
        )


# ============================================
# سیگنال 1: ایجاد سرویس‌های دوره‌ای برای سالن جدید
# ============================================
@receiver(post_save, sender=Business)
def create_periodic_services_for_new_business(sender, instance, created, **kwargs):
    """زمانی که سالن جدید ایجاد می‌شود، سرویس‌های دوره‌ای را برای آن بساز"""
    if created:
        create_periodic_services_for_business(instance)


# ============================================
# سیگنال 2: به‌روزرسانی آمار مشتری قبل از تکمیل نوبت
# ============================================
@receiver(pre_save, sender=Appointment)
def update_customer_stats_on_appointment_complete(sender, instance, **kwargs):
    """
    قبل از ذخیره شدن نوبت، اگر وضعیت از غیر completed به completed تغییر کند،
    بعد از ذخیره شدن آمار مشتری را به‌روز می‌کنیم
    """
    if instance.pk:
        try:
            old_instance = Appointment.objects.get(pk=instance.pk)
            # اگر وضعیت قبلی completed نبوده و الان completed شده
            if old_instance.status != 'completed' and instance.status == 'completed':
                # نشانه‌گذاری برای به‌روزرسانی بعد از ذخیره
                instance._update_stats_after_save = True
        except Appointment.DoesNotExist:
            pass


# ============================================
# سیگنال 3: به‌روزرسانی آمار مشتری بعد از ذخیره نوبت
# ============================================
@receiver(post_save, sender=Appointment)
def update_customer_stats_post_save(sender, instance, created, **kwargs):
    """
    بعد از ذخیره شدن نوبت، اگر نیاز به به‌روزرسانی آمار باشد
    """
    if hasattr(instance, '_update_stats_after_save') and instance._update_stats_after_save:
        if instance.customer:
            instance.customer.update_stats()
        delattr(instance, '_update_stats_after_save')


# ============================================
# سیگنال 4: ایجاد یادآوری برای سرویس‌های دوره‌ای بعد از تکمیل نوبت
# ============================================
@receiver(post_save, sender=Appointment)
def create_service_reminder_on_completion(sender, instance, created, **kwargs):
    if instance.status == 'completed' and instance.customer:
        for service in instance.services.all():
            if service.is_periodic and service.reminder_days:
                # ✅ تنظیم service_date با ساعت واقعی نوبت
                service_datetime = datetime.combine(
                    instance.appointment_date,
                    instance.appointment_time
                )
                service_datetime = timezone.make_aware(service_datetime)
                
                # ✅ تنظیم next_reminder_date به 9 صبح
                reminder_date = instance.appointment_date + timedelta(days=service.reminder_days)
                reminder_datetime = datetime.combine(reminder_date, time(9, 0, 0))
                reminder_datetime = timezone.make_aware(reminder_datetime)
                
                CustomerServiceReminder.objects.create(
                    customer=instance.customer,
                    appointment=instance,
                    service=service,
                    service_date=service_datetime,  # ✅ با ساعت واقعی
                    next_reminder_date=reminder_datetime,
                    status='pending'
                )
                

@receiver(post_save, sender=Appointment)
def create_or_update_business_report(sender, instance, **kwargs):
    """بعد از هر تغییر در نوبت، گزارش کسب‌وکار را به‌روزرسانی کن"""
    if instance.status == 'completed' or instance.status == 'cancelled':
        from Subscriptions.models import BusinessReport
        
        report_date = instance.appointment_date
        business = instance.business
        
        # پیدا کردن یا ایجاد گزارش برای آن روز
        report, created = BusinessReport.objects.get_or_create(
            business=business,
            report_date=report_date
        )
        
        # محاسبه آمار آن روز
        appointments = Appointment.objects.filter(
            business=business,
            appointment_date=report_date
        )
        
        report.new_customers_count = Customer.objects.filter(
            businesses=business,
            created_at__date=report_date
        ).count()
        
        report.total_customers = Customer.objects.filter(
            businesses=business,
            created_at__date__lte=report_date
        ).count()
        
        completed = appointments.filter(status='completed')
        report.total_revenue = sum(app.total_price for app in completed)
        
        report.cancelled_appointments = appointments.filter(status='cancelled').count()
        report.total_appointments = appointments.count()
        report.pending_appointments = appointments.filter(status='pending').count()
        
        report.save()