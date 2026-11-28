from decimal import Decimal

from django.db import migrations


LEGACY_UNIT_FACTORS = {
    'kg': ('g', Decimal('1000')),
    'l': ('ml', Decimal('1000')),
    'L': ('ml', Decimal('1000')),
}
VALID_UNITS = ('g', 'ml', 'un', *LEGACY_UNIT_FACTORS)
MAX_RECIPE_QUANTITY = Decimal('999999999.999')


def normalize_legacy_units(apps, schema_editor):
    Ingredient = apps.get_model('core', 'Ingredient')
    RecipeIngredient = apps.get_model('core', 'RecipeIngredient')
    database = schema_editor.connection.alias

    invalid_units = list(
        Ingredient.objects.using(database)
        .exclude(unit__in=VALID_UNITS)
        .values_list('unit', flat=True)
        .distinct()
    )
    if invalid_units:
        raise RuntimeError(
            'Unidades legadas não reconhecidas em ingredientes: '
            f'{", ".join(invalid_units)}. Revise esses registros antes '
            'de aplicar a migração.'
        )

    ingredients = list(
        Ingredient.objects.using(database).filter(
            unit__in=LEGACY_UNIT_FACTORS
        )
    )
    scaled_recipe_items = []

    for ingredient in ingredients:
        _, factor = LEGACY_UNIT_FACTORS[ingredient.unit]
        recipe_items = RecipeIngredient.objects.using(database).filter(
            ingredient_id=ingredient.pk
        )

        for item in recipe_items.iterator():
            quantity = item.quantity * factor
            if abs(quantity) > MAX_RECIPE_QUANTITY:
                raise RuntimeError(
                    'A conversão da quantidade do ingrediente '
                    f'{ingredient.pk} excederia o limite do campo. '
                    'Revise os dados antes de aplicar a migração.'
                )
            item.quantity = quantity
            scaled_recipe_items.append(item)

    if scaled_recipe_items:
        RecipeIngredient.objects.using(database).bulk_update(
            scaled_recipe_items,
            ['quantity'],
        )

    for ingredient in ingredients:
        base_unit, _ = LEGACY_UNIT_FACTORS[ingredient.unit]
        Ingredient.objects.using(database).filter(
            pk=ingredient.pk
        ).update(unit=base_unit)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_purchase_content_unit'),
    ]

    operations = [
        migrations.RunPython(normalize_legacy_units),
    ]
