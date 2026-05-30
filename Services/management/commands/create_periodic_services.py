# Services/management/commands/create_periodic_services.py
from django.core.management.base import BaseCommand
from Services.models import Service, ServiceCategory
from Salons.models import Business


PERIODIC_SERVICES_DATA = [
    {"name": "کاشت ناخن", "category": "ناخن", "price": 500000, "duration_minutes": 60, "reminder_days": 20},
    {"name": "ژلیش ناخن", "category": "ناخن", "price": 400000, "duration_minutes": 45, "reminder_days": 21},
    {"name": "لمینت ناخن", "category": "ناخن", "price": 350000, "duration_minutes": 45, "reminder_days": 21},
    {"name": "طراحی ناخن", "category": "ناخن", "price": 300000, "duration_minutes": 30, "reminder_days": None},
    {"name": "رنگ مو", "category": "مو", "price": 800000, "duration_minutes": 120, "reminder_days": 56},
    {"name": "دکلره مو", "category": "مو", "price": 900000, "duration_minutes": 120, "reminder_days": 56},
    {"name": "هایلایت مو", "category": "مو", "price": 1200000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "آمبره مو", "category": "مو", "price": 1300000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "بالیاژ مو", "category": "مو", "price": 1300000, "duration_minutes": 150, "reminder_days": 90},
    {"name": "کراتین مو", "category": "مو", "price": 1500000, "duration_minutes": 180, "reminder_days": 180},
    {"name": "بوتاکس مو", "category": "مو", "price": 1200000, "duration_minutes": 120, "reminder_days": 120},
    {"name": "صافی مو", "category": "مو", "price": 1000000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "احیای مو", "category": "مو", "price": 1000000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "اکستنشن مو", "category": "مو", "price": 2000000, "duration_minutes": 180, "reminder_days": 56},
    {"name": "بافت مو", "category": "مو", "price": 500000, "duration_minutes": 60, "reminder_days": None},
    {"name": "پروتز مو", "category": "مو", "price": 3000000, "duration_minutes": 240, "reminder_days": None},
    {"name": "فر دائم مو", "category": "مو", "price": 800000, "duration_minutes": 120, "reminder_days": None},
    {"name": "اکستنشن مژه", "category": "مژه", "price": 600000, "duration_minutes": 90, "reminder_days": 21},
    {"name": "لیفت مژه", "category": "مژه", "price": 300000, "duration_minutes": 60, "reminder_days": 42},
    {"name": "لمینت مژه", "category": "مژه", "price": 350000, "duration_minutes": 60, "reminder_days": 42},
    {"name": "لیفت ابرو", "category": "ابرو", "price": 250000, "duration_minutes": 45, "reminder_days": 35},
    {"name": "لمینت ابرو", "category": "ابرو", "price": 250000, "duration_minutes": 45, "reminder_days": 35},
    {"name": "میکروبلیدینگ ابرو", "category": "آرایش دائم", "price": 2500000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "میکروپیگمنتیشن ابرو", "category": "آرایش دائم", "price": 2500000, "duration_minutes": 120, "reminder_days": 180},
    {"name": "خط چشم دائم", "category": "آرایش دائم", "price": 2000000, "duration_minutes": 90, "reminder_days": 365},
    {"name": "خط لب دائم", "category": "آرایش دائم", "price": 2000000, "duration_minutes": 90, "reminder_days": 365},
    {"name": "پاکسازی پوست", "category": "پوست", "price": 500000, "duration_minutes": 60, "reminder_days": 28},
    {"name": "میکرونیدلینگ", "category": "پوست", "price": 800000, "duration_minutes": 60, "reminder_days": None},
    {"name": "مزوتراپی", "category": "پوست", "price": 600000, "duration_minutes": 45, "reminder_days": None},
    {"name": "لایه‌برداری پوست", "category": "پوست", "price": 400000, "duration_minutes": 45, "reminder_days": None},
    {"name": "وکس بدن", "category": "از بین بردن مو", "price": 300000, "duration_minutes": 45, "reminder_days": 28},
    {"name": "اپیلاسیون", "category": "از بین بردن مو", "price": 350000, "duration_minutes": 45, "reminder_days": 28},
    {"name": "بند صورت", "category": "از بین بردن مو", "price": 150000, "duration_minutes": 20, "reminder_days": 28},
    {"name": "بند ابرو", "category": "از بین بردن مو", "price": 80000, "duration_minutes": 15, "reminder_days": 28},
]


class Command(BaseCommand):
    help = 'ایجاد سرویس‌های دوره‌ای برای همه سالن‌ها'

    def add_arguments(self, parser):
        parser.add_argument(
            '--business-id',
            type=int,
            help='فقط برای یک سالن خاص اجرا کن (اختیاری)'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='فقط نمایش عملیات بدون ذخیره در دیتابیس'
        )
        parser.add_argument(
            '--verbose',
            action='store_true',
            help='نمایش جزئیات بیشتر'
        )

    def handle(self, *args, **options):
        business_id = options.get('business_id')
        dry_run = options.get('dry_run')
        verbose = options.get('verbose')
        
        # انتخاب سالن‌ها
        if business_id:
            businesses = Business.objects.filter(id=business_id, is_active=True)
            if not businesses.exists():
                self.stdout.write(self.style.ERROR(f"❌ سالن با ID {business_id} یافت نشد"))
                return
        else:
            businesses = Business.objects.filter(is_active=True)
        
        self.stdout.write(self.style.SUCCESS(f"📊 تعداد سالن‌های فعال: {businesses.count()}"))
        
        if dry_run:
            self.stdout.write(self.style.WARNING("⚠️ حالت DRY RUN - هیچ تغییری در دیتابیس اعمال نخواهد شد"))
        
        total_categories_created = 0
        total_services_created = 0
        total_services_updated = 0
        
        for business in businesses:
            self.stdout.write(f"\n🏢 در حال پردازش سالن: {business.name} (ID: {business.id})")
            
            # ایجاد دسته‌بندی‌ها برای این سالن
            categories = {}
            category_names = set([s["category"] for s in PERIODIC_SERVICES_DATA])
            
            for cat_name in category_names:
                if dry_run:
                    self.stdout.write(f"  🔍 [DRY RUN] دسته‌بندی {cat_name} ایجاد خواهد شد")
                    categories[cat_name] = None
                    total_categories_created += 1
                else:
                    cat, created = ServiceCategory.objects.get_or_create(
                        name=cat_name,
                        business=business
                    )
                    categories[cat_name] = cat
                    if created:
                        total_categories_created += 1
                        if verbose:
                            self.stdout.write(f"  ✅ دسته‌بندی {cat_name} ایجاد شد")
                    elif verbose:
                        self.stdout.write(f"  ⏭️ دسته‌بندی {cat_name} از قبل وجود داشت")
            
            # ایجاد سرویس‌ها برای این سالن
            for service_data in PERIODIC_SERVICES_DATA:
                category = categories.get(service_data["category"])
                if not category and not dry_run:
                    self.stdout.write(self.style.WARNING(f"  ⚠️ دسته‌بندی {service_data['category']} برای سرویس {service_data['name']} یافت نشد"))
                    continue
                
                reminder_days = service_data["reminder_days"] or 0
                is_periodic = service_data["reminder_days"] is not None
                
                # متن پیش‌فرض پیامک یادآوری
                default_reminder_text = f"سلام {{customer_name}}، زمان ترمیم سرویس {service_data['name']} شما فرا رسیده است. لطفاً برای نوبت‌گیری با سالن {{business_name}} تماس بگیرید."
                
                if dry_run:
                    self.stdout.write(f"  🔍 [DRY RUN] سرویس {service_data['name']} (دوره: {reminder_days} روز) ایجاد خواهد شد")
                    total_services_created += 1
                else:
                    defaults = {
                        "category": category,
                        "price": service_data["price"],
                        "duration_minutes": service_data["duration_minutes"],
                        "is_periodic": is_periodic,
                        "reminder_days": reminder_days if reminder_days > 0 else None,
                        "reminder_text": default_reminder_text,
                        "is_active": True
                    }
                    
                    service, created = Service.objects.get_or_create(
                        name=service_data["name"],
                        business=business,
                        defaults=defaults
                    )
                    
                    if created:
                        total_services_created += 1
                        if verbose:
                            self.stdout.write(f"  ✅ سرویس {service.name} (دوره: {service.reminder_days or 0} روز) ایجاد شد")
                    else:
                        # به‌روزرسانی فیلدهای دوره‌ای برای سرویس‌های موجود
                        need_update = False
                        if service.reminder_days != (reminder_days if reminder_days > 0 else None):
                            service.reminder_days = reminder_days if reminder_days > 0 else None
                            need_update = True
                        if service.is_periodic != is_periodic:
                            service.is_periodic = is_periodic
                            need_update = True
                        if service.price != service_data["price"]:
                            service.price = service_data["price"]
                            need_update = True
                        if service.duration_minutes != service_data["duration_minutes"]:
                            service.duration_minutes = service_data["duration_minutes"]
                            need_update = True
                        
                        if need_update:
                            service.save()
                            total_services_updated += 1
                            if verbose:
                                self.stdout.write(f"  🔄 سرویس {service.name} به‌روزرسانی شد (دوره: {service.reminder_days or 0} روز)")
                        elif verbose:
                            self.stdout.write(f"  ⏭️ سرویس {service.name} از قبل وجود داشت و به‌روز است")
        
        # گزارش نهایی
        self.stdout.write(self.style.SUCCESS("\n" + "="*50))
        self.stdout.write(self.style.SUCCESS("📊 گزارش نهایی:"))
        self.stdout.write(self.style.SUCCESS(f"   ✅ دسته‌بندی‌های ایجاد شده: {total_categories_created}"))
        self.stdout.write(self.style.SUCCESS(f"   ✅ سرویس‌های ایجاد شده: {total_services_created}"))
        self.stdout.write(self.style.SUCCESS(f"   🔄 سرویس‌های به‌روزرسانی شده: {total_services_updated}"))
        
        if dry_run:
            self.stdout.write(self.style.WARNING("\n⚠️ این یک DRY RUN بود. برای اعمال تغییرات، بدون --dry-run اجرا کنید."))
        else:
            self.stdout.write(self.style.SUCCESS("\n✅ عملیات با موفقیت انجام شد"))


# برای اجرای مستقیم فایل (برای تست)
if __name__ == "__main__":
    import django
    import os
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'accounting.settings')
    django.setup()
    
    command = Command()
    command.handle()