from datetime import date
import hashlib
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module
from secrets import token_urlsafe
from types import SimpleNamespace
from urllib.parse import urlencode, urlsplit, parse_qs

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.forms import (
    DailyRevenueForm,
    ExpenseForm,
    IngredientForm,
    IngredientPurchaseForm,
    ProductionForm,
)
from core.models import (
    DailyRevenue,
    Expense,
    Ingredient,
    IngredientPurchase,
    Product,
    ProductRecipe,
    Production,
    ProductionItem,
    Recipe,
    RecipeIngredient,
    UserInvitation,
)


class AuthenticationTests(TestCase):
    protected_routes = (
        ('core:dashboard', {}),
        ('core:product_list', {}),
        ('core:product_create', {}),
        ('core:product_update', {'pk': 1}),
        ('core:product_delete', {'pk': 1}),
        ('core:product_recipe_manage', {'pk': 1}),
        ('core:ingredient_list', {}),
        ('core:ingredient_create', {}),
        ('core:ingredient_update', {'pk': 1}),
        ('core:ingredient_delete', {'pk': 1}),
        ('core:purchase_list', {}),
        ('core:purchase_create', {}),
        ('core:purchase_update', {'pk': 1}),
        ('core:purchase_delete', {'pk': 1}),
        ('core:recipe_list', {}),
        ('core:recipe_create', {}),
        ('core:recipe_update', {'pk': 1}),
        ('core:recipe_delete', {'pk': 1}),
        ('core:production_list', {}),
        ('core:production_create', {}),
        ('core:production_update', {'pk': 1}),
        ('core:production_delete', {'pk': 1}),
        ('core:expense_list', {}),
        ('core:expense_create', {}),
        ('core:expense_update', {'pk': 1}),
        ('core:expense_delete', {'pk': 1}),
        ('core:revenue_list', {}),
        ('core:revenue_create', {}),
        ('core:revenue_update', {'pk': 1}),
        ('core:revenue_delete', {'pk': 1}),
        ('core:reports', {}),
    )

    write_routes = (
        ('core:product_create', {}),
        ('core:product_update', {'pk': 1}),
        ('core:product_delete', {'pk': 1}),
        ('core:product_recipe_manage', {'pk': 1}),
        ('core:ingredient_create', {}),
        ('core:ingredient_update', {'pk': 1}),
        ('core:ingredient_delete', {'pk': 1}),
        ('core:purchase_create', {}),
        ('core:purchase_update', {'pk': 1}),
        ('core:purchase_delete', {'pk': 1}),
        ('core:recipe_create', {}),
        ('core:recipe_update', {'pk': 1}),
        ('core:recipe_delete', {'pk': 1}),
        ('core:production_create', {}),
        ('core:production_update', {'pk': 1}),
        ('core:production_delete', {'pk': 1}),
        ('core:expense_create', {}),
        ('core:expense_update', {'pk': 1}),
        ('core:expense_delete', {'pk': 1}),
        ('core:revenue_create', {}),
        ('core:revenue_update', {'pk': 1}),
        ('core:revenue_delete', {'pk': 1}),
    )

    @classmethod
    def setUpTestData(cls):
        cls.password = token_urlsafe(32)
        cls.user = get_user_model().objects.create_user(
            username='lucra-auth-test',
            password=cls.password,
        )

    def assert_login_redirect(self, response, requested_path):
        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, reverse('login'))
        self.assertEqual(
            parse_qs(urlsplit(response.url).query).get('next'),
            [requested_path],
        )

    def test_anonymous_user_can_access_public_landing_page(self):
        response = self.client.get(reverse('core:landing'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Organize a rotina do seu negócio')
        self.assertContains(response, reverse('login'))
        self.assertContains(response, 'Não há cadastro público')

    def test_authenticated_user_at_root_is_redirected_to_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('core:landing'))

        self.assertRedirects(response, reverse('core:dashboard'))

    def test_anonymous_requests_to_all_core_routes_redirect_to_login(self):
        for route_name, kwargs in self.protected_routes:
            with self.subTest(route=route_name, kwargs=kwargs):
                requested_path = reverse(route_name, kwargs=kwargs)
                response = self.client.get(requested_path)
                self.assert_login_redirect(response, requested_path)

    def test_anonymous_post_cannot_reach_write_views(self):
        for route_name, kwargs in self.write_routes:
            with self.subTest(route=route_name, kwargs=kwargs):
                requested_path = reverse(route_name, kwargs=kwargs)
                response = self.client.post(requested_path, {})
                self.assert_login_redirect(response, requested_path)

    def test_authenticated_user_can_access_module_lists(self):
        self.client.force_login(self.user)

        for route_name in (
            'core:dashboard',
            'core:product_list',
            'core:ingredient_list',
            'core:purchase_list',
            'core:recipe_list',
            'core:production_list',
            'core:expense_list',
            'core:revenue_list',
            'core:reports',
        ):
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)

    def test_valid_login_always_redirects_to_dashboard(self):
        response = self.client.post(
            reverse('login'),
            {
                'username': self.user.username,
                'password': self.password,
                'next': reverse('core:expense_list'),
            },
        )

        self.assertRedirects(
            response,
            reverse('core:dashboard'),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            int(self.client.session['_auth_user_id']),
            self.user.pk,
        )

    def test_invalid_login_shows_generic_error(self):
        response = self.client.post(
            reverse('login'),
            {
                'username': self.user.username,
                'password': 'invalid-password',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Usuário ou senha incorretos')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_authenticated_user_visiting_login_is_sent_to_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('login'))

        self.assertRedirects(
            response,
            reverse('core:dashboard'),
            fetch_redirect_response=False,
        )

    def test_logout_is_post_only_and_ends_the_session(self):
        self.client.force_login(self.user)

        get_response = self.client.get(reverse('logout'))
        self.assertEqual(get_response.status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

        post_response = self.client.post(reverse('logout'))
        self.assertRedirects(
            post_response,
            reverse('login'),
            fetch_redirect_response=False,
        )
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.get(reverse('core:dashboard'))
        csrf_token = response.cookies['csrftoken'].value

        rejected = csrf_client.post(reverse('logout'))
        self.assertEqual(rejected.status_code, 403)

        accepted = csrf_client.post(
            reverse('logout'),
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 302)
        self.assertNotIn('_auth_user_id', csrf_client.session)

    def test_admin_login_remains_available(self):
        response = self.client.get(reverse('admin:login'))

        self.assertEqual(response.status_code, 200)


class DailyRevenueMultipleEntriesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='lucra-revenue-test',
            password=token_urlsafe(32),
        )

    def setUp(self):
        self.client.force_login(self.user)

    def create_revenue(self, revenue_date, cash, pix, card):
        return DailyRevenue.objects.create(
            revenue_date=revenue_date,
            cash_amount=Decimal(cash),
            pix_amount=Decimal(pix),
            card_amount=Decimal(card),
        )

    def test_create_accepts_multiple_entries_on_the_same_date(self):
        create_url = reverse('core:revenue_create')
        revenue_date = '2026-11-25'

        for cash_amount, pix_amount, card_amount in (
            ('10.00', '0.00', '0.00'),
            ('0.00', '20.00', '0.00'),
        ):
            response = self.client.post(create_url, {
                'revenue_date': revenue_date,
                'cash_amount': cash_amount,
                'pix_amount': pix_amount,
                'card_amount': card_amount,
                'notes': '',
            })
            self.assertEqual(response.status_code, 302)

        self.assertEqual(
            DailyRevenue.objects.filter(
                revenue_date=date(2026, 11, 25)
            ).count(),
            2,
        )

    def test_list_calculates_daily_and_general_totals(self):
        self.create_revenue(date(2026, 11, 25), '10.00', '2.50', '0.00')
        self.create_revenue(date(2026, 11, 25), '0.00', '7.50', '20.00')
        self.create_revenue(date(2026, 11, 24), '5.00', '0.00', '15.00')

        response = self.client.get(reverse('core:revenue_list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['revenue_entries_count'], 3)
        self.assertEqual(response.context['revenue_days_count'], 2)
        self.assertEqual(response.context['total_cash'], Decimal('15.00'))
        self.assertEqual(response.context['total_pix'], Decimal('10.00'))
        self.assertEqual(response.context['total_card'], Decimal('35.00'))
        self.assertEqual(response.context['total_revenue'], Decimal('60.00'))

        daily_revenues = response.context['daily_revenues']
        self.assertEqual(daily_revenues[0]['revenue_date'], date(2026, 11, 25))
        self.assertEqual(daily_revenues[0]['cash_total'], Decimal('10.00'))
        self.assertEqual(daily_revenues[0]['pix_total'], Decimal('10.00'))
        self.assertEqual(daily_revenues[0]['card_total'], Decimal('20.00'))
        self.assertEqual(daily_revenues[0]['total_amount'], Decimal('40.00'))
        self.assertEqual(len(daily_revenues[0]['revenues']), 2)
        self.assertEqual(
            {revenue.total_amount for revenue in daily_revenues[0]['revenues']},
            {Decimal('12.50'), Decimal('27.50')},
        )
        self.assertEqual(daily_revenues[1]['total_amount'], Decimal('20.00'))

        for revenue in daily_revenues[0]['revenues']:
            self.assertContains(
                response,
                reverse('core:revenue_update', kwargs={'pk': revenue.pk}),
            )
            self.assertContains(
                response,
                reverse('core:revenue_delete', kwargs={'pk': revenue.pk}),
            )

        response_text = ' '.join(response.content.decode().split())
        self.assertIn(
            '3 lançamentos · 2 dias com faturamento',
            response_text,
        )
        self.assertRegex(response_text, r'R\$\s*15[,.]00')
        self.assertRegex(response_text, r'R\$\s*10[,.]00')
        self.assertRegex(response_text, r'R\$\s*35[,.]00')
        self.assertRegex(response_text, r'R\$\s*40[,.]00')
        self.assertRegex(response_text, r'R\$\s*60[,.]00')
        self.assertRegex(response_text, r'R\$\s*12[,.]50')
        self.assertRegex(response_text, r'R\$\s*27[,.]50')
        self.assertContains(response, 'Subtotal do dia')
        self.assertContains(response, 'Total do lançamento')

        dashboard_response = self.client.get(reverse('core:dashboard'))
        self.assertEqual(
            dashboard_response.context['total_revenue'],
            Decimal('60.00'),
        )

    def test_editing_one_entry_does_not_change_other_entries(self):
        revenue_date = date(2026, 11, 25)
        edited = self.create_revenue(revenue_date, '10.00', '2.00', '0.00')
        unchanged = self.create_revenue(
            revenue_date,
            '3.00',
            '4.00',
            '5.00',
        )

        response = self.client.post(
            reverse('core:revenue_update', kwargs={'pk': edited.pk}),
            {
                'revenue_date': '2026-11-25',
                'cash_amount': '50.00',
                'pix_amount': '0.00',
                'card_amount': '0.00',
                'notes': '',
            },
        )

        self.assertEqual(response.status_code, 302)
        edited.refresh_from_db()
        unchanged.refresh_from_db()

        self.assertEqual(edited.cash_amount, Decimal('50.00'))
        self.assertEqual(edited.pix_amount, Decimal('0.00'))
        self.assertEqual(unchanged.cash_amount, Decimal('3.00'))
        self.assertEqual(unchanged.pix_amount, Decimal('4.00'))
        self.assertEqual(unchanged.card_amount, Decimal('5.00'))
        self.assertEqual(DailyRevenue.objects.count(), 2)

    def test_deleting_one_entry_does_not_change_other_entries(self):
        revenue_date = date(2026, 11, 25)
        to_delete = self.create_revenue(
            revenue_date,
            '10.00',
            '2.00',
            '0.00',
        )
        remaining = self.create_revenue(
            revenue_date,
            '3.00',
            '4.00',
            '5.00',
        )

        response = self.client.post(
            reverse('core:revenue_delete', kwargs={'pk': to_delete.pk})
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            DailyRevenue.objects.filter(pk=to_delete.pk).exists()
        )
        remaining.refresh_from_db()
        self.assertEqual(remaining.cash_amount, Decimal('3.00'))
        self.assertEqual(remaining.pix_amount, Decimal('4.00'))
        self.assertEqual(remaining.card_amount, Decimal('5.00'))
        self.assertEqual(DailyRevenue.objects.count(), 1)


class UnitAndCostTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='lucra-unit-cost-test',
            password=token_urlsafe(32),
        )

    def setUp(self):
        self.client.force_login(self.user)

    def create_ingredient(self, name='Farinha', unit='g'):
        return Ingredient.objects.create(name=name, unit=unit)

    def create_purchase(
        self,
        ingredient,
        package_quantity='1.000',
        content_per_package='1000.000',
        content_unit='g',
        total_price='10.00',
    ):
        return IngredientPurchase.objects.create(
            ingredient=ingredient,
            package_quantity=Decimal(package_quantity),
            package_description='Pacote',
            content_per_package=Decimal(content_per_package),
            content_unit=content_unit,
            total_price=Decimal(total_price),
            purchased_at=date(2026, 11, 25),
        )

    def create_recipe(
        self,
        ingredient,
        quantity='1.000',
        yield_quantity='1.000',
        yield_unit='un',
        name='Receita',
    ):
        recipe = Recipe.objects.create(
            name=name,
            yield_quantity=Decimal(yield_quantity),
            yield_unit=yield_unit,
        )
        RecipeIngredient.objects.create(
            recipe=recipe,
            ingredient=ingredient,
            quantity=Decimal(quantity),
        )
        return recipe

    def create_product(self, recipe, name='Produto', quantity='1.000'):
        product = Product.objects.create(
            name=name,
            selling_price=Decimal('20.00'),
        )
        ProductRecipe.objects.create(
            product=product,
            recipe=recipe,
            quantity_per_product=Decimal(quantity),
        )
        return product

    def test_purchase_units_normalize_to_the_ingredient_base_unit(self):
        mass = self.create_ingredient('Farinha', 'g')
        volume = self.create_ingredient('Leite', 'ml')
        count = self.create_ingredient('Ovos', 'un')

        mass_purchase = self.create_purchase(
            mass,
            package_quantity='2.000',
            content_per_package='5.000',
            content_unit='kg',
            total_price='50.00',
        )
        volume_purchase = self.create_purchase(
            volume,
            content_per_package='0.500',
            content_unit='L',
            total_price='4.00',
        )
        count_purchase = self.create_purchase(
            count,
            package_quantity='2.000',
            content_per_package='0.500',
            content_unit='un',
            total_price='3.00',
        )

        self.assertEqual(mass_purchase.total_quantity, Decimal('10000.000'))
        self.assertEqual(volume_purchase.total_quantity, Decimal('500.000'))
        self.assertEqual(count_purchase.total_quantity, Decimal('1.000'))
        self.assertEqual(mass_purchase.unit_price, Decimal('0.005'))

    def test_purchase_search_filters_by_ingredient_and_preserves_query(self):
        flour = self.create_ingredient('Farinha de trigo')
        rice = self.create_ingredient('Arroz')
        self.create_purchase(flour)
        self.create_purchase(rice)

        response = self.client.get(
            reverse('core:purchase_list'),
            {'q': 'farinha'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Farinha de trigo')
        self.assertNotContains(response, 'Arroz')
        self.assertContains(response, 'value="farinha"')

    def test_ingredient_search_preserves_query_after_filtering(self):
        self.create_ingredient('Farinha de trigo')
        self.create_ingredient('Arroz')

        response = self.client.get(
            reverse('core:ingredient_list'),
            {'q': 'farinha'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Farinha de trigo')
        self.assertNotContains(response, 'Arroz')
        self.assertContains(response, 'value="farinha"')

    def test_date_inputs_render_iso_values_and_accept_iso_dates(self):
        date_value = date(2026, 11, 25)
        date_forms = (
            (IngredientPurchaseForm(), 'purchased_at'),
            (ProductionForm(), 'production_date'),
            (ExpenseForm(), 'expense_date'),
            (DailyRevenueForm(), 'revenue_date'),
        )

        for form, field_name in date_forms:
            with self.subTest(field=field_name):
                form.initial[field_name] = date_value
                rendered_field = str(form[field_name])
                self.assertIn('type="date"', rendered_field)
                self.assertIn('value="2026-11-25"', rendered_field)

        revenue_form = DailyRevenueForm(data={
            'revenue_date': '2026-11-25',
            'cash_amount': '10.00',
            'pix_amount': '0.00',
            'card_amount': '0.00',
            'notes': '',
        })
        self.assertTrue(revenue_form.is_valid(), revenue_form.errors)

    def test_incompatible_purchase_dimension_is_rejected_by_model_and_form(self):
        ingredient = self.create_ingredient('Farinha', 'g')
        purchase_data = {
            'ingredient': ingredient.pk,
            'package_quantity': '1.000',
            'package_description': 'Garrafa',
            'content_per_package': '1.000',
            'content_unit': 'L',
            'total_price': '10.00',
            'purchased_at': '2026-11-25',
        }

        form = IngredientPurchaseForm(data=purchase_data)
        self.assertFalse(form.is_valid())
        self.assertIn('content_unit', form.errors)

        with self.assertRaises(ValidationError):
            self.create_purchase(
                ingredient,
                content_per_package='1.000',
                content_unit='L',
            )

        self.assertFalse(ingredient.purchases.exists())

    def test_new_or_confirmed_purchase_cannot_be_saved_without_a_unit(self):
        ingredient = self.create_ingredient()

        with self.assertRaises(ValidationError):
            self.create_purchase(ingredient, content_unit=None)

        purchase = self.create_purchase(ingredient)
        purchase.content_unit = None

        with self.assertRaises(ValidationError):
            purchase.save()

        purchase.refresh_from_db()
        self.assertEqual(purchase.content_unit, 'g')

    def test_ingredient_base_unit_is_immutable_after_creation(self):
        ingredient = self.create_ingredient('Farinha', 'g')
        form = IngredientForm(instance=ingredient)
        self.assertTrue(form.fields['unit'].disabled)

        ingredient.unit = 'ml'
        with self.assertRaises(ValidationError):
            ingredient.save()

        ingredient.refresh_from_db()
        self.assertEqual(ingredient.unit, 'g')

    def test_weighted_average_uses_all_confirmed_normalized_purchases(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            package_quantity='2.000',
            content_per_package='5.000',
            content_unit='kg',
            total_price='50.00',
        )
        self.create_purchase(
            ingredient,
            content_per_package='1000.000',
            content_unit='g',
            total_price='15.00',
        )

        expected_average = Decimal('65.00') / Decimal('11000.000')
        self.assertEqual(ingredient.average_unit_cost, expected_average)

        recipe = self.create_recipe(
            ingredient,
            quantity='1000.000',
            yield_quantity='2000.000',
            yield_unit='g',
        )
        product = self.create_product(
            recipe,
            quantity='100.000',
        )

        self.assertEqual(
            recipe.total_cost,
            Decimal('1000.000') * expected_average,
        )
        self.assertEqual(
            recipe.cost_per_yield_unit,
            recipe.total_cost / Decimal('2000.000'),
        )
        self.assertEqual(
            product.production_cost,
            recipe.cost_per_yield_unit * Decimal('100.000'),
        )

    def test_legacy_pending_purchase_is_excluded_and_displayed_as_incomplete(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            content_per_package='1000.000',
            content_unit='g',
            total_price='10.00',
        )
        pending = self.create_purchase(
            ingredient,
            content_per_package='500.000',
            content_unit='g',
            total_price='20.00',
        )
        IngredientPurchase.objects.filter(pk=pending.pk).update(
            content_unit=None
        )
        pending.refresh_from_db()

        self.assertIsNone(pending.total_quantity)
        self.assertIsNone(pending.unit_price)
        self.assertEqual(ingredient.average_unit_cost, Decimal('0.01'))
        self.assertTrue(ingredient.has_pending_purchases)

        pending_form = IngredientPurchaseForm(
            data={
                'ingredient': ingredient.pk,
                'package_quantity': '1.000',
                'package_description': 'Pacote',
                'content_per_package': '500.000',
                'content_unit': '',
                'total_price': '20.00',
                'purchased_at': '2026-11-25',
            },
            instance=pending,
        )
        self.assertFalse(pending_form.is_valid())
        self.assertIn('content_unit', pending_form.errors)

        recipe = self.create_recipe(
            ingredient,
            quantity='100.000',
            name='Receita incompleta',
        )
        self.create_product(recipe, name='Produto incompleto')

        purchase_response = self.client.get(reverse('core:purchase_list'))
        self.assertContains(purchase_response, 'sem unidade confirmada')
        self.assertContains(purchase_response, 'fora do custo médio')

        ingredient_response = self.client.get(
            reverse('core:ingredient_list')
        )
        self.assertContains(
            ingredient_response,
            'Há compras sem unidade confirmada fora desta média.',
        )

        recipe_response = self.client.get(reverse('core:recipe_list'))
        self.assertContains(
            recipe_response,
            'Custo parcial — média exclui compras pendentes',
        )

        product_response = self.client.get(reverse('core:product_list'))
        self.assertContains(
            product_response,
            'Custo parcial — média exclui compras pendentes',
        )

    def test_deleting_a_purchase_removes_it_from_the_weighted_average(self):
        ingredient = self.create_ingredient()
        purchase_to_delete = self.create_purchase(
            ingredient,
            content_per_package='1000.000',
            content_unit='g',
            total_price='10.00',
        )
        self.create_purchase(
            ingredient,
            content_per_package='500.000',
            content_unit='g',
            total_price='20.00',
        )
        self.assertEqual(
            ingredient.average_unit_cost,
            Decimal('30.00') / Decimal('1500.000'),
        )

        purchase_to_delete.delete()

        self.assertEqual(ingredient.average_unit_cost, Decimal('0.04'))

    def test_fractional_recipe_quantity_is_valid_for_count_units(self):
        ingredient = self.create_ingredient('Ovos', 'un')
        self.create_purchase(
            ingredient,
            content_per_package='12.000',
            content_unit='un',
            total_price='6.00',
        )

        recipe = self.create_recipe(
            ingredient,
            quantity='0.500',
            yield_unit='un',
        )

        self.assertEqual(
            recipe.ingredients.get().quantity,
            Decimal('0.500'),
        )
        self.assertEqual(recipe.total_cost, Decimal('0.25'))

    def test_legacy_unit_migration_scales_recipe_quantities_only(self):
        mass = self.create_ingredient('Farinha', 'g')
        volume = self.create_ingredient('Leite', 'ml')
        mass_purchase = self.create_purchase(
            mass,
            content_per_package='1000.000',
            content_unit='g',
            total_price='10.00',
        )
        volume_purchase = self.create_purchase(
            volume,
            content_per_package='1000.000',
            content_unit='ml',
            total_price='4.00',
        )
        mass_recipe = self.create_recipe(
            mass,
            quantity='2.500',
            name='Receita de massa',
        )
        volume_recipe = self.create_recipe(
            volume,
            quantity='0.250',
            name='Receita de volume',
        )
        IngredientPurchase.objects.filter(
            pk=mass_purchase.pk
        ).update(content_unit=None)
        Ingredient.objects.filter(pk=mass.pk).update(unit='kg')
        Ingredient.objects.filter(pk=volume.pk).update(unit='l')

        migration = import_module(
            'core.migrations.0009_normalize_legacy_ingredient_units'
        )
        migration.normalize_legacy_units(
            django_apps,
            SimpleNamespace(connection=connection),
        )

        mass.refresh_from_db()
        volume.refresh_from_db()
        mass_purchase.refresh_from_db()
        volume_purchase.refresh_from_db()
        self.assertEqual(mass.unit, 'g')
        self.assertEqual(volume.unit, 'ml')
        self.assertEqual(
            mass_recipe.ingredients.get().quantity,
            Decimal('2500.000'),
        )
        self.assertEqual(
            volume_recipe.ingredients.get().quantity,
            Decimal('250.000'),
        )
        self.assertIsNone(mass_purchase.content_unit)
        self.assertEqual(volume_purchase.content_unit, 'ml')
        self.assertTrue(mass.has_pending_purchases)
        self.assertIsNone(mass.average_unit_cost)

    def test_legacy_unit_migration_rejects_quantities_that_would_overflow(self):
        ingredient = self.create_ingredient()
        recipe = self.create_recipe(
            ingredient,
            quantity='999999999.999',
            name='Receita no limite',
        )
        Ingredient.objects.filter(pk=ingredient.pk).update(unit='kg')

        migration = import_module(
            'core.migrations.0009_normalize_legacy_ingredient_units'
        )

        with self.assertRaises(RuntimeError):
            migration.normalize_legacy_units(
                django_apps,
                SimpleNamespace(connection=connection),
            )

        ingredient.refresh_from_db()
        self.assertEqual(ingredient.unit, 'kg')
        self.assertEqual(
            recipe.ingredients.get().quantity,
            Decimal('999999999.999'),
        )

    def test_existing_production_snapshots_survive_price_and_recipe_changes(self):
        ingredient = self.create_ingredient()
        purchase = self.create_purchase(
            ingredient,
            content_per_package='3.000',
            content_unit='g',
            total_price='1.00',
        )
        recipe = self.create_recipe(
            ingredient,
            quantity='1.000',
            yield_quantity='1.000',
        )
        product = self.create_product(recipe)
        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )
        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=3,
        )
        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('0.333333333333'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('1.00'))

        purchase.total_price = Decimal('2.00')
        purchase.save()
        item.produced_quantity = 6
        item.save()
        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('0.333333333333'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('2.00'))

        recipe_ingredient = recipe.ingredients.get()
        recipe_ingredient.quantity = Decimal('2.000')
        recipe_ingredient.save()
        item.refresh_from_db()
        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('0.333333333333'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('2.00'))
        self.assertEqual(
            product.production_cost,
            Decimal('4') / Decimal('3'),
        )

    def test_changing_production_product_refreshes_only_that_snapshot(self):
        ingredient_a = self.create_ingredient('A', 'g')
        self.create_purchase(
            ingredient_a,
            content_per_package='1.000',
            content_unit='g',
            total_price='10.00',
        )
        product_a = self.create_product(
            self.create_recipe(ingredient_a, name='Receita A'),
            name='Produto A',
        )

        ingredient_b = self.create_ingredient('B', 'g')
        self.create_purchase(
            ingredient_b,
            content_per_package='3.000',
            content_unit='g',
            total_price='1.00',
        )
        product_b = self.create_product(
            self.create_recipe(ingredient_b, name='Receita B'),
            name='Produto B',
        )

        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )
        item = ProductionItem.objects.create(
            production=production,
            product=product_a,
            produced_quantity=2,
        )
        item.product = product_b
        item.save()

        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('0.333333333333'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('0.67'))

    def test_product_without_calculable_cost_cannot_replace_snapshot(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            content_per_package='1.000',
            content_unit='g',
            total_price='10.00',
        )
        product = self.create_product(
            self.create_recipe(ingredient),
            name='Produto com custo',
        )
        product_without_cost = Product.objects.create(
            name='Produto sem custo',
            selling_price=Decimal('30.00'),
        )
        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )
        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=2,
        )
        original_cost = item.unit_cost_snapshot

        item.product = product_without_cost
        with self.assertRaises(ValidationError):
            item.save()

        item.refresh_from_db()
        self.assertEqual(item.product_id, product.pk)
        self.assertEqual(item.unit_cost_snapshot, original_cost)
        self.assertEqual(item.total_cost_snapshot, Decimal('20.00'))

    def test_production_edit_view_rejects_product_without_cost(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            content_per_package='1.000',
            content_unit='g',
            total_price='10.00',
        )
        product = self.create_product(
            self.create_recipe(ingredient),
            name='Produto original',
        )
        product_without_cost = Product.objects.create(
            name='Produto sem custo na view',
            selling_price=Decimal('30.00'),
        )
        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )
        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=2,
        )

        response = self.client.post(
            reverse(
                'core:production_update',
                kwargs={'pk': production.pk},
            ),
            {
                'production_date': '2026-11-25',
                'notes': '',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '1',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-id': str(item.pk),
                'items-0-production': str(production.pk),
                'items-0-product': str(product_without_cost.pk),
                'items-0-produced_quantity': '2',
                'items-0-discarded_quantity': '0',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'não possui custo calculável')
        item.refresh_from_db()
        self.assertEqual(item.product_id, product.pk)
        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('10.0000000000000000'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('20.00'))

    def test_snapshot_stores_twelve_decimals_and_total_rounds_half_up(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            content_per_package='2.000',
            content_unit='g',
            total_price='2.01',
        )
        product = self.create_product(
            self.create_recipe(ingredient),
            name='Produto arredondado',
        )
        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )

        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=1,
        )

        self.assertEqual(
            item.unit_cost_snapshot,
            Decimal('1.005000000000'),
        )
        self.assertEqual(item.total_cost_snapshot, Decimal('1.01'))

    def test_production_total_uses_unrounded_unit_cost(self):
        ingredient = self.create_ingredient()
        self.create_purchase(
            ingredient,
            content_per_package='20408.163',
            content_unit='g',
            total_price='0.01',
        )
        product = self.create_product(
            self.create_recipe(ingredient),
            name='Produto de baixo custo',
        )
        production = Production.objects.create(
            production_date=date(2026, 11, 25)
        )

        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=10205,
        )

        original_unit_cost = item.unit_cost_snapshot
        self.assertEqual(
            item.unit_cost_snapshot,
            product.production_cost.quantize(
                Decimal('0.000000000001'),
            ),
        )
        self.assertNotEqual(item.unit_cost_snapshot, Decimal('0.000000'))
        self.assertEqual(item.total_cost_snapshot, Decimal('0.01'))

        purchase = ingredient.purchases.get()
        purchase.total_price = Decimal('0.02')
        purchase.save()
        item.produced_quantity = 10206
        item.save()
        self.assertEqual(item.unit_cost_snapshot, original_unit_cost)
        self.assertEqual(item.total_cost_snapshot, Decimal('0.01'))

        item.discarded_quantity = 1
        item.save()
        self.assertEqual(item.total_cost_snapshot, Decimal('0.01'))


class ReportsViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='lucra-reports-test',
            password=token_urlsafe(32),
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.reports_url = reverse('core:reports')

    def create_revenue(self, revenue_date, cash, pix, card):
        return DailyRevenue.objects.create(
            revenue_date=revenue_date,
            cash_amount=Decimal(cash),
            pix_amount=Decimal(pix),
            card_amount=Decimal(card),
        )

    def create_expense(
        self,
        expense_date,
        amount,
        category=Expense.Category.OTHER,
        payment_method=Expense.PaymentMethod.CASH,
    ):
        return Expense.objects.create(
            description='Despesa de teste',
            category=category,
            amount=Decimal(amount),
            expense_date=expense_date,
            payment_method=payment_method,
        )

    def create_costed_product(
        self,
        name='Bolo',
        ingredient_name='Farinha',
        purchase_price='10.00',
        content_per_package='1000.000',
        recipe_quantity='100.000',
        yield_quantity='10.000',
        quantity_per_product='2.000',
    ):
        ingredient = Ingredient.objects.create(
            name=ingredient_name,
            unit='g',
        )
        purchase = IngredientPurchase.objects.create(
            ingredient=ingredient,
            package_quantity=Decimal('1.000'),
            package_description='Pacote',
            content_per_package=Decimal(content_per_package),
            content_unit='g',
            total_price=Decimal(purchase_price),
            purchased_at=date(2020, 1, 1),
        )
        recipe = Recipe.objects.create(
            name=f'Receita de {name}',
            yield_quantity=Decimal(yield_quantity),
            yield_unit='g',
        )
        RecipeIngredient.objects.create(
            recipe=recipe,
            ingredient=ingredient,
            quantity=Decimal(recipe_quantity),
        )
        product = Product.objects.create(
            name=name,
            selling_price=Decimal('20.00'),
        )
        ProductRecipe.objects.create(
            product=product,
            recipe=recipe,
            quantity_per_product=Decimal(quantity_per_product),
        )
        return ingredient, purchase, recipe, product

    def create_production_item(
        self,
        product,
        production_date,
        produced_quantity=10,
        discarded_quantity=0,
    ):
        production = Production.objects.create(
            production_date=production_date,
        )
        return ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=produced_quantity,
            discarded_quantity=discarded_quantity,
        )

    def test_default_period_and_empty_periods_are_explicit(self):
        default_response = self.client.get(self.reports_url)
        today = timezone.localdate()
        self.assertEqual(default_response.status_code, 200)
        self.assertEqual(
            default_response.context['reports']['period_label'],
            f'{today.replace(day=1):%d/%m/%Y} a {today:%d/%m/%Y}',
        )
        self.assertContains(default_response, 'mês atual até hoje')

        response = self.client.get(self.reports_url, {
            'start_date': '2026-03-01',
            'end_date': '2026-03-31',
        })
        report = response.context['reports']
        self.assertEqual(report['revenue']['total'], Decimal('0.00'))
        self.assertEqual(report['expenses']['total'], Decimal('0.00'))
        self.assertEqual(
            report['production']['historical_cost'],
            Decimal('0.00'),
        )
        self.assertEqual(report['revenue']['by_day'], [])
        self.assertEqual(report['expenses']['categories'], [])
        self.assertEqual(report['production']['products'], [])

        all_history_response = self.client.get(self.reports_url, {
            'start_date': '',
            'end_date': '',
        })
        self.assertEqual(
            all_history_response.context['reports']['period_label'],
            'Todo o histórico',
        )

    def test_reversed_date_range_is_reported_without_calculating_totals(self):
        response = self.client.get(self.reports_url, {
            'start_date': '2026-04-30',
            'end_date': '2026-04-01',
        })

        self.assertIsNone(response.context['reports'])
        self.assertContains(
            response,
            'A data inicial não pode ser posterior à data final.',
        )

    def test_inclusive_dates_and_multiple_revenue_entries_are_aggregated(self):
        self.create_revenue(date(2026, 4, 1), '10.00', '2.00', '1.00')
        self.create_revenue(date(2026, 4, 1), '3.00', '5.00', '4.00')
        self.create_revenue(date(2026, 3, 31), '100.00', '0.00', '0.00')
        self.create_revenue(date(2026, 4, 2), '100.00', '0.00', '0.00')
        self.create_expense(
            date(2026, 4, 1),
            '7.00',
            category=Expense.Category.STAFF,
            payment_method=Expense.PaymentMethod.CASH,
        )
        self.create_expense(
            date(2026, 4, 1),
            '11.00',
            category=Expense.Category.GAS,
            payment_method=Expense.PaymentMethod.PIX,
        )
        self.create_expense(
            date(2026, 3, 31),
            '90.00',
            category=Expense.Category.STAFF,
        )

        response = self.client.get(self.reports_url, {
            'start_date': '2026-04-01',
            'end_date': '2026-04-01',
        })
        report = response.context['reports']

        self.assertEqual(report['revenue']['entry_count'], 2)
        self.assertEqual(report['revenue']['day_count'], 1)
        self.assertEqual(report['revenue']['total'], Decimal('25.00'))
        self.assertEqual(
            {
                row['label']: row['amount']
                for row in report['revenue']['method_totals']
            },
            {
                'Dinheiro': Decimal('13.00'),
                'Pix': Decimal('7.00'),
                'Cartão': Decimal('5.00'),
            },
        )
        self.assertEqual(
            report['revenue']['by_day'][0]['total_amount'],
            Decimal('25.00'),
        )
        self.assertEqual(report['expenses']['entry_count'], 2)
        self.assertEqual(report['expenses']['total'], Decimal('18.00'))
        self.assertEqual(
            {
                row['label']: (row['total'], row['entry_count'])
                for row in report['expenses']['categories']
            },
            {
                'Funcionários': (Decimal('7.00'), 1),
                'Gás': (Decimal('11.00'), 1),
            },
        )
        self.assertEqual(report['balance'], Decimal('7.00'))

    def test_payment_and_category_filters_apply_to_their_records(self):
        self.create_revenue(date(2026, 5, 5), '12.00', '30.00', '40.00')
        self.create_expense(
            date(2026, 5, 5),
            '8.00',
            category=Expense.Category.STAFF,
            payment_method=Expense.PaymentMethod.CASH,
        )
        self.create_expense(
            date(2026, 5, 5),
            '20.00',
            category=Expense.Category.GAS,
            payment_method=Expense.PaymentMethod.CASH,
        )
        self.create_expense(
            date(2026, 5, 5),
            '50.00',
            category=Expense.Category.STAFF,
            payment_method=Expense.PaymentMethod.PIX,
        )

        response = self.client.get(self.reports_url, {
            'start_date': '2026-05-05',
            'end_date': '2026-05-05',
            'expense_category': Expense.Category.STAFF,
            'payment_method': Expense.PaymentMethod.CASH,
        })
        report = response.context['reports']

        self.assertEqual(report['revenue']['total'], Decimal('12.00'))
        self.assertEqual(
            report['revenue']['method_totals'],
            [{'label': 'Dinheiro', 'amount': Decimal('12.00')}],
        )
        self.assertEqual(report['expenses']['total'], Decimal('8.00'))
        self.assertEqual(report['expenses']['entry_count'], 1)
        self.assertEqual(
            [row['label'] for row in report['expenses']['categories']],
            ['Funcionários'],
        )

        unsupported_response = self.client.get(self.reports_url, {
            'start_date': '2026-05-05',
            'end_date': '2026-05-05',
            'payment_method': Expense.PaymentMethod.TRANSFER,
        })
        unsupported_report = unsupported_response.context['reports']
        self.assertFalse(unsupported_report['revenue']['method_supported'])
        self.assertIsNone(unsupported_report['revenue']['total'])
        self.assertIsNone(unsupported_report['balance'])
        response_text = ' '.join(
            unsupported_response.content.decode().split()
        )
        self.assertIn(
            'não é registrada no faturamento.',
            response_text,
        )

    def test_production_uses_historical_snapshots_and_includes_inactive_products(self):
        ingredient, purchase, recipe, product = self.create_costed_product()
        item = self.create_production_item(
            product,
            date(2026, 6, 10),
            produced_quantity=10,
            discarded_quantity=3,
        )
        product.is_active = False
        product.save(update_fields=['is_active'])
        original_unit_snapshot = item.unit_cost_snapshot
        original_total_snapshot = item.total_cost_snapshot

        purchase.total_price = Decimal('20.00')
        purchase.save()

        response = self.client.get(self.reports_url, {
            'start_date': '2026-06-10',
            'end_date': '2026-06-10',
        })
        report = response.context['reports']
        production = report['production']
        product_row = production['products'][0]
        current_product_row = next(
            row
            for row in report['costs']['products']
            if row['product'].pk == product.pk
        )

        self.assertEqual(item.unit_cost_snapshot, original_unit_snapshot)
        self.assertEqual(item.total_cost_snapshot, original_total_snapshot)
        self.assertEqual(production['historical_cost'], Decimal('2.00'))
        self.assertEqual(production['discarded_cost'], Decimal('0.60'))
        self.assertEqual(product_row['produced_quantity'], 10)
        self.assertEqual(product_row['discarded_quantity'], 3)
        self.assertFalse(product_row['product'].is_active)
        self.assertEqual(product_row['historical_cost'], Decimal('2.00'))
        self.assertEqual(product_row['discarded_cost'], Decimal('0.60'))
        self.assertEqual(
            current_product_row['unit_cost'],
            product.production_cost,
        )
        self.assertNotEqual(
            current_product_row['unit_cost'],
            item.unit_cost_snapshot,
        )

    def test_current_costs_match_model_estimates_without_join_duplication(self):
        ingredient, purchase, recipe, product = self.create_costed_product()
        second_ingredient = Ingredient.objects.create(
            name='Leite',
            unit='ml',
        )
        IngredientPurchase.objects.create(
            ingredient=second_ingredient,
            package_quantity=Decimal('1.000'),
            package_description='Garrafa',
            content_per_package=Decimal('1000.000'),
            content_unit='ml',
            total_price=Decimal('20.00'),
            purchased_at=date(2020, 1, 1),
        )
        second_recipe = Recipe.objects.create(
            name='Cobertura',
            yield_quantity=Decimal('10.000'),
            yield_unit='ml',
        )
        RecipeIngredient.objects.create(
            recipe=second_recipe,
            ingredient=second_ingredient,
            quantity=Decimal('100.000'),
        )
        ProductRecipe.objects.create(
            product=product,
            recipe=second_recipe,
            quantity_per_product=Decimal('3.000'),
        )
        pending_purchase = IngredientPurchase.objects.create(
            ingredient=ingredient,
            package_quantity=Decimal('1.000'),
            package_description='Compra antiga',
            content_per_package=Decimal('500.000'),
            content_unit='g',
            total_price=Decimal('99.00'),
            purchased_at=date(2020, 1, 2),
        )
        IngredientPurchase.objects.filter(pk=pending_purchase.pk).update(
            content_unit=None
        )

        response = self.client.get(self.reports_url, {
            'start_date': '2026-07-01',
            'end_date': '2026-07-31',
            'product': str(product.pk),
            'ingredient': str(ingredient.pk),
        })
        report = response.context['reports']
        ingredient_row = report['costs']['ingredients'][0]
        recipe_rows = {
            row['recipe'].pk: row
            for row in report['costs']['recipes']
        }
        product_row = report['costs']['products'][0]

        self.assertEqual(len(report['costs']['ingredients']), 1)
        self.assertEqual(len(report['costs']['recipes']), 1)
        self.assertEqual(
            ingredient_row['unit_cost'],
            ingredient.average_unit_cost,
        )
        self.assertTrue(ingredient_row['has_pending_purchases'])
        self.assertTrue(report['costs']['has_pending_purchases'])
        self.assertEqual(report['costs']['pending_purchase_count'], 1)
        self.assertEqual(
            recipe_rows[recipe.pk]['total_cost'],
            recipe.total_cost,
        )
        self.assertEqual(
            recipe_rows[recipe.pk]['unit_cost'],
            recipe.cost_per_yield_unit,
        )
        self.assertEqual(product_row['unit_cost'], product.production_cost)
        self.assertEqual(product_row['unit_cost'], Decimal('0.80'))
        self.assertTrue(product_row['has_pending_purchases'])
        self.assertContains(response, 'não participa do custo médio')

    def test_combined_filters_limit_only_applicable_report_sections(self):
        ingredient, purchase, recipe, product = self.create_costed_product()
        other_ingredient, other_purchase, other_recipe, other_product = (
            self.create_costed_product(
                name='Torta',
                ingredient_name='Açúcar',
            )
        )
        self.create_revenue(date(2026, 8, 15), '15.00', '5.00', '0.00')
        self.create_expense(
            date(2026, 8, 15),
            '6.00',
            category=Expense.Category.STAFF,
            payment_method=Expense.PaymentMethod.CASH,
        )
        self.create_expense(
            date(2026, 8, 15),
            '9.00',
            category=Expense.Category.GAS,
            payment_method=Expense.PaymentMethod.CASH,
        )
        self.create_production_item(product, date(2026, 8, 15))
        self.create_production_item(other_product, date(2026, 8, 15))
        self.create_production_item(product, date(2026, 7, 31))

        response = self.client.get(self.reports_url, {
            'start_date': '2026-08-15',
            'end_date': '2026-08-15',
            'product': str(product.pk),
            'ingredient': str(ingredient.pk),
            'expense_category': Expense.Category.STAFF,
            'payment_method': Expense.PaymentMethod.CASH,
        })
        report = response.context['reports']

        self.assertEqual(report['revenue']['total'], Decimal('15.00'))
        self.assertEqual(report['expenses']['total'], Decimal('6.00'))
        self.assertEqual(
            [row['product'].pk for row in report['production']['products']],
            [product.pk],
        )
        self.assertEqual(
            [row['ingredient'].pk for row in report['costs']['ingredients']],
            [ingredient.pk],
        )
        self.assertEqual(
            [row['label'] for row in report['expenses']['categories']],
            ['Funcionários'],
        )
        self.assertEqual(
            report['production']['historical_cost'],
            Decimal('2.00'),
        )


class AdminPendingCostWarningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = get_user_model().objects.create_superuser(
            username='lucra-admin-cost-warning',
            email='lucra-admin-cost-warning@example.com',
            password=token_urlsafe(32),
        )

        cls.partial_ingredient = cls.create_ingredient(
            'Ingrediente parcial'
        )
        cls.create_purchase(cls.partial_ingredient, content_unit='g')
        cls.create_pending_purchase(cls.partial_ingredient)
        cls.partial_recipe = cls.create_recipe(
            cls.partial_ingredient,
            'Receita parcial',
        )
        cls.partial_product = cls.create_product(
            cls.partial_recipe,
            'Produto parcial',
        )

        cls.pending_ingredient = cls.create_ingredient(
            'Ingrediente pendente'
        )
        cls.create_pending_purchase(cls.pending_ingredient)
        cls.pending_recipe = cls.create_recipe(
            cls.pending_ingredient,
            'Receita pendente',
        )
        cls.pending_product = cls.create_product(
            cls.pending_recipe,
            'Produto pendente',
        )

    @classmethod
    def create_ingredient(cls, name):
        return Ingredient.objects.create(name=name, unit='g')

    @classmethod
    def create_purchase(cls, ingredient, content_unit):
        return IngredientPurchase.objects.create(
            ingredient=ingredient,
            package_quantity=Decimal('1.000'),
            package_description='Pacote',
            content_per_package=Decimal('1000.000'),
            content_unit=content_unit,
            total_price=Decimal('10.00'),
            purchased_at=date(2026, 11, 25),
        )

    @classmethod
    def create_pending_purchase(cls, ingredient):
        purchase = cls.create_purchase(ingredient, 'g')
        IngredientPurchase.objects.filter(pk=purchase.pk).update(
            content_unit=None
        )

    @classmethod
    def create_recipe(cls, ingredient, name):
        recipe = Recipe.objects.create(
            name=name,
            yield_quantity=Decimal('1.000'),
            yield_unit='un',
        )
        RecipeIngredient.objects.create(
            recipe=recipe,
            ingredient=ingredient,
            quantity=Decimal('1000.000'),
        )
        return recipe

    @classmethod
    def create_product(cls, recipe, name):
        product = Product.objects.create(
            name=name,
            selling_price=Decimal('20.00'),
        )
        ProductRecipe.objects.create(
            product=product,
            recipe=recipe,
            quantity_per_product=Decimal('1.000'),
        )
        return product

    def setUp(self):
        self.client.force_login(self.admin_user)

    def test_admin_changelists_mark_calculable_costs_as_partial(self):
        for route in (
            'admin:core_ingredient_changelist',
            'admin:core_recipe_changelist',
            'admin:core_product_changelist',
        ):
            response = self.client.get(reverse(route))
            self.assertContains(
                response,
                '(parcial: compras pendentes)',
            )

    def test_admin_changelists_explain_costs_without_confirmed_purchases(self):
        response = self.client.get(
            reverse('admin:core_ingredient_changelist')
        )
        self.assertContains(
            response,
            'Custo incompleto — compras pendentes',
        )

        for route in (
            'admin:core_recipe_changelist',
            'admin:core_product_changelist',
        ):
            response = self.client.get(reverse(route))
            self.assertContains(
                response,
                'Incompleto — compras pendentes',
            )


class ProductionItemSnapshotPrecisionMigrationTests(TransactionTestCase):
    migrate_from = ('core', '0009_normalize_legacy_ingredient_units')
    migrate_to = ('core', '0010_productionitem_unit_cost_snapshot_precision')

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state(
            [self.migrate_from]
        ).apps
        Product = old_apps.get_model('core', 'Product')
        Production = old_apps.get_model('core', 'Production')
        ProductionItem = old_apps.get_model('core', 'ProductionItem')

        product = Product.objects.create(
            name='Produto legado de migração',
            selling_price=Decimal('10.00'),
        )
        production = Production.objects.create(
            production_date=date(2026, 11, 25),
        )
        item = ProductionItem.objects.create(
            production=production,
            product=product,
            produced_quantity=2,
            discarded_quantity=0,
            unit_cost_snapshot=Decimal('1.234567'),
            total_cost_snapshot=Decimal('2.47'),
        )
        self.item_pk = item.pk

        MigrationExecutor(connection).migrate([self.migrate_to])

    def tearDown(self):
        try:
            MigrationExecutor(connection).migrate([self.migrate_to])
        finally:
            super().tearDown()

    def test_migration_preserves_existing_snapshot_values(self):
        new_apps = MigrationExecutor(connection).loader.project_state(
            [self.migrate_to]
        ).apps
        ProductionItem = new_apps.get_model('core', 'ProductionItem')
        item = ProductionItem.objects.get(pk=self.item_pk)

        self.assertEqual(item.unit_cost_snapshot, Decimal('1.234567'))
        self.assertEqual(item.total_cost_snapshot, Decimal('2.47'))


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'
)
class UserInvitationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            username='invitation-admin',
            email='invitation-admin@example.com',
            password=token_urlsafe(32),
            is_staff=True,
        )
        self.common_user = User.objects.create_user(
            username='invitation-user',
            email='invitation-user@example.com',
            password=token_urlsafe(32),
        )

    def create_invitation(self, email, expires_at=None, accepted_at=None):
        token = token_urlsafe(32)
        invitation = UserInvitation.objects.create(
            email=email,
            token_digest=hashlib.sha256(
                token.encode('utf-8')
            ).hexdigest(),
            created_by=self.admin,
            expires_at=expires_at or timezone.now() + timedelta(hours=72),
            accepted_at=accepted_at,
        )
        return invitation, token

    def test_staff_can_send_invitation_by_email(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse('core:invitation_list'),
            {'email': 'new-user@example.com'},
        )

        self.assertRedirects(response, reverse('core:invitation_list'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['new-user@example.com'])
        invitation = UserInvitation.objects.get(
            email='new-user@example.com'
        )
        self.assertEqual(invitation.created_by, self.admin)

        invite_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if '/convites/aceitar/' in line
        )
        token = urlsplit(invite_url).path.rstrip('/').split('/')[-1]
        self.assertNotEqual(token, invitation.token_digest)
        self.assertEqual(
            hashlib.sha256(token.encode('utf-8')).hexdigest(),
            invitation.token_digest,
        )

        acceptance_response = self.client.get(
            reverse('core:accept_invitation', kwargs={'token': token})
        )
        self.assertEqual(acceptance_response.status_code, 200)
        self.assertContains(acceptance_response, 'new-user@example.com')
        self.assertNotContains(acceptance_response, token)

    def test_common_user_cannot_manage_or_send_invitations(self):
        self.client.force_login(self.common_user)
        invitation_url = reverse('core:invitation_list')

        self.assertEqual(self.client.get(invitation_url).status_code, 403)
        self.assertEqual(
            self.client.post(
                invitation_url,
                {'email': 'blocked@example.com'},
            ).status_code,
            403,
        )
        self.assertFalse(
            UserInvitation.objects.filter(
                email='blocked@example.com'
            ).exists()
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_common_user_cannot_access_admin_and_does_not_see_admin_links(self):
        self.client.force_login(self.common_user)

        admin_response = self.client.get(reverse('admin:index'))
        self.assertNotEqual(admin_response.status_code, 200)

        dashboard_response = self.client.get(reverse('core:dashboard'))
        self.assertNotContains(dashboard_response, 'Painel administrativo')
        self.assertNotContains(dashboard_response, '>Convites<')

    def test_valid_invitation_creates_user_and_allows_login(self):
        email = 'created-user@example.com'
        invitation, token = self.create_invitation(email)
        password = token_urlsafe(32)

        response = self.client.post(
            reverse('core:accept_invitation', kwargs={'token': token}),
            {
                'full_name': 'Pessoa Convidada',
                'password1': password,
                'password2': password,
            },
        )

        self.assertRedirects(
            response,
            reverse('login'),
            fetch_redirect_response=False,
        )
        invitation.refresh_from_db()
        self.assertIsNotNone(invitation.accepted_at)

        created_user = get_user_model().objects.get(email=email)
        self.assertEqual(created_user.username, email)
        self.assertEqual(created_user.first_name, 'Pessoa Convidada')
        self.assertEqual(invitation.accepted_user, created_user)
        self.assertTrue(created_user.check_password(password))

        login_response = self.client.post(
            reverse('login'),
            {'username': email, 'password': password},
        )
        self.assertRedirects(
            login_response,
            reverse('core:dashboard'),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            int(self.client.session['_auth_user_id']),
            created_user.pk,
        )
        self.assertEqual(
            self.client.get(
                reverse('core:accept_invitation', kwargs={'token': token})
            ).status_code,
            410,
        )

    def test_expired_invitation_cannot_be_accepted(self):
        invitation, token = self.create_invitation(
            'expired-user@example.com',
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        accept_url = reverse(
            'core:accept_invitation',
            kwargs={'token': token},
        )

        self.assertEqual(self.client.get(accept_url).status_code, 410)
        self.assertEqual(
            self.client.post(
                accept_url,
                {
                    'full_name': 'Pessoa',
                    'password1': token_urlsafe(32),
                    'password2': token_urlsafe(32),
                },
            ).status_code,
            410,
        )
        self.assertFalse(
            get_user_model().objects.filter(
                email=invitation.email
            ).exists()
        )

    def test_used_invitation_cannot_be_accepted_again(self):
        invitation, token = self.create_invitation(
            'used-user@example.com',
            accepted_at=timezone.now(),
        )
        accept_url = reverse(
            'core:accept_invitation',
            kwargs={'token': token},
        )

        self.assertEqual(self.client.get(accept_url).status_code, 410)
        self.assertEqual(
            self.client.post(
                accept_url,
                {
                    'full_name': 'Outra Pessoa',
                    'password1': token_urlsafe(32),
                    'password2': token_urlsafe(32),
                },
            ).status_code,
            410,
        )
        self.assertFalse(
            get_user_model().objects.filter(
                email=invitation.email
            ).exists()
        )

    def test_public_registration_route_does_not_exist(self):
        response = self.client.get('/accounts/signup/')

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            self.client.get(reverse('core:invitation_list')).status_code,
            302,
        )
