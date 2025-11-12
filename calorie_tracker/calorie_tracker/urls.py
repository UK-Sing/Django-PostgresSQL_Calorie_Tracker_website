from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.authtoken import views as auth_views
from tracker import views as tracker_views

urlpatterns = [
    path('', tracker_views.home, name='home'),
    path('admin/', admin.site.urls),
    path('api/', include('tracker.urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('api/token-auth/', auth_views.obtain_auth_token, name='api_token_auth'),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
