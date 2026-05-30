# Salons/views.py
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import Business, BusinessHours, City, Province
from .serializers import BusinessSerializer, CitySerializer, BusinessHoursSerializer, ProvinceSerializer, BusinessHoursBulkSerializer
from core.permissions import OwnerOrActiveStaffPermission, IsBusinessOwner
from core.views import BaseBusinessFilteredViewSet, BulkCreateMixin, CachePageMixin
from core.mixins import DynamicFieldsMixin
from core.views import BaseBusinessMixin  

# ========== BusinessViewSet ==========
class BusinessViewSet(BaseBusinessFilteredViewSet, BaseBusinessMixin):
    """
    مدیریت کسب و کار (فقط سالندار)
    """
    model = Business
    permission_classes = [IsAuthenticated]
    serializer_class = BusinessSerializer
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Business.objects.none()
        
        user = self.request.user
        
        if user.is_superuser:
            return Business.objects.filter(is_active=True)
        
        # پرسنل: دسترسی ندارد
        if hasattr(user, 'staff_profile'):
            return Business.objects.none()
        
        # فقط سالندار
        return Business.objects.filter(
            owner=user, is_active=True
        ).select_related('owner', 'province', 'city').prefetch_related('business_hours')
    
    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.rejection_reason:
            instance.rejection_reason = None
            instance.is_approved = False
        serializer.save()
    
    @action(detail=True, methods=['get'])
    def hours(self, request, pk=None):
        """ساعات کاری"""
        business = self.get_object()
        serializer = BusinessHoursSerializer(business.business_hours.all(), many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def set_hours(self, request, pk=None):
        """تنظیم ساعات کاری (جایگزینی کامل)"""
        business = self.get_object()
        serializer = BusinessHoursBulkSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        with transaction.atomic():
            business.business_hours.all().delete()
            BusinessHours.objects.bulk_create([
                BusinessHours(business=business, **hour_data)
                for hour_data in serializer.validated_data['hours']
            ])
        
        return Response({'message': 'ساعات کاری ذخیره شد'})
    
    @action(detail=True, methods=['get'])
    def rejection_info(self, request, pk=None):
        """دریافت دلیل رد شدن"""
        business = self.get_object()
        if business.is_approved:
            return Response({'message': 'کسب‌وکار تأیید شده است'})
        return Response({
            'rejection_reason': business.rejection_reason,
            'can_edit': True
        })


# ========== ProvinceListView ==========
class ProvinceListView(CachePageMixin, DynamicFieldsMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Province.objects.all().prefetch_related('cities')
    serializer_class = ProvinceSerializer
    permission_classes = [AllowAny]
    pagination_class = None


# ========== CityListView ==========
class CityListView(CachePageMixin, DynamicFieldsMixin, viewsets.ReadOnlyModelViewSet):
    """
    لیست شهرها (اختیاری با فیلتر استان)
    """
    serializer_class = CitySerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        queryset = City.objects.all().select_related('province')
        if province_id := self.request.query_params.get('province'):
            queryset = queryset.filter(province_id=province_id)
        return queryset


# ========== BusinessReportViewSet ==========
class BusinessReportViewSet(BaseBusinessFilteredViewSet, BaseBusinessMixin):
    """
    گزارش‌گیری از کسب‌وکارها بر اساس شهر و استان
    """
    permission_classes = [IsAuthenticated]
    model = Business
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = {
        'city_id': ['exact'],
        'province_id': ['exact'],
        'is_approved': ['exact'],
        'is_active': ['exact'],
    }
    search_fields = ['name', 'address']
    ordering_fields = ['id', 'name', 'created_at']
    
    def _get_base_queryset(self, user):
        """کمکی: دریافت queryset پایه بر اساس نقش کاربر"""
        if user.is_superuser:
            return Business.objects.all()
        if hasattr(user, 'staff_profile'):
            return Business.objects.none()
        return Business.objects.filter(owner=user)
    
    def get_queryset(self):
        return self._get_base_queryset(self.request.user).select_related('city', 'province')
    
    def _check_staff_access(self, user):
        """کمکی: بررسی دسترسی پرسنل"""
        if hasattr(user, 'staff_profile'):
            return Response(
                {'error': 'شما دسترسی به این گزارش ندارید'},
                status=status.HTTP_403_FORBIDDEN
            )
        return None
    
    def _get_stats(self, request, group_by):
        """کمکی: دریافت آمار گروه‌بندی شده"""
        user = request.user
        
        if error := self._check_staff_access(user):
            return error
        
        base_filter = {} if user.is_superuser else {'owner': user}
        stats = Business.objects.filter(**base_filter).values(*group_by).annotate(
            count=Count('id')
        ).order_by('-count')
        
        return Response(stats)
    
    @action(detail=False, methods=['get'])
    def stats_by_city(self, request):
        """گزارش: تعداد کسب‌وکارها در هر شهر"""
        return self._get_stats(request, ['city__name', 'province__name'])
    
    @action(detail=False, methods=['get'])
    def stats_by_province(self, request):
        """گزارش: تعداد کسب‌وکارها در هر استان"""
        return self._get_stats(request, ['province__name'])


# ========== BusinessHoursViewSet ==========
class BusinessHoursViewSet(BulkCreateMixin, BaseBusinessFilteredViewSet, BaseBusinessMixin):
    """
    مدیریت ساعات کاری
    """
    serializer_class = BusinessHoursSerializer
    model = BusinessHours
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return BusinessHours.objects.none()
        
        user = self.request.user
        
        if user.is_superuser:
            return BusinessHours.objects.filter(is_active=True).select_related('business')
        
        if hasattr(user, 'staff_profile'):
            return BusinessHours.objects.filter(
                business=user.staff_profile.business, is_active=True
            ).select_related('business')
        
        return BusinessHours.objects.filter(
            business__owner=user, is_active=True
        ).select_related('business')
    
    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAuthenticated(), IsBusinessOwner()]
        return [IsAuthenticated(), OwnerOrActiveStaffPermission()]
    
    def perform_create(self, serializer):
        user = self.request.user
        
        # دریافت business (از میکسین یا مستقیم)
        if hasattr(user, 'staff_profile') and user.staff_profile.business:
            business = user.staff_profile.business
        else:
            business = user.businesses.filter(is_active=True).first()
        
        if not business:
            raise ValidationError("شما هیچ کسب و کار فعالی ندارید. ابتدا کسب و کار خود را ثبت کنید.")
        
        serializer.save(business=business)