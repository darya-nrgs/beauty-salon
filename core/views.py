# core/views.py
import csv
import logging
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.throttling import UserRateThrottle, AnonRateThrottle
from rest_framework.filters import SearchFilter
from django.core.cache import cache
from django.http import HttpResponse
from django.core.exceptions import ValidationError
logger = logging.getLogger(__name__)
from rest_framework.views import exception_handler as drf_exception_handler


def custom_exception_handler(exc, context):
    """
    سفارشی‌سازی خطاهای API
    """
    response = drf_exception_handler(exc, context)
    
    if response is not None:
        error_messages = {
            429: ('شما بیش از حد مجاز درخواست ارسال کرده‌اید. لطفاً بعداً تلاش کنید.', 429),
            403: ('شما دسترسی لازم برای این عملیات را ندارید.', 403),
            401: ('لطفاً ابتدا وارد شوید.', 401),
        }
        
        if response.status_code in error_messages:
            msg, code = error_messages[response.status_code]
            response.data = {
                'error': msg,
                'status_code': code
            }
            if response.status_code == 429 and 'detail' in response.data:
                response.data['detail'] = response.data.get('detail', '')
    
    return response


class CachePageMixin:
    """
    میکسین برای کش کردن پاسخ ViewSet با در نظر گرفتن user و query params
    """
    cache_timeout = 60 * 15  # 15 دقیقه پیش‌فرض
    
    def get_cache_key(self, request, *args, **kwargs):
        """
        ساخت کلید منحصر به فرد برای هر درخواست
        """
        user_id = request.user.id if request.user.is_authenticated else 'anonymous'
        query_params = frozenset(request.GET.items())
        return f"view_{request.path}_{user_id}_{query_params}_{kwargs}"
    
    def list(self, request, *args, **kwargs):
        cache_key = self.get_cache_key(request, *args, **kwargs)
        cached_response = cache.get(cache_key)
        
        if cached_response:
            return cached_response
        
        response = super().list(request, *args, **kwargs)
        
        # ✅ رندر کردن response قبل از کش
        response.render()
        cache.set(cache_key, response, self.cache_timeout)
        return response
    
    def retrieve(self, request, *args, **kwargs):
        cache_key = self.get_cache_key(request, *args, **kwargs)
        cached_response = cache.get(cache_key)
        
        if cached_response:
            return cached_response
        
        response = super().retrieve(request, *args, **kwargs)
        
        # ✅ رندر کردن response قبل از کش
        response.render()
        cache.set(cache_key, response, self.cache_timeout)
        return response
    
    
class ThrottleMixin:
    """میکسین برای محدودیت نرخ درخواست"""
    
    throttle_classes = [UserRateThrottle, AnonRateThrottle]


class BulkCreateMixin:
    """میکسین برای ایجاد دسته‌جمعی رکوردها"""
    
    @action(detail=False, methods=['post'], url_path='bulk-create')
    def bulk_create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExportDataMixin:
    """میکسین برای خروجی گرفتن از داده‌ها (CSV)"""
    
    @action(detail=False, methods=['get'], url_path='export-csv')
    def export_csv(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="export.csv"'
        
        writer = csv.writer(response)
        if serializer.data:
            writer.writerow(serializer.data[0].keys())
            for item in serializer.data:
                writer.writerow(item.values())
        
        return response


class SoftDeleteMixin:
    """میکسین برای پشتیبانی از حذف نرم"""
    
    @action(detail=True, methods=['post'], url_path='soft-delete')
    def soft_delete(self, request, pk=None):
        obj = self.get_object()
        obj.is_active = False
        obj.save()
        return Response({'message': 'آیتم با موفقیت غیرفعال شد'})
    
    @action(detail=True, methods=['post'], url_path='restore')
    def restore(self, request, pk=None):
        obj = self.get_object()
        obj.is_active = True
        obj.save()
        return Response({'message': 'آیتم با موفقیت فعال شد'})


class SearchFilterMixin:
    """میکسین برای اضافه کردن جستجوی پیشرفته"""
    
    filter_backends = [SearchFilter]
    search_fields = ['name', 'description']
    
    @action(detail=False, methods=['get'], url_path='search')
    def search(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class BaseBusinessFilteredViewSet(viewsets.ModelViewSet):
    """
    کلاس پایه برای ViewSet‌هایی که نیاز به فیلتر بر اساس کسب‌وکار دارند.
    همچنین از فیلدهای پویا (fields و omit) پشتیبانی می‌کند.
    """
    
    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return self.model.objects.none()
        
        user = self.request.user
        if user.is_superuser:
            return self.model.objects.all()
        
        if hasattr(user, 'staff_profile'):
            self.current_business = user.staff_profile.business
        else:
            self.current_business = user.businesses.first()
        
        if hasattr(self.model, 'business'):
            return self.model.objects.filter(business=self.current_business)
        
        return self.model.objects.all()
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['business'] = getattr(self, 'current_business', None)
        return context


class BaseBusinessMixin:
    """میکسین برای دریافت business جاری"""
    
    def get_business(self, request):
        user = request.user
        if hasattr(user, 'staff_profile'):
            return user.staff_profile.business
        return user.businesses.first()
    
    def get_business_or_none(self, request):
        return self.get_business(request)
    
    def get_business_or_error(self, request):
        business = self.get_business(request)
        if not business:
            raise ValidationError("کسب و کار یافت نشد")
        return business
