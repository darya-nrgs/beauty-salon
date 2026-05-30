# core/shaparak.py
"""
ماژول اتصال به API شاپرک
"""

import requests
import json
import logging
from typing import Dict, Optional, Any
from django.conf import settings  # ← این خط رو اضافه کنید

logger = logging.getLogger(__name__)


class ShaparakAPI:
    """
    کلاس اتصال به API شاپرک برای استعلام هویت
    """
    
    # آدرس API شاپرک (برای تست و production متفاوت است)
    BASE_URL = getattr(settings, 'SHAPARAK_API_URL', 'https://api.shaparak.ir')
    
    def __init__(self, username: str = None, password: str = None):
        """
        مقداردهی اولیه با credentials
        """
        self.username = username or getattr(settings, 'SHAPARAK_USERNAME', 'test_user')
        self.password = password or getattr(settings, 'SHAPARAK_PASSWORD', 'test_pass')
        self.token = None
    
    def authenticate(self) -> bool:
        """
        احراز هویت در شاپرک و دریافت توکن
        """
        try:
            response = requests.post(
                f"{self.BASE_URL}/auth/token",
                json={
                    "username": self.username,
                    "password": self.password
                },
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('access_token')
                return True
            
            logger.error(f"Shaparak auth failed: {response.text}")
            return False
            
        except Exception as e:
            logger.error(f"Shaparak connection error: {str(e)}")
            return False
    
    def verify_identity(self, national_code: str, mobile: str) -> Dict[str, Any]:
        """
        استعلام هویت فرد از شاپرک
        
        Args:
            national_code: کد ملی (۱۰ رقم)
            mobile: شماره موبایل (۱۱ رقم)
            
        Returns:
            dict: نتیجه استعلام
        """
        # اگر توکن نداری، اول احراز هویت کن
        if not self.token:
            if not self.authenticate():
                return {
                    'success': False,
                    'error': 'Unable to authenticate with Shaparak',
                    'verified': False
                }
        
        try:
            response = requests.post(
                f"{self.BASE_URL}/v1/identity/verify",
                json={
                    "national_code": national_code,
                    "mobile": mobile
                },
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.token}"
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                return {
                    'success': True,
                    'verified': data.get('verified', False),
                    'name': data.get('first_name'),
                    'family': data.get('last_name'),
                    'birth_date': data.get('birth_date'),
                    'national_code': data.get('national_code'),
                    'gender': data.get('gender')
                }
            else:
                return {
                    'success': False,
                    'error': f"API error: {response.status_code}",
                    'verified': False
                }
                
        except requests.exceptions.Timeout:
            return {
                'success': False,
                'error': 'Connection timeout',
                'verified': False
            }
        except Exception as e:
            logger.error(f"Shaparak verify error: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'verified': False
            }
    
    def verify_business(self, economic_code: str, registration_number: str = None) -> Dict[str, Any]:
        """
        استعلام اطلاعات کسب‌وکار از شاپرک
        """
        if not self.token:
            if not self.authenticate():
                return {
                    'success': False,
                    'error': 'Unable to authenticate with Shaparak',
                    'verified': False
                }
        
        try:
            payload = {"economic_code": economic_code}
            if registration_number:
                payload["registration_number"] = registration_number
            
            response = requests.post(
                f"{self.BASE_URL}/v1/business/verify",
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.token}"
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                return {
                    'success': True,
                    'verified': data.get('verified', False),
                    'business_name': data.get('company_name'),
                    'registration_number': data.get('registration_number'),
                    'economic_code': data.get('economic_code'),
                    'activity_type': data.get('activity_type')
                }
            else:
                return {
                    'success': False,
                    'error': f"API error: {response.status_code}",
                    'verified': False
                }
                
        except Exception as e:
            logger.error(f"Shaparak business verify error: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'verified': False
            }


# ============================================
# نمونه استفاده (برای تست)
# ============================================
def verify_national_code_mock(national_code: str, mobile: str) -> Dict[str, Any]:
    """
    تابع کمکی برای تست - بدون نیاز به اتصال واقعی
    این رو در محیط تست استفاده کنید
    """
    # کدهای ملی تستی که همیشه تأیید می‌شن
    TEST_VALID_CODES = ['1234567890', '9876543210', '0012345678']
    if not national_code or not isinstance(national_code, str):
        return {'success': False, 'error': 'کد ملی نامعتبر', 'verified': False}

    if national_code in TEST_VALID_CODES:
        return {
            'success': True,
            'verified': True,
            'name': 'علی',
            'family': 'محمدی',
            'birth_date': '1370/01/01',
            'national_code': national_code,
            'gender': 'male'
        }
    
    # برای بقیه کدها، شبیه‌سازی تأیید
    if len(national_code) == 10 and national_code.isdigit():
        return {
            'success': True,
            'verified': True,  # در واقعیت ممکنه False باشه
            'name': 'نام',
            'family': 'نام خانوادگی',
            'birth_date': '1375/05/15',
            'national_code': national_code,
            'gender': 'female'
        }
    
    return {
        'success': False,
        'error': 'کد ملی نامعتبر',
        'verified': False
    }


# ============================================
# تابع اصلی که در views استفاده میشه
# ============================================
def verify_identity(national_code: str, mobile: str, use_mock: bool = None) -> Dict[str, Any]:
    """
    تابع اصلی برای استعلام هویت
    
    Args:
        national_code: کد ملی
        mobile: شماره موبایل
        use_mock: اگر None باشه از تنظیمات settings استفاده میشه
        
    Returns:
        dict: نتیجه استعلام
    """
    # اگر use_mock داده نشده، از تنظیمات بگیر
    if use_mock is None:
        use_mock = getattr(settings, 'SHAPARAK_USE_MOCK', True)
    
    if use_mock:
        # استفاده از نسخه تست
        return verify_national_code_mock(national_code, mobile)
    else:
        # استفاده از API واقعی شاپرک
        shaparak = ShaparakAPI()
        return shaparak.verify_identity(national_code, mobile)