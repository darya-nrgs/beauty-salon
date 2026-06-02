from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin  # ← اضافه کنید
from django.utils import timezone
from .models import Subscription, BusinessReport, ServiceReport ,Discount


class SubscriptionSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    plan_type_display = serializers.CharField(source='get_plan_type_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    is_expired = serializers.SerializerMethodField()
    
    class Meta:
        model = Subscription
        fields = ['id', 'plan_type', 'plan_type_display', 'price', 'start_date', 'end_date',
                  'is_active', 'payment_status', 'payment_status_display', 'is_expired', 
                  'transaction_id', 'created_at']
        read_only_fields = ['id', 'created_at', 'transaction_id']
    
    def get_is_expired(self, obj):
        return obj.end_date < timezone.now() if obj.end_date else False


class BusinessReportSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    class Meta:
        model = BusinessReport
        fields = ['id', 'report_date', 'new_customers_count', 'total_customers',
                  'total_revenue', 'cancelled_appointments', 'total_appointments',
                  'average_rating', 'created_at']
        read_only_fields = ['id', 'created_at']


class ServiceReportSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    service_name = serializers.CharField(source='service.name', read_only=True)
    
    class Meta:
        model = ServiceReport
        fields = ['id', 'service', 'service_name', 'period_start', 'period_end',
                  'total_appointments', 'total_revenue', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def validate_service(self, value):
        business = self.context.get('business')
        if value.business != business:
            raise serializers.ValidationError("این خدمات متعلق به سالن شما نیست")
        return value
    

class DiscountSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    is_valid = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = Discount
        fields = ['id', 'code', 'name', 'discount_type', 'value', 
                  'max_usage', 'used_count', 'start_date', 'end_date', 
                  'is_active', 'business', 'is_valid']
        read_only_fields = ['id', 'used_count', 'business']
    
    # ✅ ID 40: درصد بین 1 تا 100
    def validate_value(self, value):
        discount_type = self.initial_data.get('discount_type')
        if discount_type == 'percentage' and (value < 1 or value > 100):
            raise serializers.ValidationError("درصد تخفیف باید بین 1 تا 100 باشد")
        if discount_type == 'fixed' and value <= 0:
            raise serializers.ValidationError("مبلغ تخفیف باید بزرگتر از صفر باشد")
        return value
    
    # ✅ ID 41: تاریخ انقضا معتبر
    def validate(self, data):
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        
        if start_date and end_date and start_date >= end_date:
            raise serializers.ValidationError({
                'end_date': 'تاریخ انقضا باید بعد از تاریخ شروع باشد'
            })
        
        if end_date and end_date < timezone.now():
            raise serializers.ValidationError({
                'end_date': 'تاریخ انقضا نمی‌تواند در گذشته باشد'
            })
        
        return data
    
    # ✅ ID 42: بیش از سقف استفاده نباشد (در مدل با is_valid بررسی می‌شود)
    def validate_max_usage(self, value):
        if value < 1:
            raise serializers.ValidationError("حداکثر تعداد استفاده باید حداقل 1 باشد")
        return value