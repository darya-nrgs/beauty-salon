# core/tests/test_permissions.py
from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model
from core.permissions import IsOwnerOrStaff, IsStaffUser, CanManageStaff
from Staff.models import Staff
from Salons.models import Business, Province, City

User = get_user_model()


class PermissionTest(TestCase):
    
    def setUp(self):
        # ایجاد استان و شهر برای تست
        self.province = Province.objects.create(name='تهران', code='01')
        self.city = City.objects.create(name='تهران', province=self.province, code='0101')
        
        # ایجاد کاربران تست
        self.owner = User.objects.create_user(
            phone_number='09123456789',
            user_type='owner',
            national_code='1234567890'
        )
        self.staff_user = User.objects.create_user(
            phone_number='09876543210',
            user_type='staff',
            national_code='0987654321'
        )
        self.other_owner = User.objects.create_user(
            phone_number='09111111111',
            user_type='owner',
            national_code='1111111111'
        )
        
        # ایجاد کسب‌وکار
        self.business = Business.objects.create(
            name='سالن تست',
            owner=self.owner,
            address='آدرس تست',
            phone='02112345678',
            province=self.province,
            city=self.city,
            postal_code='1234567890'
        )
        
        # ایجاد پرسنل
        self.staff = Staff.objects.create(
            business=self.business,
            user=self.staff_user,
            first_name='علی',
            last_name='رضایی',
            phone_number='09876543210',
            national_code='0987654321',
            is_active=True
        )
        
        # ✅ استفاده از RequestFactory ساده
        self.factory = RequestFactory()
    
    def _create_request(self, user):
        """کمکی: ایجاد request با user"""
        request = self.factory.get('/')
        request.user = user
        return request
    
    def test_owner_can_access_own_business(self):
        """مالک باید به کسب‌وکار خودش دسترسی داشته باشد"""
        request = self._create_request(self.owner)
        
        permission = IsOwnerOrStaff()
        result = permission.has_object_permission(request, None, self.business)
        
        self.assertTrue(result)
    
    def test_owner_cannot_access_other_business(self):
        """مالک نباید به کسب‌وکار دیگران دسترسی داشته باشد"""
        other_business = Business.objects.create(
            name='سالن دیگر',
            owner=self.other_owner,
            address='آدرس دیگر',
            phone='02187654321',
            province=self.province,
            city=self.city,
            postal_code='0987654321'
        )
        
        request = self._create_request(self.owner)
        
        permission = IsOwnerOrStaff()
        result = permission.has_object_permission(request, None, other_business)
        
        self.assertFalse(result)
    
    def test_other_owner_cannot_access_business(self):
        """مالک دیگر نباید به کسب‌وکار این مالک دسترسی داشته باشد"""
        request = self._create_request(self.other_owner)
        
        permission = IsOwnerOrStaff()
        result = permission.has_object_permission(request, None, self.business)
        
        self.assertFalse(result)
    
    def test_staff_can_access_own_business(self):
        """پرسنل باید به کسب‌وکار خودش دسترسی داشته باشد"""
        request = self._create_request(self.staff_user)
        
        permission = IsStaffUser()
        result = permission.has_object_permission(request, None, self.business)
        
        self.assertTrue(result)
    
    def test_staff_cannot_access_other_business(self):
        """پرسنل نباید به کسب‌وکار دیگران دسترسی داشته باشد"""
        other_business = Business.objects.create(
            name='سالن دیگر',
            owner=self.other_owner,
            address='آدرس دیگر',
            phone='02187654321',
            province=self.province,
            city=self.city,
            postal_code='0987654321'
        )
        
        request = self._create_request(self.staff_user)
        
        permission = IsStaffUser()
        result = permission.has_object_permission(request, None, other_business)
        
        self.assertFalse(result)
    
    def test_superuser_has_full_access(self):
        """ادمین باید به همه چیز دسترسی داشته باشد"""
        admin = User.objects.create_superuser(
            phone_number='09999999999',
            username='admin',
            national_code='9999999999'
        )
        
        request = self._create_request(admin)
        
        permission = IsOwnerOrStaff()
        result = permission.has_object_permission(request, None, self.business)
        
        self.assertTrue(result)
    
    def test_owner_can_manage_staff(self):
        """مالک باید بتواند پرسنل را مدیریت کند"""
        request = self._create_request(self.owner)
        
        permission = CanManageStaff()
        result = permission.has_object_permission(request, None, self.staff)
        
        self.assertTrue(result)
    
    def test_other_owner_cannot_manage_staff(self):
        """مالک دیگر نباید پرسنل این کسب‌وکار را مدیریت کند"""
        request = self._create_request(self.other_owner)
        
        permission = CanManageStaff()
        result = permission.has_object_permission(request, None, self.staff)
        
        self.assertFalse(result)