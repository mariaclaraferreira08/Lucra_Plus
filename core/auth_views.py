from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .forms import SignupForm


class EmailOrUsernameModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        identifier = username or kwargs.get(User.USERNAME_FIELD)

        if identifier and password and User.USERNAME_FIELD == 'username':
            matching_users = User._default_manager.filter(
                email__iexact=identifier
            )
            match_count = matching_users.count()
            if match_count == 1:
                username = matching_users.get().get_username()
            elif match_count > 1:
                return None

        return super().authenticate(
            request,
            username=username,
            password=password,
            **kwargs,
        )


class DashboardLoginView(LoginView):
    template_name = 'core/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse('core:dashboard')


@require_http_methods(['GET', 'POST'])
def signup(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard')

    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                'Conta criada com sucesso. Entre usando seu e-mail ou usuário.',
            )
            return redirect('login')
    else:
        form = SignupForm()

    return render(request, 'core/signup.html', {'form': form})
