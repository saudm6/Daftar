from datetime import datetime, time

from django import forms
from django.db import transaction
from django.template.defaultfilters import floatformat
from django.utils import timezone
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from registration.forms import money_field
from registration.models import Contribution, SavingsGoal

from .models import CATEGORY_CHOICES, Budget, Expense


class ExpenseForm(forms.ModelForm):
    amount = money_field(_('Amount (OMR)'))
    category = forms.ChoiceField(choices=[('', _('Choose a category'))] + CATEGORY_CHOICES, label=_('Category'))
    goal = forms.ModelChoiceField(
        queryset=SavingsGoal.objects.none(), required=False, empty_label=_('Not from savings'),
        label=_('Paid from a savings goal (optional)'))

    class Meta:
        model = Expense
        fields = ['amount', 'category', 'spent_on', 'note']
        labels = {'spent_on': _('Date'), 'note': _('Name (optional)')}
        widgets = {'spent_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user
        self.order_fields(['amount', 'note', 'category', 'spent_on', 'goal'])
        self.fields['spent_on'].widget.attrs['max'] = timezone.localdate().isoformat()
        goal_field = self.fields['goal']
        # A completed goal with nothing left in it can't pay for anything, unless it already paid for this expense
        paid_by = self.instance.withdrawal.savings_goal_id if self.instance.withdrawal else None
        spent = [goal.pk for goal in SavingsGoal.objects.filter(user=user, completed_on__isnull=False).exclude(pk=paid_by)
                 if goal.get_total_contributed() <= 0]
        goal_field.queryset = SavingsGoal.objects.filter(user=user).exclude(pk__in=spent)
        goal_field.label_from_instance = lambda goal: (
            _('%(name)s (%(amount)s Omani rials saved)')
            % {'name': goal.name, 'amount': floatformat(goal.get_total_contributed(), '2g')})
        if self.instance.withdrawal:
            self.initial['goal'] = self.instance.withdrawal.savings_goal_id

    def clean_spent_on(self):
        spent_on = self.cleaned_data['spent_on']
        if spent_on > timezone.localdate():
            raise forms.ValidationError(_('Choose today or an earlier date'))
        return spent_on

    def clean(self):
        cleaned_data = super().clean()
        goal, amount = cleaned_data.get('goal'), cleaned_data.get('amount')
        if goal and amount:
            available = goal.get_total_contributed()
            old = self.instance.withdrawal
            if old and old.savings_goal_id == goal.pk:
                available += old.amount
            if amount > available:
                self.add_error('amount', _('Only %(amount)s OMR is saved towards %(goal)s. Enter that much or less.')
                               % {'amount': floatformat(available, '2g'), 'goal': goal.name})
        return cleaned_data

    @transaction.atomic
    def save(self):
        expense = super().save(commit=False)
        goal = self.cleaned_data['goal']
        old = expense.withdrawal
        if goal:
            withdrawal = old or Contribution(transaction_type=Contribution.WITHDRAWAL)
            withdrawal.savings_goal = goal
            withdrawal.amount = expense.amount
            withdrawal.save()
            # The goal's history should show the day the money was spent.
            # update() is needed because the date field is set automatically on create.
            if timezone.localtime(withdrawal.date).date() != expense.spent_on:
                withdrawal.date = timezone.make_aware(datetime.combine(expense.spent_on, time(12)))
                Contribution.objects.filter(pk=withdrawal.pk).update(date=withdrawal.date)
            expense.withdrawal = withdrawal
        else:
            expense.withdrawal = None
        expense.save()
        if old and not goal:
            old.delete()
        return expense


class BudgetForm(forms.Form):
    """One optional monthly limit per category."""

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        saved = dict(Budget.objects.filter(user=user).values_list('category', 'limit'))
        for category, label in CATEGORY_CHOICES:
            self.fields[category] = money_field(
                format_lazy('{} (OMR)', label), error=_('Enter a limit above 0, or leave it empty'), required=False)
            self.initial[category] = saved.get(category)

    @transaction.atomic
    def save(self):
        for category, label in CATEGORY_CHOICES:
            limit = self.cleaned_data.get(category)
            if limit is None:
                Budget.objects.filter(user=self.user, category=category).delete()
            else:
                Budget.objects.update_or_create(user=self.user, category=category, defaults={'limit': limit})
