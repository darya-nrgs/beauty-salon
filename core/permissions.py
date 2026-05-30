# core/permissions.py
from rest_framework import permissions
from django.utils import timezone
from django.utils import timezone
from Users.models import TemporaryToken, User
import logging

logger = logging.getLogger(__name__)

# core/permissions.py
class CanCompleteRegistration(permissions.BasePermission):
    message = 'لطفاً ابتدا مراحل قبلی را تکمیل کنید یا دوباره وارد شوید'

    def has_permission(self, request, view):
        # فقط برای مسیرهای ثبت‌نام (step4 و step5) اعمال شود
        if view.__class__.__name__ not in ['Step4_ManualConfirmView', 'Step4_ShaparakVerificationView', 'Step5_BusinessView']:
            return True
        
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return False
        
        temp_token = auth_header.split(' ')[1]
        
        try:
            token_obj = TemporaryToken.objects.get(
                token=temp_token,
                is_used=False,
                expires_at__gt=timezone.now()
            )
            request.user = token_obj.user
            return True
        except TemporaryToken.DoesNotExist:
            return False
        

class IsOwner(permissions.BasePermission):
    """فقط مالک کسب‌وکار دسترسی دارد"""
    
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        # اگر کاربر خودش مالک است (user_type = 'owner')
        return request.user.user_type == 'owner'
    
    def has_object_permission(self, request, view, obj):
        # اگر آبجکت دارای owner است
        if hasattr(obj, 'owner'):
            return obj.owner == request.user
        
        # اگر آبجکت دارای business و business دارای owner است
        if hasattr(obj, 'business') and hasattr(obj.business, 'owner'):
            return obj.business.owner == request.user
        
        return False
# ─────────────────────────────────────────────────────────────
# 💳 دسترسی اشتراک
# ─────────────────────────────────────────────────────────────

class HasActiveSubscription(permissions.BasePermission):
    """
    فقط کاربران با اشتراک فعال دسترسی دارند
    """
    message = 'برای دسترسی به این بخش باید اشتراک فعال داشته باشید.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
           return False
        # ادمین‌ها دسترسی دارند
        if request.user.is_superuser:
            return True
        
        if not check_subscription_status(request.user):
            return False
        
        return True


class CanCreateBusiness(permissions.BasePermission):
    """
    فقط کاربرانی که ثبت‌نام کامل کرده‌اند و هنوز کسب‌وکار ندارند
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        # باید مراحل ثبت‌نام تکمیل شده باشد
        if not request.user.is_phone_verified:
            return False
        
        if not request.user.is_national_verified:
            return False
        
        # نباید کسب‌وکار داشته باشد (یا اگر دارد باید در حال ویرایش باشد)
        business = request.user.businesses.first()
        if business and business.is_approved:
            # اگر کسب‌وکار تأیید شده، فقط برای ویرایش
            if view.action not in ['update', 'partial_update', 'retrieve']:
                return False
        
        return True


# ─────────────────────────────────────────────────────────────
# 🔐 دسترسی قفل برنامه
# ─────────────────────────────────────────────────────────────

class IsAppUnlocked(permissions.BasePermission):
    """
    اگر قفل برنامه فعال است، باید باز شود
    """
    message = 'برنامه قفل است. لطفاً پین را وارد کنید.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return True  # کاربر لاگین نکرده، اجازه بده
        
        # اگر قفل فعال نیست
        if not request.user.is_locked:
            return True
        
        # برای صفحات لاگین و آنلاک اجازه بده
        exempted_views = [
            'LoginRequestOTPView',
            'LoginVerifyOTPView',
            'UnlockAppView',
            'RefreshTokenView',
        ]
        if view.__class__.__name__ in exempted_views:
            return True
        
        # ادمین‌ها نیاز به آنلاک ندارند
        if request.user.is_superuser:
            return True
        
        return False


# ─────────────────────────────────────────────────────────────
# 📝 دسترسی ثبت‌نام/ورود
# ─────────────────────────────────────────────────────────────

class IsNotAuthenticated(permissions.BasePermission):
    """
    فقط کاربران لاگین‌نکرده دسترسی دارند
    (برای صفحات ثبت‌نام و ورود)
    """
    message = 'شما قبلاً وارد شده‌اید.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return True
        
        # برای ثبت‌نام چندمرحله‌ای اجازه بده
        if request.user.registration_step < 5:
            return True
        
        return False


# ─────────────────────────────────────────────────────────────
# 🏢 دسترسی کسب‌وکار
# ─────────────────────────────────────────────────────────────

class IsBusinessOwner(permissions.BasePermission):
    """
    فقط مالک کسب‌وکار دسترسی دارد
    """
    message = 'شما مالک این کسب‌وکار نیستید.'

    def has_object_permission(self, request, view, obj):
        # اگر خود obj کسب‌وکار است
        if hasattr(obj, 'owner'):
            return obj.owner == request.user
        
        # اگر آبجکت کسب‌وکار دارد
        if hasattr(obj, 'business'):
            return obj.business.owner == request.user
        
        return False


class CanApproveBusiness(permissions.BasePermission):
    """
    فقط ادمین‌ها می‌توانند کسب‌وکار را تأیید کنند
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.is_superuser


# ─────────────────────────────────────────────────────────────
# 👥 دسترسی پرسنل
# ─────────────────────────────────────────────────────────────
class IsStaffUser(permissions.BasePermission):
    """
    فقط پرسنل دسترسی دارد (برای view های خاص پرسنل)
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        return hasattr(request.user, 'staff_profile') and request.user.staff_profile.is_active


class IsOwnerOrStaff(permissions.BasePermission):
    """
    مالک یا پرسنل دسترسی دارند - نهایی
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        if request.user.is_superuser:
            return True
        
        # مالک
        if request.user.user_type == 'owner':
            return True
        
        # پرسنل فعال
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.is_active
        
        return False
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        
        if hasattr(obj, 'business'):
            # بررسی مالکیت business
            if obj.business.owner == request.user:
                return True
            # بررسی اینکه پرسنل متعلق به همین business باشد
            if hasattr(request.user, 'staff_profile'):
                return obj.business == request.user.staff_profile.business
        
        if hasattr(obj, 'owner'):
            return obj.owner == request.user
        
        return True
    
    
class IsActiveStaffOrOwner(permissions.BasePermission):
    """
    فقط پرسنل فعال دسترسی دارد
    """
    message = 'پرسنل غیرفعال است.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        if request.user.is_superuser:
            return True
        
        # اگر staff_profile دارد → پرسنل
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.is_active
        
        # اگر ندارد → مالک یا اپراتور
        return request.user.user_type in ['owner', 'operator']


class CanManageStaff(permissions.BasePermission):
    """
    فقط مالک می‌تواند پرسنل را مدیریت کند
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        if request.user.is_superuser:
            return True
        
        return request.user.user_type == 'owner'


class CanAssignStaffToService(permissions.BasePermission):
    """
    فقط مالک می‌تواند خدمات را به پرسنل اختصاص دهد
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.user_type == 'owner'


# ─────────────────────────────────────────────────────────────
# 📅 دسترسی نوبت‌ها
# ─────────────────────────────────────────────────────────────

class CanManageAppointment(permissions.BasePermission):
    """
    مالک یا پرسنل مرتبط می‌تواند نوبت را مدیریت کند
    """
    def has_object_permission(self, request, view, obj):
        # مالک
        if obj.business.owner == request.user:
            return True
        
        # پرسنل مرتبط
        if hasattr(request.user, 'staff_profile'):
            return obj.staff == request.user.staff_profile
        
        return False


class CanCancelAppointment(permissions.BasePermission):
    """
    فقط قبل از انجام نوبت می‌توان لغو کرد
    """
    def has_object_permission(self, request, view, obj):
        if obj.status in ['completed', 'cancelled']:
            return False
        
        return True


# ─────────────────────────────────────────────────────────────
# 💰 دسترسی مالی
# ─────────────────────────────────────────────────────────────

class CanViewFinancialReports(permissions.BasePermission):
    """
    فقط مالک می‌تواند گزارشات مالی را ببیند
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        if request.user.is_superuser:
            return True
        
        return request.user.user_type == 'owner'


class CanPurchaseSubscription(permissions.BasePermission):
    message = 'ابتدا کسب‌وکار شما باید توسط اپراتور تأیید شود.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        business = request.user.businesses.filter(is_approved=True).first()
        if not business:
            return False
        
        # اگر اشتراک فعال دارد و هنوز منقضی نشده → اجازه خرید نده
        if request.user.has_active_subscription:
            if request.user.subscription_expires_at and request.user.subscription_expires_at > timezone.now():
                return False
            # اگر منقضی شده → اجازه تمدید بده
        return True


class CanSendSMS(permissions.BasePermission):
    """
    فقط مالک یا پرسنل مجاز به ارسال پیامک هستند
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        if request.user.user_type == 'owner':
            return True
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.is_active
        return False


class CanManageWorkLog(permissions.BasePermission):
    """
    فقط پرسنل یا مالک می‌توانند ساعت کاری ثبت کنند
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        if request.user.user_type == 'owner':
            return True
        if hasattr(request.user, 'staff_profile'):
            return request.user.staff_profile.is_active
        return False


class CanManageLeave(permissions.BasePermission):
    """
    فقط پرسنل یا مالک می‌توانند مرخصی ثبت کنند
    """
    def has_permission(self, request, view):
        return CanManageWorkLog.has_permission(self, request, view)  # همان منطق

# ─────────────────────────────────────────────────────────────
# 🎫 دسترسی تیکت
# ─────────────────────────────────────────────────────────────

class IsTicketOwner(permissions.BasePermission):
    """
    فقط صاحب تیکت دسترسی دارد
    """
    def has_object_permission(self, request, view, obj):
        return obj.user == request.user or request.user.is_superuser


# ─────────────────────────────────────────────────────────────
# 🔔 دسترسی نوتیفیکیشن
# ─────────────────────────────────────────────────────────────

class IsNotificationRecipient(permissions.BasePermission):
    """
    فقط دریافت‌کننده نوتیف دسترسی دارد
    """
    def has_object_permission(self, request, view, obj):
        # اگر نوتیف برای کسب‌وکار است
        if obj.business and obj.business.owner == request.user:
            return True
        
        # اگر نوتیف برای پرسنل است
        if hasattr(request.user, 'staff_profile'):
            return obj.staff == request.user.staff_profile
        
        return False


# ─────────────────────────────────────────────────────────────
# 🔒 ترکیب مجوزها (Permission Mixins)
# ─────────────────────────────────────────────────────────────

class OwnerSubscriptionPermission(permissions.BasePermission):
    """
    ترکیب: مالک + اشتراک فعال
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        # ادمین
        if request.user.is_superuser:
            return True
        
        # باید مالک باشد
        if request.user.user_type != 'owner':
            return False
        
        # باید اشتراک فعال داشته باشد
        if not request.user.has_active_subscription:
            return False
        
        if request.user.subscription_expires_at:
            if request.user.subscription_expires_at < timezone.now():
                return False
        
        return True


class OwnerOrActiveStaffPermission(permissions.BasePermission):
    """
    ترکیب: مالک یا پرسنل فعال + اشتراک فعال
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        
        if request.user.is_superuser:
            return True
        
        # مالک با اشتراک فعال
        if request.user.user_type == 'owner':
            if not request.user.has_active_subscription:
                return False
            if request.user.subscription_expires_at:
                if request.user.subscription_expires_at < timezone.now():
                    return False
            return True
        
        # پرسنل فعال (مالک هم باید اشتراک فعال داشته باشد)
        if hasattr(request.user, 'staff_profile'):
            staff = request.user.staff_profile
            if not staff.is_active:
                return False
            if not staff.business.owner.has_active_subscription:
                return False
            return True
        
        return False


# ─────────────────────────────────────────────────────────────
# 🔧 Helper Functions
# ─────────────────────────────────────────────────────────────
def check_subscription_status(user):
    """کمکی: بررسی وضعیت اشتراک"""
    if not user:
        return False
    if not user.has_active_subscription:
        return False
    if user.subscription_expires_at and user.subscription_expires_at < timezone.now():
        return False
    return True

def check_business_ownership(user, business):
    if not user or not business:
        return False
    return business.owner == user

def get_user_business(user):
    if not user:
        return None
    return user.businesses.filter(is_approved=True).first()