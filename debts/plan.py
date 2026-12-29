"""What a debt's schedule says: how much is due by now, what is left, and when it ends."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

CENT = Decimal('0.01')
MAX_TERM = 600  # 50 years of months; anything longer is a typo, not a schedule


def months_between(start, end):
    return (end.year - start.year) * 12 + end.month - start.month


def add_months(day, count, on_day=None):
    """The same day `count` months later, or the last day of a shorter month."""
    year, month = divmod(day.year * 12 + day.month - 1 + count, 12)
    return date(year, month + 1, min(on_day or day.day, monthrange(year, month + 1)[1]))


class Plan:
    """Equal monthly payments, from the debt's own monthly amount or from its due date."""

    def __init__(self, debt, paid, today):
        self.total, self.paid, self.today = Decimal(debt.amount), Decimal(paid), today
        self.left = max(Decimal(0), self.total - self.paid)
        if debt.monthly_payment:
            self.exact = Decimal(debt.monthly_payment)
            self.first = debt.first_payment_on or add_months(debt.borrowed_on, 1)
            self.day = self.first.day
            self.term = int((self.total / self.exact).to_integral_value(ROUND_CEILING))
        else:
            self.term = max(1, months_between(debt.borrowed_on, debt.due_date))
            self.exact = self.total / self.term
            self.day = debt.due_date.day
            self.first = add_months(debt.due_date, 1 - self.term, self.day)
        self.monthly = self.exact.quantize(CENT, ROUND_HALF_UP)

        passed = months_between(self.first, today) + 1
        if passed > 0 and self.due_on(passed - 1) > today:
            passed -= 1
        self.payments_due = min(self.term, max(0, passed))
        self.due = self.scheduled(self.payments_due)
        self.gap = self.paid - self.due
        self.difference = abs(self.gap)
        self.status = 'behind' if self.gap < 0 else 'ahead' if self.gap > 0 else 'on-target'

        # Rounded to a cent first, so thirds of a rial never add an extra payment
        left = (self.left / self.exact).quantize(Decimal('0.0001'))
        self.payments_left = int(left.to_integral_value(ROUND_CEILING))
        next_payment = max(passed, 0)
        self.finish = self.due_on(next_payment + self.payments_left - 1) if self.payments_left else today
        self.months_left = max(self.payments_left, months_between(today, self.finish)) if self.payments_left else 0
        self.due_percentage = float(self.due / self.total * 100)

    @classmethod
    def of(cls, debt, paid, today):
        if debt.monthly_payment:
            fits = Decimal(debt.amount) <= Decimal(debt.monthly_payment) * MAX_TERM
        else:
            # From the due date on everything is due, so there are no months left to split it into
            fits = debt.due_date and debt.due_date > today and months_between(debt.borrowed_on, debt.due_date) <= MAX_TERM
        return cls(debt, paid, today) if fits else None

    def due_on(self, index):
        return add_months(self.first, index, self.day)

    def scheduled(self, count):
        """Everything due once `count` payments have come round."""
        return self.total if count >= self.term else (self.exact * count).quantize(CENT, ROUND_HALF_UP)

    @property
    def years(self):
        return range(self.first.year, self.due_on(self.term - 1).year + 1)

    def schedule(self, year):
        rows = []
        for index in range(self.term):
            due_on = self.due_on(index)
            if due_on.year != year:
                continue
            before = self.scheduled(index)
            size = self.scheduled(index + 1) - before
            covered = min(max(self.paid - before, Decimal(0)), size)
            rows.append({'due_on': due_on, 'amount': size, 'paid': covered, 'status': (
                'paid' if covered >= size else 'due' if due_on <= self.today else 'part' if covered else 'upcoming')})
        return rows
