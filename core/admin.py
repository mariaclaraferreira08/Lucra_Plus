
from decimal import Decimal, ROUND_HALF_UP

from django.contrib import admin
from django.utils.formats import number_format

from .models import (
    Ingredient,
    IngredientPurchase,
    Recipe,
    RecipeIngredient,
    Product,
    ProductRecipe,
    Production,
    ProductionItem,
)


def format_unit_cost(value):
    rounded = value.quantize(
        Decimal('0.000001'),
        rounding=ROUND_HALF_UP,
    )
    return format(rounded.normalize(), 'f').replace('.', ',')


def format_money(value):
    rounded = value.quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP,
    )
    return format(rounded, 'f').replace('.', ',')


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'unit',
        'display_average_unit_cost',
        'updated_at',
    )
    list_filter = ('unit',)
    search_fields = ('name',)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ('unit',)
        return ()

    @admin.display(description='Custo médio ponderado')
    def display_average_unit_cost(self, obj):
        price = obj.average_unit_cost

        if price is None:
            return (
                'Custo incompleto — compras pendentes'
                if obj.has_pending_purchases
                else 'Sem compras confirmadas'
            )

        formatted = format_unit_cost(price)
        display = f'R$ {formatted}/{obj.unit}'
        if obj.has_pending_purchases:
            return f'{display} (parcial: compras pendentes)'
        return display


@admin.register(IngredientPurchase)
class IngredientPurchaseAdmin(admin.ModelAdmin):
    list_display = (
        'ingredient',
        'package_quantity',
        'package_description',
        'content_per_package',
        'content_unit',
        'display_total_quantity',
        'total_price',
        'display_unit_price',
        'purchased_at',
    )
    list_filter = ('ingredient', 'purchased_at')
    search_fields = ('ingredient__name',)
    date_hierarchy = 'purchased_at'

    @admin.display(description='Quantidade total')
    def display_total_quantity(self, obj):
        if obj.total_quantity is None:
            return 'Pendente de revisão'

        quantity = number_format(obj.total_quantity, decimal_pos=3)
        return f'{quantity} {obj.ingredient.unit}'

    @admin.display(description='Custo por unidade-base')
    def display_unit_price(self, obj):
        if obj.unit_price is None:
            return 'Pendente de revisão'

        price = format_unit_cost(obj.unit_price)
        return f'R$ {price}/{obj.ingredient.unit}'


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ('ingredient',)


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'yield_quantity',
        'yield_unit',
        'display_total_cost',
        'display_unit_cost',
        'updated_at',
    )
    search_fields = ('name',)
    inlines = [RecipeIngredientInline]

    @admin.display(description='Custo da preparação')
    def display_total_cost(self, obj):
        cost = obj.total_cost
        if cost is None:
            return (
                'Incompleto — compras pendentes'
                if obj.has_pending_cost_review
                else 'Incompleto'
            )

        display = f'R$ {format_money(cost)}'
        if obj.has_pending_cost_review:
            return f'{display} (parcial: compras pendentes)'
        return display

    @admin.display(description='Custo por unidade')
    def display_unit_cost(self, obj):
        cost = obj.cost_per_yield_unit
        if cost is None:
            return 'Incompleto'
        return f'R$ {format_unit_cost(cost)}/{obj.yield_unit}'


class ProductRecipeInline(admin.TabularInline):
    model = ProductRecipe
    extra = 1
    autocomplete_fields = ('recipe',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'selling_price',
        'display_production_cost',
        'display_estimated_result',
        'is_active',
    )
    list_filter = ('is_active',)
    search_fields = ('name',)
    inlines = [ProductRecipeInline]

    @admin.display(description='Custo estimado')
    def display_production_cost(self, obj):
        cost = obj.production_cost
        if cost is None:
            return (
                'Incompleto — compras pendentes'
                if obj.has_pending_cost_review
                else 'Incompleto'
            )

        display = f'R$ {format_money(cost)}'
        if obj.has_pending_cost_review:
            return f'{display} (parcial: compras pendentes)'
        return display

    @admin.display(description='Resultado estimado/un.')
    def display_estimated_result(self, obj):
        result = obj.estimated_unit_result
        return (
            'Incompleto'
            if result is None
            else f'R$ {format_money(result)}'
        )


class ProductionItemInline(admin.TabularInline):
    model = ProductionItem
    extra = 1
    autocomplete_fields = ('product',)
    readonly_fields = (
        'unit_cost_snapshot',
        'total_cost_snapshot',
    )


@admin.register(Production)
class ProductionAdmin(admin.ModelAdmin):
    list_display = (
        'production_date',
        'display_total_items',
        'display_total_discarded',
        'display_total_cost',
    )
    date_hierarchy = 'production_date'
    inlines = [ProductionItemInline]

    @admin.display(description='Unidades produzidas')
    def display_total_items(self, obj):
        return obj.total_items

    @admin.display(description='Unidades descartadas')
    def display_total_discarded(self, obj):
        return obj.total_discarded

    @admin.display(description='Custo do lote')
    def display_total_cost(self, obj):
        return f'R$ {format_money(obj.total_cost)}'
