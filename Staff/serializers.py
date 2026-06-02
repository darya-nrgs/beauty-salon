# Staff/serializers.py
from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin
from django.utils import timezone
from .models import Staff, StaffLeave, StaffWorkLog, StaffWorkingDay
from Services.models import Service
from datetime import date


class StaffWorkingDaySerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    day_name = serializers.SerializerMethodField()
    
    class Meta:
        model = StaffWorkingDay
        fields = ['id', 'staff', 'day', 'day_name', 'start_time', 'end_time']
        read_only_fields = ['id']
    
    def get_day_name(self, obj):
        days = ['شنبه', 'یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنج‌شنبه', 'جمعه']
        return days[obj.day] if 0 <= obj.day < len(days) else '-'

    def validate(self, data):
        staff = data.get('staff')
        day = data.get('day')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        
        # بررسی تداخل شیفت
        overlapping = StaffWorkingDay.objects.filter(
            staff=staff, 
            day=day
        ).exclude(pk=self.instance.pk if self.instance else None)
        
        for existing in overlapping:
            if (start_time < existing.end_time and end_time > existing.start_time):
                raise serializers.ValidationError({
                    'start_time': f'این شیفت با شیفت دیگر ({existing.start_time} تا {existing.end_time}) تداخل دارد'
                })
        
        # بررسی منطقی بودن زمان
        if start_time and end_time and start_time >= end_time:
            raise serializers.ValidationError({
                'start_time': 'ساعت شروع باید از ساعت پایان کمتر باشد'
            })
        
        return data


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
    
    def validate_services(self, services):
        if not services:
            raise serializers.ValidationError("حداقل یک تخصص باید برای پرسنل انتخاب شود")
        
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        
        for service in services:
            if service.business != business:
                raise serializers.ValidationError(f"خدمات '{service.name}' متعلق به سالن شما نیست")
        return services
    
    def validate_national_code(self, value):
        if value and (len(value) != 10 or not value.isdigit()):
            raise serializers.ValidationError("کد ملی باید ۱۰ رقم باشد")
        return value
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11 or not value.isdigit():
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value
    
    def create(self, validated_data):
        services = validated_data.pop('services', [])
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        
        # بررسی یکتایی
        national_code = validated_data.get('national_code')
        phone_number = validated_data.get('phone_number')
        
        if national_code and Staff.objects.filter(business=business, national_code=national_code).exists():
            raise serializers.ValidationError({'national_code': 'این کد ملی قبلاً ثبت شده است'})
        if Staff.objects.filter(business=business, phone_number=phone_number).exists():
            raise serializers.ValidationError({'phone_number': 'این شماره تماس قبلاً ثبت شده است'})
        
        validated_data['business'] = business
        staff = Staff.objects.create(**validated_data)
        staff.services.set(services)
        return staff
    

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

    def validate(self, data):
        staff = data.get('staff')
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        
        if start_date and end_date and start_date > end_date:
            raise serializers.ValidationError({
                'start_date': 'تاریخ شروع باید از تاریخ پایان کمتر باشد'
            })
        
        # بررسی تداخل با مرخصی‌های دیگر
        if staff and start_date and end_date:
            overlapping = StaffLeave.objects.filter(
                staff=staff,
                start_date__lte=end_date,
                end_date__gte=start_date,
                status__in=['pending', 'approved']
            ).exclude(pk=self.instance.pk if self.instance else None)
            
            if overlapping.exists():
                raise serializers.ValidationError(
                    'این بازه زمانی با مرخصی دیگر تداخل دارد'
                )
        
        return data
class StaffWorkLogSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    
    class Meta:
        model = StaffWorkLog
        fields = ['id', 'staff', 'staff_name', 'date', 'start_time', 'end_time', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def get_staff_name(self, obj):
        return f"{obj.staff.first_name} {obj.staff.last_name}"