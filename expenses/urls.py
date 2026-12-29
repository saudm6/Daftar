from django.urls import path

from . import views

urlpatterns = [
    path('expenses/', views.month, name='expenses'),
    path('insights/', views.insights, name='insights'),
    path('expenses/add/', views.add_expense, name='add_expense'),
    path('expenses/<int:expense_id>/', views.edit_expense, name='edit_expense'),
    path('expenses/<int:expense_id>/delete/', views.delete_expense, name='delete_expense'),
    path('expenses/budgets/', views.budgets, name='budgets'),
]
