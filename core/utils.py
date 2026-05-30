#User.utils.py
import jwt
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
import uuid


def generate_access_token(user, **extra_claims):
    """
    تولید توکن دسترسی با قابلیت اضافه کردن claims دلخواه
    """
    payload = {
        'user_id': user.id,
        'phone_number': user.phone_number,
        'user_type': user.user_type,
        'exp': timezone.now() + timedelta(days=1),
        'iat': timezone.now(),
        'jti': str(uuid.uuid4()),
        'type': 'access'
    }
    # اضافه کردن claims اضافی (مانند user_type, staff_id)
    payload.update(extra_claims)
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm='HS256')
    return token


def generate_refresh_token(user, **extra_claims):
    """
    تولید توکن رفرش با قابلیت اضافه کردن claims دلخواه
    """
    payload = {
        'user_id': user.id,
        'exp': timezone.now() + timedelta(days=30),  # 30 روز اعتبار
        'iat': timezone.now(),
        'jti': str(uuid.uuid4()),
        'type': 'refresh'
    }
    payload.update(extra_claims)
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm='HS256')
    return token


def decode_token(token):
    """
    رمزگشایی توکن
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return {'error': 'توکن منقضی شده'}
    except jwt.InvalidTokenError:
        return {'error': 'توکن نامعتبر'}


def verify_token(token):
    """
    بررسی اعتبار توکن
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])
        return {'valid': True, 'payload': payload}
    except jwt.ExpiredSignatureError:
        return {'valid': False, 'error': 'توکن منقضی شده'}
    except jwt.InvalidTokenError:
        return {'valid': False, 'error': 'توکن نامعتبر'}