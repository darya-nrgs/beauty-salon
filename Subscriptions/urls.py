from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"subscriptions", views.SubscriptionViewSet, basename="subscription")
router.register(r"business-reports", views.BusinessReportViewSet, basename="business-report")
router.register(r"service-reports", views.ServiceReportViewSet, basename="service-report")

app_name = "subscriptions"

urlpatterns = [
    path("", include(router.urls)),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("reports/", views.ReportView.as_view(), name="report"),
    path("staff-dashboard/", views.StaffDashboardView.as_view(), name="staff-dashboard"),
]