from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import RecipeForm, RecipeIngredientFormSet
from .models import Recipe


def recipe_list(request):
    recipes = Recipe.objects.prefetch_related(
        'ingredients__ingredient'
    ).order_by('name')

    context = {
        'recipes': recipes,
    }

    return render(request, 'core/recipe_list.html', context)


def recipe_create(request):
    if request.method == 'POST':
        form = RecipeForm(request.POST)

        if form.is_valid():
            recipe = form.save(commit=False)

            formset = RecipeIngredientFormSet(
                request.POST,
                instance=recipe,
                prefix='ingredients',
            )

            if formset.is_valid():
                with transaction.atomic():
                    recipe.save()
                    formset.instance = recipe
                    formset.save()

                messages.success(
                    request,
                    'Receita cadastrada com sucesso!'
                )
                return redirect('core:recipe_list')
        else:
            formset = RecipeIngredientFormSet(
                request.POST,
                prefix='ingredients',
            )
    else:
        form = RecipeForm()
        formset = RecipeIngredientFormSet(
            prefix='ingredients',
        )

    context = {
        'form': form,
        'formset': formset,
        'page_title': 'Nova receita',
        'page_description': 'Cadastre uma receita e seus ingredientes.',
        'submit_label': 'Salvar receita',
        'breadcrumb': 'Nova receita',
    }

    return render(request, 'core/recipe_form.html', context)


def recipe_update(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)

    if request.method == 'POST':
        form = RecipeForm(request.POST, instance=recipe)

        formset = RecipeIngredientFormSet(
            request.POST,
            instance=recipe,
            prefix='ingredients',
        )

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()

            messages.success(
                request,
                'Receita atualizada com sucesso!'
            )
            return redirect('core:recipe_list')

    else:
        form = RecipeForm(instance=recipe)

        formset = RecipeIngredientFormSet(
            instance=recipe,
            prefix='ingredients',
        )

    context = {
        'form': form,
        'formset': formset,
        'recipe': recipe,
        'page_title': 'Editar receita',
        'page_description': 'Atualize os dados e os ingredientes da receita.',
        'submit_label': 'Salvar alterações',
        'breadcrumb': 'Editar receita',
    }

    return render(request, 'core/recipe_form.html', context)


@require_POST
def recipe_delete(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)

    try:
        recipe.delete()
        messages.success(
            request,
            'Receita excluída com sucesso!'
        )
    except Exception:
        messages.error(
            request,
            'Não foi possível excluir esta receita. '
            'Verifique se ela está vinculada a algum produto.'
        )

    return redirect('core:recipe_list')
