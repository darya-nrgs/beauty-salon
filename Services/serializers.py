from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin  # ← اضافه کنید
from .models import Service, ServiceCategory


class ServiceCategorySerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    services_count = serializers.SerializerMethodField()
    services = serializers.SerializerMethodField()
    
    class Meta:
        model = ServiceCategory
        fields = ['id', 'name', 'description', 'icon', 'is_active', 'services_count', 'services']
        read_only_fields = ['id']
    
    def get_services_count(self, obj):
        return obj.services.filter(is_active=True).count()
    
    def get_services(self, obj):
        # بهینه‌سازی: فقط فیلدهای ضروری برای خدمات
        return ServiceSerializer(obj.services.filter(is_active=True), many=True).data
    
    def validate(self, data):
        request = self.context.get('request')
        if request and request.user and self.instance is None:
            business = request.user.businesses.first()
            if not business:
                raise serializers.ValidationError("ابتدا کسب و کار خود را ثبت کنید")
        return data


class ServiceSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    category_name = serializers.CharField(source='category.name', read_only=True)
    business_name = serializers.SerializerMethodField()  # اضافه شد
    
    class Meta:
        model = Service
        fields = ['id', 'category', 'category_name', 'name', 'description', 'image',
                  'duration_minutes', 'price', 'is_active', 'business_name',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
    
    def get_business_name(self, obj):
        """نمایش نام کسب‌وکار بدون کوئری اضافی"""
        return obj.business.name if hasattr(obj, 'business') and obj.business else None
    
    def validate_category(self, value):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        if value and value.business != business:
            raise serializers.ValidationError("این دسته‌بندی متعلق به سالن شما نیست")
        return value
    
    def validate_duration_minutes(self, value):
        if value < 5 or value > 600:
            raise serializers.ValidationError("مدت زمان باید بین ۵ تا ۶۰۰ دقیقه باشد")
        return value
    
    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("قیمت نمی‌تواند منفی باشد")
        return value
    
    def create(self, validated_data):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        validated_data['business'] = business
        return super().create(validated_data)
    
    def update(self, instance, validated_data):
        business = self.context.get('business')
        if instance.business != business:
            raise serializers.ValidationError("شما اجازه ویرایش این خدمات را ندارید")
        return super().update(instance, validated_data)
    
    def validate_name(self, value):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        
        # بررسی تکراری بودن نام سرویس در همان سالن
        queryset = Service.objects.filter(
            business=business, 
            name__iexact=value
        )
        
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        
        if queryset.exists():
            raise serializers.ValidationError("یک سرویس با این نام قبلاً در این سالن ثبت شده است")
        
        return value