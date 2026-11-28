from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


PURCHASE_UNIT_DIMENSIONS = {
    'g': 'mass',
    'kg': 'mass',
    'ml': 'volume',
    'L': 'volume',
    'un': 'count',
}

PURCHASE_UNIT_FACTORS = {
    'g': Decimal('1'),
    'kg': Decimal('1000'),
    'ml': Decimal('1'),
    'L': Decimal('1000'),
    'un': Decimal('1'),
}


class Ingredient(models.Model):
    class Unit(models.TextChoices):
        G = 'g', 'Gramas'
        ML = 'ml', 'Mililitros'
        UN = 'un', 'Unidades'

    name = models.CharField('Nome', max_length=100, unique=True)
    unit = models.CharField('Unidade', max_length=2, choices=Unit.choices)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    @property
    def average_unit_cost(self):
        total_price = Decimal('0')
        total_quantity = Decimal('0')

        purchases = self.purchases.filter(
            content_unit__isnull=False
        ).only(
            'package_quantity',
            'content_per_package',
            'content_unit',
            'total_price',
        )

        for purchase in purchases:
            total_price += purchase.total_price
            total_quantity += purchase.total_quantity

        if total_quantity == 0:
            return None

        return total_price / total_quantity

    @property
    def has_pending_purchases(self):
        return self.purchases.filter(content_unit__isnull=True).exists()

    def clean(self):
        super().clean()

        if self.pk:
            current_unit = type(self).objects.filter(
                pk=self.pk
            ).values_list('unit', flat=True).first()

            if current_unit is not None and current_unit != self.unit:
                raise ValidationError({
                    'unit': (
                        'A unidade-base não pode ser alterada após '
                        'a criação do ingrediente.'
                    )
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Ingrediente'
        verbose_name_plural = 'Ingredientes'
        ordering = ['name']


class IngredientPurchase(models.Model):
    class ContentUnit(models.TextChoices):
        G = 'g', 'Gramas'
        KG = 'kg', 'Quilogramas'
        ML = 'ml', 'Mililitros'
        L = 'L', 'Litros'
        UN = 'un', 'Unidades'

    ingredient = models.ForeignKey(
        Ingredient,
        on_delete=models.PROTECT,
        related_name='purchases',
        verbose_name='Ingrediente'
    )
    package_quantity = models.DecimalField(
        'Quantidade de embalagens',
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))]
    )
    package_description = models.CharField(
        'Descrição da embalagem',
        max_length=100
    )
    content_per_package = models.DecimalField(
        'Conteúdo por embalagem',
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))]
    )
    content_unit = models.CharField(
        'Unidade do conteúdo',
        max_length=2,
        choices=ContentUnit.choices,
        null=True,
        blank=True,
        help_text=(
            'Compras antigas sem unidade confirmada precisam de revisão '
            'manual e não participam do custo médio.'
        )
    )
    total_price = models.DecimalField(
        'Valor total da compra',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    purchased_at = models.DateField('Data da compra')
    created_at = models.DateTimeField('Registrado em', auto_now_add=True)

    @property
    def total_quantity(self):
        if self.content_unit is None:
            return None

        return (
            self.package_quantity
            * self.content_per_package
            * PURCHASE_UNIT_FACTORS[self.content_unit]
        )

    @property
    def unit_price(self):
        quantity = self.total_quantity

        if quantity is None or quantity == 0:
            return None

        return self.total_price / quantity

    def clean(self):
        super().clean()

        if self.content_unit is None:
            original = None
            if self.pk:
                original = type(self).objects.filter(
                    pk=self.pk
                ).values('content_unit').first()

            if (
                self._state.adding
                or original is None
                or original['content_unit'] is not None
            ):
                raise ValidationError({
                    'content_unit': (
                        'Confirme a unidade do conteúdo desta compra.'
                    )
                })

            return

        if self.ingredient_id:
            ingredient_dimension = {
                'g': 'mass',
                'ml': 'volume',
                'un': 'count',
            }.get(self.ingredient.unit)
            content_dimension = PURCHASE_UNIT_DIMENSIONS.get(
                self.content_unit
            )

            if ingredient_dimension != content_dimension:
                raise ValidationError({
                    'content_unit': (
                        'A unidade da compra deve corresponder à dimensão '
                        'da unidade-base do ingrediente.'
                    )
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.ingredient.name} - {self.purchased_at}'

    class Meta:
        verbose_name = 'Compra de ingrediente'
        verbose_name_plural = 'Compras de ingredientes'
        ordering = ['-purchased_at', '-created_at']


class Recipe(models.Model):
    name = models.CharField('Nome', max_length=100, unique=True)
    description = models.TextField('Descrição', blank=True)
    yield_quantity = models.DecimalField(
        'Rendimento por lote',
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))]
    )
    yield_unit = models.CharField(
        'Unidade do rendimento',
        max_length=2,
        choices=Ingredient.Unit.choices
    )
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    @property
    def total_cost(self):
        ingredients = list(
            self.ingredients.select_related('ingredient')
        )
        total = Decimal('0')

        if not ingredients:
            return None

        for item in ingredients:
            unit_price = item.ingredient.average_unit_cost

            if unit_price is None:
                return None

            total += item.quantity * unit_price

        return total

    @property
    def has_pending_cost_review(self):
        return any(
            item.ingredient.has_pending_purchases
            for item in self.ingredients.select_related('ingredient')
        )

    @property
    def cost_per_yield_unit(self):
        total = self.total_cost

        if total is None or not self.yield_quantity:
            return None

        return total / self.yield_quantity

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Receita'
        verbose_name_plural = 'Receitas'
        ordering = ['name']


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(
        Recipe,
        on_delete=models.CASCADE,
        related_name='ingredients',
        verbose_name='Receita'
    )
    ingredient = models.ForeignKey(
        Ingredient,
        on_delete=models.PROTECT,
        related_name='recipe_usages',
        verbose_name='Ingrediente'
    )
    quantity = models.DecimalField(
        'Quantidade utilizada',
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))]
    )

    @property
    def total_cost(self):
        price = self.ingredient.average_unit_cost

        if price is None:
            return None

        return self.quantity * price

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.ingredient.name} - {self.recipe.name}'

    class Meta:
        verbose_name = 'Ingrediente da receita'
        verbose_name_plural = 'Ingredientes da receita'
        constraints = [
            models.UniqueConstraint(
                fields=['recipe', 'ingredient'],
                name='unique_ingredient_per_recipe'
            )
        ]


class Product(models.Model):
    name = models.CharField('Nome', max_length=100, unique=True)
    description = models.TextField('Descrição', blank=True)
    selling_price = models.DecimalField(
        'Preço de venda',
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    is_active = models.BooleanField('Ativo', default=True)
    created_at = models.DateTimeField('Criado em', auto_now_add=True)

    @property
    def production_cost(self):
        components = self.recipe_components.select_related('recipe')

        if not components.exists():
            return None

        total = Decimal('0')

        for component in components:
            cost = component.production_cost

            if cost is None:
                return None

            total += cost

        return total

    @property
    def has_pending_cost_review(self):
        return any(
            component.recipe.has_pending_cost_review
            for component in self.recipe_components.select_related('recipe')
        )

    @property
    def estimated_unit_result(self):
        cost = self.production_cost

        if cost is None:
            return None

        return self.selling_price - cost

    @property
    def estimated_margin_percentage(self):
        result = self.estimated_unit_result

        if result is None or not self.selling_price:
            return None

        return (result / self.selling_price) * Decimal('100')

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Produto'
        verbose_name_plural = 'Produtos'
        ordering = ['name']


class ProductRecipe(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='recipe_components',
        verbose_name='Produto'
    )
    recipe = models.ForeignKey(
        Recipe,
        on_delete=models.PROTECT,
        related_name='product_usages',
        verbose_name='Preparação'
    )
    quantity_per_product = models.DecimalField(
        'Quantidade por produto',
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))]
    )

    @property
    def production_cost(self):
        unit_cost = self.recipe.cost_per_yield_unit

        if unit_cost is None:
            return None

        return self.quantity_per_product * unit_cost

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.product.name} - {self.recipe.name}'

    class Meta:
        verbose_name = 'Preparação do produto'
        verbose_name_plural = 'Preparações do produto'
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'recipe'],
                name='unique_recipe_per_product'
            )
        ]


class Production(models.Model):
    production_date = models.DateField(
        'Data da produção',
        default=timezone.localdate
    )
    notes = models.TextField('Observações', blank=True)
    created_at = models.DateTimeField('Registrado em', auto_now_add=True)

    @property
    def total_items(self):
        return sum(item.produced_quantity for item in self.items.all())

    @property
    def total_discarded(self):
        return sum(item.discarded_quantity for item in self.items.all())

    @property
    def total_cost(self):
        return sum(
            (item.total_cost_snapshot for item in self.items.all()),
            Decimal('0.00')
        )

    def __str__(self):
        return f'Produção de {self.production_date:%d/%m/%Y}'

    class Meta:
        verbose_name = 'Produção'
        verbose_name_plural = 'Produções'
        ordering = ['-production_date', '-created_at']


class ProductionItem(models.Model):
    production = models.ForeignKey(
        Production,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Produção'
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='production_records',
        verbose_name='Produto'
    )
    produced_quantity = models.PositiveIntegerField(
        'Quantidade produzida',
        validators=[MinValueValidator(1)]
    )
    discarded_quantity = models.PositiveIntegerField(
        'Quantidade descartada',
        default=0
    )
    unit_cost_snapshot = models.DecimalField(
        'Custo unitário registrado',
        max_digits=24,
        decimal_places=12,
        editable=False
    )
    total_cost_snapshot = models.DecimalField(
        'Custo total registrado',
        max_digits=14,
        decimal_places=2,
        editable=False
    )

    @property
    def remaining_quantity(self):
        return self.produced_quantity - self.discarded_quantity

    @property
    def discarded_cost(self):
        value = self.unit_cost_snapshot * self.discarded_quantity

        return value.quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

    def clean(self):
        super().clean()

        if self.discarded_quantity > self.produced_quantity:
            raise ValidationError({
                'discarded_quantity': (
                    'A quantidade descartada não pode superar '
                    'a quantidade produzida.'
                )
            })

        if self.product_id:
            product_changed = self._state.adding

            if self.pk and not self._state.adding:
                original_product_id = type(self).objects.filter(
                    pk=self.pk
                ).values_list('product_id', flat=True).first()
                product_changed = original_product_id != self.product_id

            if product_changed and self.product.production_cost is None:
                raise ValidationError(
                    {
                        'product': (
                            'Não é possível usar este produto porque ele '
                            'não possui custo calculável. Confira as receitas '
                            'e as compras dos ingredientes.'
                        )
                    }
                )

    def save(self, *args, **kwargs):
        self.full_clean(
            exclude=['unit_cost_snapshot', 'total_cost_snapshot']
        )

        product_changed = self._state.adding
        original_item = None
        exact_unit_cost = None

        if self.pk and not self._state.adding:
            original_item = type(self).objects.filter(
                pk=self.pk
            ).values(
                'product_id',
                'unit_cost_snapshot',
                'total_cost_snapshot',
                'produced_quantity',
            ).first()
            product_changed = (
                original_item is None
                or original_item['product_id'] != self.product_id
            )

        if product_changed:
            current_cost = self.product.production_cost

            if current_cost is None:
                raise ValidationError(
                    {
                        'product': (
                            'Cadastre compras confirmadas, receitas e '
                            'preparações com custo calculável para este '
                            'produto antes de registrar a produção.'
                        )
                    }
                )

            exact_unit_cost = current_cost
            self.unit_cost_snapshot = current_cost.quantize(
                Decimal('0.000000000001'),
                rounding=ROUND_HALF_UP
            )
        elif original_item is not None:
            self.unit_cost_snapshot = original_item['unit_cost_snapshot']
            if self.produced_quantity == original_item['produced_quantity']:
                self.total_cost_snapshot = original_item[
                    'total_cost_snapshot'
                ]
            else:
                exact_unit_cost = self.unit_cost_snapshot

        if self.unit_cost_snapshot is None:
            raise ValidationError({
                'unit_cost_snapshot': (
                    'O custo histórico deste item não está disponível.'
                )
            })

        if exact_unit_cost is not None:
            self.total_cost_snapshot = (
                exact_unit_cost * self.produced_quantity
            ).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP
            )

        self.full_clean()

        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {
                'unit_cost_snapshot',
                'total_cost_snapshot',
            }

        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.product.name} - {self.produced_quantity} un.'

    class Meta:
        verbose_name = 'Item da produção'
        verbose_name_plural = 'Itens da produção'
        constraints = [
            models.UniqueConstraint(
                fields=['production', 'product'],
                name='unique_product_per_production'
            )
        ]


# ==========================================================
# FINANCEIRO — DESPESAS
# ==========================================================

class Expense(models.Model):
    class Category(models.TextChoices):
        STAFF = 'staff', 'Funcionários'
        GAS = 'gas', 'Gás'
        FUEL = 'fuel', 'Combustível'
        WATER = 'water', 'Água'
        ELECTRICITY = 'electricity', 'Energia'
        RENT = 'rent', 'Aluguel'
        MAINTENANCE = 'maintenance', 'Manutenção'
        OTHER = 'other', 'Outros'

    class PaymentMethod(models.TextChoices):
        CASH = 'cash', 'Dinheiro'
        PIX = 'pix', 'Pix'
        CARD = 'card', 'Cartão'
        TRANSFER = 'transfer', 'Transferência'
        OTHER = 'other', 'Outro'

    description = models.CharField(
        'Descrição',
        max_length=150
    )
    category = models.CharField(
        'Categoria',
        max_length=20,
        choices=Category.choices
    )
    amount = models.DecimalField(
        'Valor',
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    expense_date = models.DateField(
        'Data da despesa',
        default=timezone.localdate
    )
    payment_method = models.CharField(
        'Forma de pagamento',
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.CASH
    )
    notes = models.TextField(
        'Observações',
        blank=True
    )
    created_at = models.DateTimeField(
        'Registrado em',
        auto_now_add=True
    )
    updated_at = models.DateTimeField(
        'Atualizado em',
        auto_now=True
    )

    def __str__(self):
        return f'{self.description} - R$ {self.amount}'

    class Meta:
        verbose_name = 'Despesa'
        verbose_name_plural = 'Despesas'
        ordering = ['-expense_date', '-created_at']


# ==========================================================
# FINANCEIRO — FATURAMENTO DIÁRIO
# ==========================================================

class DailyRevenue(models.Model):
    revenue_date = models.DateField(
        'Data do faturamento',
        default=timezone.localdate
    )
    cash_amount = models.DecimalField(
        'Recebido em dinheiro',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    pix_amount = models.DecimalField(
        'Recebido via Pix',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    card_amount = models.DecimalField(
        'Recebido em cartão',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    notes = models.TextField(
        'Observações',
        blank=True
    )
    created_at = models.DateTimeField(
        'Registrado em',
        auto_now_add=True
    )
    updated_at = models.DateTimeField(
        'Atualizado em',
        auto_now=True
    )

    @property
    def total_amount(self):
        return (
            self.cash_amount
            + self.pix_amount
            + self.card_amount
        )

    def clean(self):
        super().clean()

        if self.total_amount <= Decimal('0.00'):
            raise ValidationError(
                'Informe pelo menos um valor de faturamento.'
            )

    def __str__(self):
        return f'Faturamento de {self.revenue_date:%d/%m/%Y}'

    class Meta:
        verbose_name = 'Faturamento diário'
        verbose_name_plural = 'Faturamentos diários'
        ordering = ['-revenue_date']


class UserInvitation(models.Model):
    email = models.EmailField('E-mail', max_length=254)
    token_digest = models.CharField(
        'Resumo do token',
        max_length=64,
        unique=True,
        editable=False,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='sent_invitations',
        verbose_name='Enviado por',
    )
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    expires_at = models.DateTimeField('Expira em')
    accepted_at = models.DateTimeField(
        'Aceito em',
        null=True,
        blank=True,
    )
    accepted_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='accepted_invitation',
        verbose_name='Usuário criado',
    )

    @property
    def is_usable(self):
        return (
            self.accepted_at is None
            and self.expires_at > timezone.now()
        )

    def __str__(self):
        return self.email

    class Meta:
        verbose_name = 'Convite de usuário'
        verbose_name_plural = 'Convites de usuários'
        ordering = ['-created_at']
