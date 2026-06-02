from django.db import models
from Salons.models import Business
from Services.models import Service
from django.utils import timezone
from core.mixins import TimeStampedModel,SoftDeleteModel
# Create your models here.
class Subscription(SoftDeleteModel,TimeStampedModel,models.Model):
    PLAN_TYPE_CHOICES = [('monthly', 'ماهانه'), ('yearly', 'سالانه')]
    PAYMENT_STATUS_CHOICES = [('pending', 'در انتظار پرداخت'), ('paid', 'پرداخت شده'), ('failed', 'ناموفق')]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='subscriptions')
    plan_type = models.CharField(max_length=20, choices=PLAN_TYPE_CHOICES)
    price = models.PositiveIntegerField()
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    transaction_id = models.CharField(max_length=100, null=True, blank=True)
    
    class Meta:
        db_table = 'subscriptions'
    
    def __str__(self):
        return f"{self.business.name} - {self.plan_type}"


class BusinessReport(TimeStampedModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='reports')
    report_date = models.DateField()
    new_customers_count = models.PositiveIntegerField(default=0)
    total_customers = models.PositiveIntegerField(default=0)
    total_revenue = models.PositiveIntegerField(default=0)
    cancelled_appointments = models.PositiveIntegerField(default=0)
    total_appointments = models.PositiveIntegerField(default=0)
    average_rating = models.FloatField(default=0)
    pending_appointments = models.PositiveIntegerField(default=0)
    
    class Meta:
        db_table = 'business_reports'
        unique_together = ['business', 'report_date']
        ordering = ['-report_date']
    
    def __str__(self):
        return f"{self.business.name} - {self.report_date}"


class ServiceReport(TimeStampedModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='service_reports')
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name='reports')
    period_start = models.DateField()
    period_end = models.DateField()
    total_appointments = models.PositiveIntegerField(default=0)
    total_revenue = models.PositiveIntegerField(default=0)
   
    class Meta:
        db_table = 'service_reports'
    
    def __str__(self):
        return f"{self.service.name} - {self.period_start} تا {self.period_end}"
    
    
class Discount(models.Model):
    DISCOUNT_TYPE_CHOICES = [
        ('percentage', 'درصدی'),
        ('fixed', 'مبلغ ثابت'),
    ]
    
    code = models.CharField(max_length=50, unique=True, verbose_name="کد تخفیف")
    name = models.CharField(max_length=200, verbose_name="نام تخفیف")
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES, default='percentage')
    value = models.PositiveIntegerField(verbose_name="مقدار تخفیف (درصد یا مبلغ)")
    
    # محدودیت‌ها
    max_usage = models.PositiveIntegerField(default=1, verbose_name="حداکثر تعداد استفاده")
    used_count = models.PositiveIntegerField(default=0, verbose_name="تعداد استفاده شده")
    
    # تاریخ اعتبار
    start_date = models.DateTimeField(verbose_name="تاریخ شروع")
    end_date = models.DateTimeField(verbose_name="تاریخ انقضا")
    
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='discounts')
    
    class Meta:
        db_table = 'discounts'
        verbose_name = 'تخفیف'
        verbose_name_plural = 'تخفیف‌ها'
    
    def __str__(self):
        return f"{self.code} - {self.value}%"
    
    @property
    def is_valid(self):
        now = timezone.now()
        return (self.is_active and 
                self.start_date <= now <= self.end_date and 
                self.used_count < self.max_usage)
    
    def apply(self, total_price):
        if self.discount_type == 'percentage':
            # ✅ ID 40: درصد بین 1 تا 100
            if self.value < 1 or self.value > 100:
                raise ValueError("درصد تخفیف باید بین 1 تا 100 باشد")
            return total_price * (100 - self.value) / 100
        else:
            return max(0, total_price - self.value)