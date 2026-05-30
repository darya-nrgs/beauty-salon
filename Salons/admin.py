from django.contrib import admin
from django.contrib.admin import SimpleListFilter
from django.forms import ModelChoiceField
from .models import Business, BusinessHours, Province, City


class OwnerFilter(SimpleListFilter):
    """فیلتر سفارشی برای نمایش سالن‌های متعلق به مالک جاری"""
    title = 'مالک'
    parameter_name = 'owner'

    def lookups(self, request, model_admin):
        if request.user.is_superuser:
            from Users.models import User
            return [(u.id, str(u)) for u in User.objects.filter(user_type='owner')]
        return [(request.user.id, str(request.user))]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(owner_id=self.value())
        return queryset


@admin.register(Province)
class ProvinceAdmin(admin.ModelAdmin):
    list_display = ['name', 'code']
    search_fields = ['name', 'code']


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ['name', 'province', 'code']
    list_filter = ['province']
    search_fields = ['name', 'code']


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ['name', 'get_owner_name', 'province', 'city', 'phone', 'is_approved']
    list_filter = [OwnerFilter, 'province', 'city', 'is_approved']
    search_fields = ['name', 'owner__phone_number', 'phone', 'address']
    
    fieldsets = (
        ('اطلاعات مالک', {
            'fields': ('owner',)
        }),
        ('اطلاعات سالن', {
            'fields': ('name', 'logo', 'establishment_year', 'phone')
        }),
        ('آدرس', {
            'fields': ('address', 'province', 'city', 'district', 'plaque', 'postal_code')
        }),
        ('موقعیت مکانی', {
            'fields': ('latitude', 'longitude')
        }),
        ('وضعیت تأیید', {
            'fields': ('is_approved', 'approval_date', 'rejection_reason')
        }),
    )
    readonly_fields = ['created_at', 'updated_at', 'approval_date']
    
    def get_owner_name(self, obj):
        if obj.owner.first_name and obj.owner.last_name:
            return f"{obj.owner.first_name} {obj.owner.last_name}"
        return obj.owner.phone_number
    get_owner_name.short_description = 'مالک'
    get_owner_name.admin_order_field = 'owner__first_name'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(owner=request.user)
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'owner':
            from Users.models import User
            # فقط کاربران نوع owner را نمایش بده
            kwargs['queryset'] = User.objects.filter(user_type='owner')
            # استفاده از to_field_name برای نمایش نام
            kwargs['to_field_name'] = 'id'  # یا 'phone_number'
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


    
@admin.register(BusinessHours)
class BusinessHoursAdmin(admin.ModelAdmin):
    list_display = ['get_business_name', 'day', 'is_open', 'opening_time', 'closing_time']
    list_filter = ['business', 'day', 'is_open']
    
    def get_business_name(self, obj):
        return obj.business.name
    get_business_name.short_description = 'سالن'
    get_business_name.admin_order_field = 'business__name'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(business__owner=request.user)
    
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'business':
            if not request.user.is_superuser:
                kwargs['queryset'] = Business.objects.filter(owner=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
