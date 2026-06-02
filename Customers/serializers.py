from rest_framework import serializers
from drf_dynamic_fields import DynamicFieldsMixin
from django.utils import timezone
from .models import Customer, Appointment,ServiceRating, CustomerBusiness, Payment
from Staff.serializers import StaffSerializer
from Services.models import Service
from datetime import datetime, timedelta,date  
from django.db.models import Sum 
from Staff.models import Staff
class CustomerSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    businesses_info = serializers.SerializerMethodField()
    
    class Meta:
        model = Customer
        fields = ['id', 'first_name', 'last_name', 'full_name', 'phone_number', 
                  'gender', 'birth_date', 'notes', 'total_visits', 'total_spent', 
                  'rating', 'businesses_info', 'created_at', 'updated_at']
        read_only_fields = ['id', 'total_visits', 'total_spent', 'rating', 'businesses_info', 'created_at', 'updated_at']
    
    def get_full_name(self, obj):
        return f"{obj.first_name or ''} {obj.last_name or ''}".strip()
    
    def get_businesses_info(self, obj):
        businesses = obj.businesses.all()
        return [{'id': b.id, 'name': b.name} for b in businesses]
    
    def validate_phone_number(self, value):
        if not value.startswith('09') or len(value) != 11 or not value.isdigit():
            raise serializers.ValidationError("شماره موبایل نامعتبر است")
        return value
    
    def validate_birth_date(self, value):
        if value and value > date.today():
            raise serializers.ValidationError("تاریخ تولد نمی‌تواند در آینده باشد")
        return value
    
    def validate(self, data):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        
        # بررسی یکتایی شماره موبایل در همان سالن (فقط برای ایجاد جدید)
        phone_number = data.get('phone_number')
        if phone_number and self.instance is None:
            existing_customer = Customer.objects.filter(phone_number=phone_number).first()
            if existing_customer:
                if not existing_customer.businesses.filter(id=business.id).exists():
                    raise serializers.ValidationError({
                        'phone_number': 'این شماره تماس قبلاً ثبت شده است. اگر صاحب آن هستید، از بخش جستجو استفاده کنید.'
                    })
        birth_date = data.get('birth_date')
        if birth_date:
            today = date.today()
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            if age > 120:
                raise serializers.ValidationError({'birth_date': 'تاریخ تولد نامعتبر است'})
            if age < 10:
                raise serializers.ValidationError({'birth_date': 'سن مشتری باید بیشتر از 10 سال باشد'})
        
        return data
    
    
class AppointmentSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    services_names = serializers.SerializerMethodField()
    services = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Service.objects.all(),
        required=False
    )
    staff = StaffSerializer(read_only=True)
    staff_id = serializers.PrimaryKeyRelatedField(
        source='staff',
        queryset=Staff.objects.all(),
        write_only=True,
        required=False
    )
    customer_info = serializers.SerializerMethodField()
    
    class Meta:
        model = Appointment
        fields = ['id', 'customer', 'customer_info', 'services', 'services_names',
                  'staff', 'staff_name', 'appointment_date', 'appointment_time', 
                  'has_deposit','staff_id', 'deposit_amount', 'status', 'status_display', 
                  'notes', 'cancellation_reason', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at', 'status', 'status_display']
    
    def get_staff_name(self, obj):
        return f"{obj.staff.first_name} {obj.staff.last_name}" if obj.staff else None
    
    def get_services_names(self, obj):
        return list(obj.services.values_list('name', flat=True))
    
    def get_customer_info(self, obj):
        if obj.customer:
            return {
                'id': obj.customer.id,
                'name': f"{obj.customer.first_name} {obj.customer.last_name}",
                'phone': obj.customer.phone_number
            }
        return None
    
    def validate_customer(self, value):
        business = self.context.get('business')
        if not business:
            raise serializers.ValidationError("شناسه سالن یافت نشد")
        if value and not value.businesses.filter(id=business.id).exists():
            raise serializers.ValidationError("این مشتری متعلق به سالن شما نیست")
        return value
    
    def validate(self, data):
        business = self.context.get('business')
        
        #: انتخاب مشتری اجباری
        if not data.get('customer'):
            raise serializers.ValidationError({'customer': 'انتخاب مشتری الزامی است'})
        
        # محاسبه مجموع زمان سرویس‌ها
        total_duration = 0
        if data.get('services'):
            for service in data['services']:
                if service.business != business:
                    raise serializers.ValidationError({
                        'services': f"خدمات '{service.name}' متعلق به سالن شما نیست"
                    })
                total_duration += service.duration_minutes

        #: حداقل یک سرویس
        if not data.get('services'):
            raise serializers.ValidationError({'services': 'حداقل یک سرویس باید انتخاب شود'})
        
        # بررسی تعلق پرسنل به سالن
        if data.get('staff') and data['staff'].business != business:
            raise serializers.ValidationError({'staff': 'این پرسنل متعلق به سالن شما نیست'})
        
        # اعتبارسنجی بیعانه
        if data.get('has_deposit') and not data.get('deposit_amount'):
            raise serializers.ValidationError({'deposit_amount': 'مبلغ بیعانه الزامی است'})
        
        if data.get('deposit_amount') and data['deposit_amount'] < 0:
            raise serializers.ValidationError({'deposit_amount': 'مبلغ بیعانه نمی‌تواند منفی باشد'})
        
        appointment_date = data.get('appointment_date')
        appointment_time = data.get('appointment_time')
        staff = data.get('staff')
        
        if not staff:
            raise serializers.ValidationError({'staff_id': 'انتخاب کارمند الزامی است'})
        customer = data.get('customer')
        
        #: تاریخ نوبت در گذشته نباشد
        if appointment_date and appointment_date < timezone.now().date():
            raise serializers.ValidationError({'appointment_date': 'تاریخ نوبت نمی‌تواند گذشته باشد'})
        
        #: ساعت معتبر
        if appointment_time:
            time_str = appointment_time.strftime('%H:%M')
            if time_str < '08:00' or time_str > '22:00':
                raise serializers.ValidationError({'appointment_time': 'ساعت نوبت باید بین ۸:۰۰ تا ۲۲:۰۰ باشد'})
        
        #: عدم همپوشانی نوبت‌های کارمند
        if appointment_date and appointment_time and staff:
            start_datetime = datetime.combine(appointment_date, appointment_time)
            end_datetime = start_datetime + timedelta(minutes=total_duration)
            
            overlapping = Appointment.objects.filter(
                business=business,
                staff=staff,
                appointment_date=appointment_date,
                status__in=['pending', 'confirmed']
            ).exclude(pk=self.instance.pk if self.instance else None)
            
            for existing in overlapping:
                existing_start = datetime.combine(existing.appointment_date, existing.appointment_time)
                existing_duration = existing.services.aggregate(total=Sum('duration_minutes'))['total'] or 0
                existing_end = existing_start + timedelta(minutes=existing_duration)
                
                if start_datetime < existing_end and end_datetime > existing_start:
                    staff_name = staff.first_name or staff.first_name
                    raise serializers.ValidationError({
                        'appointment_time': f'این زمان با نوبت دیگر برای پرسنل {staff_name} تداخل دارد'
                    })
        # ============================================
        # : فاصله استراحت بین نوبت‌ها
        # ============================================
        from django.conf import settings
        BREAK_TIME_MINUTES = getattr(settings, 'APPOINTMENT_BREAK_TIME', 15)  # 15 دقیقه پیش‌فرض
        
        if staff and appointment_date and appointment_time:
            if not Appointment.has_break_time(business, staff, appointment_date, appointment_time, BREAK_TIME_MINUTES):
                raise serializers.ValidationError({
                    'appointment_time': f'باید حداقل {BREAK_TIME_MINUTES} دقیقه فاصله استراحت بین نوبت‌ها رعایت شود'
                })
        
        # : اعتبارسنجی باز بودن سالن
        if business and appointment_date and appointment_time:
            from Salons.models import BusinessHours
            
            if not BusinessHours.is_business_open_on_date(business, appointment_date):
                raise serializers.ValidationError({
                    'appointment_date': f'سالن در تاریخ {appointment_date} تعطیل است'
                })
            
            if not BusinessHours.is_time_in_business_hours(business, appointment_date, appointment_time):
                day_of_week = appointment_date.weekday()
                try:
                    hours = BusinessHours.objects.get(business=business, day=day_of_week)
                    open_time = hours.opening_time.strftime('%H:%M')
                    close_time = hours.closing_time.strftime('%H:%M')
                    raise serializers.ValidationError({
                        'appointment_time': f'ساعت کاری سالن از {open_time} تا {close_time} است'
                    })
                except BusinessHours.DoesNotExist:
                    raise serializers.ValidationError({
                        'appointment_time': 'ساعت کاری سالن برای این روز مشخص نشده است'
                    })
        
        # : اعتبارسنجی روزهای کاری پرسنل
        if staff and appointment_date and appointment_time:
            from Staff.models import StaffWorkingDay, StaffLeave
            
            if not StaffWorkingDay.is_staff_working_on_date(staff, appointment_date):
                raise serializers.ValidationError({
                    'staff': f'پرسنل {staff.first_name} {staff.last_name} در روز {appointment_date} کار نمی‌کند'
                })
            
            if not StaffWorkingDay.is_time_in_staff_working_hours(staff, appointment_date, appointment_time):
                day_of_week = appointment_date.weekday()
                try:
                    working_day = StaffWorkingDay.objects.get(staff=staff, day=day_of_week)
                    start_time = working_day.start_time.strftime('%H:%M')
                    end_time = working_day.end_time.strftime('%H:%M')
                    raise serializers.ValidationError({
                        'appointment_time': f'ساعت کاری پرسنل {staff.first_name} {staff.last_name} از {start_time} تا {end_time} است'
                    })
                except StaffWorkingDay.DoesNotExist:
                    raise serializers.ValidationError({
                        'staff': f'ساعت کاری پرسنل {staff.first_name} {staff.last_name} برای این روز مشخص نشده است'
                    })
            
            # بررسی مرخصی کارمند
            if StaffLeave.objects.filter(
                staff=staff,
                status='approved',
                start_date__lte=appointment_date,
                end_date__gte=appointment_date
            ).exists():
                raise serializers.ValidationError({
                    'staff': f'پرسنل {staff.first_name} {staff.last_name} در تاریخ {appointment_date} در مرخصی است'
                })
        
        # ============================================
        #  عدم ثبت نوبت تکراری مشتری در یک زمان
        # ============================================
        if customer and appointment_date and appointment_time:
            start_datetime = datetime.combine(appointment_date, appointment_time)
            end_datetime = start_datetime + timedelta(minutes=total_duration)
            
            overlapping_customer = Appointment.objects.filter(
                business=business,
                customer=customer,
                appointment_date=appointment_date,
                status__in=['pending', 'confirmed']
            ).exclude(pk=self.instance.pk if self.instance else None)
            
            for existing in overlapping_customer:
                existing_start = datetime.combine(existing.appointment_date, existing.appointment_time)
                existing_duration = existing.services.aggregate(total=Sum('duration_minutes'))['total'] or 0
                existing_end = existing_start + timedelta(minutes=existing_duration)
                
                if start_datetime < existing_end and end_datetime > existing_start:
                    raise serializers.ValidationError({
                        'appointment_time': 'این مشتری در این زمان نوبت فعال دیگری دارد'
                    })
        
        return data
    
    def create(self, validated_data):
        services = validated_data.pop('services', [])
        appointment = Appointment.objects.create(**validated_data)
        appointment.services.set(services)
        return appointment
    
    def update(self, instance, validated_data):
        services = validated_data.pop('services', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if services is not None:
            instance.services.set(services)
        return instance

class CustomerBusinessSerializer(DynamicFieldsMixin, serializers.ModelSerializer):  # ← اضافه کنید
    customer_name = serializers.SerializerMethodField()
    business_name = serializers.CharField(source='business.name', read_only=True)
    
    class Meta:
        model = CustomerBusiness
        fields = ['id', 'customer', 'customer_name', 'business', 'business_name',
                  'visits_in_this_business', 'spent_in_this_business', 
                  'rating_in_this_business', 'first_visit_date', 'last_visit_date']
        read_only_fields = ['id', 'first_visit_date', 'last_visit_date']
    
    def get_customer_name(self, obj):
        return f"{obj.customer.first_name} {obj.customer.last_name}"


class ServiceRatingSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    appointment_id = serializers.IntegerField(source='appointment.id', read_only=True)
    customer_name = serializers.SerializerMethodField()
    services_names = serializers.SerializerMethodField()
    business_name = serializers.SerializerMethodField()
    
    class Meta:
        model = ServiceRating
        fields = ['id', 'appointment_id', 'customer', 'customer_name', 'services_names', 
                  'business_name', 'rating', 'comment', 'created_at']
        read_only_fields = ['id', 'created_at']
    
    def get_customer_name(self, obj):
        return f"{obj.customer.first_name} {obj.customer.last_name}"
    
    def get_services_names(self, obj):
        return list(obj.appointment.services.values_list('name', flat=True))
    
    def get_business_name(self, obj):
        return obj.appointment.business.name if obj.appointment.business else None
    
    
class PaymentSerializer(DynamicFieldsMixin, serializers.ModelSerializer):
    appointment_id = serializers.IntegerField(source='appointment.id', read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    
    class Meta:
        model = Payment
        fields = ['id', 'appointment', 'appointment_id', 'amount', 'method', 
                  'method_display', 'transaction_id', 'payment_date', 'is_verified']
        read_only_fields = ['id', 'payment_date']
    
    # : مبلغ بزرگتر از صفر
    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("مبلغ پرداختی باید بزرگتر از صفر باشد")
        return value
    
    # : مبلغ بیشتر از فاکتور نباشد
    def validate(self, data):
        appointment = data.get('appointment')
        amount = data.get('amount')
        
        if appointment and amount:
            total_price = appointment.total_price
            if amount > total_price:
                raise serializers.ValidationError({
                    'amount': f'مبلغ پرداختی ({amount}) نمی‌تواند بیشتر از مبلغ فاکتور ({total_price}) باشد'
                })
        
        # عدم ثبت پرداخت تکراری
        if appointment and Payment.objects.filter(appointment=appointment).exists():
            raise serializers.ValidationError({
                'appointment': 'برای این نوبت قبلاً پرداخت ثبت شده است'
            })
        
        return data
