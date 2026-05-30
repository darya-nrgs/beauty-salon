from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"notifications", views.NotificationViewSet, basename="notification")
router.register(r"sms-templates", views.SMSTemplateViewSet, basename="sms-template")
router.register(r"sms-logs", views.SMSLogViewSet, basename="sms-log")
router.register(r"tickets", views.TicketViewSet, basename="ticket")
router.register(r"staff-notifications", views.StaffNotificationViewSet, basename="staff-notification")

app_name = "communications"

urlpatterns = [
    path("", include(router.urls)),
    path("sms/send/", views.SendSMSView.as_view(), name="send-sms"),
    path("notifications/send-to-staff/", views.CreateNotificationView.as_view(), name="send-notification-to-staff"),
]