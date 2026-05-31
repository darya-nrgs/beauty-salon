from django.db import models
from Users.models import User
from Salons.models import Business
from Services.models import Service
from django.core.validators import RegexValidator
from core.mixins import CreatedByModel,TimeStampedModel,SoftDeleteModel
# Create your models here.
class Staff(CreatedByModel,SoftDeleteModel,TimeStampedModel,models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='staff')
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='staff_profile', null=True, blank=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=11,unique=True,validators=[RegexValidator(regex=r'^09\d{9}$',message='شماره موبایل باید با 09 شروع شود و 11 رقم باشد')])
    national_code = models.CharField(max_length=10,validators=[RegexValidator(regex=r'^\d{10}$',message='کد ملی باید 10 رقم باشد')])
    services = models.ManyToManyField(Service, related_name='staff_members', blank=True)
    
    class Meta:
        db_table = 'staff'
    
    def __str__(self):
        return f"{self.first_name} {self.last_name} - {self.business.name}"


class StaffWorkingDay(models.Model):
    DAYS_OF_WEEK = [
        (0, 'شنبه'),
        (1, 'یکشنبه'),
        (2, 'دوشنبه'),
        (3, 'سه‌شنبه'),
        (4, 'چهارشنبه'),
        (5, 'پنج‌شنبه'),
        (6, 'جمعه'),
    ]
    
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='working_days')
    day = models.IntegerField(choices=DAYS_OF_WEEK)
    start_time = models.TimeField(verbose_name="ساعت شروع")
    end_time = models.TimeField(verbose_name="ساعت پایان")
    
    class Meta:
        unique_together = ['staff', 'day']
    
    def __str__(self):
        return f"{self.staff} - {self.get_day_display()}: {self.start_time} تا {self.end_time}"
    
    @classmethod
    def is_staff_working_on_date(cls, staff, date):
        """بررسی می‌کند پرسنل در تاریخ مشخص شده کار می‌کند یا خیر"""
        day_of_week = date.weekday()
        
        try:
            working_day = cls.objects.get(staff=staff, day=day_of_week)
            return working_day.start_time is not None  # اگر ساعت شروع داشته باشد یعنی کار می‌کند
        except cls.DoesNotExist:
            return False
    
    @classmethod
    def is_time_in_staff_working_hours(cls, staff, date, time):
        """بررسی می‌کند ساعت مشخص شده در ساعات کاری پرسنل است"""
        day_of_week = date.weekday()
        
        try:
            working_day = cls.objects.get(staff=staff, day=day_of_week)
            if not working_day.start_time:
                return False
            return working_day.start_time <= time <= working_day.end_time
        except cls.DoesNotExist:
            return False
    
class StaffLeave(TimeStampedModel,models.Model):
    LEAVE_TYPE_CHOICES = [('hourly', 'ساعتی'), ('daily', 'روزانه')]
    STATUS_CHOICES = [('pending', 'در انتظار'), ('approved', 'تأیید شده'), ('rejected', 'رد شده')]
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='leaves')
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE_CHOICES)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    reason = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    class Meta:
        db_table = 'staff_leaves'
    
    def __str__(self):
        return f"{self.staff} - {self.start_date.date()}"


class StaffWorkLog(TimeStampedModel,models.Model):
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='work_logs')
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    
    class Meta:
        unique_together = ['staff', 'date']  
    
    def __str__(self):
        return f"{self.staff} - {self.date}: {self.start_time} تا {self.end_time or '...'}"
    
    @property
    def is_late(self):
        """بررسی تاخیر (مقایسه با برنامه کاری)"""
        try:
            working_day = self.staff.working_days.get(day=self.date.weekday())
            return self.start_time > working_day.start_time
        except:
            return False
    
    @property
    def worked_hours(self):
        """محاسبه ساعت کاری"""
        if self.start_time and self.end_time:
            from datetime import datetime, date
            start = datetime.combine(date.today(), self.start_time)
            end = datetime.combine(date.today(), self.end_time)
            return (end - start).seconds / 3600
        return 0

