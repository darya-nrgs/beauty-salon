from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"categories", views.ServiceCategoryViewSet, basename="category")
router.register(r"services", views.ServiceViewSet, basename="service")

app_name = "services"

urlpatterns = [
    path("", include(router.urls)),
]