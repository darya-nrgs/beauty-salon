from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin  # ← اضافه کنید
from .models import Business, BusinessHours, Province, City
from Users.serializers import UserResponseSerializer


class ProvinceSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    class Meta:
        model = Province
        fields = ['id', 'name', 'code']


class CitySerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    class Meta:
        model = City
        fields = ['id', 'name', 'province']


class BusinessSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    province_name = serializers.CharField(source='province.name', read_only=True)
    city_name = serializers.CharField(source='city.name', read_only=True)
    owner_name = serializers.SerializerMethodField()
    owner = UserResponseSerializer(read_only=True)
    business_hours = serializers.SerializerMethodField()
    categories_count = serializers.SerializerMethodField()
    services_count = serializers.SerializerMethodField()
    staff_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Business
        fields = [
            'id', 'owner', 'owner_name', 'name', 'logo', 'establishment_year',
            'address', 'province', 'city', 'province_name', 'city_name',
            'district', 'plaque', 'postal_code', 'phone',
            'latitude', 'longitude', 'is_ownership_verified', 'is_active', 
            'is_approved', 'approval_date', 'rejection_reason', 
            'rejection_reason_by_operator', 'business_hours', 'categories_count', 
            'services_count', 'staff_count', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'owner', 'created_at', 'updated_at', 'approval_date',
            'categories_count', 'services_count', 'staff_count',
            'province_name', 'city_name'
        ]
    
    def get_owner_name(self, obj):
        return f"{obj.owner.first_name or ''} {obj.owner.last_name or ''}".strip() or obj.owner.username
    
    def get_business_hours(self, obj):
        return BusinessHoursSerializer(obj.business_hours.all(), many=True).data
    
    def get_categories_count(self, obj):
        return obj.categories.filter(is_active=True).count()
    
    def get_services_count(self, obj):
        return obj.services.filter(is_active=True).count()
    
    def get_staff_count(self, obj):
        return obj.staff.filter(is_active=True).count()


class BusinessHoursSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    day_name = serializers.CharField(source='get_day_display', read_only=True)
    
    class Meta:
        model = BusinessHours
        fields = ['id', 'day', 'day_name', 'is_open', 'opening_time', 'closing_time']
    
    def validate(self, data):
        business = self.context.get('business')
        day = data.get('day')
        
        if business and day is not None:
            queryset = BusinessHours.objects.filter(business=business, day=day)
            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({'day': 'ساعت کاری این روز قبلاً ثبت شده است'})
        return data


class BusinessHoursBulkSerializer(serializers.Serializer):
    hours = BusinessHoursSerializer(many=True)
    
    def validate_hours(self, value):
        days = [h['day'] for h in value]
        if len(days) != len(set(days)):
            raise serializers.ValidationError("روزهای تکراری وجود دارند")
        
        for hour_data in value:
            if hour_data.get('is_open'):
                if not hour_data.get('opening_time'):
                    raise serializers.ValidationError("ساعت شروع برای روزهای فعال الزامی است")
                if not hour_data.get('closing_time'):
                    raise serializers.ValidationError("ساعت پایان برای روزهای فعال الزامی است")
                if hour_data['opening_time'] >= hour_data['closing_time']:
                    raise serializers.ValidationError("ساعت پایان باید بعد از ساعت شروع باشد")
        return value