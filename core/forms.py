from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory
from django.forms.models import BaseInlineFormSet
from django.utils import timezone

from .models import (
    Ingredient,
    IngredientPurchase,
    Product,
    Recipe,
    RecipeIngredient,
    ProductRecipe,
    Production,
    ProductionItem,
    Expense,
    DailyRevenue,
    UserInvitation,
)


# ==========================================================
# INGREDIENTES
# ==========================================================

class IngredientForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields['unit'].disabled = True
            self.fields['unit'].help_text = (
                'A unidade-base não pode ser alterada após a criação.'
            )

    class Meta:
        model = Ingredient
        fields = ['name', 'unit']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ex.: Farinha de trigo',
            }),
            'unit': forms.Select(attrs={'class': 'form-input'}),
        }


# ==========================================================
# PRODUTOS
# ==========================================================

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'description', 'selling_price', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Nome do produto',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 3,
                'placeholder': 'Descrição do produto',
            }),
            'selling_price': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0',
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-checkbox',
            }),
        }


# ==========================================================
# COMPRAS DE INGREDIENTES
# ==========================================================

class IngredientPurchaseForm(forms.ModelForm):
    class Meta:
        model = IngredientPurchase
        fields = [
            'ingredient',
            'package_quantity',
            'package_description',
            'content_per_package',
            'content_unit',
            'total_price',
            'purchased_at',
        ]
        widgets = {
            'ingredient': forms.Select(attrs={'class': 'form-input'}),
            'package_quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.001',
                'min': '0.001',
            }),
            'package_description': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ex.: pacote de 1 kg',
            }),
            'content_per_package': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.001',
                'min': '0.001',
            }),
            'content_unit': forms.Select(attrs={'class': 'form-input'}),
            'total_price': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
            }),
            'purchased_at': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'class': 'form-input',
                    'type': 'date',
                },
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['content_unit'].required = True
        self.fields['content_unit'].help_text = (
            'Escolha a unidade do conteúdo de cada embalagem. '
            'A dimensão deve corresponder à unidade-base do ingrediente.'
        )


# ==========================================================
# RECEITAS
# ==========================================================

class RecipeForm(forms.ModelForm):
    class Meta:
        model = Recipe
        fields = ['name', 'description', 'yield_quantity', 'yield_unit']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Nome da receita',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 3,
            }),
            'yield_quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.001',
                'min': '0.001',
            }),
            'yield_unit': forms.Select(attrs={
                'class': 'form-input',
            }),
        }


class RecipeIngredientForm(forms.ModelForm):
    class Meta:
        model = RecipeIngredient
        fields = ['ingredient', 'quantity']
        widgets = {
            'ingredient': forms.Select(attrs={'class': 'form-input'}),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.001',
                'min': '0.001',
            }),
        }


class BaseRecipeIngredientFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()

        if any(self.errors):
            return

        ingredients = []

        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)

            if not data or data.get('DELETE'):
                continue

            ingredient = data.get('ingredient')

            if ingredient is None:
                continue

            if ingredient.pk in ingredients:
                raise ValidationError(
                    'Não é possível adicionar o mesmo ingrediente '
                    'mais de uma vez na receita.'
                )

            ingredients.append(ingredient.pk)


RecipeIngredientFormSet = inlineformset_factory(
    Recipe,
    RecipeIngredient,
    form=RecipeIngredientForm,
    formset=BaseRecipeIngredientFormSet,
    extra=6,
    can_delete=True,
)


# ==========================================================
# COMPOSIÇÃO DOS PRODUTOS
# ==========================================================

class ProductRecipeForm(forms.ModelForm):
    class Meta:
        model = ProductRecipe
        fields = ['recipe', 'quantity_per_product']
        widgets = {
            'recipe': forms.Select(attrs={'class': 'form-input'}),
            'quantity_per_product': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.001',
                'min': '0.001',
            }),
        }


class BaseProductRecipeFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()

        if any(self.errors):
            return

        recipes = []

        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)

            if not data or data.get('DELETE'):
                continue

            recipe = data.get('recipe')

            if recipe is None:
                continue

            if recipe.pk in recipes:
                raise ValidationError(
                    'A mesma receita não pode ser adicionada '
                    'mais de uma vez ao produto.'
                )

            recipes.append(recipe.pk)


ProductRecipeFormSet = inlineformset_factory(
    Product,
    ProductRecipe,
    form=ProductRecipeForm,
    formset=BaseProductRecipeFormSet,
    extra=5,
    can_delete=True,
)


# ==========================================================
# PRODUÇÃO
# ==========================================================

class ProductionForm(forms.ModelForm):
    class Meta:
        model = Production
        fields = ['production_date', 'notes']
        widgets = {
            'production_date': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'class': 'form-input',
                    'type': 'date',
                },
            ),
            'notes': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 3,
                'placeholder': 'Observações sobre este lote (opcional)',
            }),
        }


class ProductionItemForm(forms.ModelForm):
    class Meta:
        model = ProductionItem
        fields = ['product', 'produced_quantity', 'discarded_quantity']
        widgets = {
            'product': forms.Select(attrs={'class': 'form-input'}),
            'produced_quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'min': '1',
                'step': '1',
            }),
            'discarded_quantity': forms.NumberInput(attrs={
                'class': 'form-input',
                'min': '0',
                'step': '1',
            }),
        }


class BaseProductionItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()

        if any(self.errors):
            return

        products = []
        active_items = 0

        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)

            if not data or data.get('DELETE'):
                continue

            product = data.get('product')

            if product is None:
                continue

            active_items += 1

            if product.pk in products:
                raise ValidationError(
                    'Adicione cada produto somente uma vez por lote. '
                    'Some as quantidades na mesma linha.'
                )

            products.append(product.pk)

        if active_items == 0:
            raise ValidationError(
                'Adicione pelo menos um produto à produção.'
            )


ProductionItemFormSet = inlineformset_factory(
    Production,
    ProductionItem,
    form=ProductionItemForm,
    formset=BaseProductionItemFormSet,
    extra=3,
    can_delete=True,
)


# ==========================================================
# DESPESAS
# ==========================================================

class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = [
            'description',
            'category',
            'amount',
            'expense_date',
            'payment_method',
            'notes',
        ]
        widgets = {
            'description': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Ex.: Pagamento dos funcionários',
            }),
            'category': forms.Select(attrs={
                'class': 'form-input',
            }),
            'amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0,00',
            }),
            'expense_date': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'class': 'form-input',
                    'type': 'date',
                },
            ),
            'payment_method': forms.Select(attrs={
                'class': 'form-input',
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 3,
                'placeholder': 'Informações adicionais (opcional)',
            }),
        }

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')

        if amount is not None and amount <= 0:
            raise ValidationError('O valor da despesa deve ser maior que zero.')

        return amount


# ==========================================================
# FATURAMENTO DIÁRIO
# ==========================================================

class DailyRevenueForm(forms.ModelForm):
    class Meta:
        model = DailyRevenue
        fields = [
            'revenue_date',
            'cash_amount',
            'pix_amount',
            'card_amount',
            'notes',
        ]
        widgets = {
            'revenue_date': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'class': 'form-input',
                    'type': 'date',
                },
            ),
            'cash_amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0',
                'placeholder': '0,00',
            }),
            'pix_amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0',
                'placeholder': '0,00',
            }),
            'card_amount': forms.NumberInput(attrs={
                'class': 'form-input',
                'step': '0.01',
                'min': '0',
                'placeholder': '0,00',
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-input',
                'rows': 3,
                'placeholder': 'Observações sobre o faturamento (opcional)',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()

        cash = cleaned_data.get('cash_amount') or 0
        pix = cleaned_data.get('pix_amount') or 0
        card = cleaned_data.get('card_amount') or 0

        if cash + pix + card <= 0:
            raise ValidationError(
                'Informe pelo menos um valor de faturamento.'
            )

        return cleaned_data


class ReportFilterForm(forms.Form):
    start_date = forms.DateField(
        label='Data inicial',
        required=False,
        help_text='Aplica-se ao faturamento, às despesas e à produção.',
        widget=forms.DateInput(
            format='%Y-%m-%d',
            attrs={'class': 'form-input', 'type': 'date'},
        ),
    )
    end_date = forms.DateField(
        label='Data final',
        required=False,
        help_text='Aplica-se ao faturamento, às despesas e à produção.',
        widget=forms.DateInput(
            format='%Y-%m-%d',
            attrs={'class': 'form-input', 'type': 'date'},
        ),
    )
    product = forms.ModelChoiceField(
        label='Produto',
        required=False,
        queryset=Product.objects.none(),
        empty_label='Todos os produtos',
        help_text='Aplica-se à produção e aos custos do produto.',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )
    expense_category = forms.ChoiceField(
        label='Categoria da despesa',
        required=False,
        choices=[
            ('', 'Todas as categorias'),
            *Expense.Category.choices,
        ],
        help_text='Aplica-se somente às despesas.',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )
    payment_method = forms.ChoiceField(
        label='Forma de pagamento',
        required=False,
        choices=[
            ('', 'Todas as formas'),
            *Expense.PaymentMethod.choices,
        ],
        help_text='Filtra faturamento quando aplicável e despesas.',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )
    ingredient = forms.ModelChoiceField(
        label='Ingrediente',
        required=False,
        queryset=Ingredient.objects.none(),
        empty_label='Todos os ingredientes',
        help_text=(
            'Aplica-se ao ingrediente e às receitas e produtos que o utilizam.'
        ),
        widget=forms.Select(attrs={'class': 'form-input'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.order_by('name')
        self.fields['ingredient'].queryset = Ingredient.objects.order_by(
            'name'
        )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')

        if start_date and end_date and start_date > end_date:
            raise ValidationError(
                'A data inicial não pode ser posterior à data final.'
            )

        return cleaned_data


class InvitationCreateForm(forms.Form):
    email = forms.EmailField(
        label='E-mail da pessoa convidada',
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'autocomplete': 'email',
        }),
    )

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        User = get_user_model()
        username_field = User.USERNAME_FIELD
        username_max_length = User._meta.get_field(
            username_field
        ).max_length

        if len(email) > username_max_length:
            raise ValidationError(
                'Este e-mail é longo demais para ser usado como usuário.'
            )

        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                'Já existe uma conta cadastrada com este e-mail.'
            )

        if User.objects.filter(
            **{f'{username_field}__iexact': email}
        ).exists():
            raise ValidationError(
                'Já existe uma conta cadastrada com este e-mail.'
            )

        if UserInvitation.objects.filter(
            email__iexact=email,
            accepted_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).exists():
            raise ValidationError(
                'Já existe um convite válido para este e-mail.'
            )

        return email


class InvitationAcceptanceForm(forms.Form):
    full_name = forms.CharField(
        label='Nome completo',
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'autocomplete': 'name',
        }),
    )
    password1 = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'autocomplete': 'new-password',
        }),
    )
    password2 = forms.CharField(
        label='Confirme a senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'autocomplete': 'new-password',
        }),
    )

    def __init__(self, *args, invitation, **kwargs):
        self.invitation = invitation
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'As senhas informadas não coincidem.')
            return cleaned_data

        if password1:
            User = get_user_model()
            user = User(
                username=self.invitation.email,
                email=self.invitation.email,
                first_name=cleaned_data.get('full_name', ''),
            )

            try:
                validate_password(password1, user)
            except ValidationError as error:
                self.add_error('password1', error)

        return cleaned_data
