# Customers/views.py
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Q, Avg, Count, Sum, Prefetch
from django.utils import timezone
from datetime import datetime, timedelta
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from django.conf import settings
from .models import ServiceRating, Customer, Appointment, CustomerBusiness
from Communications.models import Notification, SMSLog
from .serializers import ServiceRatingSerializer, CustomerSerializer, AppointmentSerializer
from core.permissions import HasActiveSubscription, OwnerOrActiveStaffPermission, IsOwner
from core.views import SearchFilterMixin, ExportDataMixin, BaseBusinessFilteredViewSet,BaseBusinessMixin
from core.services import SmsVoiceService
from Services.models import Service
from Staff.models import Staff


# ========== CustomerViewSet ==========
class CustomerViewSet(SearchFilterMixin, ExportDataMixin, BaseBusinessFilteredViewSet, BaseBusinessMixin):
    model = Customer
    serializer_class = CustomerSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['gender', 'total_visits', 'rating']
    search_fields = ['first_name', 'last_name', 'phone_number']
    ordering_fields = ['created_at', 'total_visits', 'total_spent', 'rating']
    ordering = ['-created_at']
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Customer.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return Customer.objects.all().prefetch_related('businesses')
        
        business = self.get_business(self.request)
        if not business:
            return Customer.objects.none()
        
        return Customer.objects.filter(businesses=business).prefetch_related('businesses')
    
    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated(), OwnerOrActiveStaffPermission()]
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['business'] = self.get_business(self.request)
        return context
    
    def perform_create(self, serializer):
        business = self.get_business_or_error(self.request)
        phone_number = serializer.validated_data.get('phone_number')
        
        existing_customer = Customer.objects.filter(phone_number=phone_number).first()
        
        if existing_customer:
            CustomerBusiness.objects.get_or_create(
                customer=existing_customer,
                business=business,
                defaults={'first_visit_date': timezone.now()}
            )
            serializer.instance = existing_customer
        else:
            customer = serializer.save()
            customer.businesses.add(business)


# ========== AppointmentViewSet ==========
class AppointmentViewSet(BaseBusinessFilteredViewSet, BaseBusinessMixin):
    model = Appointment
    serializer_class = AppointmentSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['status', 'staff', 'appointment_date', 'has_deposit']
    search_fields = ['customer__first_name', 'customer__last_name', 'customer__phone_number', 'services__name']
    ordering_fields = ['appointment_date', 'appointment_time', 'created_at']
    ordering = ['-appointment_date', '-appointment_time']
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Appointment.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return Appointment.objects.all().select_related('customer', 'staff', 'business').prefetch_related('services')
        
        business = self.get_business(self.request)
        if not business:
            return Appointment.objects.none()
        
        return Appointment.objects.filter(business=business).select_related(
            'customer', 'staff', 'business'
        ).prefetch_related('services')
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['business'] = self.get_business(self.request)
        return context
    
    def perform_create(self, serializer):
        business = self.get_business_or_error(self.request)
        serializer.save(business=business)
    
    def _send_sms(self, business, phone, message):
        """کمکی: ارسال پیامک و ثبت لاگ"""
        sms_service = SmsVoiceService()
        sms_service.send_sms(phone, message)
        SMSLog.objects.create(
            business=business,
            customer_phone=phone,
            message=message,
            status='sent'
        )
    
    def _create_notification(self, business, title, message, notification_type='appointment'):
        """کمکی: ایجاد نوتیفیکیشن"""
        return Notification.objects.create(
            business=business,
            notification_type=notification_type,
            title=title,
            message=message
        )
    
    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        appointment = self.get_object()
        appointment.status = 'confirmed'
        appointment.save(update_fields=['status'])
        
        customer_name = f"{appointment.customer.first_name} {appointment.customer.last_name}" if appointment.customer else "بدون نام"
        
        self._create_notification(
            appointment.business,
            'نوبت تایید شد',
            f'نوبت {", ".join(appointment.services_names_list)} برای {customer_name} تایید شد'
        )
        
        if appointment.customer and appointment.customer.phone_number:
            message = f"نوبت شما برای {appointment.appointment_date} ساعت {appointment.appointment_time} در سالن {appointment.business.name} تایید شد."
            self._send_sms(appointment.business, appointment.customer.phone_number, message)
        
        return Response({'message': 'نوبت تایید شد'})
    
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        appointment = self.get_object()
        appointment.status = 'cancelled'
        appointment.cancellation_reason = request.data.get('reason', '')
        appointment.save(update_fields=['status', 'cancellation_reason'])
        return Response({'message': 'نوبت لغو شد'})
    
    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        appointment = self.get_object()
        appointment.status = 'completed'
        appointment.save(update_fields=['status'])
        
        if appointment.customer:
            appointment.customer.update_stats()
            customer_business = CustomerBusiness.objects.filter(
                customer=appointment.customer,
                business=appointment.business
            ).first()
            if customer_business:
                customer_business.visits_in_this_business += 1
                customer_business.spent_in_this_business += appointment.total_price
                if not customer_business.first_visit_date:
                    customer_business.first_visit_date = timezone.now()
                customer_business.last_visit_date = timezone.now()
                customer_business.save(update_fields=['visits_in_this_business', 'spent_in_this_business', 'first_visit_date', 'last_visit_date'])
        
        if appointment.customer and appointment.customer.phone_number:
            rating_link = f"{settings.FRONTEND_URL}/rate-appointment/{appointment.id}/"
            service_names = ", ".join(appointment.services_names_list)
            message = f"از اینکه خدمات '{service_names}' را از سالن {appointment.business.name} انتخاب کردید متشکریم. لطفاً برای امتیازدهی به لینک زیر مراجعه کنید:\n{rating_link}"
            self._send_sms(appointment.business, appointment.customer.phone_number, message)
        
        return Response({'message': 'نوبت تکمیل شد'})
    
    @action(detail=False, methods=['get'])
    def dashboard_stats(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        appointments = Appointment.objects.filter(business=business)
        completed = appointments.filter(status='completed')
        
        total_revenue = sum(app.total_price for app in completed)
        
        return Response({
            'total_revenue': total_revenue,
            'total_customers': Customer.objects.filter(businesses=business).count(),
            'new_customers_last_30_days': CustomerBusiness.objects.filter(
                business=business, created_at__gte=timezone.now() - timedelta(days=30)
            ).count(),
            'average_rating': round(ServiceRating.objects.filter(
                appointment__business=business
            ).aggregate(avg=Avg('rating'))['avg'] or 0, 1),
            'total_appointments': appointments.count(),
            'completed_appointments': completed.count(),
            'cancelled_appointments': appointments.filter(status='cancelled').count(),
            'today_appointments': appointments.filter(appointment_date=timezone.now().date()).count()
        })
    
    @action(detail=False, methods=['get'])
    def calendar(self, request):
        date_str = request.query_params.get('date')
        date = datetime.strptime(date_str, '%Y-%m-%d').date() if date_str else timezone.now().date()
        appointments = self.get_queryset().filter(appointment_date=date)
        return Response(self.get_serializer(appointments, many=True).data)
    
    @action(detail=False, methods=['get'])
    def service_report(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        report = []
        for service in Service.objects.filter(business=business, is_active=True):
            appointments = Appointment.objects.filter(business=business, services=service, status='completed')
            count = appointments.count()
            report.append({
                'service_id': service.id,
                'service_name': service.name,
                'completed_count': count,
                'total_revenue': sum(app.total_price for app in appointments),
                'price_per_service': service.price
            })
        
        return Response(report)
    
    @action(detail=False, methods=['get'])
    def staff_performance_report(self, request):
        business = self.get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        report = []
        for staff in Staff.objects.filter(business=business, is_active=True):
            appointments = Appointment.objects.filter(business=business, staff=staff)
            total = appointments.count()
            cancelled = appointments.filter(status='cancelled').count()
            report.append({
                'staff_id': staff.id,
                'staff_name': f"{staff.first_name} {staff.last_name}",
                'total_appointments': total,
                'completed_count': appointments.filter(status='completed').count(),
                'cancelled_count': cancelled,
                'cancellation_rate': round(cancelled / total * 100, 1) if total > 0 else 0
            })
        
        return Response(report)


# ========== ServiceRatingViewSet ==========
class ServiceRatingViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ServiceRatingSerializer
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ServiceRating.objects.none()
        return ServiceRating.objects.filter(
            appointment__business__owner=self.request.user
        ).select_related('customer', 'appointment', 'appointment__business')
    
    def get_serializer(self, *args, **kwargs):
        if fields_param := self.request.query_params.get('fields'):
            kwargs['fields'] = fields_param.split(',')
        return super().get_serializer(*args, **kwargs)
    
    @action(detail=False, methods=['post'])
    def rate(self, request):
        appointment_id = request.data.get('appointment_id')
        rating = request.data.get('rating')
        comment = request.data.get('comment', '')
        
        try:
            appointment = Appointment.objects.select_related('customer').get(id=appointment_id)
        except Appointment.DoesNotExist:
            return Response({'error': 'نوبت یافت نشد'}, status=404)
        
        if appointment.status != 'completed':
            return Response({'error': 'امتیازدهی فقط برای نوبت‌های انجام شده امکان‌پذیر است'}, status=400)
        
        if hasattr(appointment, 'rating'):
            return Response({'error': 'قبلاً امتیاز داده شده است'}, status=400)
        
        if not appointment.customer:
            return Response({'error': 'این نوبت مشتری ندارد'}, status=400)
        
        # ثبت امتیاز
        ServiceRating.objects.create(
            appointment=appointment,
            customer=appointment.customer,
            rating=rating,
            comment=comment
        )
        
        # به‌روزرسانی میانگین امتیاز مشتری
        avg_rating = ServiceRating.objects.filter(customer=appointment.customer).aggregate(avg=Avg('rating'))['avg'] or 0
        appointment.customer.rating = round(avg_rating, 1)
        appointment.customer.save(update_fields=['rating'])
        
        # به‌روزرسانی آمار سالن خاص
        customer_business = CustomerBusiness.objects.filter(
            customer=appointment.customer,
            business=appointment.business
        ).first()
        if customer_business:
            avg_rating_business = ServiceRating.objects.filter(
                customer=appointment.customer,
                appointment__business=appointment.business
            ).aggregate(avg=Avg('rating'))['avg'] or 0
            customer_business.rating_in_this_business = round(avg_rating_business, 1)
            customer_business.save(update_fields=['rating_in_this_business'])
        
        return Response({'message': 'امتیاز شما با موفقیت ثبت شد'}, status=201)