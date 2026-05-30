#Users/authentication.py
import jwt
from rest_framework import authentication, exceptions
from django.conf import settings
from .models import TemporaryToken ,User
from django.utils import timezone
# Users/authentication.py (اضافه کردن لاگ)
import logging
logger = logging.getLogger(__name__)


class JWTAuthentication(authentication.BaseAuthentication):
    """
    کلاس احراز هویت JWT
    """
    
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            return None
        
        try:
            prefix, token = auth_header.split(' ')
            if prefix.lower() != 'bearer':
                return None
        except ValueError:
            return None
        
        return self.authenticate_token(token)
    
    def authenticate_token(self, token):
        try:
            payload = jwt.decode(
                token, 
                settings.SECRET_KEY, 
                algorithms=['HS256']
            )
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed('توکن منقضی شده')
        except jwt.InvalidTokenError:
            raise exceptions.AuthenticationFailed('توکن نامعتبر')
        
        try:
            user = User.objects.get(id=payload['user_id'])
        except User.DoesNotExist:
            raise exceptions.AuthenticationFailed('کاربر یافت نشد')
        
        if not user.is_active:
            raise exceptions.AuthenticationFailed('حساب کاربری غیرفعال است')
        
        return (user, token)


class JWTAuthenticationOptional(authentication.BaseAuthentication):
    """
    کلاس احراز هویت JWT (اختیاری - برای صفحات عمومی)
    """
    
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            return (None, None)
        
        try:
            prefix, token = auth_header.split(' ')
            if prefix.lower() != 'bearer':
                return (None, None)
        except ValueError:
            return (None, None)
        
        try:
            payload = jwt.decode(
                token, 
                settings.SECRET_KEY, 
                algorithms=['HS256']
            )
            user = User.objects.get(id=payload['user_id'])
            if user.is_active:
                return (user, token)
        except:
            pass
        
        return (None, None)
    


class TemporaryTokenAuthentication(authentication.BaseAuthentication):
    """احراز هویت با توکن موقت (برای مراحل ثبت‌نام)"""
    
    def authenticate(self, request):
        
        logger.info("🔍 TemporaryTokenAuthentication اجرا شد")
        print("🔍 TemporaryTokenAuthentication اجرا شد")
        auth_header = request.headers.get('Authorization')
        logger.info(f"📋 هدر Authorization: {auth_header}")
        
        if not auth_header:
            return None  # نه raise exception
        
        if not auth_header or not auth_header.startswith('Bearer '):
            logger.warning("❌ هدر Authorization وجود ندارد یا فرمت آن اشتباه است")
            return None
        
        token = auth_header.split(' ')[1]
        logger.info(f"🔑 توکن استخراج شده: {token}")
        
        try:
            temp_token = TemporaryToken.objects.get(
                token=token,
                is_used=False,
                expires_at__gt=timezone.now()
            )
            logger.info(f"✅ توکن معتبر برای کاربر: {temp_token.user.phone_number}")
            return (temp_token.user, token)
        except TemporaryToken.DoesNotExist:
            logger.warning("❌ توکن موقت نامعتبر یا منقضی شده است")
            raise exceptions.AuthenticationFailed('توکن موقت نامعتبر یا منقضی شده است')