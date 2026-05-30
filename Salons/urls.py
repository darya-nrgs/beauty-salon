from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"business", views.BusinessViewSet, basename="business")
router.register(r"business-hours", views.BusinessHoursViewSet, basename="business-hours")
router.register(r'provinces', views.ProvinceListView, basename='province')
router.register(r'cities', views.CityListView, basename='city')
router.register(r'reports', views.BusinessReportViewSet, basename='report')

app_name = "salons"

urlpatterns = [
    path("", include(router.urls)),
]