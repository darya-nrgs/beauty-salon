# Services/views.py
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from django.db.models import Prefetch
from django.core.exceptions import ValidationError
from .models import ServiceCategory, Service
from .serializers import ServiceCategorySerializer, ServiceSerializer
from core.views import BulkCreateMixin, SearchFilterMixin, BaseBusinessFilteredViewSet
from core.permissions import OwnerOrActiveStaffPermission
from core.views import BaseBusinessMixin 

# ========== کلاس پایه مشترک برای خدمات ==========
class BaseServiceViewSetMixin(BaseBusinessMixin):
    """میکسین مشترک برای ViewSetهای خدمات"""
    
    def get_business_from_user(self, user):
        """دریافت business از کاربر جاری"""
        if hasattr(user, 'staff_profile'):
            return user.staff_profile.business
        return user.businesses.filter(is_active=True).first()
    
    def get_business_or_error(self, user):
        """دریافت business یا raise خطا"""
        business = self.get_business_from_user(user)
        if not business:
            raise ValidationError("شما هیچ کسب و کاری ندارید")
        return business


# ========== ServiceCategoryViewSet ==========
class ServiceCategoryViewSet(BaseBusinessFilteredViewSet, BaseServiceViewSetMixin):
    """
    مدیریت دسته‌بندی خدمات
    """
    model = ServiceCategory
    serializer_class = ServiceCategorySerializer
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ServiceCategory.objects.none()
        
        user = self.request.user
        
        if user.is_superuser:
            qs = ServiceCategory.objects.all()
        elif hasattr(user, 'staff_profile'):
            qs = ServiceCategory.objects.filter(business=user.staff_profile.business)
        else:
            qs = ServiceCategory.objects.filter(business__owner=user)
        
        return qs.prefetch_related(
            Prefetch('services', queryset=Service.objects.filter(is_active=True))
        )
    
    def perform_create(self, serializer):
        business = self.get_business_or_error(self.request.user)
        serializer.save(business=business)
    
    def perform_update(self, serializer):
        if serializer.instance.business.owner != self.request.user:
            raise PermissionDenied("شما اجازه ویرایش این دسته‌بندی را ندارید")
        serializer.save()


# ========== ServiceViewSet ==========
class ServiceViewSet(SearchFilterMixin, BulkCreateMixin, BaseBusinessFilteredViewSet, BaseServiceViewSetMixin):
    """
    مدیریت خدمات (سالندار و پرسنل مجاز)
    """
    model = Service
    serializer_class = ServiceSerializer
    permission_classes = [IsAuthenticated, OwnerOrActiveStaffPermission]
    filterset_fields = ['category', 'is_active', 'price']
    search_fields = ['name', 'description']
    ordering_fields = ['price', 'duration_minutes', 'name']
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['business'] = self.get_business_from_user(self.request.user)
        return context
    
    def get_queryset(self):
        """بهینه‌سازی با select_related برای جلوگیری از N+1"""
        qs = super().get_queryset()
        return qs.select_related('category', 'business')