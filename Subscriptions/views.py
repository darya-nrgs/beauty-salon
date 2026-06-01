# Subscriptions/views.py
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from django.db.models import Sum, Avg, Count, Q, Prefetch, Value, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import datetime, timedelta
import random

from .models import Subscription, BusinessReport, ServiceReport
from .serializers import SubscriptionSerializer, BusinessReportSerializer, ServiceReportSerializer
from core.permissions import HasActiveSubscription, OwnerOrActiveStaffPermission, IsStaffUser, IsOwner
from core.views import BaseBusinessFilteredViewSet, ExportDataMixin

# importهای یکجا
from Customers.models import Appointment, Customer, CustomerBusiness, ServiceRating
from Services.models import Service
from Communications.models import Notification
from Staff.models import Staff


# ========== کلاس پایه مشترک ==========
class BaseBusinessViewMixin:
    """میکسین برای دریافت business جاری"""
    
    def get_business(self, request):
        user = request.user
        if hasattr(user, 'staff_profile'):
            return user.staff_profile.business
        return user.businesses.first()
    
    def get_business_or_error(self, request):
        business = self.get_business(request)
        if not business:
            raise ValidationError("کسب و کار یافت نشد")
        return business


# ========== SubscriptionViewSet ==========
class SubscriptionViewSet(BaseBusinessFilteredViewSet, BaseBusinessViewMixin):
    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = SubscriptionSerializer
    model = Subscription
    
    def _get_active_subscription(self, business):
        """کمکی: دریافت اشتراک فعال"""
        return Subscription.objects.filter(
            business=business, is_active=True, payment_status='paid', end_date__gte=timezone.now()
        ).select_related('business').first()
    
    @action(detail=False, methods=['get'])
    def current(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        subscription = self._get_active_subscription(business)
        if subscription:
            return Response(SubscriptionSerializer(subscription).data)
        return Response({'error': 'اشتراک فعال یافت نشد'}, status=404)
    
    def _handle_subscription(self, request, action_name):
        user = request.user
        if user.user_type != 'owner' and not user.is_superuser:
            return Response({'error': f'فقط مالک می‌تواند اشتراک {action_name} کند'}, status=403)
        
        serializer = SubscriptionSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)
        
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        active_sub = self._get_active_subscription(business)
        
        # اعتبارسنجی بر اساس نوع عملیات
        if (action_name == 'خریداری' and active_sub) or (action_name == 'تمدید' and not active_sub):
            error_msg = 'شما قبلاً اشتراک فعال دارید' if action_name == 'خریداری' else 'اشتراک فعالی برای تمدید وجود ندارد'
            return Response({'error': error_msg}, status=400)
        
        # غیرفعال کردن اشتراک‌های منقضی
        Subscription.objects.filter(business=business, is_active=True, end_date__lt=timezone.now()).update(is_active=False)
        
        subscription = serializer.save(
            business=business, payment_status='paid',
            transaction_id=f"TXN_{random.randint(100000, 999999)}_{int(timezone.now().timestamp())}"
        )
        
        # ❌ حذف این خط - دیگر نیاز نیست
        # user.has_active_subscription = True
        
        # ✅ فقط expires_at را به‌روزرسانی کن
        user.subscription_expires_at = subscription.end_date
        user.save(update_fields=['subscription_expires_at'])  # only update expires_at
        
        return Response({
            'message': f'اشتراک با موفقیت {action_name} شد',
            'subscription': SubscriptionSerializer(subscription).data,
            'expires_at': subscription.end_date,
            'days_left': (subscription.end_date - timezone.now()).days
        })
        
    @action(detail=False, methods=['post'])
    def purchase(self, request):
        return self._handle_subscription(request, 'خریداری')
    
    @action(detail=False, methods=['post'])
    def renew(self, request):
        return self._handle_subscription(request, 'تمدید')
    
    @action(detail=False, methods=['get'])
    def check_status(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        active_sub = self._get_active_subscription(business)
        last_sub = Subscription.objects.filter(business=business).order_by('-created_at').first()
        
        return Response({
            'has_active_subscription': active_sub is not None,
            'active_subscription': SubscriptionSerializer(active_sub).data if active_sub else None,
            'last_subscription': SubscriptionSerializer(last_sub).data if last_sub else None,
            'subscription_required': active_sub is None,
            'can_purchase': active_sub is None,
            'can_renew': active_sub is not None
        })


# ========== BaseReportViewSet ==========
class BaseReportViewSet(BaseBusinessFilteredViewSet, BaseBusinessViewMixin):
    permission_classes = [IsAuthenticated, HasActiveSubscription]
    http_method_names = ['get', 'post', 'head', 'options']
    
    def perform_create(self, serializer):
        business = self.get_business_or_error(self.request)
        serializer.save(business=business)


# ========== BusinessReportViewSet ==========
class BusinessReportViewSet(ExportDataMixin, BaseReportViewSet):
    model = BusinessReport
    serializer_class = BusinessReportSerializer
    
    @action(detail=False, methods=['get'])
    def summary(self, request):
        reports = self.get_queryset()
        today = timezone.now().date()
        
        return Response({
            'total_revenue': reports.aggregate(Sum('total_revenue'))['total_revenue__sum'] or 0,
            'total_customers': reports.latest('report_date').total_customers if reports.exists() else 0,
            'total_appointments': reports.aggregate(Sum('total_appointments'))['total_appointments__sum'] or 0,
            'cancelled_appointments': reports.aggregate(Sum('cancelled_appointments'))['cancelled_appointments__sum'] or 0,
            'this_month': {
                'new_customers': reports.filter(report_date__gte=today.replace(day=1)).aggregate(
                    Sum('new_customers_count')
                )['new_customers_count__sum'] or 0
            }
        })


# ========== ServiceReportViewSet ==========
class ServiceReportViewSet(ExportDataMixin, BaseBusinessFilteredViewSet, BaseBusinessViewMixin):
    serializer_class = ServiceReportSerializer
    http_method_names = ['get', 'post', 'head', 'options']
    model = ServiceReport
    
    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated(), OwnerOrActiveStaffPermission()]
    
    def perform_create(self, serializer):
        serializer.save(business=self.get_business_or_error(self.request))
    
    @action(detail=False, methods=['get'])
    def by_service(self, request):
        queryset = self.get_queryset()
        service_id = request.query_params.get('service_id')
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')
        
        if service_id:
            queryset = queryset.filter(service_id=service_id)
        if date_from:
            queryset = queryset.filter(period_start__gte=date_from)
        if date_to:
            queryset = queryset.filter(period_end__lte=date_to)
        
        return Response({
            'reports': ServiceReportSerializer(queryset, many=True).data,
            'summary': {
                'total_revenue': queryset.aggregate(Sum('total_revenue'))['total_revenue__sum'] or 0,
                'total_appointments': queryset.aggregate(Sum('total_appointments'))['total_appointments__sum'] or 0,
            }
        })
    
    @action(detail=False, methods=['get'], url_path='dynamic-stats')
    def dynamic_stats(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        # پردازش پارامترهای تاریخ
        date_from, date_to, period = self._parse_date_params(request)
        
        # دریافت نوبت‌های تکمیل شده
        appointments = Appointment.objects.filter(
            business=business, status='completed',
            **({'appointment_date__gte': date_from} if date_from else {}),
            **({'appointment_date__lte': date_to} if date_to else {})
        ).prefetch_related(Prefetch('services', queryset=Service.objects.only('id', 'name', 'price')))
        
        # محاسبه آمار خدمات
        service_stats = {}
        for appt in appointments:
            appt_total = appt.total_price
            services = list(appt.services.all())
            service_count = len(services)
            
            for service in services:
                stats = service_stats.setdefault(service.id, {
                    'service_id': service.id, 'service_name': service.name,
                    'total_appointments': 0, 'total_revenue': 0
                })
                stats['total_appointments'] += 1
                stats['total_revenue'] += appt_total / service_count
        
        return Response({
            'period': period,
            'date_range': {'from': date_from, 'to': date_to},
            'services': list(service_stats.values()),
            'total_revenue_all': sum(s['total_revenue'] for s in service_stats.values()),
            'total_appointments_all': sum(s['total_appointments'] for s in service_stats.values())
        })
    
    def _parse_date_params(self, request):
        """کمکی: پردازش پارامترهای تاریخ"""
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')
        period = request.query_params.get('period', 'custom')
        today = timezone.now().date()
        
        if date_from and date_to:
            return date_from, date_to, period
        
        if period == 'daily':
            return today.isoformat(), today.isoformat(), period
        elif period == 'weekly':
            return (today - timedelta(days=7)).isoformat(), today.isoformat(), period
        elif period == 'monthly':
            return today.replace(day=1).isoformat(), today.isoformat(), period
        
        return None, None, period


# ========== کلاس پایه برای گزارشات ==========
class BaseReportAPIView(APIView, BaseBusinessViewMixin):
    permission_classes = [IsAuthenticated, HasActiveSubscription]
    
    def get_business_or_error_response(self, request):
        business = self.get_business(request)
        if not business:
            return None, Response({'error': 'کسب و کار یافت نشد'}, status=404)
        return business, None
    
    def get_date_range(self, request):
        """کمکی: دریافت بازه زمانی"""
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')
        period = request.query_params.get('period', 'monthly')
        today = timezone.now().date()
        
        if date_from and date_to:
            return datetime.strptime(date_from, '%Y-%m-%d').date(), datetime.strptime(date_to, '%Y-%m-%d').date(), period
        
        if period == 'daily':
            return today, today, period
        elif period == 'weekly':
            return today - timedelta(days=7), today, period
        return today.replace(day=1), today, period


# ========== DashboardView ==========
class DashboardView(BaseReportAPIView):
    
    def get(self, request):
        business, error_response = self.get_business_or_error_response(request)
        if error_response:
            return error_response
        
        start_date, end_date, period = self.get_date_range(request)
        
        # محاسبه درآمد با annotation
        completed_appointments = Appointment.objects.filter(
            business=business, status='completed', appointment_date__range=[start_date, end_date]
        ).annotate(total_price=Coalesce(Sum('services__price'), Value(0)))
        
        total_revenue = completed_appointments.aggregate(total=Sum('total_price'))['total'] or 0
        
        # آمار یکجا
        appointments = Appointment.objects.filter(business=business)
        subscription = Subscription.objects.filter(
            business=business, is_active=True, payment_status='paid'
        ).select_related('business').first()
        
        return Response({
            'period': period,
            'date_range': {'from': start_date.isoformat(), 'to': end_date.isoformat()},
            'new_customers': CustomerBusiness.objects.filter(business=business, created_at__date__range=[start_date, end_date]).count(),
            'total_customers': Customer.objects.filter(businesses=business).count(),
            'total_revenue': total_revenue,
            'total_appointments': appointments.count(),
            'completed_appointments': completed_appointments.count(),
            'cancelled_appointments': appointments.filter(status='cancelled').count(),
            'pending_appointments': appointments.filter(status='pending').count(),
            'average_rating': round(ServiceRating.objects.filter(appointment__business=business).aggregate(avg=Avg('rating'))['avg'] or 0, 1),
            'active_services': business.services.filter(is_active=True).count(),
            'active_staff': business.staff.filter(is_active=True).count(),
            'subscription_status': 'active' if subscription else 'inactive',
            'subscription_expires': subscription.end_date if subscription else None,
        })


# ========== ReportView ==========
class ReportView(BaseReportAPIView):
    
    def get(self, request):
        business, error_response = self.get_business_or_error_response(request)
        if error_response:
            return error_response
        
        start_date, end_date, period = self.get_date_range(request)
        
        appointments = Appointment.objects.filter(
            business=business, appointment_date__range=[start_date, end_date]
        ).select_related('staff')
        
        completed = appointments.filter(status='completed')
        
        return Response({
            'period': period,
            'date_range': {'from': start_date, 'to': end_date},
            'total_revenue': completed.aggregate(total=Sum('services__price'))['total'] or 0,
            'total_customers': Customer.objects.filter(businesses=business).count(),
            'new_customers': Customer.objects.filter(businesses=business, created_at__date__range=[start_date, end_date]).count(),
            'average_rating': Customer.objects.filter(businesses=business).aggregate(avg=Avg('rating'))['avg'] or 0,
            'total_appointments': appointments.count(),
            'cancelled_appointments': appointments.filter(status='cancelled').count(),
            'pending_appointments': appointments.filter(status='pending').count(),
            'cancelled_by_staff': appointments.filter(status='cancelled').values('staff__first_name', 'staff__last_name').annotate(count=Count('id')),
        })


# ========== StaffDashboardView ==========
class StaffDashboardView(APIView, BaseBusinessViewMixin):
    permission_classes = [IsAuthenticated, IsStaffUser]
    
    def get(self, request):
        staff = request.user.staff_profile
        today = timezone.now().date()
        today_appointments = Appointment.objects.filter(staff=staff, appointment_date=today)
        
        return Response({
            'staff_name': f"{staff.first_name} {staff.last_name}",
            'business_name': staff.business.name,
            'today_appointments_count': today_appointments.count(),
            'pending_appointments': today_appointments.filter(status='pending').count(),
            'completed_today': today_appointments.filter(status='completed').count(),
            'unread_notifications': Notification.objects.filter(staff=staff, is_read=False).count(),
        })