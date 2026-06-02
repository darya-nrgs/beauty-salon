from django.db import models
from Salons.models import Business
from Staff.models import Staff
from datetime import timedelta,datetime,date
from Services.models import Service
from django.db.models import Sum, F, Value, DecimalField
from django.db.models.functions import Coalesce
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db.models import Sum ,Avg
from django.core.validators import RegexValidator
from core.mixins import CreatedByModel,TimeStampedModel
# Create your models here.
class Customer(CreatedByModel,TimeStampedModel,models.Model):
    GENDER_CHOICES = [('female', 'زن'),('male', 'مرد')]
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=11,unique=True,validators=[RegexValidator(regex=r'^09\d{9}$',message='شماره موبایل باید با 09 شروع شود و 11 رقم باشد')])
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    businesses = models.ManyToManyField(Business, related_name='customers', through='CustomerBusiness')
    total_visits = models.PositiveIntegerField(default=0)
    total_spent = models.PositiveIntegerField(default=0)
    rating = models.FloatField(default=0)
    birth_date = models.DateField(null=True, blank=True, verbose_name="تاریخ تولد",validators=[MaxValueValidator(limit_value=date.today, message="تاریخ تولد نمی‌تواند در آینده باشد")])                              
    class Meta:
        db_table = 'customers'
        # unique_together = ['business', 'phone_number']
        ordering = ['-id']
    
    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.phone_number}"
    
    def get_full_name(self):
        """برگرداندن نام کامل مشتری"""
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name if full_name else None

    def update_stats(self):
        """به‌روزرسانی آمار مشتری بر اساس نوبت‌های تکمیل شده"""
        from django.db.models import Avg
        
        completed_appointments = self.appointments.filter(status='completed')
        
        self.total_visits = completed_appointments.count()
        self.total_spent = sum(appt.total_price for appt in completed_appointments)
        

        
        # ذخیره فقط فیلدهایی که تغییر کرده‌اند
        self.save(update_fields=['total_visits', 'total_spent'])
        
        
class CustomerBusiness(models.Model):
    """مدل میانی برای ذخیره اطلاعات مشتری در هر سالن"""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    
    # آمار در سطح این سالن خاص
    visits_in_this_business = models.PositiveIntegerField(default=0)
    spent_in_this_business = models.PositiveIntegerField(default=0)
    rating_in_this_business = models.FloatField(default=0)
    
    # تاریخچه
    first_visit_date = models.DateTimeField(null=True, blank=True)
    last_visit_date = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['customer', 'business']  # هر مشتری یک بار در هر سالن
        

class Appointment(TimeStampedModel,models.Model):
    STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('confirmed', 'تأیید شده'),
        ('completed', 'انجام شده'),
        ('cancelled', 'لغو شده'),
        ('no_show', 'حاضر نشد'),
    ]
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='appointments')
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    services = models.ManyToManyField(Service, related_name='appointments')
    staff = models.ForeignKey(Staff, on_delete=models.SET_NULL, null=True, blank=True, related_name='appointments')
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    has_deposit = models.BooleanField(default=False)
    deposit_amount = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    notes = models.TextField(null=True, blank=True)
    cancellation_reason = models.TextField(null=True, blank=True)
    
    class Meta:
        # جلوگیری از نوبت تکراری برای یک مشتری در یک زمان
        unique_together = ['business', 'customer', 'appointment_date', 'appointment_time']
        db_table = 'appointments'
        ordering = ['-appointment_date', '-appointment_time']
    
    @property
    def total_price(self):
        return self.services.aggregate(total=Sum('price'))['total'] or 0
    
    @property
    def services_names_list(self):
        return list(self.services.values_list('name', flat=True))
    
    @classmethod
    def annotate_total_price(cls, queryset):
        """اضافه کردن فیلد محاسباتی total_price به queryset"""
        return queryset.annotate(
            _total_price=Coalesce(Sum('services__price'), Value(0))
        )
    @property
    def services_count(self):
        return self.services.count()
    
    def __str__(self):
        # فقط اطلاعات ساده - بدون دسترسی به services که باعث recursion می‌شود
        customer_name = f"{self.customer.first_name} {self.customer.last_name}" if self.customer and self.customer.first_name else "بدون مشتری"
        return f"{customer_name} - {self.appointment_date}"

    @classmethod
    def has_break_time(cls, business, staff, appointment_date, appointment_time, duration_minutes=30):
        """
        بررسی فاصله استراحت بین نوبت‌ها
        duration_minutes: حداقل فاصله زمانی مورد نیاز (دقیقه)
        """
        appointment_start = datetime.combine(appointment_date, appointment_time)
        appointment_end = appointment_start + timedelta(minutes=duration_minutes)
        
        # پیدا کردن نوبت‌های قبل و بعد
        previous_appointments = Appointment.objects.filter(
            business=business,
            staff=staff,
            appointment_date=appointment_date,
            appointment_time__lt=appointment_time,
            status__in=['pending', 'confirmed']
        ).order_by('-appointment_time').first()
        
        next_appointments = Appointment.objects.filter(
            business=business,
            staff=staff,
            appointment_date=appointment_date,
            appointment_time__gt=appointment_time,
            status__in=['pending', 'confirmed']
        ).order_by('appointment_time').first()
        
        break_time = timedelta(minutes=duration_minutes)
        
        if previous_appointments:
            prev_start = datetime.combine(previous_appointments.appointment_date, previous_appointments.appointment_time)
            prev_duration = previous_appointments.services.aggregate(total=Sum('duration_minutes'))['total'] or 0
            prev_end = prev_start + timedelta(minutes=prev_duration)
            if appointment_start - prev_end < break_time:
                return False
        
        if next_appointments:
            next_start = datetime.combine(next_appointments.appointment_date, next_appointments.appointment_time)
            if next_start - appointment_end < break_time:
                return False
        
        return True


class ServiceRating(models.Model):
    appointment = models.OneToOneField(
        'Appointment', 
        on_delete=models.CASCADE, 
        related_name='rating',
        verbose_name="نوبت"
    )
    customer = models.ForeignKey(
        'Customer', 
        on_delete=models.CASCADE, 
        related_name='ratings',
        verbose_name="مشتری"
    )
    rating = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="امتیاز (1 تا 5)"
    )
    comment = models.TextField(
        null=True, 
        blank=True,
        verbose_name="نظر"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ثبت"
    )
    
    class Meta:
        db_table = 'service_ratings'
        verbose_name = "امتیاز سرویس"
        verbose_name_plural = "امتیازات سرویس"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.customer} - {self.appointment} - {self.rating}⭐"
    

class Payment(models.Model):
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'نقدی'),
        ('card', 'کارت بانکی'),
        ('online', 'آنلاین'),
        ('deposit', 'بیعانه'),
    ]
    
    appointment = models.OneToOneField(
        Appointment, 
        on_delete=models.CASCADE, 
        related_name='payment'
    )
    amount = models.PositiveIntegerField(verbose_name="مبلغ پرداختی")
    method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, verbose_name="روش پرداخت")
    transaction_id = models.CharField(max_length=100, null=True, blank=True, verbose_name="شماره تراکنش")
    payment_date = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ پرداخت")
    is_verified = models.BooleanField(default=False, verbose_name="تأیید شده")
    
    class Meta:
        db_table = 'payments'
        verbose_name = 'پرداخت'
        verbose_name_plural = 'پرداخت‌ها'
    
    def __str__(self):
        return f"{self.appointment} - {self.amount} - {self.method}"