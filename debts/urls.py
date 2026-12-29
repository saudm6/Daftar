from django.urls import path

from . import views

urlpatterns = [
    path('debts/', views.debt_list, name='debts'),
    path('debts/add/', views.add_debt, name='add_debt'),
    path('debts/pay/', views.record_payment, name='record_payment'),
    path('debts/<int:debt_id>/', views.debt_details, name='debt_details'),
    path('debts/<int:debt_id>/edit/', views.edit_debt, name='edit_debt'),
    path('debts/<int:debt_id>/delete/', views.delete_debt, name='delete_debt'),
    path('debts/<int:debt_id>/pay/', views.add_payment, name='add_payment'),
    path('debts/payment/<int:payment_id>/', views.edit_payment, name='edit_payment'),
    path('debts/payment/<int:payment_id>/delete/', views.delete_payment, name='delete_payment'),
]
