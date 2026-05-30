from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
# router.register(r"users", views.UserViewSet, basename="user")

app_name = "Users"

urlpatterns = [
    # ============================================
    # 🔐 فلوی ثبت‌نام (Registration Flow)
    # ============================================
    path("auth/nationalcode/", views.Step1_NationalCodeView.as_view(), name="auth-step1"),
    path("auth/phonenumber/", views.Step2_PhoneNumberView.as_view(), name="auth-step2"),
    path("auth/verifyotp/", views.Step3_VerifyOTPView.as_view(), name="auth-step3"),
    path("auth/resend-otp/", views.ResendOTPView.as_view(), name="auth-resend-otp"),
    path("auth/shaparak/", views.Step4_ShaparakVerificationView.as_view(), name="auth-step4"),
    path("auth/shaparak/manual/", views.Step4_ManualConfirmView.as_view(), name="auth-step4-manual"),
    path("auth/enterbusiness/", views.Step5_BusinessView.as_view(), name="auth-step5"),
    path("auth/registration-status/", views.RegistrationStatusView.as_view(), name="registration-status"),
    
    # ============================================
    # 🔐 فلوی ورود (Login Flow)
    # ============================================
    path("auth/login/request/", views.LoginRequestOTPView.as_view(), name="login-request"),
    path("auth/login/verify/", views.LoginVerifyOTPView.as_view(), name="login-verify"),
    
    # ============================================
    # 🔄 عملیات توکن
    # ============================================
    path("auth/refresh/", views.RefreshTokenView.as_view(), name="refresh-token"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("auth/change-password/", views.ChangePasswordView.as_view(), name="change-password"),
    
    # ============================================
    # 👤 پروفایل و قفل برنامه
    # ============================================
    path("users/profile/", views.UserProfileView.as_view(), name="user-profile"),
    path("users/lock/", views.LockAppView.as_view(), name="lock-app"),
    path("users/unlock/", views.UnlockAppView.as_view(), name="unlock-app"),
    path("users/lock/remove/", views.RemoveLockView.as_view(), name="remove-lock"),
    
    # ============================================
    # 📋 مدیریت کاربران (فقط ادمین) - از router
    # ============================================
    path("", include(router.urls)),
]