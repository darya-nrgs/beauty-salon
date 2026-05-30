from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"staff", views.StaffViewSet, basename="staff")
router.register(r"staff-leaves", views.StaffLeaveViewSet, basename="staff-leave")
router.register(r"staff-work-logs", views.StaffWorkLogViewSet, basename="staff-work-log")
router.register(r"staff-working-days", views.StaffWorkingDayViewSet, basename="staff-working-day")

app_name = "staff"

urlpatterns = [
    path("", include(router.urls)),
    path("staff/profile/", views.StaffProfileView.as_view(), name="staff-profile"),
    path("staff/login/", views.StaffLoginView.as_view(), name="staff-login"),
]