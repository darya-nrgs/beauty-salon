from django.db import models
from Salons.models import Business
from core.mixins import CreatedByModel, TimeStampedModel, SoftDeleteModel
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import datetime, timedelta, time

class ServiceCategory(CreatedByModel, SoftDeleteModel, models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='categories')
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)
    icon = models.ImageField(upload_to='categories/icons/', null=True, blank=True)
    
    class Meta:
        db_table = 'service_categories'
    
    def __str__(self):
        return self.name


class Service(CreatedByModel, SoftDeleteModel, TimeStampedModel, models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='services')
    category = models.ForeignKey(ServiceCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='services')
    name = models.CharField(max_length=200)
    description = models.TextField(null=True, blank=True)
    image = models.ImageField(upload_to='services/images/', null=True, blank=True)
    duration_minutes = models.PositiveIntegerField()
    price = models.PositiveIntegerField()
    rejection_reason = models.TextField(null=True, blank=True)
    
    # ✅ فیلدهای سرویس دوره‌ای (اینجا کافی است، نیازی به مدل جدا نیست)
    is_periodic = models.BooleanField(
        default=False, 
        verbose_name="سرویس دوره‌ای",
        help_text="آیا این سرویس نیاز به ترمیم دوره‌ای دارد؟ (مثل کاشت ناخن، ژلیش، اکستنشن مژه)"
    )
    reminder_days = models.PositiveIntegerField(
        null=True, 
        blank=True, 
        verbose_name="روزهای تا یادآوری",
        help_text="بعد از چند روز یادآوری ارسال شود؟ (مثلاً 21 برای کاشت ناخن)"
    )
    reminder_text = models.TextField(
        null=True, 
        blank=True,
        verbose_name="متن پیامک یادآوری",
        default="سلام {customer_name}، زمان ترمیم سرویس {service_name} شما فرا رسیده است. لطفاً برای نوبت‌گیری با سالن {business_name} تماس بگیرید.",
        help_text="متغیرها: {customer_name}, {service_name}, {reminder_date}, {business_name}"
    )
    
    class Meta:
        db_table = 'services'
        verbose_name = 'خدمات'
        verbose_name_plural = 'خدمات'
    
    def __str__(self):
        return self.name
    
    def clean(self):
        """اعتبارسنجی: اگر دوره‌ای است، حتماً reminder_days داشته باشد"""
        if self.is_periodic and not self.reminder_days:
            raise ValidationError({'reminder_days': 'برای سرویس‌های دوره‌ای، تعداد روزهای یادآوری الزامی است'})
        if self.reminder_days and self.reminder_days <= 0:
            raise ValidationError({'reminder_days': 'تعداد روزهای یادآوری باید بزرگتر از صفر باشد'})
    
    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
    
    def get_reminder_days(self):
        """دریافت روزهای یادآوری (برای استفاده در جای دیگر)"""
        return self.reminder_days if self.is_periodic else None


class CustomerServiceReminder(CreatedByModel, models.Model):
    """
    ثبت رکورد سرویس انجام شده برای مشتری و زمان یادآوری بعدی
    این مدل جایگزین PeriodicService شده است
    """
    STATUS_CHOICES = [
        ('pending', 'در انتظار یادآوری'),
        ('sent', 'یادآوری ارسال شد'),
        ('completed', 'ترمیم انجام شد'),
        ('cancelled', 'لغو شد'),
    ]
    
    customer = models.ForeignKey(
        'Customers.Customer', 
        on_delete=models.CASCADE, 
        related_name='service_reminders',
        verbose_name="مشتری"
    )
    appointment = models.ForeignKey(
        'Customers.Appointment', 
        on_delete=models.CASCADE, 
        related_name='service_reminders',
        verbose_name="نوبت مربوطه",
        null=True,
        blank=True
    )
    service = models.ForeignKey(
        Service,  # ✅ مستقیماً به Service اشاره می‌کند
        on_delete=models.CASCADE, 
        related_name='customer_reminders',
        verbose_name="سرویس انجام شده"
    )
    service_date = models.DateTimeField(
        verbose_name="تاریخ انجام سرویس"
    )
    next_reminder_date = models.DateTimeField(
        verbose_name="تاریخ یادآوری بعدی"
    )
    reminder_sent = models.BooleanField(default=False, verbose_name="یادآوری ارسال شد؟")
    reminder_sent_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان ارسال یادآوری")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    notes = models.TextField(blank=True, verbose_name="توضیحات")
    
    class Meta:
        verbose_name = "یادآوری مشتری"
        verbose_name_plural = "یادآوری‌های مشتری"
        ordering = ['next_reminder_date']
    
    def __str__(self):
        return f"{self.customer} - {self.service} - {self.next_reminder_date}"
    
    def mark_reminder_sent(self):
        """علامت گذاری به عنوان ارسال شده"""
        self.reminder_sent = True
        self.reminder_sent_at = timezone.now()
        self.status = 'sent'
        self.save()
    
    def reschedule(self, days_from_now=None):
        """
        تغییر زمان یادآوری بعدی (برای ترمیم بعدی)
        
        مثال: 
        - کاشت ناخن: بعد از 21 روز دوباره یادآوری می‌شود
        - اگر مشتری ترمیم را انجام داد، این متد دوباره برای یادآوری بعدی فراخوانی می‌شود
        """
        if days_from_now:
            self.next_reminder_date = timezone.now() + timedelta(days=days_from_now)
        else:
            if self.service.is_periodic and self.service.reminder_days:
                # ✅ تنظیم ساعت به 9 صبح
                new_date = timezone.now() + timedelta(days=self.service.reminder_days)
                self.next_reminder_date = datetime.combine(
                    new_date.date(),
                    time(9, 0, 0)
                )
                self.next_reminder_date = timezone.make_aware(self.next_reminder_date)
            
        self.status = 'pending'
        self.reminder_sent = False
        self.save()
    
    @classmethod
    def create_from_appointment(cls, appointment):
        """
        ایجاد رکورد یادآوری از روی نوبت انجام شده
        
        این متد زمانی صدا زده می‌شود که:
        1. نوبت با موفقیت انجام شد (status='completed')
        2. سرویس دوره‌ای است (is_periodic=True)
        """
        if not appointment.service.is_periodic:
            return None
        
        reminder = cls.objects.create(
            customer=appointment.customer,
            appointment=appointment,
            service=appointment.service,
            service_date=appointment.appointment_datetime,
            next_reminder_date=appointment.appointment_datetime + timedelta(days=appointment.service.reminder_days),
            status='pending'
        )
        return reminder