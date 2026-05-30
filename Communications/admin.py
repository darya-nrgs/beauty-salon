from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django import forms
from django.core.exceptions import ValidationError
from django.contrib import messages
from .models import Notification, SMSTemplate, SMSLog, Ticket
from Salons.models import Business
from Staff.models import Staff


class BusinessFilterForNotification(SimpleListFilter):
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


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['title', 'get_business', 'get_staff', 'notification_type', 'is_read', 'created_at']
    list_filter = [BusinessFilterForNotification, 'notification_type', 'is_read', 'created_at']
    search_fields = ['title', 'message', 'business__name', 'staff__first_name', 'staff__last_name']
    readonly_fields = ['created_at']
    
    fieldsets = (
        ('اطلاعات اصلی', {
            'fields': ('business', 'staff', 'title', 'message', 'notification_type')
        }),
        ('وضعیت', {
            'fields': ('is_read',),
            'classes': ('collapse',)
        }),
        ('تاریخچه', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
    
    def get_business(self, obj):
        return obj.business.name if obj.business else '-'
    get_business.short_description = 'سالن'
    get_business.admin_order_field = 'business__name'
    
    def get_staff(self, obj):
        return f"{obj.staff.first_name} {obj.staff.last_name}" if obj.staff else '-'
    get_staff.short_description = 'پرسنل'
    get_staff.admin_order_field = 'staff__first_name'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('business', 'staff')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        
        return qs.none()
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """محدود کردن انتخاب‌ها در فرم"""
        
        if db_field.name == 'business':
            if not request.user.is_superuser:
                if hasattr(request.user, 'staff_profile'):
                    kwargs['queryset'] = Business.objects.filter(id=request.user.staff_profile.business.id)
                elif request.user.businesses.exists():
                    kwargs['queryset'] = request.user.businesses.all()
        
        elif db_field.name == 'staff':
            kwargs['queryset'] = Staff.objects.filter(is_active=True)
            
            if hasattr(request.user, 'staff_profile'):
                kwargs['queryset'] = Staff.objects.filter(
                    business=request.user.staff_profile.business,
                    is_active=True
                )
            elif request.user.businesses.exists():
                business = request.user.businesses.first()
                kwargs['queryset'] = Staff.objects.filter(business=business, is_active=True)
        
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
    
    def save_model(self, request, obj, form, change):
        """ذخیره با اعتبارسنجی"""
        
        # ❗ مهم: اعتبارسنجی - بررسی اینکه پرسنل متعلق به سالن انتخاب شده باشد
        if obj.business and obj.staff and obj.staff.business != obj.business:
            messages.error(
                request, 
                f'خطا: پرسنل "{obj.staff.first_name} {obj.staff.last_name}" متعلق به سالن "{obj.staff.business.name}" است، '
                f'اما شما سالن "{obj.business.name}" را انتخاب کرده‌اید!'
            )
            return  # عدم ذخیره
        
        # تنظیم خودکار business اگر انتخاب نشده باشد
        if not obj.business_id:
            if hasattr(request.user, 'staff_profile'):
                obj.business = request.user.staff_profile.business
            elif request.user.businesses.exists():
                obj.business = request.user.businesses.first()
        
        # اگر staff انتخاب شده و business ندارد، business را از staff بگیر
        if obj.staff and not obj.business_id:
            obj.business = obj.staff.business
        
        super().save_model(request, obj, form, change)
        

@admin.register(SMSTemplate)
class SMSTemplateAdmin(admin.ModelAdmin):
    list_display = ['name', 'business', 'is_active']
    list_filter = ['business', 'is_active']
    search_fields = ['name', 'content']


from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.contrib import messages
from .models import Notification, SMSTemplate, SMSLog, Ticket
from Salons.models import Business
from Staff.models import Staff


@admin.register(SMSLog)
class SMSLogAdmin(admin.ModelAdmin):
    list_display = ['customer_phone', 'get_business', 'message_preview', 'status', 'sent_at']
    list_filter = ['status', 'sent_at', 'business']
    search_fields = ['customer_phone', 'message']
    readonly_fields = ['customer_phone', 'message', 'status', 'sent_at', 'business']
    date_hierarchy = 'sent_at'
    
    def get_business(self, obj):
        return obj.business.name if obj.business else '-'
    get_business.short_description = 'سالن'
    get_business.admin_order_field = 'business__name'
    
    def message_preview(self, obj):
        return obj.message[:50] + '...' if len(obj.message) > 50 else obj.message
    message_preview.short_description = 'پیام'
    
    def has_add_permission(self, request):
        """غیرفعال کردن افزودن دستی - نمایش پیام به جای خطای 403"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """غیرفعال کردن ویرایش"""
        return False
    
    def changelist_view(self, request, extra_context=None):
        """اضافه کردن پیام هشدار در صفحه لیست"""
        messages.info(request, 'لاگ‌های پیامک فقط به صورت خودکار ایجاد می‌شوند و قابلیت افزودن دستی ندارند.')
        return super().changelist_view(request, extra_context)
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        
        return qs.none()
    
    
@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ['subject', 'user', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['subject', 'message', 'user__phone_number']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'