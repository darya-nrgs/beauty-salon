from django.db import models
from Users.models import User
from Salons.models import Business
from Staff.models import Staff
from core.mixins import CreatedByModel,TimeStampedModel,SoftDeleteModel
# Create your models here.
class Notification(CreatedByModel,TimeStampedModel,models.Model):
    NOTIFICATION_TYPE_CHOICES = [
        ('system', 'سیستمی'),
        ('salandar', 'سالندار'),
        ('appointment', 'نوبت'),
        ('staff', 'پرسنل'),
    ]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPE_CHOICES, default='system')
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']
    
    def __str__(self):
        return self.title


class SMSTemplate(SoftDeleteModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='sms_templates', null=True, blank=True)
    name = models.CharField(max_length=100)
    content = models.TextField()
    variables = models.JSONField(default=list)
    
    class Meta:
        db_table = 'sms_templates'
    
    def __str__(self):
        return self.name


class SMSLog(models.Model):
    STATUS_CHOICES = [('sent', 'ارسال شده'), ('failed', 'ناموفق')]
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='sms_logs')
    customer_phone = models.CharField(max_length=11)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='sent')
    sent_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'sms_logs'
    
    def __str__(self):
        return f"{self.customer_phone} - {self.sent_at}"


class Ticket(CreatedByModel,TimeStampedModel,models.Model):
    STATUS_CHOICES = [('open', 'باز'), ('in_progress', 'در حال بررسی'), ('closed', 'بسته شده')]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tickets')
    subject = models.CharField(max_length=200)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open')
    response = models.TextField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'tickets'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.subject} - {self.user.phone_number}"
