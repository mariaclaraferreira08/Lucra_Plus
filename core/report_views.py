from collections import defaultdict
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.utils import timezone

from .forms import ReportFilterForm
from .models import (
    DailyRevenue,
    Expense,
    Ingredient,
    IngredientPurchase,
    Product,
    ProductRecipe,
    ProductionItem,
    Recipe,
    RecipeIngredient,
)


ZERO = Decimal('0.00')
REVENUE_METHOD_FIELDS = {
    'cash': 'cash_amount',
    'pix': 'pix_amount',
    'card': 'card_amount',
}


def _apply_date_range(queryset, field_name, start_date, end_date):
    if start_date:
        queryset = queryset.filter(**{
            f'{field_name}__gte': start_date,
        })
    if end_date:
        queryset = queryset.filter(**{
            f'{field_name}__lte': end_date,
        })
    return queryset


def _period_label(start_date, end_date):
    if start_date and end_date:
        return (
            f'{start_date:%d/%m/%Y} a {end_date:%d/%m/%Y}'
        )
    if start_date:
        return f'A partir de {start_date:%d/%m/%Y}'
    if end_date:
        return f'Até {end_date:%d/%m/%Y}'
    return 'Todo o histórico'


def _current_cost_estimates(product_filter, ingredient_filter):
    ingredients = list(Ingredient.objects.order_by('name'))
    purchase_totals = {}
    pending_ingredient_ids = set()
    pending_purchase_count = 0

    purchases = IngredientPurchase.objects.only(
        'ingredient_id',
        'package_quantity',
        'content_per_package',
        'content_unit',
        'total_price',
    )
    for purchase in purchases:
        if purchase.content_unit is None:
            pending_ingredient_ids.add(purchase.ingredient_id)
            pending_purchase_count += 1
            continue

        totals = purchase_totals.setdefault(
            purchase.ingredient_id,
            [Decimal('0'), Decimal('0')],
        )
        totals[0] += purchase.total_price
        totals[1] += purchase.total_quantity

    ingredient_costs = {}
    ingredient_rows = []
    for ingredient in ingredients:
        totals = purchase_totals.get(ingredient.pk)
        unit_cost = None
        if totals and totals[1] != 0:
            unit_cost = totals[0] / totals[1]
        ingredient_costs[ingredient.pk] = unit_cost

        if ingredient_filter and ingredient.pk != ingredient_filter.pk:
            continue
        ingredient_rows.append({
            'ingredient': ingredient,
            'unit_cost': unit_cost,
            'has_cost': unit_cost is not None,
            'has_pending_purchases': (
                ingredient.pk in pending_ingredient_ids
            ),
        })

    recipes = list(Recipe.objects.order_by('name'))
    recipe_totals = defaultdict(lambda: Decimal('0'))
    recipe_ids_with_ingredients = set()
    recipe_ids_without_cost = set()
    pending_recipe_ids = set()
    ingredient_recipe_ids = set()

    recipe_ingredients = RecipeIngredient.objects.only(
        'recipe_id',
        'ingredient_id',
        'quantity',
    )
    for item in recipe_ingredients:
        recipe_ids_with_ingredients.add(item.recipe_id)
        if ingredient_filter and item.ingredient_id == ingredient_filter.pk:
            ingredient_recipe_ids.add(item.recipe_id)
        ingredient_cost = ingredient_costs[item.ingredient_id]
        if ingredient_cost is None:
            recipe_ids_without_cost.add(item.recipe_id)
        else:
            recipe_totals[item.recipe_id] += (
                item.quantity * ingredient_cost
            )
        if item.ingredient_id in pending_ingredient_ids:
            pending_recipe_ids.add(item.recipe_id)

    recipe_costs = {}
    recipe_rows = []
    for recipe in recipes:
        has_cost = (
            recipe.pk in recipe_ids_with_ingredients
            and recipe.pk not in recipe_ids_without_cost
        )
        total_cost = recipe_totals[recipe.pk] if has_cost else None
        unit_cost = (
            total_cost / recipe.yield_quantity
            if has_cost and recipe.yield_quantity
            else None
        )
        recipe_costs[recipe.pk] = unit_cost
        if (
            ingredient_filter
            and recipe.pk not in ingredient_recipe_ids
        ):
            continue
        recipe_rows.append({
            'recipe': recipe,
            'total_cost': total_cost,
            'unit_cost': unit_cost,
            'has_cost': has_cost,
            'has_pending_purchases': recipe.pk in pending_recipe_ids,
        })

    products = Product.objects.order_by('name')
    if product_filter:
        products = products.filter(pk=product_filter.pk)
    products = list(products)
    product_ids = [product.pk for product in products]
    product_totals = defaultdict(lambda: Decimal('0'))
    product_ids_with_recipes = set()
    product_ids_without_cost = set()
    pending_product_ids = set()
    product_recipe_ids = defaultdict(set)

    components = ProductRecipe.objects.filter(
        product_id__in=product_ids
    ).only(
        'product_id',
        'recipe_id',
        'quantity_per_product',
    )
    for component in components:
        product_ids_with_recipes.add(component.product_id)
        product_recipe_ids[component.product_id].add(component.recipe_id)
        recipe_cost = recipe_costs[component.recipe_id]
        if recipe_cost is None:
            product_ids_without_cost.add(component.product_id)
        else:
            product_totals[component.product_id] += (
                component.quantity_per_product * recipe_cost
            )
        if component.recipe_id in pending_recipe_ids:
            pending_product_ids.add(component.product_id)

    product_rows = []
    for product in products:
        if (
            ingredient_filter
            and not (
                product_recipe_ids[product.pk] & ingredient_recipe_ids
            )
        ):
            continue
        has_cost = (
            product.pk in product_ids_with_recipes
            and product.pk not in product_ids_without_cost
        )
        product_rows.append({
            'product': product,
            'unit_cost': (
                product_totals[product.pk] if has_cost else None
            ),
            'has_cost': has_cost,
            'has_pending_purchases': product.pk in pending_product_ids,
        })

    return {
        'ingredients': ingredient_rows,
        'recipes': recipe_rows,
        'products': product_rows,
        'pending_purchase_count': pending_purchase_count,
        'has_pending_purchases': pending_purchase_count > 0,
    }


def _production_report(start_date, end_date, product_filter):
    items = ProductionItem.objects.select_related(
        'product',
        'production',
    )
    items = _apply_date_range(
        items,
        'production__production_date',
        start_date,
        end_date,
    )
    if product_filter:
        items = items.filter(product_id=product_filter.pk)

    products = {}
    production_cost = ZERO
    discarded_cost = ZERO
    production_ids = set()

    for item in items:
        row = products.setdefault(item.product_id, {
            'product': item.product,
            'produced_quantity': 0,
            'discarded_quantity': 0,
            'historical_cost': ZERO,
            'discarded_cost': ZERO,
            'production_ids': set(),
        })
        row['produced_quantity'] += item.produced_quantity
        row['discarded_quantity'] += item.discarded_quantity
        row['historical_cost'] += item.total_cost_snapshot
        row['discarded_cost'] += item.discarded_cost
        row['production_ids'].add(item.production_id)
        production_cost += item.total_cost_snapshot
        discarded_cost += item.discarded_cost
        production_ids.add(item.production_id)

    product_rows = []
    for row in products.values():
        row['production_count'] = len(row.pop('production_ids'))
        product_rows.append(row)
    product_rows.sort(key=lambda row: row['product'].name.casefold())

    return {
        'products': product_rows,
        'historical_cost': production_cost,
        'discarded_cost': discarded_cost,
        'production_count': len(production_ids),
    }


def _build_report(start_date, end_date, filters):
    payment_method = filters['payment_method']

    revenues = _apply_date_range(
        DailyRevenue.objects.all(),
        'revenue_date',
        start_date,
        end_date,
    )
    revenue_summary = revenues.aggregate(
        cash=Sum('cash_amount'),
        pix=Sum('pix_amount'),
        card=Sum('card_amount'),
    )
    revenue_totals = {
        'cash': revenue_summary['cash'] or ZERO,
        'pix': revenue_summary['pix'] or ZERO,
        'card': revenue_summary['card'] or ZERO,
    }

    revenue_method_supported = (
        not payment_method or payment_method in REVENUE_METHOD_FIELDS
    )
    selected_revenue_field = REVENUE_METHOD_FIELDS.get(payment_method)
    if not revenue_method_supported:
        revenue_total = None
        revenue_entry_count = None
        revenue_by_day = []
        revenue_method_totals = []
    else:
        if selected_revenue_field:
            revenue_total = revenue_totals[payment_method]
            revenue_entry_count = revenues.filter(
                **{f'{selected_revenue_field}__gt': ZERO}
            ).count()
            revenue_method_totals = [{
                'label': dict(Expense.PaymentMethod.choices)[payment_method],
                'amount': revenue_total,
            }]
        else:
            revenue_total = sum(revenue_totals.values(), ZERO)
            revenue_entry_count = revenues.count()
            revenue_method_totals = [
                {
                    'label': dict(Expense.PaymentMethod.choices)[method],
                    'amount': amount,
                }
                for method, amount in revenue_totals.items()
            ]

        grouped_revenues = revenues.values('revenue_date').annotate(
            cash=Sum('cash_amount'),
            pix=Sum('pix_amount'),
            card=Sum('card_amount'),
        ).order_by('revenue_date')

        revenue_by_day = []
        for day in grouped_revenues:
            day.update({
                'cash': day['cash'] or ZERO,
                'pix': day['pix'] or ZERO,
                'card': day['card'] or ZERO,
            })
            if selected_revenue_field:
                day['selected_amount'] = day[payment_method] or ZERO
                if day['selected_amount'] == ZERO:
                    continue
                day['total_amount'] = day['selected_amount']
            else:
                day['total_amount'] = (
                    day['cash'] + day['pix'] + day['card']
                )
            revenue_by_day.append(day)

    expenses = _apply_date_range(
        Expense.objects.all(),
        'expense_date',
        start_date,
        end_date,
    )
    if filters['expense_category']:
        expenses = expenses.filter(category=filters['expense_category'])
    if payment_method:
        expenses = expenses.filter(payment_method=payment_method)

    expense_summary = expenses.aggregate(total=Sum('amount'))
    expense_total = expense_summary['total'] or ZERO
    expense_categories = expenses.values('category').annotate(
        total=Sum('amount'),
        entry_count=Count('pk'),
    ).order_by('category')
    category_labels = dict(Expense.Category.choices)
    expense_category_rows = [
        {
            'category': row['category'],
            'label': category_labels.get(
                row['category'],
                row['category'],
            ),
            'total': row['total'],
            'entry_count': row['entry_count'],
        }
        for row in expense_categories
    ]

    production = _production_report(
        start_date,
        end_date,
        filters['product'],
    )
    costs = _current_cost_estimates(
        filters['product'],
        filters['ingredient'],
    )

    return {
        'period_label': _period_label(start_date, end_date),
        'revenue': {
            'total': revenue_total,
            'method_totals': revenue_method_totals,
            'by_day': revenue_by_day,
            'entry_count': revenue_entry_count,
            'day_count': len(revenue_by_day),
            'method_supported': revenue_method_supported,
            'selected_method': payment_method,
        },
        'expenses': {
            'total': expense_total,
            'entry_count': expenses.count(),
            'categories': expense_category_rows,
        },
        'balance': (
            revenue_total - expense_total
            if revenue_total is not None
            else None
        ),
        'balance_available': revenue_total is not None,
        'production': production,
        'costs': costs,
    }


@login_required
def reports(request):
    today = timezone.localdate()
    default_data = {
        'start_date': today.replace(day=1).isoformat(),
        'end_date': today.isoformat(),
    }
    if request.GET:
        default_data.update(request.GET.dict())

    filter_form = ReportFilterForm(data=default_data)
    report_data = None
    if filter_form.is_valid():
        filters = filter_form.cleaned_data
        report_data = _build_report(
            filters['start_date'],
            filters['end_date'],
            filters,
        )

    return render(request, 'core/reports.html', {
        'filter_form': filter_form,
        'reports': report_data,
        'default_period_note': (
            'Por padrão, o relatório considera o mês atual até hoje. '
            'Limpe as duas datas para consultar todo o histórico.'
        ),
    })
