from copy import copy

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import date as format_date, floatformat
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from .forms import DebtForm, PaymentForm
from .models import Debt, Payment
from .plan import add_months
from .summary import debt_summary, timeline, with_balance


def _owned_debt(request, debt_id):
    return get_object_or_404(Debt, pk=debt_id, user=request.user)


def _owned_payment(request, payment_id):
    return get_object_or_404(Payment, pk=payment_id, debt__user=request.user)


@login_required(login_url='login')
def debt_list(request):
    summary = debt_summary(request.user)
    first = (summary['open'] + summary['settled'])[:1]
    return _debts_page(request, summary, first[0] if first else None)


@login_required(login_url='login')
def debt_details(request, debt_id):
    return _debts_page(request, debt_summary(request.user), with_balance(_owned_debt(request, debt_id)), chosen=True)


def _debts_page(request, summary, debt, chosen=False):
    """Every debt, with one of them open below: its balance, schedule and payments."""
    today = timezone.localdate()
    schedule = year = None
    if debt and debt.plan:
        years = debt.plan.years
        try:
            year = int(request.GET.get('year', today.year))
        except ValueError:
            year = today.year
        year = min(max(year, years[0]), years[-1])
        schedule = debt.plan.schedule(year)
    return render(request, 'debts/list.html', {
        'summary': summary,
        'timeline': timeline(summary['open'], today),
        'debt': debt,
        'chosen': chosen,
        'payments': list(debt.payments.select_related('expense')) if debt else [],
        'schedule': schedule,
        'year': year,
    })


@login_required(login_url='login')
def add_debt(request):
    form = DebtForm(request.POST or None, user=request.user, initial={
        'borrowed_on': timezone.localdate(), 'first_payment_on': add_months(timezone.localdate(), 1)})
    with transaction.atomic():
        debt = form.save() if form.is_valid() else None
    if debt:
        messages.success(request, _('Debt added.'))
        return redirect('debt_details', debt.id)
    return render(request, 'debts/debt_form.html', {'form': form})


@login_required(login_url='login')
def edit_debt(request, debt_id):
    debt = _owned_debt(request, debt_id)
    # The form writes into a copy, so the page keeps describing the saved record
    form = DebtForm(request.POST or None, instance=copy(debt), user=request.user)
    # Check what is paid and save under one write lock, so a payment can't slip in between
    with transaction.atomic():
        saved = form.save() if form.is_valid() else None
    if saved:
        messages.success(request, _('Debt updated.'))
        return redirect('debt_details', debt.id)
    return render(request, 'debts/debt_form.html', {'form': form, 'debt': debt})


@login_required(login_url='login')
def delete_debt(request, debt_id):
    debt = _owned_debt(request, debt_id)
    if request.method == 'POST':
        debt.delete()
        messages.success(request, _('Debt deleted.'))
        return redirect('debts')
    return render(request, 'confirm_delete.html', {
        'heading': _('Delete the debt to %(lender)s?') % {'lender': debt.lender},
        'consequence': _("Its payment history goes too. Expenses already recorded are kept. This can't be undone"),
        'items': [(debt.lender, _('%(amount)s OMR left to pay') % {'amount': floatformat(debt.remaining(), '2g')})],
        'button': _('Delete debt'),
        'cancel_url': reverse('debt_details', args=[debt.id]),
    })


@login_required(login_url='login')
def record_payment(request):
    """From Overview, where no debt is chosen yet: open the form for the one that needs it most."""
    open_debts = debt_summary(request.user)['open']
    if not open_debts:
        messages.info(request, _('No open debts to pay.'))
        return redirect('debts')
    behind = [d for d in open_debts if d.plan and d.plan.status == 'behind']
    return redirect('add_payment', ([d for d in open_debts if d.days_overdue] or behind or open_debts)[0].id)


def _suggested_payment(debt):
    """What it takes to be on target again, or the usual monthly amount."""
    if debt.due_date and debt.due_date <= timezone.localdate():
        return debt.left or None
    if not debt.plan or not debt.left:
        return None
    missing = debt.plan.difference if debt.plan.status == 'behind' else 0
    return min(debt.left, missing or debt.plan.monthly)


@login_required(login_url='login')
def add_payment(request, debt_id):
    debt = with_balance(_owned_debt(request, debt_id))
    form = PaymentForm(request.POST or None, debt=debt, initial={
        'paid_on': timezone.localdate(), 'amount': _suggested_payment(debt)})
    # Check what is left and save under one write lock, so a double-click can't pay twice
    with transaction.atomic():
        payment = form.save() if form.is_valid() else None
    if payment:
        left = debt.remaining()
        paid = _('%(amount)s OMR paid to %(lender)s.') % {
            'amount': floatformat(payment.amount, '2g'), 'lender': debt.lender}
        status = _('Paid off.') if not left else _('%(amount)s OMR left.') % {'amount': floatformat(left, '2g')}
        messages.success(request, f'{paid} {status}')
        return redirect('debt_details', debt.id)
    return render(request, 'debts/payment_form.html', {
        'form': form, 'debt': debt, 'open_debts': debt_summary(request.user)['open']})


@login_required(login_url='login')
def edit_payment(request, payment_id):
    payment = _owned_payment(request, payment_id)
    form = PaymentForm(request.POST or None, instance=copy(payment), debt=payment.debt)
    with transaction.atomic():
        saved = form.save() if form.is_valid() else None
    if saved:
        messages.success(request, _('Payment updated.'))
        return redirect('debt_details', payment.debt_id)
    return render(request, 'debts/payment_form.html', {
        'form': form, 'debt': with_balance(payment.debt), 'payment': payment})


@login_required(login_url='login')
def delete_payment(request, payment_id):
    payment = _owned_payment(request, payment_id)
    debt = payment.debt
    expense = payment.expense
    if request.method == 'POST':
        with transaction.atomic():
            payment.delete()
            if expense:
                expense.delete()
        messages.success(request, _('Payment deleted.'))
        return redirect('debt_details', debt.id)
    parts = [_('You will owe %(amount)s OMR.') % {'amount': floatformat(debt.remaining() + payment.amount, '2g')}]
    if expense:
        parts.append(_('Its expense is removed too.'))
    parts.append(_("This can't be undone"))
    return render(request, 'confirm_delete.html', {
        'heading': _('Delete this payment?'),
        'consequence': ' '.join(parts),
        'items': [(f"{floatformat(payment.amount, '2g')} OMR",
                   f"{format_date(payment.paid_on, 'j M Y')} · {debt.lender}")],
        'button': _('Delete payment'),
        'cancel_url': reverse('edit_payment', args=[payment.id]),
    })
