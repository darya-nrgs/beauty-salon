from django.db import models
from Users.models import User
from core.mixins import CreatedByModel, TimeStampedModel,SoftDeleteModel
from django.core.validators import RegexValidator


class Province(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="نام استان")
    code = models.CharField(max_length=10, unique=True, verbose_name="کد استان", blank=True, null=True) # کد استاندارد

    class Meta:
        verbose_name = "استان"
        verbose_name_plural = "استان‌ها"
        ordering = ['name']

    def __str__(self):
        return self.name


class City(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام شهر")
    province = models.ForeignKey(Province, on_delete=models.CASCADE, related_name='cities', verbose_name="استان")
    code = models.CharField(max_length=10, verbose_name="کد شهر", blank=True, null=True) # کد استاندارد

    class Meta:
        verbose_name = "شهر"
        verbose_name_plural = "شهرها"
        ordering = ['name']
        unique_together = ('name', 'province') 

    def __str__(self):
        return f"{self.name} - {self.province.name}"


class Business(CreatedByModel,SoftDeleteModel,TimeStampedModel,models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='businesses')
    name = models.CharField(max_length=200, verbose_name='نام سالن')
    logo = models.ImageField(upload_to='business/logos/', null=True, blank=True)
    establishment_year = models.PositiveIntegerField(null=True, blank=True)
    is_ownership_verified = models.BooleanField(default=False)
    rejection_reason_by_operator = models.TextField(null=True, blank=True)
    address = models.TextField(verbose_name='آدرس کامل')
    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name='businesses', verbose_name="استان")
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name='businesses', verbose_name="شهر")
    district = models.CharField(max_length=100, null=True, blank=True)
    plaque = models.CharField(max_length=20, null=True, blank=True)
    postal_code = models.CharField(max_length=10, null=True, blank=True,validators=[RegexValidator(r'^\d{10}$', 'کد پستی باید ۱۰ رقم باشد')])
    phone = models.CharField(max_length=11, verbose_name='تلفن سالن')
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_approved = models.BooleanField(default=False)
    approval_date = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'businesses'
        verbose_name = 'کسب و کار'
        verbose_name_plural = 'کسب و کارها'
        ordering = ['-id']
    
    def __str__(self):
        return self.name
    

class BusinessHours(SoftDeleteModel, TimeStampedModel,models.Model):
    DAY_CHOICES = [(i, day) for i, day in enumerate(['شنبه', 'یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنج‌شنبه', 'جمعه'])]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='business_hours')
    day = models.IntegerField(choices=DAY_CHOICES)
    is_open = models.BooleanField(default=True)
    opening_time = models.TimeField(null=True, blank=True)
    closing_time = models.TimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'business_hours'
        unique_together = ['business', 'day']
        ordering = ['day']
    
    def __str__(self):
        return f"{self.business.name} - {self.get_day_display()}"
