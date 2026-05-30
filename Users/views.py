# Users/views.py 
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.views import APIView
from django.utils import timezone
from datetime import timedelta
import random
import secrets
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from .models import User, OTP, TemporaryToken, NationalVerification
from Salons.models import Business
from .serializers import *
from core.shaparak import verify_identity
from core.permissions import CanCompleteRegistration
from core.utils import generate_access_token, verify_token, generate_refresh_token
from core.services import SmsVoiceService
from core.views import BaseBusinessFilteredViewSet, ThrottleMixin
from rest_framework.views import exception_handler as drf_exception_handler


def custom_exception_handler(exc, context):
    """
    سفارشی‌سازی خطاهای API
    """
    response = drf_exception_handler(exc, context)
    
    if response is not None:
        error_messages = {
            429: ('شما بیش از حد مجاز درخواست ارسال کرده‌اید. لطفاً بعداً تلاش کنید.', 429),
            403: ('شما دسترسی لازم برای این عملیات را ندارید.', 403),
            401: ('لطفاً ابتدا وارد شوید.', 401),
        }
        
        if response.status_code in error_messages:
            msg, code = error_messages[response.status_code]
            response.data = {
                'error': msg,
                'status_code': code
            }
            if response.status_code == 429 and 'detail' in response.data:
                response.data['detail'] = response.data.get('detail', '')
    
    return response

import logging
logger = logging.getLogger(__name__)


# ========== کلاس پایه ==========
class BaseAuthView(APIView):
    permission_classes = [AllowAny]


def _send_otp(phone, national_code, force_voice=False):
    """ارسال OTP و برگرداندن شیء OTP"""
    recent = OTP.objects.filter(phone_number=phone, created_at__gte=timezone.now() - timedelta(minutes=10)).count()
    is_voice = force_voice or recent >= 3
    code = random.randint(100000, 999999)
    
    OTP.objects.filter(phone_number=phone, is_used=False).delete()
    otp = OTP(phone_number=phone, national_code=national_code,
              expires_at=timezone.now() + timedelta(minutes=5), is_voice_call=is_voice)
    otp.set_code(str(code))
    otp.save()
    
    svc = SmsVoiceService()
    (svc.send_voice_call if is_voice else svc.send_sms)(phone, code)
    
    return otp, is_voice, recent


# ========== Steps 1-5 ==========
class Step1_NationalCodeView(BaseAuthView):
    def post(self, request):
        s = NationalCodeSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        exists = User.objects.filter(national_code=s.validated_data['national_code']).exists()
        return Response({
            'is_registered': exists,
            'message': 'این کد ملی قبلاً ثبت شده است. لطفاً وارد شوید.' if exists else 'کد ملی تأیید شد',
            'next_step': 'login' if exists else 'phone_number',
            **({'national_code': s.validated_data['national_code']} if not exists else {})
        })


class Step2_PhoneNumberView(ThrottleMixin, BaseAuthView):
    def post(self, request):
        s = PhoneNumberSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        nc, phone = s.validated_data['national_code'], s.validated_data['phone_number']
        
        if User.objects.filter(phone_number=phone).exists():
            user = User.objects.get(phone_number=phone)
            if user.national_code != nc:
                return Response({'error': 'این شماره تماس متعلق به کد ملی دیگری است'}, status=400)
        
        otp, is_voice, recent = _send_otp(phone, nc)
        return Response({
            'message': 'کد OTP ارسال شد', 'is_voice_call': is_voice,
            'remaining_sms': max(0, 3 - recent - 1),
            'expires_at': otp.expires_at, 'next_step': 'verify_otp'
        }, status=201)


class Step3_VerifyOTPView(BaseAuthView):
    def post(self, request):
        s = OTPVerifySerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        nc, phone, code = s.validated_data['national_code'], s.validated_data['phone_number'], s.validated_data['code']
        otp = OTP.objects.filter(phone_number=phone, national_code=nc, is_used=False).order_by('-created_at').first()
        
        if not otp or not otp.verify_code(code): return Response({'error': 'کد نامعتبر'}, status=400)
        if otp.expires_at < timezone.now(): return Response({'error': 'کد منقضی شده'}, status=400)
        
        otp.attempts += 1
        if otp.attempts >= 5:
            otp.is_used = True
            otp.save()
            return Response({'error': 'تعداد تلاش‌های مجاز تمام شد'}, status=400)
        otp.save()
        
        user, created = User.objects.get_or_create(phone_number=phone, defaults={
            'username': phone, 'user_type': 'owner', 'national_code': nc, 'is_phone_verified': True
        })
        if not created:
            user.national_code = nc
            user.is_phone_verified = True
            user.save()
        
        otp.is_used = True
        otp.save()
        
        if user.is_national_verified and user.businesses.exists():
            return Response({
                'message': 'ورود موفق',
                'access': generate_access_token(user),
                'refresh': generate_refresh_token(user),
                'user_id': user.id, 'is_new_user': False, 'step': 'completed'
            })
        
        TemporaryToken.objects.filter(user=user, is_used=False).delete()
        temp = TemporaryToken.objects.create(
            user=user, token=secrets.token_urlsafe(32),
            expires_at=timezone.now() + timedelta(minutes=30)
        )
        
        return Response({
            'message': 'کد OTP تایید شد', 'temp_token': temp.token,
            'user_id': user.id, 'is_new_user': created, 'step': 'shaparak_verification'
        })


class Step4_ShaparakVerificationView(APIView):
    permission_classes = [IsAuthenticated, CanCompleteRegistration]
    
    def post(self, request):
        user = request.user
        if not user.national_code:
            return Response({'error': 'ابتدا مراحل قبلی را تکمیل کنید'}, status=400)
        if user.is_national_verified:
            return Response({'already_verified': True, 'message': 'اطلاعات قبلاً تأیید شده', 'step': 'business_info'})
        
        result = verify_identity(national_code=user.national_code, mobile=user.phone_number, use_mock=True)
        
        if result.get('verified'):
            user.first_name, user.last_name = result.get('name', ''), result.get('family', '')
            user.is_national_verified = True
            user.save()
            
            NationalVerification.objects.update_or_create(user=user, defaults={
                'national_code': user.national_code,
                'full_name': f"{result.get('name', '')} {result.get('family', '')}",
                'father_name': result.get('father_name'), 'birth_date': result.get('birth_date'),
                'birth_place': result.get('birth_place'), 'gender': result.get('gender'),
                'is_verified': True, 'verification_date': timezone.now(), 'raw_response': result
            })
            
            return Response({
                'verified': True, 'name': result.get('name'), 'family': result.get('family'),
                'birth_date': result.get('birth_date'), 'message': 'اطلاعات با موفقیت تأیید شد',
                'step': 'business_info'
            })
        
        return Response({
            'verified': False, 'message': 'اطلاعات از شاپرک دریافت نشد. لطفاً دستی تأیید کنید.',
            'can_skip': True, 'step': 'manual_confirm'
        })


class Step4_ManualConfirmView(APIView):
    permission_classes = [IsAuthenticated, CanCompleteRegistration]
    
    def post(self, request):
        s = ManualConfirmSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        user = request.user
        if user.is_national_verified:
            return Response({'error': 'اطلاعات قبلاً تأیید شده است', 'step': 'business_info'}, status=400)
        
        user.first_name, user.last_name = s.validated_data['name'], s.validated_data['family']
        user.is_national_verified = True
        user.save()
        
        NationalVerification.objects.update_or_create(user=user, defaults={
            'national_code': user.national_code,
            'full_name': f"{s.validated_data['name']} {s.validated_data['family']}",
            'birth_date': s.validated_data.get('birth_date'), 'is_verified': False,
            'verification_date': timezone.now(),
            'raw_response': {'method': 'manual', 'data': s.validated_data, 'ip': request.META.get('REMOTE_ADDR')}
        })
        
        return Response({'message': 'اطلاعات با موفقیت تأیید شد', 'step': 'business_info'})


class Step5_BusinessView(APIView):
    permission_classes = [IsAuthenticated, CanCompleteRegistration]
    
    def post(self, request):
        existing = Business.objects.filter(owner=request.user).first()
        if existing:
            return Response({
                'already_exists': True, 'business_id': existing.id,
                'message': 'کسب‌وکار قبلاً ثبت شده است',
                'is_approved': existing.is_approved, 'rejection_reason': existing.rejection_reason
            })
        
        s = BusinessRegistrationSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        business = s.save(owner=request.user)
        request.user.registration_step = 5
        request.user.save()
        
        auth = request.headers.get('Authorization')
        if auth and auth.startswith('Bearer '):
            try:
                token = TemporaryToken.objects.get(token=auth.split(' ')[1], user=request.user)
                token.is_used = True
                token.save()
            except: pass
        
        return Response({
            'message': 'کسب‌وکار با موفقیت ثبت شد و در انتظار تأیید است',
            'business_id': business.id, 'step': 'waiting_approval',
            'access': generate_access_token(request.user), 'refresh': generate_refresh_token(request.user)
        }, status=201)


# ========== Login ==========
class LoginRequestOTPView(BaseAuthView):
    def post(self, request):
        s = LoginRequestSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        try:
            user = User.objects.get(phone_number=s.validated_data['phone_number'])
        except User.DoesNotExist:
            return Response({'error': 'کاربری با این شماره تماس یافت نشد'}, status=404)
        
        code = str(random.randint(100000, 999999))
        OTP.objects.filter(phone_number=user.phone_number, is_used=False).delete()
        otp = OTP(phone_number=user.phone_number, national_code=user.national_code or '',
                  expires_at=timezone.now() + timedelta(minutes=5))
        otp.set_code(code)
        otp.save()
        SmsVoiceService().send_sms(user.phone_number, code)
        
        return Response({'message': 'کد OTP ارسال شد', 'expires_at': otp.expires_at})


class LoginVerifyOTPView(ThrottleMixin, BaseAuthView):
    throttle_scope = 'login'
    
    def post(self, request):
        s = LoginVerifySerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        phone, code = s.validated_data['phone_number'], s.validated_data['code']
        otp = OTP.objects.filter(phone_number=phone, is_used=False).order_by('-created_at').first()
        
        if not otp: return Response({'error': 'کد فعالی یافت نشد'}, status=400)
        if not otp.verify_code(code):
            otp.attempts += 1
            otp.save()
            if otp.attempts >= 5:
                otp.is_used = True
                otp.save()
                return Response({'error': 'تعداد تلاش‌های مجاز تمام شد'}, status=400)
            return Response({'error': 'کد نامعتبر'}, status=400)
        if otp.expires_at < timezone.now(): return Response({'error': 'کد منقضی شده'}, status=400)
        
        try:
            user = User.objects.get(phone_number=phone)
        except User.DoesNotExist:
            return Response({'error': 'کاربر یافت نشد'}, status=404)
        
        otp.is_used = True
        otp.save()
        
        business = user.businesses.first()
        step = 'completed'
        if not user.is_phone_verified: step = 'phone_verification'
        elif not user.is_national_verified: step = 'national_verification'
        elif not user.businesses.exists(): step = 'business_info'
        elif not business.is_approved: step = 'waiting_approval'
        elif not user.has_active_subscription: step = 'subscription'
        
        return Response({
            'message': 'ورود موفق', 'access': generate_access_token(user),
            'refresh': generate_refresh_token(user), 'user_id': user.id,
            'step': step, 'user': UserResponseSerializer(user).data
        })


# ========== Token, Profile, Lock ==========
class RefreshTokenView(BaseAuthView):
    def post(self, request):
        s = RefreshTokenSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        result = verify_token(s.validated_data['refresh'])
        if not result['valid'] or result['payload'].get('type') != 'refresh':
            return Response({'error': 'توکن نامعتبر'}, status=401)
        
        try:
            user = User.objects.get(id=result['payload']['user_id'])
        except User.DoesNotExist:
            return Response({'error': 'کاربر یافت نشد'}, status=404)
        
        return Response({'access': generate_access_token(user), 'refresh': generate_refresh_token(user)})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request): return Response({'message': 'خروج موفقیت‌آمیز'})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        s = ChangePasswordSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        user = request.user
        if not user.check_password(s.validated_data['old_password']):
            return Response({'error': 'رمز عبور فعلی اشتباه است'}, status=400)
        
        user.set_password(s.validated_data['new_password'])
        user.save()
        return Response({'message': 'رمز عبور تغییر کرد'})


class UserProfileView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request): return Response(UserSerializer(request.user).data)
    def put(self, request):
        s = UserProfileUpdateSerializer(request.user, data=request.data, partial=True)
        if s.is_valid():
            s.save()
            return Response(UserSerializer(request.user).data)
        return Response(s.errors, status=400)


class UserViewSet(BaseBusinessFilteredViewSet):
    model = User
    serializer_class = UserSerializer
    permission_classes = [IsAdminUser]
    lookup_field = 'id'
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['user_type', 'is_active', 'has_active_subscription']
    search_fields = ['phone_number', 'username', 'national_code']
    ordering_fields = ['id', 'date_joined']
    ordering = ['-date_joined']
    
    def get_queryset(self):
        return User.objects.none() if getattr(self, 'swagger_fake_view', False) else User.objects.all()


class LockAppView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        s = LockPinSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        request.user.is_locked = True
        request.user.set_lock_pin(s.validated_data['pin'])
        return Response({'message': 'قفل برنامه فعال شد'})


class UnlockAppView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        s = LockPinSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        if not request.user.verify_lock_pin(s.validated_data['pin']):
            return Response({'error': 'پین نامعتبر'}, status=400)
        return Response({'message': 'قفل باز شد'})


class RemoveLockView(APIView):
    permission_classes = [IsAuthenticated]
    def delete(self, request):
        request.user.remove_lock_pin()
        return Response({'message': 'قفل برنامه حذف شد'})


class ResendOTPView(ThrottleMixin, BaseAuthView):
    def post(self, request):
        s = ResendOTPSerializer(data=request.data)
        if not s.is_valid(): return Response(s.errors, status=400)
        
        nc, phone = s.validated_data['national_code'], s.validated_data['phone_number']
        recent = OTP.objects.filter(phone_number=phone, national_code=nc,
                                    created_at__gte=timezone.now() - timedelta(minutes=10)).count()
        
        if recent >= 3 and not request.data.get('request_voice_call', False):
            return Response({'error': 'لطفاً درخواست تماس صوتی دهید'}, status=400)
        
        otp, is_voice, _ = _send_otp(phone, nc, force_voice=recent >= 3)
        return Response({'message': 'کد OTP ارسال شد', 'is_voice_call': is_voice, 'expires_at': otp.expires_at})


class RegistrationStatusView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        user = request.user
        business = Business.objects.filter(owner=user).first()
        
        if not user.is_phone_verified: step, name = 2, 'phone_verification'
        elif not user.is_national_verified: step, name = 3, 'national_verification'
        elif not business: step, name = 4, 'business_info'
        elif not business.is_approved: step, name = 5, 'waiting_approval'
        elif not user.has_active_subscription: step, name = 6, 'subscription'
        else: step, name = 7, 'completed'
        
        return Response({
            'current_step': step, 'step_name': name, 'is_completed': name == 'completed',
            'user': UserResponseSerializer(user).data,
            'business': {
                'id': business.id, 'name': business.name,
                'is_approved': business.is_approved, 'rejection_reason': business.rejection_reason
            } if business else None,
            'subscription': {
                'is_active': user.has_active_subscription, 'expires_at': user.subscription_expires_at
            } if user.has_active_subscription else None
        })