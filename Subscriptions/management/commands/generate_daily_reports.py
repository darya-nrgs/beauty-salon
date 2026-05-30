# Subscriptions/management/commands/generate_daily_reports.py
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from Customers.models import Appointment, Customer, CustomerBusiness, ServiceRating
from Subscriptions.models import BusinessReport, ServiceReport
from Salons.models import Business
from django.db.models import Avg

class Command(BaseCommand):
    help = 'تولید گزارش‌های روزانه برای همه سالن‌ها'

    def handle(self, *args, **options):
        yesterday = timezone.now().date() - timedelta(days=1)
        
        businesses = Business.objects.filter(is_active=True)
        
        for business in businesses:
            # گزارش کسب‌وکار
            appointments = Appointment.objects.filter(business=business, appointment_date=yesterday)
            completed = appointments.filter(status='completed')
            
            total_revenue = sum(app.total_price for app in completed)
            
            BusinessReport.objects.update_or_create(
                business=business,
                report_date=yesterday,
                defaults={
                    'new_customers_count': CustomerBusiness.objects.filter(
                        business=business, created_at__date=yesterday
                    ).count(),
                    'total_customers': Customer.objects.filter(businesses=business).count(),
                    'total_revenue': total_revenue,
                    'cancelled_appointments': appointments.filter(status='cancelled').count(),
                    'total_appointments': appointments.count(),
                    'average_rating': ServiceRating.objects.filter(
                        appointment__business=business,
                        created_at__date=yesterday
                    ).aggregate(avg=Avg('rating'))['avg'] or 0,
                    'pending_appointments': appointments.filter(status='pending').count(),
                }
            )
            
            # گزارش خدمات
            for service in business.services.filter(is_active=True):
                service_appointments = completed.filter(services=service)
                ServiceReport.objects.create(
                    business=business,
                    service=service,
                    period_start=yesterday,
                    period_end=yesterday,
                    total_appointments=service_appointments.count(),
                    total_revenue=sum(app.total_price / app.services.count() for app in service_appointments)
                )
            
            self.stdout.write(f"✅ گزارش برای {business.name} در تاریخ {yesterday} تولید شد")