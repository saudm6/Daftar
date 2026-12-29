from calendar import monthrange
from datetime import timedelta

from .models import CATEGORY_CHOICES, Budget, Expense


def month_summary(user, month):
    """Spending in the month containing `month`, compared with the budgets."""
    expenses = list(Expense.objects.filter(user=user, spent_on__year=month.year, spent_on__month=month.month)
                    .select_related('withdrawal__savings_goal'))
    limits = dict(Budget.objects.filter(user=user).values_list('category', 'limit'))

    categories = []
    for category, label in CATEGORY_CHOICES:
        spent = sum(e.amount for e in expenses if e.category == category)
        limit = limits.get(category)
        if not spent and limit is None:
            continue
        categories.append({
            'category': category,
            'label': label,
            'spent': spent,
            'limit': limit,
            'left': max(0, limit - spent) if limit is not None else None,
            'over': max(0, spent - limit) if limit is not None else None,
            'percentage': int(spent * 100 // limit) if limit else 0,
        })
    categories.sort(key=lambda row: row['spent'], reverse=True)

    budget = sum(limits.values())
    budgeted_spend = sum(row['spent'] for row in categories if row['limit'] is not None)
    return {
        'month': month,
        'expenses': expenses,
        'total': sum(e.amount for e in expenses),
        'categories': categories,
        # Only categories with a limit count against the budget
        'budget': budget,
        'budget_left': max(0, budget - budgeted_spend),
        'budget_over': max(0, budgeted_spend - budget),
        'budget_percentage': int(budgeted_spend * 100 // budget) if budget else 0,
    }


def expense_rows(user):
    """Every expense, newest first, in the short form the charts and the pivot table read."""
    rows = (Expense.objects.filter(user=user)
            .values_list('id', 'amount', 'category', 'spent_on', 'note', 'withdrawal__savings_goal__name'))
    return [{'id': pk, 'value': float(amount), 'category': category, 'date': spent_on.isoformat(),
             'note': note, 'goal': goal or ''} for pk, amount, category, spent_on, note, goal in rows]


def recent_trend(user, today):
    """This month so far against the same days last month, and the daily and monthly totals behind the chart."""
    this_month = today.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    months = [this_month]
    while len(months) < 12:
        months.append((months[-1] - timedelta(days=1)).replace(day=1))
    months.reverse()
    totals = {}
    for amount, spent_on in Expense.objects.filter(user=user, spent_on__gte=months[0]).values_list('amount', 'spent_on'):
        totals[spent_on] = totals.get(spent_on, 0) + amount

    def running(month):
        total, line = 0, []
        for day in range(1, today.day + 1):
            if day <= monthrange(month.year, month.month)[1]:
                total += totals.get(month.replace(day=day), 0)
            line.append(total)
        return line

    current, previous = running(this_month), running(last_month)
    return {
        'change': round((current[-1] - previous[-1]) * 100 / previous[-1], 1) if previous[-1] else None,
        'last_month': last_month,
        'chart': {
            'month': this_month.isoformat(),
            'last_month': last_month.isoformat(),
            'current': [float(v) for v in current],
            'previous': [float(v) for v in previous],
            'year': [{'month': m.isoformat(),
                      'total': float(sum(v for d, v in totals.items() if d.replace(day=1) == m))} for m in months],
        },
    }
