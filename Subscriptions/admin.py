from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django import forms
from django.utils import timezone
from django.db.models import Count, Sum, Avg
from .models import Subscription, BusinessReport, ServiceReport
from Customers.models import Customer, Appointment
from Salons.models import Business
from Services.models import Service


class BusinessReportForm(forms.ModelForm):
    class Meta:
        model = BusinessReport
        fields = ['report_date', 'business']
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        
        report_date = instance.report_date
        business = instance.business
        
        if business and report_date:
            appointments = Appointment.objects.filter(
                business=business,
                appointment_date=report_date
            )
            
            new_customers = Customer.objects.filter(
                businesses=business,
                created_at__date=report_date
            ).count()
            
            total_customers = Customer.objects.filter(
                businesses=business,
                created_at__date__lte=report_date
            ).count()
            
            completed_appointments = appointments.filter(status='completed')
            total_revenue = completed_appointments.aggregate(
                total=Sum('services__price')
            )['total'] or 0
            
            cancelled_appointments = appointments.filter(status='cancelled').count()
            total_appointments = appointments.count()
            
            avg_rating = Customer.objects.filter(
                businesses=business
            ).aggregate(avg=Avg('rating'))['avg'] or 0
            
            pending_appointments = appointments.filter(status='pending').count()
            
            instance.new_customers_count = new_customers
            instance.total_customers = total_customers
            instance.total_revenue = total_revenue
            instance.cancelled_appointments = cancelled_appointments
            instance.total_appointments = total_appointments
            instance.average_rating = round(avg_rating, 1)
            instance.pending_appointments = pending_appointments
        
        if commit:
            instance.save()
        return instance


class ServiceReportForm(forms.ModelForm):
    """فرم سفارشی برای گزارش خدمات با محاسبه خودکار"""
    
    class Meta:
        model = ServiceReport
        fields = ['service', 'period_start', 'period_end']
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        
        service = instance.service
        period_start = instance.period_start
        period_end = instance.period_end
        
        if service and period_start and period_end:
            # ❗ مهم: تنظیم خودکار business از روی سرویس
            instance.business = service.business
            
            # پیدا کردن نوبت‌های تکمیل شده در بازه زمانی که این سرویس را دارند
            appointments = Appointment.objects.filter(
                business=service.business,
                status='completed',
                appointment_date__gte=period_start,
                appointment_date__lte=period_end,
                services=service
            )
            
            # تعداد کل نوبت‌ها
            total_appointments = appointments.count()
            
            # درآمد کل (قیمت این سرویس × تعداد)
            total_revenue = service.price * total_appointments
            
            instance.total_appointments = total_appointments
            instance.total_revenue = total_revenue
        
        if commit:
            instance.save()
        return instance


class BusinessFilter(SimpleListFilter):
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


@admin.register(BusinessReport)
class BusinessReportAdmin(admin.ModelAdmin):
    form = BusinessReportForm
    list_display = ['business', 'report_date', 'new_customers_count', 'total_customers', 
                    'total_revenue', 'total_appointments', 'average_rating']
    list_filter = [BusinessFilter, 'report_date']
    search_fields = ['business__name']
    readonly_fields = ['new_customers_count', 'total_customers', 'total_revenue', 
                       'cancelled_appointments', 'total_appointments', 'average_rating', 
                       'pending_appointments', 'created_at']
    
    fieldsets = (
        ('اطلاعات پایه', {
            'fields': ('business', 'report_date')
        }),
        ('آمار خودکار', {
            'fields': ('new_customers_count', 'total_customers', 'total_revenue', 
                       'cancelled_appointments', 'total_appointments', 
                       'average_rating', 'pending_appointments'),
            'description': 'این فیلدها به طور خودکار محاسبه می‌شوند'
        }),
        ('تاریخچه', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(business__owner=request.user)
        
        return qs.none()
    
    def save_model(self, request, obj, form, change):
        if not change and not obj.business_id:
            if hasattr(request.user, 'staff_profile'):
                obj.business = request.user.staff_profile.business
            elif request.user.businesses.exists():
                obj.business = request.user.businesses.first()
        super().save_model(request, obj, form, change)
    
    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields


class ServiceFilter(SimpleListFilter):
    title = 'سرویس'
    parameter_name = 'service'

    def lookups(self, request, model_admin):
        if hasattr(request.user, 'staff_profile'):
            business = request.user.staff_profile.business
            return [(s.id, s.name) for s in Service.objects.filter(business=business)]
        elif request.user.businesses.exists():
            business = request.user.businesses.first()
            return [(s.id, s.name) for s in Service.objects.filter(business=business)]
        return []

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(service_id=self.value())
        return queryset


@admin.register(ServiceReport)
class ServiceReportAdmin(admin.ModelAdmin):
    form = ServiceReportForm
    list_display = ['service', 'period_start', 'period_end', 'total_appointments', 'total_revenue']
    list_filter = [ServiceFilter, 'period_start', 'period_end']
    search_fields = ['service__name', 'service__business__name']
    readonly_fields = ['total_appointments', 'total_revenue', 'created_at']
    
    fieldsets = (
        ('اطلاعات پایه', {
            'fields': ('service', 'period_start', 'period_end')
        }),
        ('آمار خودکار', {
            'fields': ('total_appointments', 'total_revenue'),
            'description': 'این فیلدها به طور خودکار محاسبه می‌شوند'
        }),
        ('تاریخچه', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related('service', 'service__business', 'business')
        
        if request.user.is_superuser:
            return qs
        
        if hasattr(request.user, 'staff_profile'):
            return qs.filter(service__business=request.user.staff_profile.business)
        elif request.user.businesses.exists():
            return qs.filter(service__business__owner=request.user)
        
        return qs.none()
    
    def save_model(self, request, obj, form, change):
        # تنظیم خودکار business از روی سرویس در صورت نبودن
        if not obj.business_id and obj.service:
            obj.business = obj.service.business
        
        # اگر هنوز business ندارد، از business کاربر استفاده کن
        if not obj.business_id:
            if hasattr(request.user, 'staff_profile'):
                obj.business = request.user.staff_profile.business
            elif request.user.businesses.exists():
                obj.business = request.user.businesses.first()
        
        super().save_model(request, obj, form, change)
    
    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields
    
    
@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ['business', 'plan_type', 'price', 'start_date', 'end_date', 'is_active', 'payment_status']
    list_filter = ['plan_type', 'is_active', 'payment_status', 'start_date']
    search_fields = ['business__name', 'transaction_id']
    readonly_fields = ['created_at']
    date_hierarchy = 'start_date'



