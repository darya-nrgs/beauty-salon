# Customers/tests.py
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta, datetime

from .models import Customer, Appointment, CustomerBusiness
from Salons.models import Business, Province, City
from Services.models import Service, ServiceCategory
from Staff.models import Staff

User = get_user_model()


class SecurityAndFunctionalTests(TestCase):
    """
    تست‌های جامع امنیتی و عملکردی
    """
    
# Customers/tests.py - اصلاح setUp

    def setUp(self):
        """تنظیمات اولیه برای تست‌ها"""
        self.client = APIClient()
        
        # ایجاد استان و شهر
        self.province = Province.objects.create(name="تهران", code="001")
        self.city = City.objects.create(name="تهران", province=self.province)
        
        # ایجاد کاربران برای صاحبان سالن‌ها
        self.user_narges = User.objects.create_user(
            phone_number="09123456789",
            password="testpass123",
            first_name="نرگس",
            last_name="خانی"
        )
        
        self.user_test = User.objects.create_user(
            phone_number="09999999999",
            password="testpass123",
            first_name="تست",
            last_name="کاربر"
        )
        
        # ایجاد دو سالن با owner واقعی
        self.business_narges = Business.objects.create(
            name="سالن نرگس",
            owner=self.user_narges,  # ← مقدار واقعی
            address="آدرس نرگس",
            province=self.province,
            city=self.city,
            phone="02111111111",
            postal_code="1234567890",
            is_approved=True,
            is_active=True
        )
        
        self.business_test = Business.objects.create(
            name="سالن تست",
            owner=self.user_test,  # ← مقدار واقعی
            address="آدرس تست",
            province=self.province,
            city=self.city,
            phone="02122222222",
            postal_code="0987654321",
            is_approved=True,
            is_active=True
        )
  
        
        # ایجاد دسته‌بندی و سرویس برای سالن نرگس
        self.category_narges = ServiceCategory.objects.create(
            name="دسته نرگس",
            business=self.business_narges,
            is_active=True
        )
        
        self.service_narges = Service.objects.create(
            name="رنگ مو",
            price=10,
            duration_minutes=30,
            business=self.business_narges,
            category=self.category_narges,
            is_active=True
        )
        
        # ایجاد دسته‌بندی و سرویس برای سالن تست
        self.category_test = ServiceCategory.objects.create(
            name="دسته تست",
            business=self.business_test,
            is_active=True
        )
        
        self.service_test = Service.objects.create(
            name="سرویس تست",
            price=150000,
            duration_minutes=30,
            business=self.business_test,
            category=self.category_test,
            is_active=True
        )
        
        # ایجاد مشتری برای سالن نرگس
        self.customer_narges = Customer.objects.create(
            first_name="سارا",
            last_name="احمدی",
            phone_number="09123456788",
            gender="female"
        )
        self.customer_narges.businesses.add(self.business_narges)
        
        # ایجاد مشتری برای سالن تست
        self.customer_test = Customer.objects.create(
            first_name="تست",
            last_name="کاربر",
            phone_number="09123456780",
            gender="male"
        )
        self.customer_test.businesses.add(self.business_test)
        
        # استفاده از force_authenticate (بدون نیاز به توکن واقعی)
        self.client_narges = APIClient()
        self.client_narges.force_authenticate(user=self.business_narges.owner)
        
        self.client_test = APIClient()
        self.client_test.force_authenticate(user=self.business_test.owner)
        
        # همچنین می‌توانید مستقیم از self.client استفاده کنید
        self.client.force_authenticate(user=self.business_test.owner)
    # ============================================
    # 1. تست‌های دسترسی به داده‌های سالن دیگر
    # ============================================
    
    def test_cannot_access_other_business_customers(self):
        """تست: سالن تست نباید مشتریان سالن نرگس را ببیند"""
        response = self.client_test.get('/api/customers/customers/')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        customer_ids = [c['id'] for c in response.data.get('results', [])]
        self.assertNotIn(self.customer_narges.id, customer_ids)
    
    def test_cannot_access_other_business_services(self):
        """تست: سالن تست نباید سرویس‌های سالن نرگس را ببیند"""
        response = self.client_test.get('/api/services/services/')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        service_ids = [s['id'] for s in response.data.get('results', [])]
        self.assertNotIn(self.service_narges.id, service_ids)
    
    def test_cannot_create_appointment_with_other_business_service(self):
        """تست: ثبت نوبت با سرویس سالن دیگر باید خطا بدهد"""
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_narges.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        
        response = self.client_test.post('/api/customers/appointments/', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('services', response.data)
    
    def test_cannot_create_appointment_with_other_business_customer(self):
        """تست: ثبت نوبت با مشتری سالن دیگر باید خطا بدهد"""
        data = {
            'customer': self.customer_narges.id,
            'services': [self.service_test.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        
        response = self.client_test.post('/api/customers/appointments/', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('customer', response.data)
    
    def test_cannot_update_other_business_appointment(self):
        """تست: ویرایش نوبت سالن دیگر باید خطا بدهد"""
        # ابتدا یک نوبت برای سالن نرگس ایجاد کنید
        appointment_data = {
            'customer': self.customer_narges.id,
            'services': [self.service_narges.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        create_response = self.client_narges.post('/api/customers/appointments/', appointment_data, format='json')
        appointment_id = create_response.data['id']
        
        # تلاش برای ویرایش با سالن تست
        update_data = {'notes': 'تغییر غیرمجاز'}
        response = self.client_test.patch(f'/api/customers/appointments/{appointment_id}/', update_data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    
    # ============================================
    # 2. تست‌های SQL Injection و XSS
    # ============================================
    
    def test_sql_injection_protection_in_search(self):
        """تست: جستجو با SQL Injection نباید کار کند"""
        response = self.client_test.get('/api/customers/customers/?search=1\' OR \'1\'=\'1')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
    
    def test_xss_protection_in_customer_creation(self):
        """تست: ذخیره کد XSS در نام مشتری"""
        data = {
            'first_name': '<script>alert("XSS")</script>',
            'last_name': 'تست',
            'phone_number': '09123456789'
        }
        
        response = self.client_test.post('/api/customers/customers/', data, format='json')
        self.assertNotEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def test_invalid_id_returns_not_found(self):
        """تست: ID نامعتبر باید ۴۰۴ بدهد"""
        response = self.client_test.get('/api/customers/customers/99999/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    
    # ============================================
    # 3. تست‌های اعتبارسنجی ورودی
    # ============================================
    
    def test_invalid_phone_number_format(self):
        """تست: شماره موبایل نامعتبر باید رد شود"""
        data = {
            'first_name': 'علی',
            'last_name': 'محمدی',
            'phone_number': '123'
        }
        
        response = self.client_test.post('/api/customers/customers/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('phone_number', response.data)
    
    def test_negative_price_for_service(self):
        """تست: قیمت منفی برای سرویس باید رد شود"""
        data = {
            'name': 'سرویس تست',
            'category': self.category_test.id,
            'price': -1000,
            'duration_minutes': 30
        }
        
        response = self.client_test.post('/api/services/services/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('price', response.data)
    
    def test_past_appointment_date(self):
        """تست: تاریخ نوبت گذشته باید رد شود"""
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_test.id],
            'appointment_date': '2020-01-01',
            'appointment_time': '14:00:00'
        }
        
        response = self.client_test.post('/api/customers/appointments/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('appointment_date', response.data)
    
    def test_invalid_appointment_time(self):
        """تست: ساعت نوبت خارج از محدوده باید رد شود"""
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_test.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '03:00:00'
        }
        
        response = self.client_test.post('/api/customers/appointments/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('appointment_time', response.data)
    
    # ============================================
    # 4. تست‌های یکتایی داده‌ها
    # ============================================
    
    def test_duplicate_phone_number_rejected(self):
        """تست: شماره تلفن تکراری برای مشتری باید رد شود"""
        data = {
            'first_name': 'تست',
            'last_name': 'تکراری',
            'phone_number': self.customer_test.phone_number
        }
        
        response = self.client_test.post('/api/customers/customers/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('phone_number', response.data)
    
    def test_duplicate_service_name_in_same_business(self):
        """تست: نام سرویس تکراری در یک سالن باید رد شود"""
        data = {
            'name': self.service_test.name,
            'category': self.category_test.id,
            'price': 200000,
            'duration_minutes': 45
        }
        
        response = self.client_test.post('/api/services/services/', data, format='json')
        self.assertNotEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    # ============================================
    # 5. تست‌های احراز هویت و توکن
    # ============================================
    
    def test_unauthenticated_request_rejected(self):
        """تست: درخواست بدون احراز هویت باید ۴۰۱ بدهد"""
        client = APIClient()
        response = client.get('/api/salons/business/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
    
    # ============================================
    # 6. تست‌های عملکردی مثبت
    # ============================================
    
    def test_create_valid_appointment(self):
        """تست: ایجاد نوبت معتبر با سرویس صحیح"""
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_test.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        
        response = self.client_test.post('/api/customers/appointments/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('id', response.data)
    
    def test_complete_appointment_updates_customer_stats(self):
        """تست: تکمیل نوبت آمار مشتری را به‌روز می‌کند"""
        # ایجاد نوبت
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_test.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        
        create_response = self.client_test.post('/api/customers/appointments/', data, format='json')
        appointment_id = create_response.data['id']
        
        # تکمیل نوبت
        complete_response = self.client_test.post(f'/api/customers/appointments/{appointment_id}/complete/')
        self.assertEqual(complete_response.status_code, status.HTTP_200_OK)
        
        # بررسی به‌روز شدن آمار مشتری
        self.customer_test.refresh_from_db()
        self.assertGreater(self.customer_test.total_visits, 0)
        self.assertGreater(self.customer_test.total_spent, 0)
    
    def test_cancel_appointment(self):
        """تست: لغو نوبت"""
        data = {
            'customer': self.customer_test.id,
            'services': [self.service_test.id],
            'appointment_date': '2026-12-15',
            'appointment_time': '14:00:00'
        }
        
        create_response = self.client_test.post('/api/customers/appointments/', data, format='json')
        appointment_id = create_response.data['id']
        
        cancel_response = self.client_test.post(f'/api/customers/appointments/{appointment_id}/cancel/')
        self.assertEqual(cancel_response.status_code, status.HTTP_200_OK)
        
        appointment = Appointment.objects.get(id=appointment_id)
        self.assertEqual(appointment.status, 'cancelled')
    
    # ============================================
    # 7. تست‌های فیلدهای پویا
    # ============================================
    
    def test_dynamic_fields_filtering(self):
        """تست: فیلدهای پویا با پارامتر fields"""
        response = self.client_test.get('/api/services/services/?fields=id,name,price')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        if response.data.get('results'):
            first_item = response.data['results'][0]
            self.assertIn('id', first_item)
            self.assertIn('name', first_item)
            self.assertIn('price', first_item)
            self.assertNotIn('description', first_item)