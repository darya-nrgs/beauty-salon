from django.db import models
from django.contrib.auth.models import AbstractUser
import hashlib
from django.utils import timezone
from django.conf import settings
from django.core.validators import RegexValidator
from core.mixins import TimeStampedModel

from django.contrib.auth.models import BaseUserManager

class UserManager(BaseUserManager):
    def create_user(self, phone_number, password=None, **extra_fields):
        if not phone_number:
            raise ValueError('شماره تماس الزامی است')
        user = self.model(phone_number=phone_number, **extra_fields)
        # در صورت نیاز به username پیشفرض، آن را برابر phone_number قرار دهید
        if not user.username:
            user.username = phone_number
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone_number, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        return self.create_user(phone_number, password, **extra_fields)
    
    
class User(TimeStampedModel,AbstractUser):
    """
    مدل کاربر اصلی سیستم - مالک سالن یا پرسنل
    """
    USER_TYPE_CHOICES = [
        ('owner', 'مالک سالن'),
        ('operator', 'اپراتور'),
        ('staff', 'پرسنل'),          # ✅ اضافه شد
    ]
    first_name = models.CharField(max_length=100, null=True, blank=True, verbose_name='نام')
    last_name = models.CharField(max_length=100, null=True, blank=True, verbose_name='نام خانوادگی')
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES, default='owner')
    phone_number = models.CharField(max_length=11,unique=True,validators=[RegexValidator(regex=r'^09\d{9}$',message='شماره موبایل باید با 09 شروع شود و 11 رقم باشد')])
    national_code = models.CharField(max_length=10,unique=True,validators=[RegexValidator(regex=r'^\d{10}$',message='کد ملی باید 10 رقم باشد')])
    
    # وضعیت احراز هویت
    is_phone_verified = models.BooleanField(default=False, verbose_name='تأیید شماره تماس')
    is_national_verified = models.BooleanField(default=False, verbose_name='تأیید کد ملی')
    is_business_verified = models.BooleanField(default=False, verbose_name='تأیید کسب و کار')
    is_registered = models.BooleanField(default=False)

    # وضعیت اشتراک
    # has_active_subscription = models.BooleanField(default=False, verbose_name='اشتراک فعال')
    subscription_expires_at = models.DateTimeField(null=True, blank=True, verbose_name='تاریخ انقضای اشتراک')
    
    # قفل برنامه
    is_locked = models.BooleanField(default=False, verbose_name='قفل شده')
    lock_pin = models.CharField(max_length=4, null=True, blank=True, verbose_name='پین قفل')
    
    objects = UserManager()
    
    # مرحله ثبت‌نام
    REGISTRATION_STEP_CHOICES = [
        (0, 'شروع'),
        (1, 'کد ملی وارد شده'),
        (2, 'OTP تأیید شده'),
        (3, 'اطلاعات شاپرک تأیید شده'),
        (4, 'کسب‌وکار ثبت شده'),
        (5, 'تکمیل شده'),
    ]
    registration_step = models.IntegerField(choices=REGISTRATION_STEP_CHOICES, default=0)
    
    USERNAME_FIELD = 'phone_number'
    REQUIRED_FIELDS = []
    
    class Meta:
        db_table = 'users'
        verbose_name = 'کاربر'
        verbose_name_plural = 'کاربران'
    
    def __str__(self):
        # این متد باید وجود داشته باشد
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.phone_number
    
    # ✅ متدهای قفل برنامه (اکنون داخل کلاس هستند)
    def set_lock_pin(self, raw_pin):
        """ست کردن پین قفل با هش"""
        self.lock_pin = hashlib.sha256(raw_pin.encode()).hexdigest()
        self.is_locked = True
        self.save()
    
    def verify_lock_pin(self, raw_pin):
        """بررسی پین قفل"""
        if not self.lock_pin:
            return False
        return self.lock_pin == hashlib.sha256(raw_pin.encode()).hexdigest()
    
    def remove_lock_pin(self):
        """حذف پین قفل"""
        self.lock_pin = None
        self.is_locked = False
        self.save()
    
    # ✅ مدیریت خودکار فیلد username (از AbstractUser)
    def save(self, *args, **kwargs):
        if not self.username:
            # مقدار پیش‌فرض برای username (مثلاً شماره تماس)
            self.username = self.phone_number
        super().save(*args, **kwargs)
        
    
    @property
    def has_active_subscription(self):
        """بررسی فعال بودن اشتراک بر اساس تاریخ انقضا"""
        if not self.subscription_expires_at:
            return False
        return self.subscription_expires_at > timezone.now()
    
    @property
    def is_subscription_expired(self):
        """بررسی منقضی شدن اشتراک"""
        if not self.subscription_expires_at:
            return True
        return self.subscription_expires_at <= timezone.now()


class OTP(TimeStampedModel,models.Model):
    phone_number = models.CharField(max_length=11,validators=[RegexValidator(regex=r'^09\d{9}$',message='شماره موبایل باید با 09 شروع شود و 11 رقم باشد')])
    national_code = models.CharField(max_length=10,validators=[RegexValidator(regex=r'^\d{10}$',message='کد ملی باید 10 رقم باشد')])
    code = models.CharField(max_length=6, verbose_name='کد OTP')
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField(verbose_name='زمان انقضا')
    attempts = models.IntegerField(default=0, verbose_name='تعداد تلاش‌ها')
    is_used = models.BooleanField(default=False, verbose_name='استفاده شده')
    is_voice_call = models.BooleanField(default=False, verbose_name='ارسال صوتی')
    
    class Meta:
        db_table = 'otps'
        verbose_name = 'کد OTP'
        verbose_name_plural = 'کدهای OTP'
    
    def __str__(self):
        return f"{self.phone_number} - {self.created_at.strftime('%H:%M:%S')}"
    
    def set_code(self, raw_code):
        """هش کردن کد"""
        self.code_hash = hashlib.sha256(
            f"{raw_code}{settings.SECRET_KEY}".encode()
        ).hexdigest()
        self.code = "******"
    
    def verify_code(self, raw_code):
        """بررسی کد"""
        return self.code_hash == hashlib.sha256(
            f"{raw_code}{settings.SECRET_KEY}".encode()
        ).hexdigest()


class NationalVerification(TimeStampedModel,models.Model):
    """ذخیره اطلاعات استعلام شاپرک"""
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    national_code = models.CharField(max_length=10)
    full_name = models.CharField(max_length=200)
    father_name = models.CharField(max_length=100, null=True)
    birth_date = models.DateField(null=True)
    birth_place = models.CharField(max_length=100, null=True)
    gender = models.CharField(max_length=10, null=True)
    iban = models.CharField(max_length=26, null=True)
    is_verified = models.BooleanField(default=False)
    verification_date = models.DateTimeField(null=True)
    raw_response = models.JSONField(null=True)
    

class TemporaryToken(TimeStampedModel,models.Model):
    """توکن موقت برای ادامه ثبت‌نام"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='temp_tokens')
    token = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'temporary_tokens'
    
    def is_valid(self):
        return not self.is_used and self.expires_at > timezone.now()
