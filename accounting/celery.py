# accounting/celery.py
import os
import sys

# فقط در محیط production اجرا شود
IS_PRODUCTION = os.environ.get('IS_PRODUCTION', 'False') == 'True'

if IS_PRODUCTION:
    try:
        from celery import Celery
        
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'accounting.settings')
        
        app = Celery('accounting')
        app.config_from_object('django.conf:settings', namespace='CELERY')
        app.autodiscover_tasks()
        
        @app.task(bind=True)
        def debug_task(self):
            print(f'Request: {self.request!r}')
    except ImportError:
        # اگر celery نصب نیست، یک کلاس دامی بساز
        class Celery:
            def __init__(self, *args, **kwargs):
                pass
            def config_from_object(self, *args, **kwargs):
                pass
            def autodiscover_tasks(self, *args, **kwargs):
                pass
        
        app = Celery('accounting')
else:
    # در لوکال، یک کلاس دامی
    class Celery:
        def __init__(self, *args, **kwargs):
            pass
        def config_from_object(self, *args, **kwargs):
            pass
        def autodiscover_tasks(self, *args, **kwargs):
            pass
    
    app = Celery('accounting')