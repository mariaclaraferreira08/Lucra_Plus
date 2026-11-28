from django.urls import path
from . import report_views, views

app_name = 'core'

urlpatterns = [
    path('', views.landing, name='landing'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('relatorios/', report_views.reports, name='reports'),
    path('convites/', views.invitation_list, name='invitation_list'),
    path(
        'convites/aceitar/<str:token>/',
        views.accept_invitation,
        name='accept_invitation',
    ),

    # Produtos
    path('produtos/', views.product_list, name='product_list'),
    path('produtos/novo/', views.product_create, name='product_create'),
    path(
        'produtos/<int:pk>/editar/',
        views.product_update,
        name='product_update',
    ),
    path(
        'produtos/<int:pk>/excluir/',
        views.product_delete,
        name='product_delete',
    ),
    path(
        'produtos/<int:pk>/receitas/',
        views.product_recipe_manage,
        name='product_recipe_manage',
    ),

    # Ingredientes
    path('ingredientes/', views.ingredient_list, name='ingredient_list'),
    path(
        'ingredientes/novo/',
        views.ingredient_create,
        name='ingredient_create',
    ),
    path(
        'ingredientes/<int:pk>/editar/',
        views.ingredient_update,
        name='ingredient_update',
    ),
    path(
        'ingredientes/<int:pk>/excluir/',
        views.ingredient_delete,
        name='ingredient_delete',
    ),

    # Compras
    path('compras/', views.purchase_list, name='purchase_list'),
    path('compras/nova/', views.purchase_create, name='purchase_create'),
    path(
        'compras/<int:pk>/editar/',
        views.purchase_update,
        name='purchase_update',
    ),
    path(
        'compras/<int:pk>/excluir/',
        views.purchase_delete,
        name='purchase_delete',
    ),

    # Receitas
    path('receitas/', views.recipe_list, name='recipe_list'),
    path('receitas/nova/', views.recipe_create, name='recipe_create'),
    path(
        'receitas/<int:pk>/editar/',
        views.recipe_update,
        name='recipe_update',
    ),
    path(
        'receitas/<int:pk>/excluir/',
        views.recipe_delete,
        name='recipe_delete',
    ),

    # Produção
    path('producao/', views.production_list, name='production_list'),
    path('producao/nova/', views.production_create, name='production_create'),
    path(
        'producao/<int:pk>/editar/',
        views.production_update,
        name='production_update',
    ),
    path(
        'producao/<int:pk>/excluir/',
        views.production_delete,
        name='production_delete',
    ),

    # Despesas
    path('despesas/', views.expense_list, name='expense_list'),
    path('despesas/nova/', views.expense_create, name='expense_create'),
    path(
        'despesas/<int:pk>/editar/',
        views.expense_update,
        name='expense_update',
    ),
    path(
        'despesas/<int:pk>/excluir/',
        views.expense_delete,
        name='expense_delete',
    ),

    # Faturamento
    path('faturamento/', views.revenue_list, name='revenue_list'),
    path('faturamento/novo/', views.revenue_create, name='revenue_create'),
    path(
        'faturamento/<int:pk>/editar/',
        views.revenue_update,
        name='revenue_update',
    ),
    path(
        'faturamento/<int:pk>/excluir/',
        views.revenue_delete,
        name='revenue_delete',
    ),
]
