from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from expenses.models import money_column


KIND_CHOICES = [
    ('car', _('Car loan')),
    ('home', _('Home loan')),
    ('personal', _('Personal loan')),
    ('study', _('Study loan')),
    ('card', _('Credit card')),
    ('other', _('Other')),
]

# The first six are the defaults for each kind of debt, in the same order
ICON_CHOICES = [
    ('car', _('Car')), ('house', _('House')), ('person', _('Person')), ('study', _('Study')),
    ('card', _('Card')), ('money', _('Money')), ('bank', _('Bank')), ('phone', _('Phone')),
    ('laptop', _('Laptop')), ('motorbike', _('Motorbike')), ('boat', _('Boat')), ('plane', _('Plane')),
    ('ring', _('Ring')), ('heart', _('Health')), ('sofa', _('Furniture')), ('briefcase', _('Work')),
    ('wrench', _('Repairs')), ('gift', _('Gift')),
]
KIND_ICONS = {kind: icon for (kind, _label), (icon, _name) in zip(KIND_CHOICES, ICON_CHOICES)}


class Debt(models.Model):
    """Money the user owes. `amount` is the whole sum to pay back; no interest is calculated."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='debts')
    lender = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='other')
    # Empty means the icon follows the kind
    icon = models.CharField(max_length=10, choices=ICON_CHOICES, blank=True)
    amount = money_column()
    # Together these give the repayment schedule. Without them a due date is split into equal months.
    monthly_payment = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                          validators=[MinValueValidator(Decimal('0.01'))])
    first_payment_on = models.DateField(null=True, blank=True)
    borrowed_on = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=100, blank=True)

    class Meta:
        # Soonest due first; debts without a date come last
        ordering = [models.F('due_date').asc(nulls_last=True), 'borrowed_on', 'id']

    def __str__(self):
        return f'{self.amount} owed to {self.lender}'

    @property
    def symbol(self):
        return self.icon or KIND_ICONS[self.kind]

    def paid(self):
        # Summed in Python so decimals stay exact (SQLite would add them as floats)
        return sum(payment.amount for payment in self.payments.all())

    def remaining(self):
        return max(0, self.amount - self.paid())


class Payment(models.Model):
    debt = models.ForeignKey(Debt, on_delete=models.CASCADE, related_name='payments')
    amount = money_column()
    paid_on = models.DateField(default=timezone.localdate)
    # Set when the user also counted this payment as spending
    expense = models.OneToOneField('expenses.Expense', on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='debt_payment')

    class Meta:
        ordering = ['-paid_on', '-id']

    def __str__(self):
        return f'{self.amount} to {self.debt.lender} on {self.paid_on}'
