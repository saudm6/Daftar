from copy import copy

from django.shortcuts import render, redirect, get_object_or_404
from django.template.defaultfilters import date as format_date, floatformat
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from .forms import CreateUserForm
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.transaction import atomic
from django.views.decorators.http import require_POST
from django.contrib.auth import authenticate, login, logout
from .models import SavingsGoal, Contribution, Preferences, WishlistItem
from .forms import SavingsGoalForm, PreferencesForm, ContributionForm, WishlistItemForm, StartSavingForm
from datetime import date, timedelta

from debts.summary import debt_summary
from expenses.summary import month_summary, recent_trend


def salary_month(moment, salary_day):
    """First day of the salary month a transaction belongs to: money before payday still comes from last month's salary."""
    day = timezone.localtime(moment).date()
    start = day.replace(day=1)
    return start if day.day >= salary_day else (start - timedelta(days=1)).replace(day=1)


# Create your views here.
@login_required(login_url='login')
def home(request):
    today = timezone.localdate()
    owing = debt_summary(request.user)
    if not (owing['open'] or owing['settled']):
        owing = None
    trend = recent_trend(request.user, today)
    return render(request, 'home.html', {
        'spending': month_summary(request.user, today),
        'owing': owing,
        'trend': trend,
        'is_new': not (owing or request.user.expenses.exists() or request.user.savings_goals.exists()),
    })


def savings_summary(user):
    """Totals, monthly saving and the nearest date, across all of a user's goals."""
    goals = list(SavingsGoal.objects.filter(user=user))
    if not goals:
        return {'has_goals': False}

    today = date.today()
    total_saved = 0
    total_target = 0
    total_funded = 0  # each goal counts up to its own target, so a surplus can't mask a gap
    goal_progress = []

    for g in goals:
        contributed = g.get_total_contributed()
        total_saved += contributed
        if not g.completed_on:
            total_target += g.target_amount
            total_funded += min(contributed, g.target_amount)
        goal_progress.append({'goal': g, 'percentage': g.percentage_of_target(contributed),
                              'remaining': g.remaining(contributed)})

    # Unfinished goals first, most urgent at the top
    goal_progress.sort(key=lambda gp: (gp['percentage'] >= 100, gp['goal'].target_date))

    incomplete = [gp for gp in goal_progress if gp['percentage'] < 100]
    def timing(gp):
        days_left = (gp['goal'].target_date - today).days
        return {'goal': gp['goal'], 'days_left': days_left, 'days_overdue': -days_left}

    ahead = [timing(gp) for gp in incomplete if gp['goal'].target_date >= today]
    overdue = [timing(gp) for gp in incomplete if gp['goal'].target_date < today]
    upcoming_goal = (ahead or overdue or [None])[0]
    also_overdue = overdue if ahead else []

    preferences = Preferences.of(user)
    # Deposits and withdrawals per salary month, newest first, for the last six months
    by_month = {}
    for c in Contribution.objects.filter(savings_goal__user=user):
        row = by_month.setdefault(salary_month(c.date, preferences.salary_day), {'deposited': 0, 'withdrawn': 0})
        row['withdrawn' if c.transaction_type == Contribution.WITHDRAWAL else 'deposited'] += c.amount
    monthly = []
    month = today.replace(day=1)
    for _ in range(6):
        row = by_month.get(month, {'deposited': 0, 'withdrawn': 0})
        monthly.append({'month': month, **row, 'net': row['deposited'] - row['withdrawn']})
        month = (month - timedelta(days=1)).replace(day=1)
    # Compare the latest salary that has arrived with the one before it
    latest = 0 if monthly[0]['month'] == salary_month(timezone.now(), preferences.salary_day) else 1

    # Deposits to any goal count; spending from a goal later doesn't undo the month's saving
    deposited = monthly[latest]['deposited']
    target = preferences.monthly_target

    overall_percentage = int(total_funded * 100 // total_target) if total_target > 0 else 0

    return {
        'has_goals': True,
        'total_saved': total_saved,
        'total_target': total_target,
        'goal_count': sum(not g.completed_on for g in goals),
        'overall_percentage': overall_percentage,
        'goal_progress': goal_progress,
        'monthly': monthly,
        'latest': monthly[latest],
        'previous': monthly[latest + 1],
        'net_change': monthly[latest]['net'] - monthly[latest + 1]['net'],
        'salary_day': preferences.salary_day,
        'monthly_target': target,
        'monthly_target_left': max(target - deposited, 0) if target else 0,
        'monthly_target_percentage': min(int(deposited * 100 // target), 100) if target else 0,
        'upcoming_goal': upcoming_goal,
        'also_overdue': also_overdue,
    }


def register(request):
    form = CreateUserForm()
    if request.method == 'POST':
        form = CreateUserForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, _('Account created. Log in to continue'))
            return redirect('login')
    context = {'form': form}
    return render(request, 'authentication/register.html', context)

def login_view(request):
    if request.method == "POST":
        email = request.POST.get('email')
        password = request.POST.get('password')
        user = authenticate(request, username= email, password= password)
        if user is not None:
            login(request, user)
            next_url = request.GET.get('next', '')
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
                return redirect(next_url)
            return redirect('home')
        else:
            messages.error(request, _('Invalid email or password'))
    return render(request, 'authentication/login.html', {'email': request.POST.get('email', '')})

@login_required(login_url='login')
def edit_preferences(request):
    with atomic():
        form = PreferencesForm(request.POST or None, instance=Preferences.of(request.user))
        saved = form.save() if form.is_valid() else None
    if saved:
        messages.success(request, _('Settings saved.'))
        return redirect('home')
    return render(request, 'preferences.html', {'form': form})

@require_POST
def logoutUser(request):
    logout(request)
    return redirect('login')

def _add_progress(goal):
    """Everything the goals list shows about how far a goal has come."""
    goal.saved = goal.get_total_contributed()
    goal.progress_percentage = goal.percentage_of_target(goal.saved)
    goal.remaining_amount = goal.remaining(goal.saved)
    goal.surplus = 0 if goal.completed_on else max(0, goal.saved - goal.target_amount)
    goal.days_left = (goal.target_date - date.today()).days
    goal.days_overdue = -goal.days_left
    goal.milestone = next((label for percent, label in MILESTONES if goal.progress_percentage >= percent), None)

@login_required(login_url='login')
def manage_savings_goal(request, goal_id=None):
    if goal_id:
        # Update or delete a specific goal
        goal = get_object_or_404(SavingsGoal, pk=goal_id, user=request.user)
    else:
        # Create a new goal
        goal = None

    if request.method == 'POST':
        form = SavingsGoalForm(request.POST, instance=goal)
        if 'delete' in request.POST:
            # Handle delete
            if goal:
                goal.delete()
            return redirect('manage_savings_goal')  # Redirect to the list or create page

        if form.is_valid():
            savings_goal = form.save(commit=False)
            if goal is None:  # Only set the user if creating a new goal
                savings_goal.user = request.user
            savings_goal.save()
            if goal:
                messages.success(request, _('Goal updated.'))
                return redirect('manage_savings_goal')
            messages.success(request, _('Goal created. Add your first deposit.'))
            return redirect('goal_details', savings_goal.id)

    else:
        form = SavingsGoalForm(instance=goal)

    # Fetch all goals for the logged-in user, applying any category filter / sort from the querystring
    goals_qs = SavingsGoal.objects.filter(user=request.user, completed_on=None)

    selected_category = request.GET.get('category', '')
    if selected_category:
        goals_qs = goals_qs.filter(category=selected_category)

    sort_by = request.GET.get('sort', '')
    if sort_by == 'name':
        goals_qs = goals_qs.order_by('name')
    elif sort_by == 'target_date':
        goals_qs = goals_qs.order_by('target_date')

    goals = list(goals_qs)
    for g in goals:
        _add_progress(g)

    if sort_by in ('progress_desc', 'progress_asc'):
        goals.sort(key=lambda g: g.progress_percentage, reverse=(sort_by == 'progress_desc'))

    return render(request, 'savings_goals.html', {
        **savings_summary(request.user),
        'form': form,
        # The form is its own step: opened by the New goal button, or while editing or fixing one
        'show_form': bool(goal or 'new' in request.GET or form.is_bound),
        'goal': goal,
        'goals': goals,
        'accomplished': SavingsGoal.objects.filter(user=request.user, completed_on__isnull=False).order_by('-completed_on', '-id'),
        'category_choices': SavingsGoal.CATEGORY_CHOICES,
        'selected_category': selected_category,
        'sort_by': sort_by,
    })

@login_required(login_url='login')
def toggle_goal_completed(request, goal_id):
    goal = get_object_or_404(SavingsGoal, pk=goal_id, user=request.user)
    if request.method == 'POST':
        if goal.completed_on:
            goal.completed_on = None
            messages.success(request, _('%(goal)s is open again.') % {'goal': goal.name})
        else:
            goal.completed_on = timezone.localdate()
            messages.success(request, _('%(goal)s completed. Spending from it no longer lowers its progress.') % {'goal': goal.name})
        goal.save(update_fields=['completed_on'])
    return redirect('goal_details', goal.id)

@login_required(login_url='login')
def delete_goals(request):
    if request.method == 'POST':
        goals_to_delete = request.POST.getlist('goals_to_delete')
        goals = SavingsGoal.objects.filter(id__in=goals_to_delete, user=request.user)
        count = goals.count()
        if count and 'confirm' not in request.POST:
            items = []
            for goal in goals:
                transactions = goal.contributions.count()
                counted = ngettext('%(count)d transaction', '%(count)d transactions', transactions) % {'count': transactions}
                items.append((goal.name, _('%(transactions)s, %(amount)s Omani rials saved') % {
                    'transactions': counted, 'amount': floatformat(goal.get_total_contributed(), '2g')}))
            return render(request, 'confirm_delete.html', {
                'heading': (_('Delete %(name)s?') % {'name': items[0][0]} if count == 1
                            else ngettext('Delete %(count)d goal?', 'Delete %(count)d goals?', count) % {'count': count}),
                'consequence': _("The transaction history goes too. This can't be undone"),
                'items': items,
                'hidden': [('goals_to_delete', goal.id) for goal in goals] + [('confirm', '1')],
                'button': _('Delete goal') if count == 1 else _('Delete goals'),
                'cancel_url': reverse('manage_savings_goal'),
            })
        goals.delete()
        if count:
            messages.success(request, ngettext('%(count)d goal deleted.', '%(count)d goals deleted.', count) % {'count': count})
        else:
            messages.info(request, _('No goals selected.'))
    return redirect('manage_savings_goal')

# View for making contributions and viewing contributions history
@login_required(login_url='login')
def contribute(request):
    if request.method == 'POST':
        form = ContributionForm(request.POST, user=request.user)
        with atomic():
            saved = form.save() if form.is_valid() else None
        if saved:
            goal = saved.savings_goal
            total = goal.get_total_contributed()
            details = {'amount': floatformat(saved.amount, '2g'), 'goal': goal.name}
            moved = (_('−%(amount)s OMR from %(goal)s.') if saved.transaction_type == Contribution.WITHDRAWAL
                     else _('+%(amount)s OMR to %(goal)s.')) % details
            status = (_('Fully funded.') if total >= goal.target_amount
                      else _('%(amount)s OMR to go.') % {'amount': floatformat(goal.target_amount - total, '2g')})
            messages.success(request, f'{moved} {status}')
            # Back to the same page, with the same goal still chosen
            return redirect(f"{reverse('contribute')}?goal={saved.savings_goal_id}")
    else:
        form = ContributionForm(user=request.user, initial={'savings_goal': request.GET.get('goal')})

    # Fetch all contributions and open goals for the current user
    contributions = (Contribution.objects.filter(savings_goal__user=request.user)
                     .select_related('savings_goal').order_by('-date'))
    goals = SavingsGoal.objects.filter(user=request.user, completed_on=None)
    total_count = contributions.count()
    show_all = 'all' in request.GET
    if not show_all:
        contributions = contributions[:10]

    return render(request, 'contribute.html', {
        'form': form, 'goals': goals, 'contributions': contributions,
        'total_count': total_count, 'has_more': not show_all and total_count > 10,
    })

@login_required(login_url='login')
def edit_transaction(request, transaction_id):
    transaction = get_object_or_404(Contribution, pk=transaction_id, savings_goal__user=request.user)
    if getattr(transaction, 'expense', None):
        messages.info(request, _('This withdrawal belongs to an expense. Change it here.'))
        return redirect('edit_expense', transaction.expense.id)
    # The form writes into a copy, so the page keeps describing the saved record
    form = ContributionForm(request.POST or None, instance=copy(transaction), user=request.user)
    with atomic():
        saved = form.save() if form.is_valid() else None
    if saved:
        messages.success(request, _('Transaction updated.'))
        return redirect('goal_details', saved.savings_goal_id)
    return render(request, 'edit_transaction.html', {'form': form, 'transaction': transaction})

@login_required(login_url='login')
def delete_transaction(request, transaction_id):
    transaction = get_object_or_404(Contribution, pk=transaction_id, savings_goal__user=request.user)
    if getattr(transaction, 'expense', None):
        messages.info(request, _('This withdrawal belongs to an expense. Change it here.'))
        return redirect('edit_expense', transaction.expense.id)
    goal = transaction.savings_goal
    # Check the balance and delete under one write lock, so a withdrawal can't slip in between
    with atomic():
        balance_after = goal.get_total_contributed() - transaction.signed_amount
        blocked = balance_after < 0
        if request.method == 'POST' and not blocked:
            transaction.delete()
    if request.method == 'POST' and not blocked:
        messages.success(request, _('Transaction deleted.'))
        return redirect('goal_details', goal.id)
    is_withdrawal = transaction.transaction_type == Contribution.WITHDRAWAL
    return render(request, 'confirm_delete.html', {
        'heading': _('Delete this withdrawal?') if is_withdrawal else _('Delete this deposit?'),
        'consequence': (
            _('%(goal)s would drop below zero. Delete or reduce its withdrawals first') % {'goal': goal.name} if blocked
            else _("%(goal)s will show %(amount)s OMR saved. This can't be undone")
            % {'goal': goal.name, 'amount': floatformat(balance_after, '2g')}),
        'items': [(f"{floatformat(transaction.amount, '2g')} OMR",
                   f"{format_date(timezone.localtime(transaction.date), _('j M Y, H:i'))} · {goal.name}")],
        'button': None if blocked else (_('Delete withdrawal') if is_withdrawal else _('Delete deposit')),
        'cancel_url': reverse('goal_details', args=[goal.id]),
    })

# Builds the running-balance step chart for a goal, in percentages of the plot box.
# Each transaction is one evenly spaced step, so several entries on one day stay readable.
# Gridlines sit at the 25/50/75/100% milestones of the target.
def build_contribution_chart(contributions_ascending, target):
    items = list(contributions_ascending)
    if not items:
        return None

    target = float(target)
    balances = []
    balance = 0.0
    for c in items:
        balance += float(c.amount) if c.transaction_type == Contribution.DEPOSIT else -float(c.amount)
        balances.append(round(balance, 2))

    low = min(0.0, min(balances))
    high = max(target, max(balances)) or 1.0
    top_pad = 8  # room for the current-balance label

    def y(value):
        return round(100 - (value - low) / (high - low) * (100 - top_pad), 2)

    step = 100 / (len(items) + 1)
    line = f"M0 {y(0)}"
    points, drops = [], []
    previous = 0.0
    for i, (c, balance) in enumerate(zip(items, balances)):
        x = round(step * (i + 1), 2)
        is_withdrawal = c.transaction_type == Contribution.WITHDRAWAL
        line += f" H{x} V{y(balance)}"
        if is_withdrawal:
            drops.append({'x': x, 'y1': y(previous), 'y2': y(balance)})
        points.append({
            'x': x,
            'y': y(balance),
            'is_withdrawal': is_withdrawal,
            'date': c.date,
            'show_date': len(items) <= 8 or i in (0, len(items) - 1),
            'tooltip': _('%(date)s — %(amount)s Omani rials') % {
                'date': format_date(timezone.localtime(c.date), 'j M Y'),
                'amount': f"{'−' if is_withdrawal else '+'}{c.amount}"},
        })
        previous = balance
    line += " H100"

    grid = [{'y': y(target * f), 'value': target * f, 'is_target': f == 1, 'show_label': False}
            for f in (0, .25, .5, .75, 1)]
    # Label the target and zero first, then any gridline with room to spare
    placed = []
    for i in (4, 0, 2, 1, 3):
        if all(abs(grid[i]['y'] - other) >= 7 for other in placed):
            grid[i]['show_label'] = True
            placed.append(grid[i]['y'])

    return {
        'line': line,
        'area': f"{line} V{y(0)} H0 Z",
        'points': points,
        'drops': drops,
        'grid': grid,
        'last_y': y(balances[-1]),
        'has_withdrawals': bool(drops),
    }

# View for displaying details of a specific goal
@login_required(login_url='login')
def goal_details(request, goal_id):
    goal = get_object_or_404(SavingsGoal, pk=goal_id, user=request.user)
    contributions = Contribution.objects.filter(savings_goal=goal).order_by('-date')
    total_contributed = goal.get_total_contributed()
    chart = build_contribution_chart(contributions.order_by('date'), goal.target_amount)
    return render(request, 'goal_details.html', {
        'goal': goal,
        'contributions': contributions,
        'total_contributed': total_contributed,
        'percentage': goal.percentage_of_target(total_contributed),
        'surplus': max(0, total_contributed - goal.target_amount),
        'ready_to_complete': not goal.completed_on and goal.reached_target(),
        'chart': chart,
    })

MILESTONES = [
    (100, gettext_lazy('Funded')),
    (75, gettext_lazy('Past 75%')),
    (50, gettext_lazy('Past halfway')),
    (25, gettext_lazy('Past 25%')),
]

# View for creating/editing wishlist items and listing the user's wishlist
@login_required(login_url='login')
def manage_wishlist(request, item_id=None):
    if item_id:
        item = get_object_or_404(WishlistItem, pk=item_id, user=request.user)
    else:
        item = None

    if request.method == 'POST':
        form = WishlistItemForm(request.POST, instance=item)
        if 'delete' in request.POST:
            if item:
                item.delete()
            return redirect('manage_wishlist')

        if form.is_valid():
            wishlist_item = form.save(commit=False)
            if item is None:
                wishlist_item.user = request.user
            wishlist_item.save()
            messages.success(request, _('Wishlist item updated.') if item else _('Added to your wishlist.'))
            return redirect('manage_wishlist')
    else:
        form = WishlistItemForm(instance=item)

    items_qs = WishlistItem.objects.filter(user=request.user)

    selected_priority = request.GET.get('priority', '')
    if selected_priority:
        items_qs = items_qs.filter(priority=selected_priority)

    sort_by = request.GET.get('sort', '')
    priority_order = {WishlistItem.PRIORITY_HIGH: 0, WishlistItem.PRIORITY_MEDIUM: 1, WishlistItem.PRIORITY_LOW: 2}
    if sort_by == 'name':
        items = sorted(items_qs, key=lambda i: i.name.lower())
    elif sort_by == 'cost_desc':
        items = sorted(items_qs, key=lambda i: (i.estimated_cost is None, -(i.estimated_cost or 0)))
    elif sort_by == 'cost_asc':
        items = sorted(items_qs, key=lambda i: (i.estimated_cost is None, (i.estimated_cost or 0)))
    else:
        items = sorted(items_qs, key=lambda i: (i.is_achieved, priority_order.get(i.priority, 1)))

    for wish in items:
        if wish.linked_goal:
            wish.goal_funded = wish.linked_goal.get_total_contributed() >= wish.linked_goal.target_amount

    return render(request, 'wishlist.html', {
        'form': form,
        'item': item,
        'items': items,
        'priority_choices': WishlistItem.PRIORITY_CHOICES,
        'selected_priority': selected_priority,
        'sort_by': sort_by,
    })

@login_required(login_url='login')
def delete_wishlist_items(request):
    if request.method == 'POST':
        items_to_delete = request.POST.getlist('items_to_delete')
        items = WishlistItem.objects.filter(id__in=items_to_delete, user=request.user)
        count = items.count()
        if count and 'confirm' not in request.POST:
            rows = [(item.name, _('About %(amount)s OMR') % {'amount': floatformat(item.estimated_cost, '2g')}
                     if item.estimated_cost is not None else _('No estimated cost')) for item in items]
            return render(request, 'confirm_delete.html', {
                'heading': (_('Delete %(name)s?') % {'name': rows[0][0]} if count == 1
                            else ngettext('Delete %(count)d wishlist item?', 'Delete %(count)d wishlist items?', count)
                            % {'count': count}),
                'consequence': _("This can't be undone. Linked savings goals are kept"),
                'items': rows,
                'hidden': [('items_to_delete', item.id) for item in items] + [('confirm', '1')],
                'button': ngettext('Delete item', 'Delete items', count),
                'cancel_url': reverse('manage_wishlist'),
            })
        items.delete()
        if count:
            messages.success(request, ngettext('%(count)d item deleted.', '%(count)d items deleted.', count) % {'count': count})
        else:
            messages.info(request, _('No items selected.'))
    return redirect('manage_wishlist')

@login_required(login_url='login')
def toggle_wishlist_achieved(request, item_id):
    if request.method == 'POST':
        item = get_object_or_404(WishlistItem, pk=item_id, user=request.user)
        item.is_achieved = not item.is_achieved
        item.save()
        messages.success(request, _('Wishlist item updated.'))
    return redirect('manage_wishlist')

# Lets the user review/adjust the target amount and date before turning a wishlist
# item into a real savings goal, rather than silently picking defaults for them.
@login_required(login_url='login')
def start_saving_for_wishlist_item(request, item_id):
    item = get_object_or_404(WishlistItem, pk=item_id, user=request.user)
    if item.linked_goal:
        return redirect('manage_wishlist')

    if request.method == 'POST':
        form = StartSavingForm(request.POST)
        if form.is_valid():
            goal = SavingsGoal.objects.create(
                user=request.user,
                name=form.cleaned_data['name'],
                category=form.cleaned_data['category'],
                target_amount=form.cleaned_data['target_amount'],
                target_date=form.cleaned_data['target_date'],
            )
            item.linked_goal = goal
            item.save()
            messages.success(request, _('Goal created from your wishlist. Add your first deposit.'))
            return redirect('goal_details', goal.id)
    else:
        form = StartSavingForm(initial={
            'name': item.name,
            'category': 'other',
            'target_amount': item.estimated_cost or None,
            'target_date': date.today() + timedelta(days=90),
        })

    return render(request, 'start_saving.html', {'form': form, 'item': item})
