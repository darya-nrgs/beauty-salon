# Procfile
web: gunicorn accounting.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120
worker: celery -A accounting worker --loglevel=info --concurrency=2
beat: celery -A accounting beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler