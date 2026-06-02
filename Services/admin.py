# Services/admin.py
from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django.contrib import messages
from .models import ServiceCategory, Service ,CustomerServiceReminder
from Salons.models import Business
from Customers.models import Appointment

class BusinessFilterForService(SimpleListFilter):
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


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'business', 'is_active']
    list_filter = [BusinessFilterForService, 'is_active']
    search_fields = ['name']
    
    # حذف فیلد created_by و updated_by (اگر وجود دارند)
    def get_fields(self, request, obj=None):
        fields = ['name', 'business', 'description', 'icon', 'is_active']
        return fields
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        return qs.none()
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'business':
            if not request.user.is_superuser:
                if hasattr(request.user, 'staff_profile'):
                    kwargs['queryset'] = Business.objects.filter(id=request.user.staff_profile.business.id)
                elif request.user.businesses.exists():
                    kwargs['queryset'] = request.user.businesses.all()
                else:
                    kwargs['queryset'] = Business.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        # بررسی تکراری نبودن نام دسته‌بندی در همان سالن
        if not change:  # ایجاد جدید
            existing = ServiceCategory.objects.filter(
                name=obj.name, 
                business=obj.business
            ).exists()
            if existing:
                messages.error(request, f'دسته‌بندی "{obj.name}" قبلاً برای این سالن ثبت شده است!')
                return
        else:  # ویرایش
            existing = ServiceCategory.objects.filter(
                name=obj.name,
                business=obj.business
            ).exclude(pk=obj.pk).exists()
            if existing:
                messages.error(request, f'دسته‌بندی "{obj.name}" قبلاً برای این سالن ثبت شده است!')
                return
        super().save_model(request, obj, form, change)


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ['name', 'business', 'category', 'price', 'duration_minutes', 'is_active', 'is_periodic', 'reminder_days']
    list_filter = [BusinessFilterForService, 'category', 'is_active', 'is_periodic']
    search_fields = ['name','description']
    
    fieldsets = (
        ('اطلاعات پایه', {
            'fields': ('name', 'business', 'category', 'description', 'image')
        }),
        ('قیمت و مدت', {
            'fields': ('price', 'duration_minutes')
        }),
        ('تنظیمات دوره ترمیم', {
            'fields': ('is_periodic', 'reminder_days', 'reminder_text'),
            'classes': ('collapse',),
            'description': 'در صورت فعال بودن سرویس دوره‌ای، پس از هر بار انجام خدمت، یادآوری ترمیم برای مشتری ارسال می‌شود.'
        }),
        ('وضعیت', {
            'fields': ('is_active',)
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        return qs.none()
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'business':
            if not request.user.is_superuser:
                if hasattr(request.user, 'staff_profile'):
                    kwargs['queryset'] = Business.objects.filter(id=request.user.staff_profile.business.id)
                elif request.user.businesses.exists():
                    kwargs['queryset'] = request.user.businesses.all()
        
        elif db_field.name == 'category':
            business_id = request.GET.get('business') or request.POST.get('business')
            if business_id:
                kwargs['queryset'] = ServiceCategory.objects.filter(business_id=business_id)
            elif hasattr(request.user, 'staff_profile'):
                kwargs['queryset'] = ServiceCategory.objects.filter(business=request.user.staff_profile.business)
            elif request.user.businesses.exists():
                kwargs['queryset'] = ServiceCategory.objects.filter(business__owner=request.user)
        
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        # بررسی تکراری نبودن نام سرویس در همان سالن و دسته‌بندی
        if not change:
            existing = Service.objects.filter(
                name=obj.name,
                business=obj.business,
                category=obj.category
            ).exists()
            if existing:
                messages.error(request, f'سرویس "{obj.name}" قبلاً در این دسته‌بندی ثبت شده است!')
                return
        else:
            existing = Service.objects.filter(
                name=obj.name,
                business=obj.business,
                category=obj.category
            ).exclude(pk=obj.pk).exists()
            if existing:
                messages.error(request, f'سرویس "{obj.name}" قبلاً در این دسته‌بندی ثبت شده است!')
                return
        super().save_model(request, obj, form, change)
        
    def delete_model(self, request, obj):
        # بررسی استفاده در نوبت‌ها
        used_in_appointments = Appointment.objects.filter(services=obj).exists()
        
        if used_in_appointments:
            self.message_user(
                request,
                "این سرویس در نوبت‌ها استفاده شده است، نمی‌توان آن را حذف کرد. در صورت نیاز، آن را غیرفعال کنید.",
                level='ERROR'
            )
            return
        
        obj.delete()
        self.message_user(request, "سرویس با موفقیت حذف شد", level='SUCCESS')    
        
    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self.delete_model(request, obj)
    
@admin.register(CustomerServiceReminder)
class CustomerServiceReminderAdmin(admin.ModelAdmin):
    list_display = ['id', 'customer', 'service', 'next_reminder_date', 'reminder_sent', 'status']
    list_filter = ['reminder_sent', 'status', 'service']
    search_fields = ['customer__first_name', 'customer__last_name', 'customer__phone_number']
    # ✅ حذف readonly_fields چون این فیلدها در مدل وجود ندارند
    raw_id_fields = ['customer', 'appointment', 'service']