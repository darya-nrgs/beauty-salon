# core/tests/test_validations.py
from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import datetime, timedelta, date, time
from rest_framework.test import APIRequestFactory, force_authenticate
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.messages.middleware import MessageMiddleware

from Salons.models import Business, Province, City, BusinessHours
from Staff.models import Staff, StaffWorkingDay, StaffLeave
from Services.models import Service, ServiceCategory
from Customers.models import Customer, Appointment
from Users.models import User
from django.db import transaction, IntegrityError

User = get_user_model()


class ValidationTests(TestCase):
    
    def setUp(self):
        # ایجاد استان و شهر
        self.province = Province.objects.create(name='تهران', code='01')
        self.city = City.objects.create(name='تهران', province=self.province, code='0101')
        
        # ایجاد مالک و کسب‌وکار
        self.owner = User.objects.create_user(
            phone_number='09123456789',
            user_type='owner',
            national_code='1234567890',
            first_name='علی',
            last_name='محمدی'
        )
        
        self.business = Business.objects.create(
            name='سالن تست',
            owner=self.owner,
            address='آدرس تست',
            phone='02112345678',
            province=self.province,
            city=self.city,
            postal_code='1234567890'
        )
        
        # ایجاد ساعات کاری سالن
        for day in range(7):
            BusinessHours.objects.create(
                business=self.business,
                day=day,
                is_open=(day != 6),
                opening_time=time(9, 0),
                closing_time=time(18, 0)
            )
        
        # ایجاد دسته‌بندی و سرویس
        self.category = ServiceCategory.objects.create(
            name='مراقبت پوست',
            business=self.business
        )
        
        self.service = Service.objects.create(
            name='پاکسازی پوست',
            business=self.business,
            category=self.category,
            price=500000,
            duration_minutes=60,
            is_active=True
        )
        
        # ایجاد مشتری
        self.customer = Customer.objects.create(
            first_name='سارا',
            last_name='خانی',
            phone_number='09123456788',
            birth_date=date(1990, 1, 1)
        )
        self.customer.businesses.add(self.business)
        
        # ایجاد پرسنل
        self.staff_user = User.objects.create_user(
            phone_number='09123456777',
            user_type='staff',
            national_code='9876543210',
            first_name='مریم',
            last_name='کریمی'
        )
        
        self.staff = Staff.objects.create(
            business=self.business,
            user=self.staff_user,
            first_name='مریم',
            last_name='کریمی',
            phone_number='09123456777',
            national_code='9876543210',
            is_active=True
        )
        
        # اضافه کردن سرویس به پرسنل
        self.staff.services.add(self.service)
        
        # ایجاد شیفت کاری برای پرسنل (شنبه تا چهارشنبه)
        self.working_day = StaffWorkingDay.objects.create(
            staff=self.staff,
            day=0,  # شنبه
            start_time=time(9, 0),
            end_time=time(13, 0)
        )
        
        self.factory = RequestFactory()
    
    def _create_appointment(self, customer, staff, appointment_date, appointment_time, services=None):
        """کمکی: ایجاد نوبت"""
        if services is None:
            services = [self.service]
        
        appointment = Appointment.objects.create(
            customer=customer,
            business=self.business,
            staff=staff,  # ✅ حتماً staff را اینجا مقداردهی کن
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            status='pending'
        )
        appointment.services.set(services)
        return appointment
    
    def _setup_admin_request(self, request, user):
        """کمکی: تنظیم request برای تست ادمین"""
        request.user = user
        
        # تنظیم session middleware
        session_middleware = SessionMiddleware(lambda req: None)
        session_middleware.process_request(request)
        request.session.save()
        
        # تنظیم message middleware
        messages_middleware = MessageMiddleware(lambda req: None)
        messages_middleware.process_request(request)
        
        # تنظیم storage
        request._messages = FallbackStorage(request)
        
        return request

    # ============================================
    # ✅ ID 35: عدم رزرو در روز تعطیل
    # ============================================
    def test_id35_no_booking_on_holiday(self):
        """ID 35: عدم رزرو در روز تعطیل (جمعه)"""
        from Customers.serializers import AppointmentSerializer
        from Staff.models import StaffWorkingDay
        
        # جمعه (day=6) تعطیل است
        holiday_date = date(2026, 6, 12)  # جمعه
        
        # ✅ اطمینان از اینکه پرسنل در جمعه کار نمی‌کند
        StaffWorkingDay.objects.filter(staff=self.staff, day=6).delete()
        
        data = {
            'customer': self.customer.id,
            'staff_id': self.staff.id,
            'services': [self.service.id],
            'appointment_date': holiday_date,
            'appointment_time': time(10, 0)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        # خطا می‌تواند در appointment_date (تعطیلی سالن) یا staff (تعطیلی پرسنل) باشد
        has_error = 'appointment_date' in serializer.errors or 'staff' in serializer.errors
        self.assertTrue(has_error)


    # ============================================
    # ✅ ID 36-39: ولیدیشن‌های پرداخت
    # ============================================
    def test_id36_payment_amount_greater_than_zero(self):
        """ID 36: مبلغ پرداختی باید بزرگتر از صفر باشد"""
        from Customers.serializers import PaymentSerializer
        from Customers.models import Payment
        
        # ایجاد نوبت
        appointment = self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0)
        )
        
        # ✅ حذف پرداخت‌های قبلی
        Payment.objects.all().delete()
        
        # تلاش با مبلغ صفر
        data = {
            'appointment': appointment.id,
            'amount': 0,
            'method': 'cash'
        }
        
        serializer = PaymentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('amount', serializer.errors)
        
        # تلاش با مبلغ منفی
        data['amount'] = -1000
        serializer = PaymentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('amount', serializer.errors)
        
        # ✅ مبلغ مثبت
        data['amount'] = 50000
        serializer = PaymentSerializer(data=data)
        # بررسی کنید که خطای amount وجود نداشته باشد (ولی ممکن است خطای تکراری داشته باشد)
        if serializer.is_valid():
            pass
        elif 'amount' in serializer.errors:
            self.fail(f"Amount validation failed: {serializer.errors['amount']}")
    
    
    def test_id37_payment_amount_not_exceed_invoice(self):
        """ID 37: مبلغ پرداختی نباید بیشتر از مبلغ فاکتور باشد"""
        from Customers.serializers import PaymentSerializer
        
        # ایجاد نوبت با سرویس 500,000 تومانی
        expensive_service = Service.objects.create(
            name='سرویس گران',
            business=self.business,
            category=self.category,
            price=500000,
            duration_minutes=60
        )
        
        appointment = self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0),
            services=[expensive_service]
        )
        
        # تلاش با مبلغ بیشتر از فاکتور
        data = {
            'appointment': appointment.id,
            'amount': 600000,  # بیشتر از 500000
            'method': 'cash'
        }
        
        serializer = PaymentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('amount', serializer.errors)
        self.assertIn('بیشتر', str(serializer.errors))

    def test_id38_payment_method_valid(self):
        """ID 38: روش پرداخت معتبر باشد"""
        from Customers.serializers import PaymentSerializer
        
        appointment = self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0)
        )
        
        # روش‌های معتبر
        valid_methods = ['cash', 'card', 'online', 'deposit']
        for method in valid_methods:
            data = {
                'appointment': appointment.id,
                'amount': 50000,
                'method': method
            }
            # حذف پرداخت‌های قبلی
            from Customers.models import Payment
            Payment.objects.all().delete()
            
            serializer = PaymentSerializer(data=data)
            # فقط روش را بررسی می‌کنیم، خطای دیگر ممکن است وجود داشته باشد
            if serializer.is_valid():
                pass
            elif 'method' in serializer.errors:
                self.fail(f"Method {method} should be valid but got error: {serializer.errors['method']}")
        
        # روش نامعتبر
        data = {
            'appointment': appointment.id,
            'amount': 50000,
            'method': 'invalid_method'
        }
        
        serializer = PaymentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('method', serializer.errors)

    def test_id39_no_duplicate_payment(self):
        """ID 39: عدم ثبت پرداخت تکراری برای یک نوبت"""
        from Customers.serializers import PaymentSerializer
        from Customers.models import Payment
        
        appointment = self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0)
        )
        
        # ✅ حذف پرداخت‌های قبلی
        Payment.objects.all().delete()
        
        # ثبت پرداخت اول
        Payment.objects.create(
            appointment=appointment,
            amount=50000,
            method='cash'
        )
        
        # تلاش برای ثبت پرداخت دوم
        data = {
            'appointment': appointment.id,
            'amount': 30000,
            'method': 'card'
        }
        
        serializer = PaymentSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        # ✅ بررسی خطای یکتایی (unique constraint)
        self.assertIn('appointment', serializer.errors)
    # ============================================
    # ✅ ID 40-42: ولیدیشن‌های تخفیف
    # ============================================
    def test_id40_discount_percentage_between_1_and_100(self):
        """ID 40: درصد تخفیف باید بین 1 تا 100 باشد"""
        # ✅ اصلاح import از Subscriptions
        from Subscriptions.serializers import DiscountSerializer
        
        # درصد معتبر
        valid_data = {
            'code': 'TEST10',
            'name': 'تخفیف 10 درصد',
            'discount_type': 'percentage',
            'value': 10,
            'max_usage': 10,
            'start_date': timezone.now(),
            'end_date': timezone.now() + timezone.timedelta(days=30),
            'business': self.business.id
        }
        
        serializer = DiscountSerializer(data=valid_data, context={'business': self.business})
        if not serializer.is_valid() and 'value' in serializer.errors:
            self.fail(f"Valid percentage 10 should be accepted: {serializer.errors}")
        
        # درصد کمتر از 1
        invalid_data = valid_data.copy()
        invalid_data['value'] = 0
        serializer = DiscountSerializer(data=invalid_data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('value', serializer.errors)
        
        # درصد بیشتر از 100
        invalid_data['value'] = 101
        serializer = DiscountSerializer(data=invalid_data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('value', serializer.errors)

    def test_id41_discount_expiry_date_valid(self):
        """ID 41: تاریخ انقضای تخفیف معتبر باشد"""
        # ✅ اصلاح import از Subscriptions
        from Subscriptions.serializers import DiscountSerializer
        
        base_data = {
            'code': 'TESTDATE',
            'name': 'تخفیف تست',
            'discount_type': 'percentage',
            'value': 10,
            'max_usage': 10,
            'business': self.business.id
        }
        
        # تاریخ انقضا بعد از تاریخ شروع (معتبر)
        valid_data = base_data.copy()
        valid_data['start_date'] = timezone.now()
        valid_data['end_date'] = timezone.now() + timezone.timedelta(days=30)
        
        serializer = DiscountSerializer(data=valid_data, context={'business': self.business})
        if not serializer.is_valid():
            if 'end_date' in serializer.errors or 'start_date' in serializer.errors:
                self.fail(f"Valid dates should be accepted: {serializer.errors}")
        
        # تاریخ انقضا قبل از تاریخ شروع (نامعتبر)
        invalid_data = base_data.copy()
        invalid_data['start_date'] = timezone.now()
        invalid_data['end_date'] = timezone.now() - timezone.timedelta(days=1)
        
        serializer = DiscountSerializer(data=invalid_data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('end_date', serializer.errors)
        
        # تاریخ انقضا در گذشته (نامعتبر)
        past_data = base_data.copy()
        past_data['start_date'] = timezone.now() - timezone.timedelta(days=10)
        past_data['end_date'] = timezone.now() - timezone.timedelta(days=1)
        
        serializer = DiscountSerializer(data=past_data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('end_date', serializer.errors)

    def test_id42_discount_not_exceed_max_usage(self):
        """ID 42: تخفیف نباید بیش از سقف مجاز استفاده شود"""
        # ✅ اصلاح import از Subscriptions
        from Subscriptions.models import Discount
        
        # ایجاد تخفیف با حداکثر 2 بار استفاده
        discount = Discount.objects.create(
            code='TESTMAX',
            name='تخفیف محدود',
            discount_type='percentage',
            value=10,
            max_usage=2,
            used_count=2,  # قبلاً 2 بار استفاده شده
            start_date=timezone.now(),
            end_date=timezone.now() + timezone.timedelta(days=30),
            business=self.business,
            is_active=True
        )
        
        # بررسی اینکه تخفیف دیگر معتبر نیست
        self.assertFalse(discount.is_valid)
        
        # با استفاده کمتر از سقف (معتبر)
        discount.used_count = 1
        discount.save()
        self.assertTrue(discount.is_valid)

    def test_id48_cannot_delete_used_service(self):
        """ID 48: حذف سرویس استفاده شده در نوبت ممنوع"""
        from Services.admin import ServiceAdmin
        from django.contrib.admin.sites import AdminSite
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.contrib.sessions.middleware import SessionMiddleware
        from django.contrib.messages.middleware import MessageMiddleware
        
        # ایجاد نوبت با این سرویس
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0),
            services=[self.service]
        )
        
        # تنظیم request برای تست ادمین
        request = self.factory.get('/admin/Services/service/')
        request.user = self.owner
        
        # تنظیم middleware
        session_middleware = SessionMiddleware(lambda req: None)
        session_middleware.process_request(request)
        request.session.save()
        
        messages_middleware = MessageMiddleware(lambda req: None)
        messages_middleware.process_request(request)
        request._messages = FallbackStorage(request)
        
        admin = ServiceAdmin(Service, AdminSite())
        
        # تلاش برای حذف
        admin.delete_model(request, self.service)
        
        # بررسی اینکه سرویس حذف نشده باشد
        self.assertTrue(Service.objects.filter(id=self.service.id).exists())
        

    def test_id49_unique_constraint_prevents_duplicate(self):
        """ID 49: عدم ثبت رکورد تکراری با شناسه یکتا"""
        from Staff.models import StaffWorkingDay
        from django.db import transaction, IntegrityError
        
        # شمارش رکوردهای قبل
        initial_count = StaffWorkingDay.objects.filter(staff=self.staff).count()
        
        # ثبت یک رکورد
        StaffWorkingDay.objects.create(
            staff=self.staff,
            day=5,
            start_time=time(9, 0),
            end_time=time(13, 0)
        )
        
        # تلاش برای ثبت رکورد تکراری (همان staff و همان day)
        duplicate_created = False
        try:
            with transaction.atomic():
                StaffWorkingDay.objects.create(
                    staff=self.staff,
                    day=5,
                    start_time=time(14, 0),
                    end_time=time(18, 0)
                )
                duplicate_created = True
        except IntegrityError:
            # ✅ خطای یکتایی گرفته شده (مطلوب)
            pass
        
        # نباید رکورد تکراری ایجاد شده باشد
        self.assertFalse(duplicate_created)
        
        # تعداد رکوردها باید فقط 1 افزایش پیدا کرده باشد (نه 2)
        final_count = StaffWorkingDay.objects.filter(staff=self.staff).count()
        self.assertEqual(final_count, initial_count + 1)
    # ============================================
    # ✅ ID 9: حداقل یک تخصص برای پرسنل
    # ============================================
    def test_id9_staff_must_have_at_least_one_service(self):
        """ID 9: پرسنل باید حداقل یک تخصص داشته باشد"""
        from Staff.serializers import StaffSerializer

        data = {
            'first_name': 'تست',
            'last_name': 'تستی',
            'phone_number': '09123456766',
            'national_code': '1111111111',
            'services': []  # بدون تخصص
        }

        serializer = StaffSerializer(data=data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('services', serializer.errors)

    def test_id9_staff_with_service_is_valid(self):
        """ID 9: پرسنل با تخصص معتبر است"""
        from Staff.serializers import StaffSerializer

        data = {
            'first_name': 'تست',
            'last_name': 'تستی',
            'phone_number': '09123456766',
            'national_code': '1111111111',
            'services': [self.service.id]
        }

        serializer = StaffSerializer(data=data, context={'business': self.business})
        self.assertTrue(serializer.is_valid())

# ============================================
# ✅ ID 13: عدم همپوشانی شیفت (اصلاح شده)
# ============================================
    def test_id13_shift_overlap_not_allowed(self):
        """ID 13: تداخل شیفت مجاز نیست"""
        from Staff.serializers import StaffWorkingDaySerializer
        
        # حذف شیفت قبلی که در setUp ایجاد شده
        self.working_day.delete()
        
        # ایجاد شیفت اول
        StaffWorkingDay.objects.create(
            staff=self.staff,
            day=0,
            start_time=time(9, 0),
            end_time=time(13, 0)
        )
        
        # تلاش برای ایجاد شیفت دوم با تداخل
        data = {
            'staff': self.staff.id,
            'day': 0,
            'start_time': time(11, 0),
            'end_time': time(15, 0)
        }
        
        serializer = StaffWorkingDaySerializer(data=data)
        self.assertFalse(serializer.is_valid())
        # بررسی وجود خطا (می‌تواند در start_time یا non_field_errors باشد)
        has_error = (
            'start_time' in serializer.errors or 
            'non_field_errors' in serializer.errors
        )
        self.assertTrue(has_error)

    # ============================================
    # ✅ ID 15: عدم تداخل مرخصی (اصلاح شده)
    # ============================================
    def test_id15_leave_overlap_not_allowed(self):
        """ID 15: تداخل مرخصی مجاز نیست"""
        from Staff.serializers import StaffLeaveSerializer
        from django.utils import timezone
        
        now = timezone.now()
        
        # ایجاد مرخصی اول
        StaffLeave.objects.create(
            staff=self.staff,
            leave_type='daily',
            start_date=now + timedelta(days=10),
            end_date=now + timedelta(days=15),
            status='approved'
        )
        
        # تلاش برای ایجاد مرخصی دوم با تداخل
        data = {
            'staff': self.staff.id,
            'leave_type': 'daily',
            'start_date': now + timedelta(days=12),
            'end_date': now + timedelta(days=18)
        }
        
        serializer = StaffLeaveSerializer(data=data)
        self.assertFalse(serializer.is_valid())
    # ============================================
    # ✅ ID 21: انتخاب مشتری اجباری
    # ============================================
    def test_id21_customer_required(self):
        """ID 21: انتخاب مشتری اجباری است"""
        from Customers.serializers import AppointmentSerializer
        
        data = {
            'staff': self.staff.id,
            'services': [self.service.id],
            'appointment_date': date(2026, 6, 10),
            'appointment_time': time(10, 0)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('customer', serializer.errors)
    
    # ============================================
    # ✅ ID 22: انتخاب کارمند اجباری
    # ============================================
    def test_id22_staff_required(self):
        """ID 22: انتخاب کارمند اجباری است"""
        from Customers.serializers import AppointmentSerializer
        
        data = {
            'customer': self.customer.id,
            'services': [self.service.id],
            'appointment_date': date(2026, 6, 10),
            'appointment_time': time(10, 0)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
        self.assertIn('staff_id', serializer.errors)
    
    # ============================================
    # ✅ ID 32: نوبت تکراری مشتری ممنوع
    # ============================================
    def test_id32_cannot_book_duplicate_appointment(self):
        """ID 32: مشتری نمی‌تواند نوبت تکراری در یک زمان داشته باشد"""
        from Customers.serializers import AppointmentSerializer
        
        # ایجاد نوبت اول
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0)
        )
        
        # تلاش برای نوبت دوم همزمان
        data = {
            'customer': self.customer.id,
            'staff': self.staff.id,
            'services': [self.service.id],
            'appointment_date': date(2026, 6, 10),
            'appointment_time': time(10, 0)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        self.assertFalse(serializer.is_valid())
    
    # ============================================
    # ✅ ID 47: حذف کارمند دارای نوبت ممنوع
    # ============================================
    def test_id47_cannot_delete_staff_with_future_appointments(self):
        """ID 47: حذف کارمند دارای نوبت آینده ممنوع"""
        from Staff.admin import StaffAdmin
        from django.contrib.admin.sites import AdminSite
        
        # ایجاد نوبت آینده
        future_date = timezone.now().date() + timedelta(days=5)
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=future_date,
            appointment_time=time(10, 0)
        )
        
        # ایجاد request با middleware
        request = self.factory.get('/admin/Staff/staff/')
        request = self._setup_admin_request(request, self.owner)
        
        admin = StaffAdmin(Staff, AdminSite())
        
        # تلاش برای حذف
        admin.delete_model(request, self.staff)
        
        # بررسی اینکه کارمند حذف نشده باشد
        self.assertTrue(Staff.objects.filter(id=self.staff.id).exists())
    
    def test_id47_can_delete_staff_without_future_appointments(self):
        """ID 47: حذف کارمند بدون نوبت آینده مجاز است"""
        from Staff.admin import StaffAdmin
        from django.contrib.admin.sites import AdminSite
        
        # ایجاد request با middleware
        request = self.factory.get('/admin/Staff/staff/')
        request = self._setup_admin_request(request, self.owner)
        
        admin = StaffAdmin(Staff, AdminSite())
        
        # کارمند نوبت آینده ندارد
        admin.delete_model(request, self.staff)
        
        self.assertFalse(Staff.objects.filter(id=self.staff.id).exists())
    
    # ============================================
    # ✅ ID 48: حذف سرویس استفاده‌شده ممنوع
    # ============================================
    def test_id48_cannot_delete_used_service(self):
        """ID 48: حذف سرویس استفاده شده در نوبت ممنوع"""
        from Services.admin import ServiceAdmin
        from django.contrib.admin.sites import AdminSite
        
        # ایجاد نوبت با این سرویس
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0),
            services=[self.service]
        )
        
        # ایجاد request با middleware
        request = self.factory.get('/admin/Services/service/')
        request = self._setup_admin_request(request, self.owner)
        
        admin = ServiceAdmin(Service, AdminSite())
        
        # تلاش برای حذف
        admin.delete_model(request, self.service)
        
        # بررسی اینکه سرویس حذف نشده باشد
        self.assertTrue(Service.objects.filter(id=self.service.id).exists())


# core/tests/test_validations.py - اضافه کردن تست‌های جدید

# ============================================
# ✅ ID 17: نام سرویس تکراری نباشد
# ============================================
    def test_id17_service_name_unique_across_businesses(self):
        """ID 17: نام سرویس در سالن‌های مختلف می‌تواند تکراری باشد"""
        from Services.serializers import ServiceSerializer
        
        # ایجاد سالن دیگر
        other_business = Business.objects.create(
            name='سالن دیگر',
            owner=self.owner,
            address='آدرس دیگر',
            phone='02187654321',
            province=self.province,
            city=self.city,
            postal_code='0987654321'
        )
        
        # ✅ حذف سرویس‌های قبلی سالن دیگر
        Service.objects.filter(business=other_business).delete()
        ServiceCategory.objects.filter(business=other_business).delete()
        
        # ایجاد دسته‌بندی برای سالن دیگر
        other_category = ServiceCategory.objects.create(
            name='مراقبت پوست دیگر',
            business=other_business
        )
        
        # ✅ استفاده از نام یکتا برای اطمینان
        import time
        unique_name = f'کاشت ناخن تست {int(time.time())}'
        
        # ایجاد سرویس در سالن اول
        Service.objects.create(
            name=unique_name,
            business=self.business,
            category=self.category,
            price=500000,
            duration_minutes=60
        )
        
        # ایجاد سرویس با همین نام در سالن دیگر (باید مجاز باشد)
        data = {
            'name': unique_name,
            'category': other_category.id,
            'price': 500000,
            'duration_minutes': 60
        }
        
        serializer = ServiceSerializer(data=data, context={'business': other_business})
        self.assertTrue(serializer.is_valid(), f"Errors: {serializer.errors}")
        
    def test_id30_break_time_required(self):
        """ID 30: فاصله استراحت بین نوبت‌ها باید رعایت شود"""
        from Customers.serializers import AppointmentSerializer
        from datetime import date
        # ✅ بررسی وجود شیفت کاری برای این روز
        print(f"Day of week: {date(2026, 6, 10).weekday()}")
        working_days = StaffWorkingDay.objects.filter(staff=self.staff, day=2)
        print(f"Working days for day=2: {working_days.exists()}")
        
        # اگر وجود ندارد، ایجاد کن
        if not working_days.exists():
            StaffWorkingDay.objects.create(
                staff=self.staff,
                day=2,
                start_time=time(9, 0),
                end_time=time(17, 0)
            )
            print("✅ شیفت کاری برای سه‌شنبه ایجاد شد")
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(10, 0)
        )
        
        # ایجاد مشتری دیگر
        other_customer = Customer.objects.create(
            first_name='مریم',
            last_name='کریمی',
            phone_number='09123456701',
            birth_date=date(1992, 8, 15)
        )
        other_customer.businesses.add(self.business)
        
        data = {
            'customer': other_customer.id,
            'staff_id': self.staff.id,
            'services': [self.service.id],
            'appointment_date': date(2026, 6, 10),
            'appointment_time': time(11, 15)  # ✅ 15 دقیقه فاصله (نه 11:00)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        self.assertTrue(serializer.is_valid(), f"Errors: {serializer.errors}")
    
    def test_id30_break_time_violation(self):
        """ID 30: عدم رعایت فاصله استراحت خطا می‌دهد"""
        from Customers.serializers import AppointmentSerializer
        
        # ایجاد سرویس طولانی (90 دقیقه)
        long_service = Service.objects.create(
            name='سرویس طولانی',
            business=self.business,
            category=self.category,
            price=500000,
            duration_minutes=90
        )
        
        # ایجاد نوبت اول (9:30 تا 11:00)
        self._create_appointment(
            customer=self.customer,
            staff=self.staff,
            appointment_date=date(2026, 6, 10),
            appointment_time=time(9, 30),
            services=[long_service]
        )
        
        # ایجاد مشتری دیگر
        other_customer = Customer.objects.create(
            first_name='زهرا',
            last_name='احمدی',
            phone_number='09123456702',
            birth_date=date(1995, 5, 5)
        )
        other_customer.businesses.add(self.business)
        
        data = {
            'customer': other_customer.id,
            'staff_id': self.staff.id,
            'services': [self.service.id],
            'appointment_date': date(2026, 6, 10),
            'appointment_time': time(11, 10)  # فقط 10 دقیقه فاصله (کمتر از 15)
        }
        
        serializer = AppointmentSerializer(data=data, context={'business': self.business})
        
        self.assertFalse(serializer.is_valid())
        has_error = 'appointment_time' in serializer.errors
        self.assertTrue(has_error, f"Expected error but got: {serializer.errors}")