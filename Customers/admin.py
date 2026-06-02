# Customers/admin.py
from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.http import HttpResponseRedirect
from django.urls import reverse
from .models import Customer,Payment, Appointment, CustomerBusiness
from Salons.models import Business
from Staff.models import Staff
from Services.models import Service


class CustomerBusinessInline(admin.TabularInline):
    """نمایش و مدیریت اتصال مشتری به سالن‌ها"""
    model = CustomerBusiness
    extra = 1
    autocomplete_fields = ['business']
    fields = ['business', 'visits_in_this_business', 'spent_in_this_business', 'first_visit_date', 'last_visit_date']
    readonly_fields = ['visits_in_this_business', 'spent_in_this_business', 'first_visit_date', 'last_visit_date']


class BusinessFilterForCustomer(SimpleListFilter):
    title = 'سالن'
    parameter_name = 'business'

    def lookups(self, request, model_admin):
        if request.user.is_superuser:
            return [(b.id, b.name) for b in Business.objects.all()]
        elif hasattr(request.user, 'staff_profile'):
            return [(request.user.staff_profile.business.id, request.user.staff_profile.business.name)]
        elif request.user.businesses.exists():
            return [(b.id, b.name) for b in request.user.businesses.all()]
        return []

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(businesses__id=self.value())
        return queryset


class BusinessFilterForAppointment(SimpleListFilter):
    title = 'سالن'
    parameter_name = 'business'

    def lookups(self, request, model_admin):
        if request.user.is_superuser:
            return [(b.id, b.name) for b in Business.objects.all()]
        elif hasattr(request.user, 'staff_profile'):
            return [(request.user.staff_profile.business.id, request.user.staff_profile.business.name)]
        elif request.user.businesses.exists():
            return [(b.id, b.name) for b in request.user.businesses.all()]
        return []

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(business_id=self.value())
        return queryset


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['first_name', 'last_name', 'phone_number', 'birth_date', 'get_businesses', 'total_visits', 'total_spent']
    list_filter = [BusinessFilterForCustomer, 'gender', 'birth_date']
    search_fields = ['first_name', 'last_name', 'phone_number']
    readonly_fields = ['total_visits', 'total_spent', 'rating', 'created_at', 'updated_at']
    
    fields = ['first_name', 'last_name', 'phone_number', 'gender', 'birth_date', 'notes']
    
    inlines = [CustomerBusinessInline]
    
    def get_businesses(self, obj):
        businesses = obj.businesses.all()
        if businesses:
            return ", ".join([b.name for b in businesses])
        return '-'
    get_businesses.short_description = 'سالن‌ها'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).prefetch_related('businesses')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            business = request.user.staff_profile.business
        elif request.user.businesses.exists():
            business = request.user.businesses.first()
        else:
            return qs.none()
        
        return qs.filter(businesses=business)


class AppointmentForm(forms.ModelForm):
    """فرم سفارشی برای نوبت"""
    
    class Meta:
        model = Appointment
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # اجباری کردن سرویس‌ها
        self.fields['services'].required = True
        self.fields['services'].help_text = "حداقل یک سرویس باید انتخاب شود"
        
        # دریافت business_id
        business_id = None
        if self.instance and self.instance.pk and self.instance.business_id:
            business_id = self.instance.business_id
        elif self.initial.get('business'):
            business_id = self.initial.get('business')
        elif self.data.get('business'):
            business_id = self.data.get('business')
        
        # فیلتر کردن مقادیر بر اساس business
        if business_id:
            self.fields['customer'].queryset = Customer.objects.filter(businesses__id=business_id)
            self.fields['staff'].queryset = Staff.objects.filter(business_id=business_id, is_active=True)
            self.fields['services'].queryset = Service.objects.filter(business_id=business_id, is_active=True)
        else:
            self.fields['customer'].queryset = Customer.objects.none()
            self.fields['staff'].queryset = Staff.objects.none()
            self.fields['services'].queryset = Service.objects.none()

    def clean(self):
        cleaned_data = super().clean()
        appointment_date = cleaned_data.get('appointment_date')
        appointment_time = cleaned_data.get('appointment_time')
        business = cleaned_data.get('business')
        staff = cleaned_data.get('staff')
        services = cleaned_data.get('services')
        if not services or services.count() == 0:
            raise ValidationError({'services': 'حداقل یک سرویس باید انتخاب شود'})
        # اعتبارسنجی باز بودن سالن
        if business and appointment_date:
            from Salons.models import BusinessHours
            if not BusinessHours.is_business_open_on_date(business, appointment_date):
                raise ValidationError({
                    'appointment_date': f'سالن در تاریخ {appointment_date} تعطیل است'
                })
        
        # اعتبارسنجی ساعت کاری سالن
        if business and appointment_date and appointment_time:
            from Salons.models import BusinessHours
            if not BusinessHours.is_time_in_business_hours(business, appointment_date, appointment_time):
                day_of_week = appointment_date.weekday()
                try:
                    hours = BusinessHours.objects.get(business=business, day=day_of_week)
                    raise ValidationError({
                        'appointment_time': f'ساعت کاری سالن از {hours.opening_time} تا {hours.closing_time} است'
                    })
                except BusinessHours.DoesNotExist:
                    raise ValidationError({
                        'appointment_time': 'ساعت کاری سالن برای این روز مشخص نشده است'
                    })
        
        # اعتبارسنجی روز کاری پرسنل
        if staff and appointment_date:
            from Staff.models import StaffWorkingDay
            if not StaffWorkingDay.is_staff_working_on_date(staff, appointment_date):
                raise ValidationError({
                    'staff': f'پرسنل {staff.first_name} {staff.last_name} در این روز کار نمی‌کند'
                })
        
        return cleaned_data

@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    form = AppointmentForm
    list_display = ['id', 'get_customer_name', 'appointment_date', 'appointment_time', 'get_services_display', 'status']
    list_filter = [BusinessFilterForAppointment, 'status', 'appointment_date']
    search_fields = ['customer__first_name', 'customer__last_name', 'customer__phone_number']
    date_hierarchy = 'appointment_date'
    raw_id_fields = ['customer', 'staff', 'business']
    filter_horizontal = ['services']
    readonly_fields = ['created_at', 'updated_at']
    
    def get_customer_name(self, obj):
        if obj.customer:
            return f"{obj.customer.first_name} {obj.customer.last_name}"
        return '-'
    get_customer_name.short_description = 'مشتری'
    
    def get_services_display(self, obj):
        """نمایش سرویس‌ها - فقط برای اشیایی که در دیتابیس ذخیره شده‌اند"""
        if obj.pk and obj.services.exists():
            return ", ".join([s.name for s in obj.services.all()])
        return '-'
    get_services_display.short_description = 'خدمات'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('customer', 'business', 'staff').prefetch_related('services')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        
        return qs.none()
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'business':
            if hasattr(request.user, 'staff_profile'):
                kwargs['queryset'] = Business.objects.filter(id=request.user.staff_profile.business.id)
            elif request.user.businesses.exists():
                kwargs['queryset'] = request.user.businesses.all()
        
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        """ذخیره مدل بدون دسترسی به services قبل از ذخیره"""
        # ابتدا business را تنظیم کن
        if not obj.business_id:
            if hasattr(request.user, 'staff_profile'):
                obj.business = request.user.staff_profile.business
            elif request.user.businesses.exists():
                obj.business = request.user.businesses.first()
        
        # ابتدا مدل را ذخیره کن تا id بگیرد
        super().save_model(request, obj, form, change)
    
    def save_related(self, request, form, formsets, change):
        """بعد از ذخیره مدل، services را تنظیم کن"""
        # حالا که obj.id دارد، می‌توانیم services را تنظیم کنیم
        super().save_related(request, form, formsets, change)
    
   
   
    fieldsets = (
        ('اطلاعات اصلی', {
            'fields': ('customer', 'business', 'staff', 'services')
        }),
        ('زمان نوبت', {
            'fields': ('appointment_date', 'appointment_time')
        }),
        ('وضعیت و بیعانه', {
            'fields': ('status', 'has_deposit', 'deposit_amount', 'notes')
        }),
        ('اطلاعات سیستمی', {
            'fields': ('created_at', 'updated_at', 'cancellation_reason'),
            'classes': ('collapse',)
        }),
    )


@admin.register(CustomerBusiness)
class CustomerBusinessAdmin(admin.ModelAdmin):
    list_display = ['customer', 'business', 'visits_in_this_business', 'spent_in_this_business']
    list_filter = ['business']
    search_fields = ['customer__first_name', 'customer__last_name', 'customer__phone_number']
    raw_id_fields = ['customer']
    
    
@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['appointment', 'amount', 'method', 'payment_date', 'is_verified']
    list_filter = ['method', 'is_verified', 'payment_date']
    search_fields = ['appointment__customer__first_name', 'appointment__customer__last_name']
    raw_id_fields = ['appointment']  