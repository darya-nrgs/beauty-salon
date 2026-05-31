# Staff/serializers.py
from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin
from django.utils import timezone
from .models import Staff, StaffLeave, StaffWorkLog, StaffWorkingDay
from Services.models import Service


class StaffWorkingDaySerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    day_name = serializers.SerializerMethodField()
    
    class Meta:
        model = StaffWorkingDay
        fields = ['id', 'staff', 'day', 'day_name', 'start_time', 'end_time']
        read_only_fields = ['id']
    
    def get_day_name(self, obj):
        days = ['شنبه', 'یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنج‌شنبه', 'جمعه']
        return days[obj.day] if 0 <= obj.day < len(days) else '-'


class StaffSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    services_names = serializers.SerializerMethodField()
    services = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.all(),
        many=True,
        required=False
    )
    working_days = StaffWorkingDaySerializer(many=True, read_only=True)
    
    class Meta:
        model = Staff
        fields = ['id', 'first_name', 'last_name', 'national_code', 'phone_number',
                  'is_active', 'services', 'services_names', 'working_days', 
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
    
    def get_services_names(self, obj):
        return list(obj.services.filter(is_active=True).values_list('name', flat=True))
    
    def validate_national_code(self, value):
        if value and (len(value) != 10 or not value.isdigit()):
            raise serializers.ValidationError("کد ملی باید ۱۰ رقم باشد")
        return value
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11 or not value.isdigit():
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value
    
    def validate_services(self, services):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        
        if not services:
            return services  # خالی بودن اشکالی ندارد
        
        for service in services:
            if service.business != business:
                raise serializers.ValidationError(f"خدمات '{service.name}' متعلق به سالن شما نیست")
        return services


class StaffLeaveSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    leave_type_display = serializers.CharField(source='get_leave_type_display', read_only=True)
    
    class Meta:
        model = StaffLeave
        fields = ['id', 'staff', 'staff_name', 'leave_type', 'leave_type_display',
                  'start_date', 'end_date', 'reason', 'status', 'status_display', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def get_staff_name(self, obj):
        return f"{obj.staff.first_name} {obj.staff.last_name}"


class StaffWorkLogSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    
    class Meta:
        model = StaffWorkLog
        fields = ['id', 'staff', 'staff_name', 'date', 'start_time', 'end_time', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def get_staff_name(self, obj):
        return f"{obj.staff.first_name} {obj.staff.last_name}"