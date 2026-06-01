from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, OTP, NationalVerification, TemporaryToken


@admin.register(User)
class CustomUserAdmin(BaseUserAdmin):
    list_display = ['phone_number', 'first_name', 'last_name', 'national_code', 'user_type', 
                    'is_phone_verified', 'is_national_verified', 'has_active_subscription']
    list_filter = ['user_type', 'is_phone_verified', 'is_national_verified', 'is_active']
    search_fields = ['phone_number', 'national_code', 'first_name', 'last_name']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        (None, {'fields': ('phone_number', 'username', 'password')}),
        ('اطلاعات شخصی', {'fields': ('first_name', 'last_name', 'national_code')}),
        ('وضعیت احراز', {'fields': ('is_phone_verified', 'is_national_verified', 'is_business_verified', 'registration_step')}),
        ('اشتراک', {'fields': ('has_active_subscription', 'subscription_expires_at')}),
        ('قفل برنامه', {'fields': ('is_locked', 'lock_pin')}),
        ('تاریخ', {'fields': ('created_at', 'updated_at')}),
    )
    
    # ✅ اصلاح: اضافه کردن first_name و last_name به add_fieldsets
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'first_name', 'last_name', 'national_code', 'password1', 'password2'),
        }),
    )
    
    ordering = ['-date_joined']
    
    def has_active_subscription_display(self, obj):
        return obj.has_active_subscription
    has_active_subscription_display.boolean = True
    has_active_subscription_display.short_description = 'اشتراک فعال'
    
    # اگر می‌خواهی در list_display نشون داده شود:
    list_display = ['id', 'phone_number', 'username', 'first_name', 'last_name', 'user_type', 'has_active_subscription_display', 'is_active']


@admin.register(OTP)
class OTPAdmin(admin.ModelAdmin):
    list_display = ['phone_number', 'national_code', 'created_at', 'expires_at', 'attempts', 'is_used', 'is_voice_call']
    list_filter = ['is_used', 'is_voice_call', 'created_at']
    search_fields = ['phone_number', 'national_code']
    readonly_fields = ['created_at', 'code_hash']


# در صورت تمایل NationalVerification و TemporaryToken را هم ثبت کنید
@admin.register(NationalVerification)
class NationalVerificationAdmin(admin.ModelAdmin):
    list_display = ['national_code', 'full_name', 'is_verified', 'verification_date']
    search_fields = ['national_code', 'full_name']
    readonly_fields = ['created_at', 'verification_date']


@admin.register(TemporaryToken)
class TemporaryTokenAdmin(admin.ModelAdmin):
    list_display = ['user', 'token', 'created_at', 'expires_at', 'is_used']
    list_filter = ['is_used', 'created_at']
    search_fields = ['user__phone_number', 'token']
    readonly_fields = ['created_at']