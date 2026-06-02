from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django import forms
from .models import Staff, StaffLeave, StaffWorkLog, StaffWorkingDay  # ← اضافه شد
from Salons.models import Business
from Services.models import Service
from django.utils import timezone

class StaffWorkingDayInline(admin.TabularInline):
    """نمایش و مدیریت روزهای کاری پرسنل"""
    model = StaffWorkingDay
    extra = 7  # 7 روز هفته
    fields = ['day', 'start_time', 'end_time']
    ordering = ['day']


class BusinessFilterForStaff(SimpleListFilter):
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


class StaffForm(forms.ModelForm):
    """فرم سفارشی برای پرسنل با نمایش سرویس‌ها بر اساس سالن"""
    
    class Meta:
        model = Staff
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # دریافت business از منابع مختلف
        business_id = None
        
        # 1. از instance موجود (برای ویرایش)
        if self.instance and self.instance.pk and self.instance.business_id:
            business_id = self.instance.business_id
        
        # 2. از داده‌های POST (برای ایجاد)
        elif self.data.get('business'):
            business_id = self.data.get('business')
        
        # 3. از initial (برای ایجاد اولیه)
        elif self.initial.get('business'):
            business_id = self.initial.get('business')
        
        # 4. از request (برای کاربرانی که فقط یک سالن دارند)
        elif hasattr(self, '_request') and self._request:
            user = self._request.user
            if hasattr(user, 'staff_profile'):
                business_id = user.staff_profile.business_id
            elif user.businesses.exists():
                business_id = user.businesses.first().id
        
        # تنظیم queryset سرویس‌ها
        if business_id:
            self.fields['services'].queryset = Service.objects.filter(business_id=business_id, is_active=True)
            self.fields['services'].help_text = "سرویس‌هایی که این پرسنل ارائه می‌دهد"
        else:
            # نمایش همه سرویس‌ها (اختیاری) یا پیام راهنما
            self.fields['services'].queryset = Service.objects.none()
            self.fields['services'].help_text = "ابتدا سالن را انتخاب کنید، سپس سرویس‌ها نمایش داده می‌شوند"
    
    def _get_request(self):
        return getattr(self, '_request', None)
    
    def set_request(self, request):
        self._request = request
        
    def clean_services(self):
        services = self.cleaned_data.get('services')
        business = self.cleaned_data.get('business')
        
        # اگر business انتخاب نشده، فعلاً اعتبارسنجی نکن
        if not business:
            return services
        
        for service in services:
            if service.business != business:
                raise forms.ValidationError(f"خدمات '{service.name}' متعلق به سالن '{business.name}' نیست")
        
        return services
    
@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    form = StaffForm
    list_display = ['first_name', 'last_name', 'phone_number', 'get_business', 'is_active']
    list_filter = [BusinessFilterForStaff, 'is_active']
    search_fields = ['first_name', 'last_name', 'phone_number', 'national_code']
    filter_horizontal = ['services']
    
    # ❗ مهم: اضافه کردن Inline برای روزهای کاری
    inlines = [StaffWorkingDayInline]
    
    fieldsets = (
        ('اطلاعات شخصی', {
            'fields': ('first_name', 'last_name', 'phone_number', 'national_code')
        }),
        ('اطلاعات شغلی', {
            'fields': ('business', 'services', 'is_active')
        }),
        ('حساب کاربری (اختیاری)', {
            'fields': ('user',),
            'classes': ('collapse',),
        }),
    )
    
    def get_business(self, obj):
        return obj.business.name if obj.business else '-'
    get_business.short_description = 'سالن'
    get_business.admin_order_field = 'business__name'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        
        return qs.none()
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """محدود کردن انتخاب سالن در فرم"""
        if db_field.name == 'business':
            if hasattr(request.user, 'staff_profile'):
                kwargs['queryset'] = Business.objects.filter(id=request.user.staff_profile.business.id)
            elif request.user.businesses.exists():
                kwargs['queryset'] = request.user.businesses.all()
        
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        """تنظیم خودکار business هنگام ایجاد پرسنل"""
        if not change and not obj.business_id:
            if hasattr(request.user, 'staff_profile'):
                obj.business = request.user.staff_profile.business
            elif request.user.businesses.exists():
                obj.business = request.user.businesses.first()
        super().save_model(request, obj, form, change)


    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form._request = request
        return form
    
    def delete_model(self, request, obj):
        from Customers.models import Appointment
        
        # بررسی نوبت‌های آینده
        future_appointments = Appointment.objects.filter(
            staff=obj,
            appointment_date__gte=timezone.now().date(),
            status__in=['pending', 'confirmed']
        )
        
        if future_appointments.exists():
            self.message_user(
                request, 
                f"این کارمند دارای {future_appointments.count()} نوبت آینده است، ابتدا نوبت‌ها را لغو یا منتقل کنید", 
                level='ERROR'
            )
            return
        
        obj.delete()
        self.message_user(request, "کارمند با موفقیت حذف شد", level='SUCCESS')
        
    
@admin.register(StaffLeave)
class StaffLeaveAdmin(admin.ModelAdmin):
    list_display = ['staff', 'leave_type', 'start_date', 'end_date', 'status']
    list_filter = ['status', 'leave_type', 'start_date']
    search_fields = ['staff__first_name', 'staff__last_name', 'staff__business__name']
    date_hierarchy = 'start_date'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('staff__business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(staff=request.user.staff_profile)
        elif request.user.businesses.exists():
            return qs.filter(staff__business__owner=request.user)
        
        return qs.none()


@admin.register(StaffWorkLog)
class StaffWorkLogAdmin(admin.ModelAdmin):
    list_display = ['staff', 'date', 'start_time', 'end_time']
    list_filter = ['date', 'staff']
    search_fields = ['staff__first_name', 'staff__last_name']
    date_hierarchy = 'date'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('staff__business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(staff=request.user.staff_profile)
        elif request.user.businesses.exists():
            return qs.filter(staff__business__owner=request.user)
        
        return qs.none()