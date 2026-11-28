from django.contrib.auth.views import LoginView
from django.urls import reverse


class DashboardLoginView(LoginView):
    template_name = 'core/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse('core:dashboard')
