from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin  
from .models import Notification, SMSTemplate, SMSLog, Ticket


# ============================================
# 🔔 Notification Serializer
# ============================================
class NotificationSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    notification_type_display = serializers.CharField(source='get_notification_type_display', read_only=True)
    staff_info = serializers.SerializerMethodField()  # اضافه شد: نمایش اطلاعات پرسنل بدون کوئری اضافی
    
    class Meta:
        model = Notification
        fields = ['id', 'notification_type', 'notification_type_display', 'title', 
                  'message', 'is_read', 'created_at', 'staff', 'staff_info', 'business']
        read_only_fields = ['id', 'created_at', 'business']
    
    def get_staff_info(self, obj):
        """نمایش اطلاعات پرسنل بدون ایجاد کوئری اضافی (با استفاده از select_related)"""
        if obj.staff and hasattr(obj, '_prefetched_staff'):
            # اگر قبلاً prefetch شده، از همان استفاده کن
            return {
                'id': obj.staff.id,
                'name': f"{obj.staff.first_name} {obj.staff.last_name}",
                'phone': obj.staff.phone_number
            }
        elif obj.staff_id:
            # اگر فقط ID را داریم، کوئری جدید نزن، فقط ID را برگردان
            return {'id': obj.staff_id}
        return None


# ============================================
# 📝 SMS Template Serializer
# ============================================
class SMSTemplateSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    business_name = serializers.SerializerMethodField()
    
    class Meta:
        model = SMSTemplate
        fields = ['id', 'name', 'content', 'variables', 'is_active', 'business', 'business_name']
        read_only_fields = ['id', 'business']
    
    def get_business_name(self, obj):
        """نمایش نام business بدون کوئری اضافی"""
        if obj.business_id:
            # از select_related استفاده شده، پس مستقیماً دسترسی داریم
            return obj.business.name if hasattr(obj, 'business') and obj.business else None
        return None


# ============================================
# 📤 SMS Log Serializer
# ============================================
class SMSLogSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    business_name = serializers.SerializerMethodField()
    
    class Meta:
        model = SMSLog
        fields = ['id', 'customer_phone', 'message', 'status', 'status_display', 
                  'sent_at', 'business', 'business_name']
        read_only_fields = ['id', 'sent_at', 'business']
    
    def get_business_name(self, obj):
        if obj.business_id:
            return obj.business.name if hasattr(obj, 'business') and obj.business else None
        return None


# ============================================
# 🎫 Ticket Serializer
# ============================================
class TicketSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    user_phone = serializers.SerializerMethodField()
    
    class Meta:
        model = Ticket
        fields = ['id', 'subject', 'message', 'status', 'status_display', 
                  'created_at', 'updated_at', 'response', 'responded_at', 
                  'user', 'user_phone']
        read_only_fields = ['id', 'created_at', 'updated_at', 'response', 'responded_at', 'user']
        extra_kwargs = {
            'message': {'write_only': True},  # پیام فقط هنگام ایجاد ارسال شود
            'response': {'read_only': True}   # پاسخ فقط خواندنی است
        }
    
    def get_user_phone(self, obj):
        """نمایش شماره کاربر بدون ایجاد کوئری اضافی"""
        if obj.user_id:
            return obj.user.phone_number if hasattr(obj, 'user') and obj.user else None
        return None
    
    def to_representation(self, instance):
        """کنترل دسترسی به فیلد response بر اساس نقش کاربر"""
        data = super().to_representation(instance)
        request = self.context.get('request')
        
        # فقط ادمین و اپراتور می‌توانند فیلد response را ببینند
        if request and request.user:
            is_admin = request.user.is_superuser or request.user.user_type == 'operator'
            if not is_admin and 'response' in data:
                data.pop('response')  # حذف فیلد response برای کاربران عادی
        
        return data


# ============================================
# 📨 Serializerهای مخصوص درخواست
# ============================================
class NotificationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['staff', 'title', 'message', 'notification_type']
        extra_kwargs = {'notification_type': {'required': False, 'default': 'salandar'}}

    def validate_staff(self, value):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            business = request.user.businesses.first()
            if business and value.business != business:
                raise serializers.ValidationError("این پرسنل متعلق به سالن شما نیست")
        return value


class SendSMSSerializer(serializers.Serializer):
    customer_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    phone_numbers = serializers.ListField(child=serializers.CharField(max_length=11), required=False)
    message = serializers.CharField(max_length=500)
    template_id = serializers.IntegerField(required=False)
    
    def validate(self, data):
        if not data.get('customer_ids') and not data.get('phone_numbers'):
            raise serializers.ValidationError("حداقل یکی از فیلدهای customer_ids یا phone_numbers باید پر شود")
        return data