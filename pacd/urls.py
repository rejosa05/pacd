from django.contrib import admin
from django.urls import include, path
from app.views import logs
from app.views_ import loginViews, service_management

urlpatterns = [
    path('admin/', admin.site.urls),
    path('account/', include('app.api_urls')),
    path('', include('app.urls')),

    # Index
    path('login_', loginViews.loginView, name="login_"),
    path('logout_', loginViews.logout_view, name="logout_"),
    path('home', loginViews.loginView, name="index"),
    # path('', loginViews.loginView, name="index"),

    # Pages

    path('logs_', logs, name="logs_"),
    
    path('services_', service_management.service_management_page, name="services_")
]