# accounting/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from Subscriptions.admin import report_admin

 # اطلاعات پایه مستندات


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/users/', include('Users.urls')),
    path("api/communications/", include("Communications.urls")),
    path("api/customers/", include("Customers.urls")),
    path('api/salons/', include('Salons.urls')),
    path('api/services/', include('Services.urls')),
    path('api/staff/', include('Staff.urls')),
    path('api/subscriptions/', include('Subscriptions.urls')),
    path('admin/reports/', report_admin.urls),
    
    ]



if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)