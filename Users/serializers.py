#Users/serializers.py
from rest_framework import serializers
from django.utils import timezone
from .models import User, NationalVerification
from Salons.models import Business
from drf_dynamic_fields import DynamicFieldsMixin


class NationalCodeSerializer(serializers.Serializer):
    national_code = serializers.CharField(max_length=10)
    
    def validate_national_code(self, value):
        if len(value) != 10 or not value.isdigit():
            raise serializers.ValidationError("کد ملی باید ۱۰ رقم باشد")
        return value


class PhoneNumberSerializer(serializers.Serializer):
    national_code = serializers.CharField(max_length=10)
    phone_number = serializers.CharField(max_length=11)
    
    def validate_national_code(self, value):
        if len(value) != 10 or not value.isdigit():
            raise serializers.ValidationError("کد ملی باید ۱۰ رقم باشد")
        return value
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11 or not value.isdigit():
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value


class OTPVerifySerializer(serializers.Serializer):
    national_code = serializers.CharField(max_length=10)
    phone_number = serializers.CharField(max_length=11)
    code = serializers.CharField(max_length=6)
    
    def validate_national_code(self, value):
        if len(value) != 10 or not value.isdigit():
            raise serializers.ValidationError("کد ملی باید ۱۰ رقم باشد")
        return value
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11:
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value
    
    def validate_code(self, value):
        if len(value) != 6 or not value.isdigit():
            raise serializers.ValidationError("کد باید ۶ رقم باشد")
        return value


class ResendOTPSerializer(serializers.Serializer):
    national_code = serializers.CharField(max_length=10)
    phone_number = serializers.CharField(max_length=11)
    request_voice_call = serializers.BooleanField(default=False)


class ManualConfirmSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    family = serializers.CharField(max_length=100)
    birth_date = serializers.DateField(required=False, allow_null=True)
    
    def validate_name(self, value):
        if len(value) < 2:
            raise serializers.ValidationError("نام باید حداقل ۲ حرف باشد")
        return value
    
    def validate_family(self, value):
        if len(value) < 2:
            raise serializers.ValidationError("نام خانوادگی باید حداقل ۲ حرف باشد")
        return value


class BusinessRegistrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = ['name', 'address', 'province', 'city', 'postal_code', 'phone',
                  'plaque', 'district', 'latitude', 'longitude', 'establishment_year', 'logo']
    
    def validate_postal_code(self, value):
        if len(value) != 10 or not value.isdigit():
            raise serializers.ValidationError("کد پستی باید ۱۰ رقم باشد")
        return value
    
    def validate_phone(self, value):
        if len(value) < 10 or not value.isdigit():
            raise serializers.ValidationError("شماره تلفن نامعتبر است")
        return value
    
    def validate_establishment_year(self, value):
        current_year = timezone.now().year
        if value and (value < 1300 or value > current_year):
            raise serializers.ValidationError(f"سال تأسیس باید بین ۱۳۰۰ و {current_year} باشد")
        return value


class LoginRequestSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=11)
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11 or not value.isdigit():
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value


class LoginVerifySerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=11)
    code = serializers.CharField(max_length=6)
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11:
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value


class LockPinSerializer(serializers.Serializer):
    pin = serializers.CharField(max_length=4, min_length=4)


class UserResponseSerializer(DynamicFieldsMixin,serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    has_business = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ['id', 'phone_number', 'full_name', 'national_code',
                  'is_phone_verified', 'is_national_verified', 'is_business_verified',
                  'has_active_subscription', 'has_business']
    
    def get_full_name(self, obj):
        return f"{obj.first_name or ''} {obj.last_name or ''}".strip() or None
    
    def get_has_business(self, obj):
        return obj.businesses.exists()


class TokenResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user_id = serializers.IntegerField()
    is_new_user = serializers.BooleanField()
    step = serializers.CharField()


class NationalVerificationSerializer(DynamicFieldsMixin,serializers.ModelSerializer):
    class Meta:
        model = NationalVerification
        fields = ['national_code', 'full_name', 'father_name', 'birth_date',
                  'birth_place', 'gender', 'iban', 'is_verified', 'verification_date']
        read_only_fields = fields


class UserSerializer(DynamicFieldsMixin,serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    has_business = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ['id', 'username', 'phone_number', 'email', 'full_name', 'first_name', 'last_name',
                  'national_code', 'is_phone_verified', 'is_national_verified', 'is_business_verified',
                  'has_active_subscription', 'subscription_expires_at', 'is_locked', 'is_active',
                  'created_at', 'updated_at', 'has_business']
        read_only_fields = fields
    
    def get_full_name(self, obj):
        return f"{obj.first_name or ''} {obj.last_name or ''}".strip()
    
    def get_has_business(self, obj):
        return obj.businesses.exists()


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'lock_pin']
    
    def validate_lock_pin(self, value):
        if value and (len(value) != 4 or not value.isdigit()):
            raise serializers.ValidationError("پین باید ۴ رقم باشد")
        return value


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField()
    new_password = serializers.CharField(min_length=6)
    new_password_confirm = serializers.CharField()
    
    def validate(self, data):
        if data['new_password'] != data['new_password_confirm']:
            raise serializers.ValidationError("رمزهای عبور جدید مطابقت ندارند")
        return data


class RefreshTokenSerializer(serializers.Serializer):
    refresh = serializers.CharField()