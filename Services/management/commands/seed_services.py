# Services/management/commands/seed_services.py
from django.core.management.base import BaseCommand
from Services.models import Service, ServiceCategory
from Salons.models import Business
from django.contrib.auth import get_user_model

User = get_user_model()


class Command(BaseCommand):
    help = 'ایجاد خدمات پایه و دسته‌بندی‌ها برای همه سالن‌ها'

    def handle(self, *args, **options):
        # دیتای خدمات با دوره ترمیم (بر حسب روز)
        services_data = [
            # مو
            {"name": "رنگ مو", "category": "مو", "reminder_days": 56},
            {"name": "دکلره مو", "category": "مو", "reminder_days": 56},
            {"name": "هایلایت مو", "category": "مو", "reminder_days": 90},
            {"name": "آمبره مو", "category": "مو", "reminder_days": 90},
            {"name": "بالیاژ مو", "category": "مو", "reminder_days": 90},
            {"name": "کراتین مو", "category": "مو", "reminder_days": 180},
            {"name": "بوتاکس مو", "category": "مو", "reminder_days": 120},
            {"name": "صافی مو", "category": "مو", "reminder_days": 180},
            {"name": "احیای مو", "category": "مو", "reminder_days": 180},
            {"name": "اکستنشن مو", "category": "مو", "reminder_days": 56},
            {"name": "بافت مو", "category": "مو", "reminder_days": None},
            {"name": "پروتز مو", "category": "مو", "reminder_days": None},
            {"name": "فر دائم مو", "category": "مو", "reminder_days": None},
            {"name": "صافی دائم مو", "category": "مو", "reminder_days": None},
            
            # ناخن
            {"name": "کاشت ناخن", "category": "ناخن", "reminder_days": 20},
            {"name": "ژلیش ناخن", "category": "ناخن", "reminder_days": 21},
            {"name": "لمینت ناخن", "category": "ناخن", "reminder_days": 21},
            {"name": "طراحی ناخن", "category": "ناخن", "reminder_days": None},
            
            # مژه
            {"name": "اکستنشن مژه", "category": "مژه", "reminder_days": 21},
            {"name": "لیفت مژه", "category": "مژه", "reminder_days": 42},
            {"name": "لمینت مژه", "category": "مژه", "reminder_days": 42},
            
            # ابرو
            {"name": "لیفت ابرو", "category": "ابرو", "reminder_days": 35},
            {"name": "لمینت ابرو", "category": "ابرو", "reminder_days": 35},
            
            # آرایش دائم
            {"name": "میکروبلیدینگ ابرو", "category": "آرایش دائم", "reminder_days": 180},
            {"name": "میکروپیگمنتیشن ابرو", "category": "آرایش دائم", "reminder_days": 180},
            {"name": "خط چشم دائم", "category": "آرایش دائم", "reminder_days": 365},
            {"name": "خط لب دائم", "category": "آرایش دائم", "reminder_days": 365},
            
            # پوست
            {"name": "پاکسازی پوست", "category": "پوست", "reminder_days": 28},
            {"name": "فیشیال پوست", "category": "پوست", "reminder_days": 28},
            {"name": "میکرونیدلینگ", "category": "پوست", "reminder_days": None},
            {"name": "مزوتراپی", "category": "پوست", "reminder_days": None},
            {"name": "لایه‌برداری پوست", "category": "پوست", "reminder_days": None},
            
            # از بین بردن مو
            {"name": "وکس بدن", "category": "از بین بردن مو", "reminder_days": 28},
            {"name": "اپیلاسیون", "category": "از بین بردن مو", "reminder_days": 28},
            {"name": "بند صورت", "category": "از بین بردن مو", "reminder_days": 28},
            {"name": "بند ابرو", "category": "از بین بردن مو", "reminder_days": 28},
        ]

        # دریافت همه سالن‌های فعال
        businesses = Business.objects.filter(is_active=True)
        
        if not businesses.exists():
            self.stdout.write(self.style.WARNING("⚠️ هیچ سالن فعالی یافت نشد!"))
            self.stdout.write("💡 ابتدا یک سالن ایجاد کنید، سپس این command را اجرا کنید.")
            return

        total_services = 0
        
        for business in businesses:
            self.stdout.write(f"\n🏢 پردازش سالن: {business.name}")
            
            # ایجاد دسته‌بندی‌ها
            categories = {}
            category_names = set([s["category"] for s in services_data])
            
            for cat_name in category_names:
                cat, created = ServiceCategory.objects.get_or_create(
                    name=cat_name,
                    business=business,
                    defaults={"is_active": True}
                )
                categories[cat_name] = cat
                if created:
                    self.stdout.write(f"  ✅ دسته‌بندی {cat_name} ایجاد شد")
            
            # ایجاد سرویس‌ها
            for service_data in services_data:
                category = categories.get(service_data["category"])
                if not category:
                    continue
                
                defaults = {
                    "category": category,
                    "price": 0,  # قیمت پیش‌فرض (سالندار بعداً ویرایش می‌کند)
                    "duration_minutes": 30,  # مدت زمان پیش‌فرض
                    "is_periodic": service_data["reminder_days"] is not None,
                    "reminder_days": service_data["reminder_days"] or 0,
                    "reminder_text": f"سلام {{customer_name}}، زمان ترمیم سرویس {service_data['name']} شما فرا رسیده است. لطفاً برای نوبت‌گیری با سالن {{business_name}} تماس بگیرید.",
                    "is_active": True
                }
                
                service, created = Service.objects.get_or_create(
                    name=service_data["name"],
                    business=business,
                    defaults=defaults
                )
                
                if created:
                    total_services += 1
                    reminder_text = f"({service.reminder_days} روز)" if service.reminder_days else "(بدون دوره ترمیم)"
                    self.stdout.write(f"  ✅ سرویس {service.name} {reminder_text} ایجاد شد")
                else:
                    # به‌روزرسانی فیلدهای دوره‌ای برای سرویس‌های موجود
                    need_update = False
                    if service.is_periodic != (service_data["reminder_days"] is not None):
                        service.is_periodic = service_data["reminder_days"] is not None
                        need_update = True
                    if service.reminder_days != (service_data["reminder_days"] or 0):
                        service.reminder_days = service_data["reminder_days"] or 0
                        need_update = True
                    
                    if need_update:
                        service.save()
                        self.stdout.write(f"  🔄 سرویس {service.name} به‌روزرسانی شد")
        
        self.stdout.write(self.style.SUCCESS(f"\n✅ عملیات کامل شد! {total_services} سرویس جدید ایجاد شد."))