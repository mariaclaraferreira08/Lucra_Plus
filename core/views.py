import hashlib
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.contrib.auth import get_user_model
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .models import (
    Ingredient,
    IngredientPurchase,
    Product,
    Production,
    ProductionItem,
    Recipe,
    ProductRecipe,
    Expense,
    DailyRevenue,
    UserInvitation,
)

from .forms import (
    InvitationAcceptanceForm,
    InvitationCreateForm,
    IngredientForm,
    IngredientPurchaseForm,
    ProductForm,
    RecipeForm,
    RecipeIngredientFormSet,
    ProductRecipeFormSet,
    ProductionForm,
    ProductionItemFormSet,
    ExpenseForm,
    DailyRevenueForm,
)


# ==========================================================
# DASHBOARD
# ==========================================================

def landing(request):
    if request.user.is_authenticated:
        return redirect('core:dashboard')

    return render(request, 'core/landing.html')


@require_http_methods(['GET', 'POST'])
@login_required
def invitation_list(request):
    if not request.user.is_staff:
        raise PermissionDenied

    if request.method == 'POST':
        form = InvitationCreateForm(request.POST)

        if form.is_valid():
            token = secrets.token_urlsafe(32)
            now = timezone.now()
            invitation = UserInvitation.objects.create(
                email=form.cleaned_data['email'],
                token_digest=hashlib.sha256(
                    token.encode('utf-8')
                ).hexdigest(),
                created_by=request.user,
                expires_at=now + timedelta(hours=72),
            )
            acceptance_url = request.build_absolute_uri(
                reverse(
                    'core:accept_invitation',
                    kwargs={'token': token},
                )
            )
            message_body = (
                'Você recebeu um convite para acessar o Lucra+.\n\n'
                'Para criar sua conta, acesse o link individual abaixo. '
                'Ele é válido por 72 horas e pode ser usado uma única vez:\n\n'
                f'{acceptance_url}\n'
            )

            try:
                sent_count = send_mail(
                    'Convite para acessar o Lucra+',
                    message_body,
                    None,
                    [invitation.email],
                    fail_silently=False,
                )
            except (OSError, SMTPException):
                invitation.delete()
                messages.error(
                    request,
                    'Não foi possível enviar o convite. '
                    'Verifique as configurações de e-mail.',
                )
            else:
                if sent_count != 1:
                    invitation.delete()
                    messages.error(
                        request,
                        'O e-mail não foi enviado. '
                        'Verifique as configurações de e-mail.',
                    )
                else:
                    messages.success(
                        request,
                        f'Convite enviado para {invitation.email}.',
                    )
                    return redirect('core:invitation_list')
    else:
        form = InvitationCreateForm()

    return render(request, 'core/invitation_list.html', {
        'form': form,
        'invitations': UserInvitation.objects.select_related(
            'created_by',
            'accepted_user',
        ),
        'now': timezone.now(),
    })


@require_http_methods(['GET', 'POST'])
@never_cache
def accept_invitation(request, token):
    token_digest = hashlib.sha256(token.encode('utf-8')).hexdigest()

    if request.method == 'POST':
        with transaction.atomic():
            invitation = UserInvitation.objects.select_for_update().filter(
                token_digest=token_digest
            ).first()

            if invitation is None or not invitation.is_usable:
                response = render(
                    request,
                    'core/invitation_accept.html',
                    {'invitation_unavailable': True},
                    status=410,
                )
                response['Referrer-Policy'] = 'no-referrer'
                return response

            form = InvitationAcceptanceForm(
                request.POST,
                invitation=invitation,
            )

            if form.is_valid():
                User = get_user_model()
                username_exists = User.objects.filter(
                    username__iexact=invitation.email
                ).exists()
                email_exists = User.objects.filter(
                    email__iexact=invitation.email
                ).exists()

                if username_exists or email_exists:
                    form.add_error(
                        None,
                        'Já existe uma conta para este e-mail. '
                        'Entre em contato com o administrador.',
                    )
                else:
                    try:
                        with transaction.atomic():
                            user = User.objects.create_user(
                                username=invitation.email,
                                email=invitation.email,
                                first_name=form.cleaned_data['full_name'],
                                password=form.cleaned_data['password1'],
                            )
                    except IntegrityError:
                        form.add_error(
                            None,
                            'Não foi possível criar a conta para este e-mail. '
                            'Entre em contato com o administrador.',
                        )
                    else:
                        invitation.accepted_at = timezone.now()
                        invitation.accepted_user = user
                        invitation.save(update_fields=[
                            'accepted_at',
                            'accepted_user',
                        ])
                        messages.success(
                            request,
                            'Conta criada com sucesso. '
                            'Entre usando seu e-mail e a senha definida.',
                        )
                        return redirect('login')
    else:
        invitation = UserInvitation.objects.filter(
            token_digest=token_digest
        ).first()

        if invitation is None or not invitation.is_usable:
            response = render(
                request,
                'core/invitation_accept.html',
                {'invitation_unavailable': True},
                status=410,
            )
            response['Referrer-Policy'] = 'no-referrer'
            return response

        form = InvitationAcceptanceForm(invitation=invitation)

    response = render(
        request,
        'core/invitation_accept.html',
        {
            'form': form,
            'invitation': invitation,
        },
    )
    response['Referrer-Policy'] = 'no-referrer'
    return response


@login_required
def dashboard(request):
    production_summary = ProductionItem.objects.aggregate(
        total_produced=Sum('produced_quantity'),
        total_discarded=Sum('discarded_quantity'),
        total_cost=Sum('total_cost_snapshot'),
    )

    revenue_summary = DailyRevenue.objects.aggregate(
        cash=Sum('cash_amount'),
        pix=Sum('pix_amount'),
        card=Sum('card_amount'),
    )

    total_revenue = (
        (revenue_summary['cash'] or 0)
        + (revenue_summary['pix'] or 0)
        + (revenue_summary['card'] or 0)
    )

    total_expenses = (
        Expense.objects.aggregate(total=Sum('amount'))['total'] or 0
    )

    operational_balance = total_revenue - total_expenses

    context = {
        'ingredients_count': Ingredient.objects.count(),
        'products_count': Product.objects.filter(is_active=True).count(),
        'recipes_count': Recipe.objects.count(),
        'productions_count': Production.objects.count(),

        'total_produced': production_summary['total_produced'] or 0,
        'total_discarded': production_summary['total_discarded'] or 0,
        'total_production_cost': production_summary['total_cost'] or 0,

        'total_revenue': total_revenue,
        'total_expenses': total_expenses,
        'operational_balance': operational_balance,

        'recent_productions': Production.objects.prefetch_related(
            'items__product'
        ).order_by('-production_date', '-created_at')[:5],

        'products': Product.objects.filter(
            is_active=True
        ).order_by('name')[:5],

        'recent_expenses': Expense.objects.order_by(
            '-expense_date', '-created_at'
        )[:5],

        'recent_revenues': DailyRevenue.objects.order_by(
            '-revenue_date',
            '-created_at',
            '-pk',
        )[:5],
    }

    return render(request, 'core/dashboard.html', context)


# ==========================================================
# PRODUTOS
# ==========================================================

@login_required
def product_list(request):
    query = request.GET.get('q', '').strip()

    products = Product.objects.all().order_by('name')

    if query:
        products = products.filter(name__icontains=query)

    return render(request, 'core/product_list.html', {
        'products': products,
        'query': query,
    })


@login_required
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Produto cadastrado com sucesso.')
            return redirect('core:product_list')
    else:
        form = ProductForm()

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Novo produto',
        'breadcrumb': 'Produtos / Novo produto',
        'submit_label': 'Salvar produto',
        'back_url': 'core:product_list',
    })


@login_required
def product_update(request, pk):
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)

        if form.is_valid():
            form.save()
            messages.success(request, 'Produto atualizado com sucesso.')
            return redirect('core:product_list')
    else:
        form = ProductForm(instance=product)

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Editar produto',
        'breadcrumb': 'Produtos / Editar produto',
        'submit_label': 'Salvar alterações',
        'back_url': 'core:product_list',
    })


@login_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)

    try:
        product.delete()
        messages.success(request, 'Produto excluído com sucesso.')
    except ProtectedError:
        messages.error(
            request,
            'Este produto está vinculado a outros registros e não pode ser excluído.'
        )

    return redirect('core:product_list')


@login_required
def product_recipe_manage(request, pk):
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        formset = ProductRecipeFormSet(request.POST, instance=product)

        if formset.is_valid():
            with transaction.atomic():
                formset.save()

            messages.success(
                request,
                'Composição do produto atualizada com sucesso.'
            )
            return redirect('core:product_recipe_manage', pk=product.pk)
    else:
        formset = ProductRecipeFormSet(instance=product)

    return render(request, 'core/product_recipe_form.html', {
        'product': product,
        'formset': formset,
    })


# ==========================================================
# INGREDIENTES
# ==========================================================

@login_required
def ingredient_list(request):
    query = request.GET.get('q', '').strip()

    ingredients = Ingredient.objects.all().order_by('name')

    if query:
        ingredients = ingredients.filter(name__icontains=query)

    return render(request, 'core/ingredient_list.html', {
        'ingredients': ingredients,
        'query': query,
    })


@login_required
def ingredient_create(request):
    if request.method == 'POST':
        form = IngredientForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Ingrediente cadastrado com sucesso.')
            return redirect('core:ingredient_list')
    else:
        form = IngredientForm()

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Novo ingrediente',
        'breadcrumb': 'Ingredientes / Novo ingrediente',
        'submit_label': 'Salvar ingrediente',
        'back_url': 'core:ingredient_list',
    })


@login_required
def ingredient_update(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)

    if request.method == 'POST':
        form = IngredientForm(request.POST, instance=ingredient)

        if form.is_valid():
            form.save()
            messages.success(request, 'Ingrediente atualizado com sucesso.')
            return redirect('core:ingredient_list')
    else:
        form = IngredientForm(instance=ingredient)

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Editar ingrediente',
        'breadcrumb': 'Ingredientes / Editar ingrediente',
        'submit_label': 'Salvar alterações',
        'back_url': 'core:ingredient_list',
    })


@login_required
@require_POST
def ingredient_delete(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)

    try:
        ingredient.delete()
        messages.success(request, 'Ingrediente excluído com sucesso.')
    except ProtectedError:
        messages.error(
            request,
            'Este ingrediente está vinculado a outros registros e não pode ser excluído.'
        )

    return redirect('core:ingredient_list')


# ==========================================================
# COMPRAS
# ==========================================================

@login_required
def purchase_list(request):
    query = request.GET.get('q', '').strip()
    purchases = IngredientPurchase.objects.select_related(
        'ingredient'
    ).order_by('-purchased_at', '-created_at')

    if query:
        purchases = purchases.filter(
            ingredient__name__icontains=query
        )

    return render(request, 'core/purchase_list.html', {
        'purchases': purchases,
        'search': query,
        'pending_purchases_count': IngredientPurchase.objects.filter(
            content_unit__isnull=True
        ).count(),
    })


@login_required
def purchase_create(request):
    if request.method == 'POST':
        form = IngredientPurchaseForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Compra registrada com sucesso.')
            return redirect('core:purchase_list')
    else:
        form = IngredientPurchaseForm()

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Nova compra',
        'breadcrumb': 'Compras / Nova compra',
        'submit_label': 'Registrar compra',
        'back_url': 'core:purchase_list',
    })


@login_required
def purchase_update(request, pk):
    purchase = get_object_or_404(IngredientPurchase, pk=pk)

    if request.method == 'POST':
        form = IngredientPurchaseForm(request.POST, instance=purchase)

        if form.is_valid():
            form.save()
            messages.success(request, 'Compra atualizada com sucesso.')
            return redirect('core:purchase_list')
    else:
        form = IngredientPurchaseForm(instance=purchase)

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Editar compra',
        'breadcrumb': 'Compras / Editar compra',
        'submit_label': 'Salvar alterações',
        'back_url': 'core:purchase_list',
    })


@login_required
@require_POST
def purchase_delete(request, pk):
    purchase = get_object_or_404(IngredientPurchase, pk=pk)
    purchase.delete()

    messages.success(request, 'Compra excluída com sucesso.')

    return redirect('core:purchase_list')


# ==========================================================
# RECEITAS
# ==========================================================

@login_required
def recipe_list(request):
    query = request.GET.get('q', '').strip()

    recipes = Recipe.objects.all().order_by('name')

    if query:
        recipes = recipes.filter(name__icontains=query)

    return render(request, 'core/recipe_list.html', {
        'recipes': recipes,
        'query': query,
    })


@login_required
def recipe_create(request):
    recipe = Recipe()

    if request.method == 'POST':
        form = RecipeForm(request.POST)
        formset = RecipeIngredientFormSet(request.POST, instance=recipe)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                recipe = form.save()
                formset.instance = recipe
                formset.save()

            messages.success(request, 'Receita cadastrada com sucesso.')
            return redirect('core:recipe_list')
    else:
        form = RecipeForm()
        formset = RecipeIngredientFormSet(instance=recipe)

    return render(request, 'core/recipe_form.html', {
        'form': form,
        'formset': formset,
        'page_title': 'Nova receita',
        'breadcrumb': 'Receitas / Nova receita',
        'submit_label': 'Salvar receita',
    })


@login_required
def recipe_update(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)

    if request.method == 'POST':
        form = RecipeForm(request.POST, instance=recipe)
        formset = RecipeIngredientFormSet(request.POST, instance=recipe)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()

            messages.success(request, 'Receita atualizada com sucesso.')
            return redirect('core:recipe_list')
    else:
        form = RecipeForm(instance=recipe)
        formset = RecipeIngredientFormSet(instance=recipe)

    return render(request, 'core/recipe_form.html', {
        'form': form,
        'formset': formset,
        'page_title': 'Editar receita',
        'breadcrumb': 'Receitas / Editar receita',
        'submit_label': 'Salvar alterações',
    })


@login_required
@require_POST
def recipe_delete(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)

    try:
        recipe.delete()
        messages.success(request, 'Receita excluída com sucesso.')
    except ProtectedError:
        messages.error(
            request,
            'Esta receita está vinculada a produtos e não pode ser excluída.'
        )

    return redirect('core:recipe_list')


# ==========================================================
# PRODUÇÃO
# ==========================================================

@login_required
def production_list(request):
    productions = Production.objects.prefetch_related(
        'items__product'
    ).order_by('-production_date', '-created_at')

    return render(request, 'core/production_list.html', {
        'productions': productions,
    })


@login_required
def production_create(request):
    production = Production()

    if request.method == 'POST':
        form = ProductionForm(request.POST)
        formset = ProductionItemFormSet(request.POST, instance=production)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                production = form.save()
                formset.instance = production
                formset.save()

            messages.success(request, 'Produção registrada com sucesso.')
            return redirect('core:production_list')
    else:
        form = ProductionForm()
        formset = ProductionItemFormSet(instance=production)

    return render(request, 'core/production_form.html', {
        'form': form,
        'formset': formset,
        'page_title': 'Registrar produção',
        'breadcrumb': 'Produção / Nova produção',
        'submit_label': 'Registrar produção',
    })


@login_required
def production_update(request, pk):
    production = get_object_or_404(Production, pk=pk)

    if request.method == 'POST':
        form = ProductionForm(request.POST, instance=production)
        formset = ProductionItemFormSet(
            request.POST,
            instance=production,
        )

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()

            messages.success(request, 'Produção atualizada com sucesso.')
            return redirect('core:production_list')
    else:
        form = ProductionForm(instance=production)
        formset = ProductionItemFormSet(instance=production)

    return render(request, 'core/production_form.html', {
        'form': form,
        'formset': formset,
        'page_title': 'Editar produção',
        'breadcrumb': 'Produção / Editar lote',
        'submit_label': 'Salvar alterações',
    })


@login_required
@require_POST
def production_delete(request, pk):
    production = get_object_or_404(Production, pk=pk)
    production.delete()

    messages.success(request, 'Produção excluída com sucesso.')

    return redirect('core:production_list')


# ==========================================================
# DESPESAS
# ==========================================================

@login_required
def expense_list(request):
    expenses = Expense.objects.all().order_by(
        '-expense_date', '-created_at'
    )

    total_expenses = expenses.aggregate(
        total=Sum('amount')
    )['total'] or 0

    return render(request, 'core/expense_list.html', {
        'expenses': expenses,
        'total_expenses': total_expenses,
    })


@login_required
def expense_create(request):
    if request.method == 'POST':
        form = ExpenseForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Despesa registrada com sucesso.')
            return redirect('core:expense_list')
    else:
        form = ExpenseForm()

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Nova despesa',
        'breadcrumb': 'Despesas / Nova despesa',
        'submit_label': 'Registrar despesa',
        'back_url': 'core:expense_list',
    })


@login_required
def expense_update(request, pk):
    expense = get_object_or_404(Expense, pk=pk)

    if request.method == 'POST':
        form = ExpenseForm(request.POST, instance=expense)

        if form.is_valid():
            form.save()
            messages.success(request, 'Despesa atualizada com sucesso.')
            return redirect('core:expense_list')
    else:
        form = ExpenseForm(instance=expense)

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Editar despesa',
        'breadcrumb': 'Despesas / Editar despesa',
        'submit_label': 'Salvar alterações',
        'back_url': 'core:expense_list',
    })


@login_required
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    expense.delete()

    messages.success(request, 'Despesa excluída com sucesso.')

    return redirect('core:expense_list')


# ==========================================================
# FATURAMENTO
# ==========================================================

@login_required
def revenue_list(request):
    revenues = list(
        DailyRevenue.objects.order_by(
            '-revenue_date',
            '-created_at',
            '-pk',
        )
    )

    summary = DailyRevenue.objects.aggregate(
        cash=Sum('cash_amount'),
        pix=Sum('pix_amount'),
        card=Sum('card_amount'),
    )

    daily_revenues = list(
        DailyRevenue.objects.values('revenue_date').annotate(
            cash_total=Sum('cash_amount'),
            pix_total=Sum('pix_amount'),
            card_total=Sum('card_amount'),
        ).order_by('-revenue_date')
    )

    revenues_by_date = {}
    for revenue in revenues:
        revenues_by_date.setdefault(revenue.revenue_date, []).append(revenue)

    for daily_revenue in daily_revenues:
        daily_revenue['total_amount'] = (
            daily_revenue['cash_total']
            + daily_revenue['pix_total']
            + daily_revenue['card_total']
        )
        daily_revenue['revenues'] = revenues_by_date[
            daily_revenue['revenue_date']
        ]

    total_cash = summary['cash'] or 0
    total_pix = summary['pix'] or 0
    total_card = summary['card'] or 0
    total_revenue = (
        total_cash
        + total_pix
        + total_card
    )

    return render(request, 'core/revenue_list.html', {
        'revenues': revenues,
        'daily_revenues': daily_revenues,
        'revenue_entries_count': len(revenues),
        'revenue_days_count': len(daily_revenues),
        'total_revenue': total_revenue,
        'total_cash': total_cash,
        'total_pix': total_pix,
        'total_card': total_card,
    })


@login_required
def revenue_create(request):
    if request.method == 'POST':
        form = DailyRevenueForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'Faturamento registrado com sucesso.')
            return redirect('core:revenue_list')
    else:
        form = DailyRevenueForm()

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Registrar faturamento',
        'breadcrumb': 'Faturamento / Novo registro',
        'submit_label': 'Salvar faturamento',
        'back_url': 'core:revenue_list',
    })


@login_required
def revenue_update(request, pk):
    revenue = get_object_or_404(DailyRevenue, pk=pk)

    if request.method == 'POST':
        form = DailyRevenueForm(request.POST, instance=revenue)

        if form.is_valid():
            form.save()
            messages.success(request, 'Faturamento atualizado com sucesso.')
            return redirect('core:revenue_list')
    else:
        form = DailyRevenueForm(instance=revenue)

    return render(request, 'core/module_form.html', {
        'form': form,
        'page_title': 'Editar faturamento',
        'breadcrumb': 'Faturamento / Editar registro',
        'submit_label': 'Salvar alterações',
        'back_url': 'core:revenue_list',
    })


@login_required
@require_POST
def revenue_delete(request, pk):
    revenue = get_object_or_404(DailyRevenue, pk=pk)
    revenue.delete()

    messages.success(request, 'Faturamento excluído com sucesso.')

    return redirect('core:revenue_list')
