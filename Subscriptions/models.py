from django.db import models
from Salons.models import Business
from Services.models import Service
from core.mixins import TimeStampedModel,SoftDeleteModel
# Create your models here.
class Subscription(SoftDeleteModel,TimeStampedModel,models.Model):
    PLAN_TYPE_CHOICES = [('monthly', 'ماهانه'), ('yearly', 'سالانه')]
    PAYMENT_STATUS_CHOICES = [('pending', 'در انتظار پرداخت'), ('paid', 'پرداخت شده'), ('failed', 'ناموفق')]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='subscriptions')
    plan_type = models.CharField(max_length=20, choices=PLAN_TYPE_CHOICES)
    price = models.PositiveIntegerField()
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    transaction_id = models.CharField(max_length=100, null=True, blank=True)
    
    class Meta:
        db_table = 'subscriptions'
    
    def __str__(self):
        return f"{self.business.name} - {self.plan_type}"


class BusinessReport(TimeStampedModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='reports')
    report_date = models.DateField()
    new_customers_count = models.PositiveIntegerField(default=0)
    total_customers = models.PositiveIntegerField(default=0)
    total_revenue = models.PositiveIntegerField(default=0)
    cancelled_appointments = models.PositiveIntegerField(default=0)
    total_appointments = models.PositiveIntegerField(default=0)
    average_rating = models.FloatField(default=0)
    pending_appointments = models.PositiveIntegerField(default=0)
    
    class Meta:
        db_table = 'business_reports'
        unique_together = ['business', 'report_date']
        ordering = ['-report_date']
    
    def __str__(self):
        return f"{self.business.name} - {self.report_date}"


class ServiceReport(TimeStampedModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='service_reports')
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name='reports')
    period_start = models.DateField()
    period_end = models.DateField()
    total_appointments = models.PositiveIntegerField(default=0)
    total_revenue = models.PositiveIntegerField(default=0)
   
    class Meta:
        db_table = 'service_reports'
    
    def __str__(self):
        return f"{self.service.name} - {self.period_start} تا {self.period_end}"
    