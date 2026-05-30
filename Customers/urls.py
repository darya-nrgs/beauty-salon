from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"customers", views.CustomerViewSet, basename="customer")
router.register(r"appointments", views.AppointmentViewSet, basename="appointment")
router.register(r"ratings", views.ServiceRatingViewSet, basename="rating")


app_name = "customers"

urlpatterns = [
    path("", include(router.urls)),
]