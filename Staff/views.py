# Staff/views.py
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
import random

from .models import Staff, StaffLeave, StaffWorkLog, StaffWorkingDay
from Communications.models import Notification
from .serializers import StaffSerializer, StaffLeaveSerializer, StaffWorkLogSerializer, StaffWorkingDaySerializer
from core.utils import generate_access_token, generate_refresh_token
from core.permissions import OwnerOrActiveStaffPermission, IsStaffUser,CanManageStaffSchedule
from core.views import ExportDataMixin, SearchFilterMixin, BulkCreateMixin, BaseBusinessFilteredViewSet
from core.services import SmsVoiceService
from core.views import BaseBusinessMixin  # ✅ اضافه شد


# ========== کلاس پایه مشترک ==========
class BaseStaffViewSetMixin(BaseBusinessMixin):
    """میکسین مشترک برای ViewSetهای پرسنل"""
    
    def get_staff_or_error(self, user):
        """دریافت پروفایل پرسنل یا خطا"""
        if not hasattr(user, 'staff_profile'):
            raise ValidationError("شما دسترسی پرسنل ندارید")
        return user.staff_profile
    
    def is_owner_or_admin(self, user):
        """بررسی مالک یا ادمین بودن"""
        return user.is_superuser or user.user_type == 'owner'


# ========== StaffViewSet ==========
class StaffViewSet(ExportDataMixin, SearchFilterMixin, BulkCreateMixin, BaseBusinessFilteredViewSet, BaseStaffViewSetMixin):
    """
    مدیریت پرسنل سالن (فقط سالندار)
    """
    model = Staff
    serializer_class = StaffSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['is_active']
    search_fields = ['first_name', 'last_name', 'phone_number', 'national_code']
    ordering_fields = ['created_at', 'first_name']
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Staff.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return Staff.objects.all().prefetch_related('working_days')
        if hasattr(user, 'staff_profile'):
            return Staff.objects.filter(business=user.staff_profile.business).prefetch_related('working_days')
        return Staff.objects.filter(business__owner=user).prefetch_related('working_days')
    
    def _check_owner_access(self, user):
        """کمکی: بررسی دسترسی مالک"""
        if not self.is_owner_or_admin(user):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("فقط مالک سالن می‌تواند این عملیات را انجام دهد")
    
    def _create_user_for_staff(self, validated_data, business):
        """کمکی: ایجاد کاربر برای پرسنل"""
        from Users.models import User
        
        if User.objects.filter(phone_number=validated_data['phone_number']).exists():
            raise ValidationError({"phone_number": "این شماره تماس قبلاً در سیستم ثبت شده است"})
        
        return User.objects.create(
            phone_number=validated_data['phone_number'],
            national_code=validated_data['national_code'],
            first_name=validated_data['first_name'],
            last_name=validated_data['last_name'],
            username=validated_data['phone_number'],
            user_type='staff',
            is_phone_verified=True,
            is_national_verified=True,
            is_active=True,
            is_registered=True
        )
    
    @transaction.atomic
    def perform_create(self, serializer):
        user = self.request.user
        self._check_owner_access(user)
        
        business = user.businesses.filter(is_active=True).first()
        if not business:
            raise ValidationError("شما هیچ کسب و کار فعالی ندارید")
        
        validated_data = serializer.validated_data
        
        if Staff.objects.filter(business=business, national_code=validated_data['national_code']).exists():
            raise ValidationError({"national_code": "این کد ملی قبلاً برای این سالن ثبت شده است"})
        
        new_user = self._create_user_for_staff(validated_data, business)
        serializer.save(business=business, user=new_user)
    
    def _update_staff_status(self, staff, is_active):
        """کمکی: به‌روزرسانی وضعیت پرسنل و کاربر مرتبط"""
        staff.is_active = is_active
        staff.save(update_fields=['is_active'])
        if staff.user:
            staff.user.is_active = is_active
            staff.user.save(update_fields=['is_active'])
    
    def perform_destroy(self, instance):
        self._check_owner_access(self.request.user)
        self._update_staff_status(instance, False)
        instance.delete()
    
    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        self._update_staff_status(self.get_object(), False)
        return Response({'message': 'پرسنل غیرفعال شد'})
    
    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        self._update_staff_status(self.get_object(), True)
        return Response({'message': 'پرسنل فعال شد'})
    
    @action(detail=True, methods=['post'])
    def send_notification(self, request, pk=None):
        staff = self.get_object()
        title = request.data.get('title')
        message = request.data.get('message')
        
        if not title or not message:
            return Response({'error': 'عنوان و پیام الزامی است'}, status=400)
        
        Notification.objects.create(
            staff=staff,
            notification_type='salandar',
            title=title,
            message=message
        )
        return Response({'message': 'نوتیفیکیشن ارسال شد'})


# ========== StaffWorkingDayViewSet ==========
class StaffWorkingDayViewSet(BaseBusinessFilteredViewSet, BaseStaffViewSetMixin):
    """مدیریت روزهای کاری پرسنل"""
    model = StaffWorkingDay
    serializer_class = StaffWorkingDaySerializer
    permission_classes = [IsAuthenticated, OwnerOrActiveStaffPermission]
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return StaffWorkingDay.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return StaffWorkingDay.objects.all()
        if hasattr(user, 'staff_profile'):
            return StaffWorkingDay.objects.filter(staff=user.staff_profile)
        return StaffWorkingDay.objects.filter(staff__business__owner=user)
    
    @action(detail=False, methods=['get'], url_path='by-staff/(?P<staff_id>[^/.]+)')
    def by_staff(self, request, staff_id=None):
        working_days = self.get_queryset().filter(staff_id=staff_id)
        return Response(self.get_serializer(working_days, many=True).data)


# ========== StaffLeaveViewSet ==========
class StaffLeaveViewSet(BaseBusinessFilteredViewSet, BaseStaffViewSetMixin):
    """مدیریت مرخصی پرسنل"""
    permission_classes = [IsAuthenticated, OwnerOrActiveStaffPermission,CanManageStaffSchedule]
    serializer_class = StaffLeaveSerializer
    model = StaffLeave
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return StaffLeave.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return StaffLeave.objects.all()
        if hasattr(user, 'staff_profile'):
            return StaffLeave.objects.filter(staff=user.staff_profile)
        return StaffLeave.objects.filter(staff__business__owner=user)
    
    def perform_create(self, serializer):
        if hasattr(self.request.user, 'staff_profile'):
            serializer.save(staff=self.request.user.staff_profile, status='pending')
        else:
            serializer.save(status='pending')
    
    def _check_owner_for_leave(self, request):
        """کمکی: بررسی دسترسی سالندار برای مرخصی"""
        if not hasattr(request.user, 'staff_profile') and request.user.user_type != 'owner':
            return Response({'error': 'فقط سالندار می‌تواند این عملیات را انجام دهد'}, status=403)
        return None
    
    def _update_leave_status(self, leave, status, reason=None):
        """کمکی: به‌روزرسانی وضعیت مرخصی"""
        leave.status = status
        if reason:
            leave.reason = reason
        leave.save(update_fields=['status', 'reason'] if reason else ['status'])
    
    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        if error := self._check_owner_for_leave(request):
            return error
        self._update_leave_status(self.get_object(), 'approved')
        return Response({'message': 'مرخصی تأیید شد'})
    
    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        if error := self._check_owner_for_leave(request):
            return error
        self._update_leave_status(self.get_object(), 'rejected', request.data.get('reason', ''))
        return Response({'message': 'مرخصی رد شد'})


# ========== StaffWorkLogViewSet ==========
class StaffWorkLogViewSet(BaseBusinessFilteredViewSet, BaseStaffViewSetMixin):
    """مدیریت ساعت کاری روزانه پرسنل"""
    permission_classes = [IsAuthenticated, OwnerOrActiveStaffPermission,CanManageStaffSchedule]
    serializer_class = StaffWorkLogSerializer
    model = StaffWorkLog
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return StaffWorkLog.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return StaffWorkLog.objects.all()
        if hasattr(user, 'staff_profile'):
            return StaffWorkLog.objects.filter(staff=user.staff_profile)
        return StaffWorkLog.objects.filter(staff__business__owner=user)
    
    def perform_create(self, serializer):
        if hasattr(self.request.user, 'staff_profile'):
            serializer.save(staff=self.request.user.staff_profile)
        else:
            serializer.save()
    
    def _get_staff_and_check(self, request):
        """کمکی: دریافت پرسنل و بررسی وضعیت"""
        if not hasattr(request.user, 'staff_profile'):
            return None, Response({'error': 'فقط پرسنل می‌توانند ثبت ورود و خروج کنند'}, status=403)
        
        staff = request.user.staff_profile
        if not staff.is_active:
            return None, Response({'error': 'پرسنل غیرفعال است'}, status=403)
        
        return staff, None
    
    @action(detail=False, methods=['post'], url_path='clock-in')
    def clock_in(self, request):
        staff, error = self._get_staff_and_check(request)
        if error:
            return error
        
        today = timezone.now().date()
        
        if StaffWorkLog.objects.filter(staff=staff, date=today).exists():
            return Response({'error': 'امروز قبلاً ثبت ورود شده است'}, status=400)
        
        work_log = StaffWorkLog.objects.create(
            staff=staff,
            date=today,
            start_time=timezone.now().time()
        )
        return Response(StaffWorkLogSerializer(work_log).data, status=201)
    
    @action(detail=False, methods=['post'], url_path='clock-out')
    def clock_out(self, request):
        staff, error = self._get_staff_and_check(request)
        if error:
            return error
        
        today = timezone.now().date()
        
        try:
            work_log = StaffWorkLog.objects.get(staff=staff, date=today, end_time__isnull=True)
        except StaffWorkLog.DoesNotExist:
            return Response({'error': 'امروز شروع کار ثبت نشده است'}, status=400)
        
        work_log.end_time = timezone.now().time()
        work_log.save(update_fields=['end_time'])
        
        return Response(StaffWorkLogSerializer(work_log).data)


# ========== StaffProfileView ==========
class StaffProfileView(APIView, BaseStaffViewSetMixin):
    """پروفایل پرسنل"""
    permission_classes = [IsAuthenticated, IsStaffUser]

    def get(self, request):
        return Response(StaffSerializer(request.user.staff_profile).data)

    def put(self, request):
        staff = request.user.staff_profile
        serializer = StaffSerializer(staff, data=request.data, partial=True, 
                                     context={'business': staff.business})
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=400)


# ========== StaffLoginView ==========
class StaffLoginView(APIView):
    """ورود پرسنل با OTP"""
    permission_classes = [AllowAny]
    
    def _get_staff_or_error(self, phone):
        """کمکی: دریافت پرسنل یا None"""
        try:
            staff = Staff.objects.get(phone_number=phone)
            return staff, None
        except Staff.DoesNotExist:
            return None, Response({'error': 'پرسنل یافت نشد'}, status=404)
    
    def _create_and_send_otp(self, phone, national_code):
        """کمکی: ایجاد و ارسال OTP"""
        from Users.models import OTP
        
        code = random.randint(100000, 999999)
        OTP.objects.filter(phone_number=phone, is_used=False).delete()
        
        otp = OTP(
            phone_number=phone,
            national_code=national_code,
            expires_at=timezone.now() + timedelta(minutes=5)
        )
        otp.set_code(str(code))
        otp.save()
        
        sms_service = SmsVoiceService()
        sms_service.send_sms(phone, code)
        
        return otp
    
    def post(self, request):
        action = request.data.get('action')
        
        if action == 'request_otp':
            return self._request_otp(request)
        elif action == 'verify_otp':
            return self._verify_otp(request)
        return Response({'error': 'action باید request_otp یا verify_otp باشد'}, status=400)
    
    def _request_otp(self, request):
        phone = request.data.get('phone_number')
        if not phone:
            return Response({'error': 'شماره تماس الزامی است'}, status=400)
        
        staff, error = self._get_staff_or_error(phone)
        if error:
            return error
        
        if not staff.is_active:
            return Response({'error': 'این پرسنل غیرفعال شده است'}, status=403)
        
        otp = self._create_and_send_otp(phone, staff.national_code)
        
        return Response({
            'message': 'کد تأیید ارسال شد',
            'expires_at': otp.expires_at,
            'staff_id': staff.id
        })
    
    def _verify_otp(self, request):
        from Users.models import OTP
        
        phone = request.data.get('phone_number')
        code = request.data.get('code')
        
        if not phone or not code:
            return Response({'error': 'شماره تماس و کد الزامی است'}, status=400)
        
        otp = OTP.objects.filter(
            phone_number=phone, is_used=False, expires_at__gt=timezone.now()
        ).order_by('-created_at').first()
        
        if not otp or not otp.verify_code(code):
            return Response({'error': 'کد نامعتبر یا منقضی شده'}, status=400)
        
        otp.is_used = True
        otp.save(update_fields=['is_used'])
        
        staff, error = self._get_staff_or_error(phone)
        if error:
            return error
        
        if not staff.is_active:
            return Response({'error': 'این پرسنل غیرفعال شده است'}, status=403)
        
        if not staff.user:
            return Response({
                'error': 'حساب کاربری این پرسنل کامل نیست. با سالندار تماس بگیرید.',
                'staff_id': staff.id
            }, status=400)
        
        access_token = generate_access_token(staff.user, user_type='staff', staff_id=staff.id)
        refresh_token = generate_refresh_token(staff.user)
        
        return Response({
            'message': 'ورود موفق',
            'access': access_token,
            'refresh': refresh_token,
            'user_id': staff.user.id,
            'user_type': 'staff',
            'staff_id': staff.id,
            'staff_name': f"{staff.first_name} {staff.last_name}",
            'business_id': staff.business.id,
            'business_name': staff.business.name
        })