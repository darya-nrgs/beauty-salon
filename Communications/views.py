# Communications/views.py
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from django.db.models import Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter

from core.services import SmsVoiceService
from core.permissions import OwnerOrActiveStaffPermission, IsBusinessOwner, IsOwner, IsStaffUser
from core.views import ExportDataMixin, BaseBusinessFilteredViewSet
from .models import Notification, SMSTemplate, SMSLog, Ticket
from Customers.models import Customer
from .serializers import (
    NotificationSerializer, SMSTemplateSerializer, SMSLogSerializer,
    TicketSerializer, NotificationCreateSerializer, SendSMSSerializer
)


# ========== کلاس پایه برای ViewSet‌های نوتیف ==========
class BaseNotificationViewSet(BaseBusinessFilteredViewSet):
    """کلاس پایه برای نوتیفیکیشن‌ها با قابلیت mark read/unread"""
    
    def get_queryset(self):
        qs = super().get_queryset()
        fields = self.request.query_params.get('fields', '')
        if 'staff' in fields:
            qs = qs.select_related('staff')
        if 'business' in fields:
            qs = qs.select_related('business')
        return qs
    
    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        return Response({'unread_count': self.get_queryset().filter(is_read=False).count()})

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        updated = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'message': f'{updated} نوتیفیکیشن خوانده شد'})

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=['is_read'])
        return Response({'message': 'خوانده شد'})


# ========== NotificationViewSet (برای سالندار) ==========
class NotificationViewSet(BaseNotificationViewSet):
    model = Notification
    serializer_class = NotificationSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['notification_type', 'is_read']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    sensitive_fields = []

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAuthenticated(), IsBusinessOwner()]
        return [IsAuthenticated(), OwnerOrActiveStaffPermission()]

    def get_serializer_class(self):
        return NotificationCreateSerializer if self.action == 'create' else NotificationSerializer

    def perform_create(self, serializer):
        business = self.request.user.businesses.first()
        serializer.save(business=business)


# ========== StaffNotificationViewSet (برای پرسنل) ==========
class StaffNotificationViewSet(BaseNotificationViewSet):
    """نوتیفیکیشن‌های پرسنل (فقط خودش را می‌بیند)"""
    model = Notification
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated, IsStaffUser]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['notification_type', 'is_read']
    ordering_fields = ['created_at']
    ordering = ['-created_at']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Notification.objects.none()
        user = self.request.user
        if not hasattr(user, 'staff_profile'):
            return Notification.objects.none()
        return Notification.objects.filter(staff=user.staff_profile).select_related('staff', 'business')


# ========== SMSTemplateViewSet ==========
class SMSTemplateViewSet(BaseBusinessFilteredViewSet):
    model = SMSTemplate
    serializer_class = SMSTemplateSerializer
    sensitive_fields = []

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAuthenticated(), IsBusinessOwner()]
        return [IsAuthenticated(), OwnerOrActiveStaffPermission()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return SMSTemplate.objects.none()
        
        qs = SMSTemplate.objects.filter(
            Q(business__owner=self.request.user) | Q(business__isnull=True)
        ).select_related('business')
        
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() == 'true')
        
        return qs.order_by('name')

    def perform_create(self, serializer):
        serializer.save(business=self.request.user.businesses.first())

    @action(detail=True, methods=['post'])
    def preview(self, request, pk=None):
        template = self.get_object()
        sample_vars = {
            'customer_name': 'علی محمدی', 'service_name': 'کوتاهی مو',
            'appointment_date': '۱۴۰۴/۰۱/۱۵', 'appointment_time': '۱۴:۰۰',
            'business_name': 'سالن زیبایی نمونه'
        }
        message = template.content
        for key, val in sample_vars.items():
            message = message.replace(f'{{{key}}}', val)
        return Response({
            'template_name': template.name,
            'preview': message,
            'variables': template.variables
        })

    def _create_sms_log(self, request, phone, message):
        """کمکی: ایجاد لاگ پیامک"""
        return SMSLog.objects.create(
            business=request.user.businesses.first(),
            customer_phone=phone,
            message=message,
            status='sent'
        )

    @action(detail=True, methods=['post'])
    def send_test(self, request, pk=None):
        template = self.get_object()
        phone = request.data.get('phone_number')
        if not phone:
            return Response({'error': 'شماره تلفن الزامی است'}, status=400)
        
        message = template.content.replace('{customer_name}', 'مشتری تست')
        self._create_sms_log(request, phone, message)
        return Response({'message': 'پیامک تست ارسال شد'})

    @action(detail=False, methods=['post'])
    def send_to_customers(self, request):
        template = self.get_object()
        business = request.user.businesses.first()
        customer_ids = request.data.get('customer_ids', [])
        
        customers = Customer.objects.filter(
            business=business,
            **({'id__in': customer_ids} if customer_ids else {})
        ).only('id', 'first_name', 'last_name', 'phone_number')
        
        sent = 0
        for customer in customers:
            message = template.content.replace('{customer_name}', f"{customer.first_name} {customer.last_name}")
            self._create_sms_log(request, customer.phone_number, message)
            sent += 1
        
        return Response({'message': f'{sent} پیامک ارسال شد'})


# ========== SMSLogViewSet ==========
class SMSLogViewSet(ExportDataMixin, BaseBusinessFilteredViewSet):
    model = SMSLog
    serializer_class = SMSLogSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'head', 'options']
    sensitive_fields = []

    def get_queryset(self):
        qs = super().get_queryset().select_related('business')
        
        # فیلترهای پویا
        filters = {}
        if status := self.request.query_params.get('status'):
            filters['status'] = status
        if phone := self.request.query_params.get('phone'):
            qs = qs.filter(customer_phone__icontains=phone)
        if date_from := self.request.query_params.get('date_from'):
            filters['sent_at__date__gte'] = date_from
        if date_to := self.request.query_params.get('date_to'):
            filters['sent_at__date__lte'] = date_to
        
        return qs.filter(**filters).order_by('-sent_at')

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        qs = self.get_queryset()
        today = timezone.now().date()
        
        def counts(queryset):
            return {'all': queryset.count(), 'sent': queryset.filter(status='sent').count(), 'failed': queryset.filter(status='failed').count()}
        
        return Response({
            'total': counts(qs),
            'today': counts(qs.filter(sent_at__date=today))
        })


# ========== TicketViewSet ==========
class TicketViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer
    sensitive_fields = ['response']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Ticket.objects.none()
        return Ticket.objects.filter(user=self.request.user).select_related('user')

    def get_serializer(self, *args, **kwargs):
        if fields_param := self.request.query_params.get('fields'):
            kwargs['fields'] = fields_param.split(',')
        
        user = self.request.user
        if user and not user.is_superuser and user.user_type != 'operator':
            if 'fields' in kwargs and 'response' in kwargs['fields']:
                kwargs['fields'].remove('response')
        
        return super().get_serializer(*args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def _update_ticket_status(self, request, pk, status):
        ticket = self.get_object()
        if ticket.user != request.user:
            return Response({'error': 'شما اجازه این کار را ندارید'}, status=403)
        ticket.status = status
        ticket.save(update_fields=['status'])
        return Response({'message': f'تیکت {status} شد'})

    @action(detail=False, methods=['post'])
    def create_ticket(self, request):
        return self.create(request)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        return self._update_ticket_status(request, pk, 'closed')

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        return self._update_ticket_status(request, pk, 'open')


# ========== SendSMSView ==========
class SendSMSView(APIView):
    permission_classes = [IsAuthenticated, OwnerOrActiveStaffPermission]

    def _get_business(self, request):
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.business
        return request.user.businesses.first()

    def post(self, request):
        serializer = SendSMSSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)
        
        business = self._get_business(request)
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        data = serializer.validated_data
        phone_numbers = data.get('phone_numbers', [])
        message = data['message']
        
        sms_service = SmsVoiceService()
        success_count = fail_count = 0
        
        for phone in phone_numbers:
            try:
                result = sms_service.send_sms(phone, message)
                success_count += 1 if result else 0
                fail_count += 0 if result else 1
                status = 'sent' if result else 'failed'
            except Exception:
                status = 'failed'
                fail_count += 1
            
            SMSLog.objects.create(
                business=business, customer_phone=phone, message=message, status=status
            )
        
        return Response({
            'message': f'{success_count} پیامک ارسال شد، {fail_count} ناموفق',
            'sent_count': success_count,
            'failed_count': fail_count
        })


# ========== CreateNotificationView ==========
class CreateNotificationView(APIView):
    permission_classes = [IsAuthenticated, IsOwner]

    def post(self, request):
        serializer = NotificationCreateSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)
        
        business = request.user.businesses.first()
        if not business:
            return Response({'error': 'کسب و کار یافت نشد'}, status=404)
        
        staff = serializer.validated_data['staff']
        if staff.business != business:
            return Response({'error': 'این پرسنل متعلق به کسب‌وکار شما نیست'}, status=400)
        
        notification = Notification.objects.create(
            business=business, staff=staff,
            notification_type=serializer.validated_data.get('notification_type', 'salandar'),
            title=serializer.validated_data['title'],
            message=serializer.validated_data['message']
        )
        return Response({
            'message': 'نوتیفیکیشن ارسال شد',
            'notification_id': notification.id
        }, status=201)