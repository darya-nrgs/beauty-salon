# core/mixins.py
from django.db import models
from .managers import ActiveManager, BaseManager

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ ویرایش")

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    """
    Mixin برای فیلد is_active و مدیریت کوئری‌ها
    """
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    
    # استفاده از مدیریت سفارشی
    objects = BaseManager()      # برای دسترسی به همه رکوردها
    active_objects = ActiveManager() # برای دسترسی به فقط رکوردهای فعال

    class Meta:
        abstract = True


class DynamicFieldsMixin:
    """
    میکسین برای اضافه کردن قابلیت فیلدهای پویا به ViewSet
    با این روش نیازی به تغییر کلاس پایه اصلی نیست
    """
    
    def get_serializer(self, *args, **kwargs):
        # اضافه کردن قابلیت fields و omit از پارامترهای کوئری
        fields_param = self.request.query_params.get('fields')
        if fields_param:
            kwargs['fields'] = fields_param.split(',')
        
        omit_param = self.request.query_params.get('omit')
        if omit_param:
            kwargs['omit'] = omit_param.split(',')
        
        return super().get_serializer(*args, **kwargs)
    

class CreatedByModel(models.Model):
    """ثبت کاربر ایجادکننده"""
    created_by = models.ForeignKey(
        'Users.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='%(class)s_created',
        verbose_name="ایجاد شده توسط"
    )
    
    class Meta:
        abstract = True
