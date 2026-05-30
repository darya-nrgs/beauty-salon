from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin  # ← اضافه کنید
from django.utils import timezone
from .models import Subscription, BusinessReport, ServiceReport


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