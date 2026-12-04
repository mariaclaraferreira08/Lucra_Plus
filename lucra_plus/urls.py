from django.contrib import admin
from django.urls import include, path

from core.auth_views import DashboardLoginView, signup
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/login/', DashboardLoginView.as_view(), name='login'),
    path('accounts/signup/', signup, name='signup'),
    path(
        'accounts/logout/',
        auth_views.LogoutView.as_view(next_page='login'),
        name='logout',
    ),
    path('', include('core.urls')),
]