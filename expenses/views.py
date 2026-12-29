from copy import copy
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import date as format_date, floatformat
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from registration.icons import CATEGORY_COLORS, ICONS

from .forms import BudgetForm, ExpenseForm
from .models import CATEGORY_CHOICES, Expense
from .summary import expense_rows, month_summary


def _month_url(day):
    return f"{reverse('expenses')}?month={day:%Y-%m}"


def _owned_expense(request, expense_id):
    return get_object_or_404(Expense, pk=expense_id, user=request.user)


@login_required(login_url='login')
def month(request):
    this_month = timezone.localdate().replace(day=1)
    try:
        shown = datetime.strptime(request.GET.get('month', ''), '%Y-%m').date()
    except ValueError:
        shown = this_month
    if shown.year < 1900:
        shown = this_month
    shown = min(shown, this_month)
    return render(request, 'expenses/month.html', {
        'summary': month_summary(request.user, shown),
        'previous_month': (shown - timedelta(days=1)).replace(day=1),
        'next_month': (shown + timedelta(days=32)).replace(day=1) if shown < this_month else None,
        'chart_data': chart_data(request.user, shown),
    })


def chart_data(user, shown=None):
    """Everything the browser needs to draw charts, filter the list and build the pivot table."""
    return {
        'today': timezone.localdate().isoformat(),
        'month': shown.isoformat() if shown else None,
        'expenses': expense_rows(user),
        'categories': [{'key': key, 'label': str(label), 'icon': ICONS[key], 'color': CATEGORY_COLORS[key]}
                       for key, label in CATEGORY_CHOICES],
        'edit_url': reverse('edit_expense', args=[0]),
    }


@login_required(login_url='login')
def insights(request):
    return render(request, 'expenses/insights.html', {'chart_data': chart_data(request.user)})


def _saved_message(user, expense):
    """What was recorded, and where it leaves that category's budget."""
    text = _('%(amount)s OMR added to %(category)s.') % {
        'amount': floatformat(expense.amount, '2g'), 'category': expense.get_category_display()}
    rows = month_summary(user, expense.spent_on)['categories']
    row = next(r for r in rows if r['category'] == expense.category)
    if row['limit'] is not None:
        month_name = format_date(expense.spent_on, 'F')
        if row['over']:
            text += ' ' + _('%(month)s is over budget by %(amount)s OMR.') % {
                'month': month_name, 'amount': floatformat(row['over'], '2g')}
        else:
            text += ' ' + _('%(amount)s OMR left for %(month)s.') % {
                'month': month_name, 'amount': floatformat(row['left'], '2g')}
    goal = expense.withdrawal.savings_goal if expense.withdrawal else None
    if goal and not goal.completed_on and goal.reached_target():
        text += ' ' + _('Finished with %(goal)s? Mark it completed on its page.') % {'goal': goal.name}
    return text


@login_required(login_url='login')
def add_expense(request):
    form = ExpenseForm(request.POST or None, user=request.user)
    with transaction.atomic():
        expense = form.save() if form.is_valid() else None
    if expense:
        messages.success(request, _saved_message(request.user, expense))
        return redirect(_month_url(expense.spent_on))
    return render(request, 'expenses/expense_form.html', {'form': form})


@login_required(login_url='login')
def edit_expense(request, expense_id):
    expense = _owned_expense(request, expense_id)
    if getattr(expense, 'debt_payment', None):
        messages.info(request, _('This expense is a debt payment. Change it here.'))
        return redirect('edit_payment', expense.debt_payment.id)
    # The form writes into a copy, so the page keeps describing the saved record
    form = ExpenseForm(request.POST or None, instance=copy(expense), user=request.user)
    with transaction.atomic():
        saved = form.save() if form.is_valid() else None
    if saved:
        messages.success(request, _('Expense updated.'))
        return redirect(_month_url(saved.spent_on))
    return render(request, 'expenses/expense_form.html', {
        'form': form, 'expense': expense, 'back_url': _month_url(expense.spent_on)})


@login_required(login_url='login')
def delete_expense(request, expense_id):
    expense = _owned_expense(request, expense_id)
    if getattr(expense, 'debt_payment', None):
        messages.info(request, _('This expense is a debt payment. Change it here.'))
        return redirect('edit_payment', expense.debt_payment.id)
    withdrawal = expense.withdrawal
    if request.method == 'POST':
        back = _month_url(expense.spent_on)
        with transaction.atomic():
            expense.delete()
            if withdrawal:
                withdrawal.delete()
        messages.success(request, _('Expense deleted.'))
        return redirect(back)
    consequence = _("This can't be undone")
    if withdrawal:
        goal = withdrawal.savings_goal
        restored = floatformat(goal.get_total_contributed() + withdrawal.amount, '2g')
        returned = _('%(goal)s gets the money back and will show %(amount)s OMR saved.') % {
            'goal': goal.name, 'amount': restored}
        consequence = f'{returned} {consequence}'
    return render(request, 'confirm_delete.html', {
        'heading': _('Delete this expense?'),
        'consequence': consequence,
        'items': [(f"{floatformat(expense.amount, '2g')} OMR",
                   f"{format_date(expense.spent_on, 'j M Y')} · {expense.get_category_display()}")],
        'button': _('Delete expense'),
        'cancel_url': reverse('edit_expense', args=[expense.id]),
    })


@login_required(login_url='login')
def budgets(request):
    form = BudgetForm(request.POST or None, user=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, _('Budgets saved.'))
        return redirect('expenses')
    return render(request, 'expenses/budgets.html', {'form': form})
