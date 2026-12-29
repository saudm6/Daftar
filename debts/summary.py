from django.utils import timezone

from .models import Debt
from .plan import Plan, months_between


def with_balance(debt, today=None):
    """Attach what has been paid, what is left, how late the debt is and what its schedule says."""
    today = today or timezone.localdate()
    debt.paid_amount = debt.paid()
    debt.left = max(0, debt.amount - debt.paid_amount)
    debt.percentage = int(debt.paid_amount * 100 // debt.amount)
    late = bool(debt.left and debt.due_date and debt.due_date < today)
    debt.days_overdue = (today - debt.due_date).days if late else 0
    debt.plan = Plan.of(debt, debt.paid_amount, today)
    return debt


def debt_summary(user):
    today = timezone.localdate()
    debts = [with_balance(d, today) for d in Debt.objects.filter(user=user).prefetch_related('payments')]
    open_debts = [d for d in debts if d.left]
    planned = [d.plan for d in open_debts if d.plan]
    borrowed = sum(d.amount for d in open_debts)
    owed = sum(d.left for d in open_debts)
    return {
        'open': open_debts,
        'settled': [d for d in debts if not d.left],
        'owed': owed,
        'overdue': [d for d in open_debts if d.days_overdue],
        # Share of the still-open debts already paid back
        'percentage': int((borrowed - owed) * 100 // borrowed) if borrowed else 0,
        'monthly': sum(p.monthly for p in planned),
        'payments_left': sum(p.payments_left for p in planned),
        # Only known when every open debt has a schedule
        'debt_free': max(p.finish for p in planned) if planned and len(planned) == len(open_debts) else None,
        'months_left': max((p.months_left for p in planned), default=0),
    }


def timeline(debts, today):
    """Where each debt starts, is now and ends, in percentages of one shared stretch of years."""
    planned = [d.plan for d in debts if d.plan]
    if not planned:
        return None
    start = min(today, *(p.first for p in planned)).replace(day=1)
    ends = [max(p.finish, p.due_on(p.term - 1)) for p in planned] + [today]
    span = months_between(start, max(ends)) + 1

    def at(day):
        return round(months_between(start, day) / span * 100, 2)

    lanes = []
    for debt in debts:
        lane = {'debt': debt}
        if debt.plan:
            lane['left'] = at(debt.plan.first)
            lane['width'] = round(at(debt.plan.finish) + 100 / span - lane['left'], 2)
        lanes.append(lane)
    years = [year for year in range(start.year + (start.month > 1), start.year + span // 12 + 2)
             if months_between(start, start.replace(year=year, month=1)) < span]
    step = -(-len(years) // 6) or 1
    ticks = [{'year': y, 'at': at(start.replace(year=y, month=1))} for y in years[::step]]
    return {'lanes': lanes, 'now': round((months_between(start, today) + 1) / span * 100, 2),
            # A label this close to the end would run past it
            'years': [tick for tick in ticks if tick['at'] <= 92]}
