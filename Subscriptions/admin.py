from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django import forms
from django.utils import timezone
from django.db.models import Count, Sum, Avg
from .models import Subscription, BusinessReport, ServiceReport
from Customers.models import Customer, Appointment,ServiceRating
from Salons.models import Business
from Services.models import Service
from django.urls import path
from django.template.response import TemplateResponse
from datetime import date, timedelta
 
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


class DateRangeFilter(SimpleListFilter):
    title = 'بازه زمانی'
    parameter_name = 'date_range'

    def lookups(self, request, model_admin):
        return [
            ('today', 'امروز'),
            ('yesterday', 'دیروز'),
            ('this_week', 'این هفته'),
            ('last_week', 'هفته گذشته'),
            ('this_month', 'این ماه'),
            ('last_month', 'ماه گذشته'),
            ('this_year', 'امسال'),
        ]

    def queryset(self, request, queryset):
        today = timezone.now().date()
        
        if self.value() == 'today':
            return queryset.filter(report_date=today)
        elif self.value() == 'yesterday':
            return queryset.filter(report_date=today - timedelta(days=1))
        elif self.value() == 'this_week':
            start = today - timedelta(days=today.weekday())
            return queryset.filter(report_date__gte=start)
        elif self.value() == 'last_week':
            start = today - timedelta(days=today.weekday() + 7)
            end = start + timedelta(days=6)
            return queryset.filter(report_date__range=[start, end])
        elif self.value() == 'this_month':
            return queryset.filter(report_date__year=today.year, report_date__month=today.month)
        elif self.value() == 'last_month':
            last_month = today.month - 1 if today.month > 1 else 12
            last_month_year = today.year if today.month > 1 else today.year - 1
            return queryset.filter(report_date__year=last_month_year, report_date__month=last_month)
        elif self.value() == 'this_year':
            return queryset.filter(report_date__year=today.year)
        return queryset
    
    
@admin.register(BusinessReport)
class BusinessReportAdmin(admin.ModelAdmin):
    form = BusinessReportForm
    list_display = ['business', 'report_date', 'new_customers_count', 'total_customers', 
                    'total_revenue', 'total_appointments', 'average_rating']
    list_filter = [BusinessFilter,DateRangeFilter, 'report_date']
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
    date_hierarchy = 'report_date'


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

class AdvancedReportAdmin(admin.AdminSite):
    """گزارشات پیشرفته با قابلیت فیلتر هفتگی و ماهانه"""
    
    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('reports/dashboard/', self.dashboard_view, name='reports_dashboard'),
            path('reports/weekly/', self.weekly_report_view, name='reports_weekly'),
            path('reports/monthly/', self.monthly_report_view, name='reports_monthly'),
            path('reports/service/', self.service_report_view, name='reports_service'),
        ]
        return custom_urls + urls
    
    def dashboard_view(self, request):
        """داشبورد گزارشات"""
        business = self._get_business(request)
        if not business:
            return TemplateResponse(request, 'admin/error.html', {'message': 'کسب و کار یافت نشد'})
        
        # دریافت بازه زمانی
        period = request.GET.get('period', 'monthly')
        date_from = request.GET.get('date_from')
        date_to = request.GET.get('date_to')
        
        start_date, end_date = self._get_date_range(period, date_from, date_to)
        
        # آمار نوبت‌ها
        appointments = Appointment.objects.filter(
            business=business,
            appointment_date__range=[start_date, end_date]
        )
        completed = appointments.filter(status='completed')
        
        # محاسبه درآمد
        total_revenue = sum(app.total_price for app in completed)
        
        # آمار مشتریان
        new_customers = Customer.objects.filter(
            businesses=business,
            created_at__date__range=[start_date, end_date]
        ).count()
        
        total_customers = Customer.objects.filter(businesses=business).count()
        
        # میانگین امتیاز
        avg_rating = ServiceRating.objects.filter(
            appointment__business=business
        ).aggregate(avg=Avg('rating'))['avg'] or 0
        
        context = {
            'business': business,
            'period': period,
            'date_range': {'from': start_date, 'to': end_date},
            'total_revenue': total_revenue,
            'total_appointments': appointments.count(),
            'completed_appointments': completed.count(),
            'cancelled_appointments': appointments.filter(status='cancelled').count(),
            'pending_appointments': appointments.filter(status='pending').count(),
            'new_customers': new_customers,
            'total_customers': total_customers,
            'average_rating': round(avg_rating, 1),
            'title': 'داشبورد گزارشات',
        }
        
        return TemplateResponse(request, 'admin/reports/dashboard.html', context)
    
    def weekly_report_view(self, request):
        """گزارش هفتگی"""
        business = self._get_business(request)
        if not business:
            return TemplateResponse(request, 'admin/error.html', {'message': 'کسب و کار یافت نشد'})
        
        # هفته جاری
        today = timezone.now().date()
        start_of_week = today - timedelta(days=today.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        
        # دریافت داده‌های هفتگی
        weekly_data = []
        for i in range(4):  # 4 هفته اخیر
            week_start = start_of_week - timedelta(days=7 * i)
            week_end = week_start + timedelta(days=6)
            
            appointments = Appointment.objects.filter(
                business=business,
                appointment_date__range=[week_start, week_end]
            )
            completed = appointments.filter(status='completed')
            
            weekly_data.append({
                'week_start': week_start,
                'week_end': week_end,
                'total_appointments': appointments.count(),
                'completed_appointments': completed.count(),
                'total_revenue': sum(app.total_price for app in completed),
            })
        
        context = {
            'business': business,
            'weekly_data': weekly_data,
            'title': 'گزارش هفتگی',
        }
        
        return TemplateResponse(request, 'admin/reports/weekly.html', context)
    
    def monthly_report_view(self, request):
        """گزارش ماهانه"""
        business = self._get_business(request)
        if not business:
            return TemplateResponse(request, 'admin/error.html', {'message': 'کسب و کار یافت نشد'})
        
        # ماه جاری
        today = timezone.now().date()
        current_month = today.month
        current_year = today.year
        
        monthly_data = []
        for i in range(6):  # 6 ماه اخیر
            month = current_month - i
            year = current_year
            if month <= 0:
                month += 12
                year -= 1
            
            # اولین و آخرین روز ماه
            from calendar import monthrange
            first_day = date(year, month, 1)
            last_day = date(year, month, monthrange(year, month)[1])
            
            appointments = Appointment.objects.filter(
                business=business,
                appointment_date__range=[first_day, last_day]
            )
            completed = appointments.filter(status='completed')
            
            monthly_data.append({
                'month': month,
                'year': year,
                'month_name': self._get_month_name(month),
                'total_appointments': appointments.count(),
                'completed_appointments': completed.count(),
                'total_revenue': sum(app.total_price for app in completed),
            })
        
        context = {
            'business': business,
            'monthly_data': monthly_data,
            'title': 'گزارش ماهانه',
        }
        
        return TemplateResponse(request, 'admin/reports/monthly.html', context)
    
    def service_report_view(self, request):
        """گزارش به تفکیک خدمات"""
        business = self._get_business(request)
        if not business:
            return TemplateResponse(request, 'admin/error.html', {'message': 'کسب و کار یافت نشد'})
        
        period = request.GET.get('period', 'monthly')
        start_date, end_date = self._get_date_range(period, None, None)
        
        service_data = []
        for service in Service.objects.filter(business=business, is_active=True):
            appointments = Appointment.objects.filter(
                business=business,
                services=service,
                status='completed',
                appointment_date__range=[start_date, end_date]
            )
            count = appointments.count()
            revenue = sum(app.total_price for app in appointments)
            
            service_data.append({
                'service': service.name,
                'count': count,
                'revenue': revenue,
                'price': service.price,
            })
        
        context = {
            'business': business,
            'service_data': service_data,
            'period': period,
            'date_range': {'from': start_date, 'to': end_date},
            'title': 'گزارش خدمات',
        }
        
        return TemplateResponse(request, 'admin/reports/service.html', context)
    
    def _get_business(self, request):
        """دریافت کسب و کار جاری"""
        if request.user.is_superuser:
            return Business.objects.first()
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.business
        return request.user.businesses.first()
    
    def _get_date_range(self, period, date_from, date_to):
        """دریافت بازه زمانی"""
        today = timezone.now().date()
        
        if date_from and date_to:
            return date_from, date_to
        
        if period == 'daily':
            return today, today
        elif period == 'weekly':
            start = today - timedelta(days=today.weekday())
            return start, start + timedelta(days=6)
        elif period == 'monthly':
            start = date(today.year, today.month, 1)
            return start, today
        else:
            return today - timedelta(days=30), today
    
    def _get_month_name(self, month):
        """دریافت نام ماه به فارسی"""
        months = [
            'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
            'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند'
        ]
        return months[month - 1] if 1 <= month <= 12 else ''


# ایجاد نمونه جدید از AdminSite برای گزارشات
report_admin = AdvancedReportAdmin(name='report_admin')