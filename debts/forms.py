from django import forms
from django.db import transaction
from django.template.defaultfilters import floatformat
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from expenses.models import Expense
from registration.forms import money_field

from .models import ICON_CHOICES, KIND_ICONS, Debt, Payment
from .plan import MAX_TERM, add_months


def date_input():
    return forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


def not_in_future(value):
    if value > timezone.localdate():
        raise forms.ValidationError(_('Choose today or an earlier date'))
    return value


class DebtForm(forms.ModelForm):
    icon = forms.ChoiceField(choices=ICON_CHOICES, required=False, label=_('Icon'), widget=forms.RadioSelect)
    amount = money_field(_('Total to pay (OMR)'))
    monthly_payment = money_field(_('Each month (OMR)'), required=False)
    already_paid = money_field(_('Already paid (OMR)'), required=False)

    class Meta:
        model = Debt
        fields = ['lender', 'kind', 'icon', 'amount', 'monthly_payment', 'first_payment_on',
                  'borrowed_on', 'due_date', 'note']
        labels = {'lender': _('Name'), 'kind': _('Type'), 'first_payment_on': _('First payment'), 'borrowed_on': _('Date borrowed'),
                  'due_date': _('Due date (optional)'), 'note': _('Note (optional)')}
        widgets = {'first_payment_on': date_input(), 'borrowed_on': date_input(), 'due_date': date_input()}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user
        self.fields['kind'].required = False
        self.fields['icon'].initial = self.initial['icon'] = self.instance.symbol
        if self.instance.pk:
            del self.fields['already_paid']  # its payments are already recorded
        self.fields['borrowed_on'].widget.attrs['max'] = timezone.localdate().isoformat()

    def clean_kind(self):
        return self.cleaned_data['kind'] or self.instance.kind

    def clean_borrowed_on(self):
        return not_in_future(self.cleaned_data['borrowed_on'])

    def clean(self):
        cleaned_data = super().clean()
        borrowed, due = cleaned_data.get('borrowed_on'), cleaned_data.get('due_date')
        if borrowed and due and due < borrowed:
            self.add_error('due_date', _('The due date cannot be before the date borrowed'))
        amount, monthly = cleaned_data.get('amount'), cleaned_data.get('monthly_payment')
        first = cleaned_data.get('first_payment_on')
        if monthly and borrowed and not first:
            cleaned_data['first_payment_on'] = add_months(borrowed, 1)
        if first and borrowed and first < borrowed:
            self.add_error('first_payment_on', _('The first payment cannot be before the date borrowed'))
        if amount and monthly and monthly > amount:
            self.add_error('monthly_payment', _('This is more than the total to pay'))
        elif amount and monthly and amount > monthly * MAX_TERM:
            self.add_error('monthly_payment', _('Paying this off would take more than 50 years. Enter a higher amount'))
        # Keep only a choice that differs from the kind's own icon, so the icon can still follow the kind
        if cleaned_data.get('icon') == KIND_ICONS.get(cleaned_data.get('kind')):
            cleaned_data['icon'] = ''
        if amount and (cleaned_data.get('already_paid') or 0) > amount:
            self.add_error('already_paid', _('This is more than the total to pay'))
        if amount and self.instance.pk and amount < self.instance.paid():
            self.add_error('amount', _('You have already paid %(amount)s OMR. Enter that much or more.')
                           % {'amount': floatformat(self.instance.paid(), '2g')})
        return cleaned_data

    def save(self):
        debt = super().save()
        if self.cleaned_data.get('already_paid'):
            debt.payments.create(amount=self.cleaned_data['already_paid'])
        return debt


class PaymentForm(forms.ModelForm):
    amount = money_field(_('Amount (OMR)'))
    count_as_expense = forms.BooleanField(
        required=False, label=_('Count this as an expense'),
        help_text=_('Adds it to your spending for that month'))

    class Meta:
        model = Payment
        fields = ['amount', 'paid_on']
        labels = {'paid_on': _('Payment date')}
        widgets = {'paid_on': date_input()}

    def __init__(self, *args, debt, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.debt = debt
        self.fields['paid_on'].widget.attrs['max'] = timezone.localdate().isoformat()
        self.initial['count_as_expense'] = bool(self.instance.expense)

    def clean_paid_on(self):
        paid_on = not_in_future(self.cleaned_data['paid_on'])
        if paid_on < self.instance.debt.borrowed_on:
            raise forms.ValidationError(_('The payment cannot be before the date borrowed'))
        return paid_on

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        left = self.instance.debt.remaining()
        if self.instance.pk:  # the instance still holds the saved amount here
            left += self.instance.amount
        if amount > left:
            raise forms.ValidationError(_('Only %(amount)s OMR is left to pay. Enter that much or less.')
                                        % {'amount': floatformat(left, '2g')})
        return amount

    @transaction.atomic
    def save(self):
        payment = super().save(commit=False)
        counted = self.cleaned_data['count_as_expense']
        old = payment.expense
        if counted:
            expense = old or Expense(user=payment.debt.user, category='debt_repayment')
            expense.amount = payment.amount
            expense.spent_on = payment.paid_on
            expense.note = payment.debt.lender
            expense.save()
            payment.expense = expense
        else:
            payment.expense = None
        payment.save()
        if old and not counted:
            old.delete()
        return payment
