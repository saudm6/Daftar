from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from registration.models import Contribution, SavingsGoal

from .models import Budget, Expense


class ExpenseTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('saver', 'saver@example.com', 'pw')
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        self.today = timezone.localdate()

    def goal(self, saved=500, name='Trip'):
        goal = SavingsGoal.objects.create(user=self.user, name=name, target_amount=1000,
                                          target_date=self.today + timedelta(days=90))
        if saved:
            Contribution.objects.create(savings_goal=goal, amount=saved)
        return goal

    def post(self, url=None, amount='25', category='food', goal=None, spent_on=None, **extra):
        return self.client.post(url or reverse('add_expense'), {
            'amount': amount, 'category': category, 'spent_on': spent_on or self.today,
            'note': '', 'goal': goal.id if goal else '', **extra})


class LoggingTests(ExpenseTestCase):
    def test_add_edit_delete(self):
        self.post(amount='25.50')
        expense = Expense.objects.get()
        self.assertEqual((expense.user, expense.amount), (self.user, Decimal('25.50')))
        self.post(reverse('edit_expense', args=[expense.id]), amount='30')
        self.assertEqual(Expense.objects.get().amount, Decimal('30'))
        url = reverse('delete_expense', args=[expense.id])
        self.assertContains(self.client.get(url), 'Delete this expense?')
        self.assertTrue(Expense.objects.exists())
        self.client.post(url)
        self.assertFalse(Expense.objects.exists())

    def test_car_repairs_can_be_logged_and_budgeted(self):
        self.client.post(reverse('budgets'), {'car_repairs': '100'})
        self.post(amount='40', category='car_repairs')
        rows = self.client.get(reverse('expenses')).context['summary']['categories']
        self.assertEqual([(r['category'], r['left']) for r in rows], [('car_repairs', Decimal('60'))])

    def test_bad_input_is_rejected(self):
        self.post(amount='0')
        self.post(amount='-4')
        self.post(spent_on=self.today + timedelta(days=1))
        self.post(category='')
        self.assertFalse(Expense.objects.exists())

    def test_private_to_its_owner(self):
        self.post()
        expense = Expense.objects.get()
        other = User.objects.create_user('other', 'other@example.com', 'pw')
        self.client.force_login(other, backend='django.contrib.auth.backends.ModelBackend')
        for name in ('edit_expense', 'delete_expense'):
            self.assertEqual(self.client.post(reverse(name, args=[expense.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('expenses')).context['summary']['total'], 0)
        self.client.logout()
        for url in (reverse('expenses'), reverse('add_expense'), reverse('budgets')):
            self.assertEqual(self.client.get(url).status_code, 302)


class MonthAndBudgetTests(ExpenseTestCase):
    def test_a_month_far_in_the_past_falls_back_to_this_month(self):
        for month in ('0001-01', '0002-01', '1800-12'):
            response = self.client.get(reverse('expenses') + f'?month={month}')
            self.assertEqual(response.status_code, 200, month)
            self.assertEqual(response.context['summary']['month'], timezone.localdate().replace(day=1), month)

    def test_month_totals_and_budget_status(self):
        last_month = self.today.replace(day=1) - timedelta(days=1)
        self.client.post(reverse('budgets'), {'food': '40', 'transport': '100'})
        self.post(amount='30')
        self.post(amount='25')
        self.post(amount='10', category='shopping')
        self.post(amount='99', spent_on=last_month)

        summary = self.client.get(reverse('expenses')).context['summary']
        self.assertEqual(summary['total'], Decimal('65'))
        rows = {row['category']: row for row in summary['categories']}
        self.assertEqual(rows['food']['over'], Decimal('15'))
        self.assertEqual(rows['transport']['left'], Decimal('100'))
        self.assertIsNone(rows['shopping']['limit'])
        self.assertEqual(summary['budget'], Decimal('140'))
        self.assertEqual(summary['budget_left'], Decimal('85'))  # shopping has no limit

        older = self.client.get(reverse('expenses') + f'?month={last_month:%Y-%m}')
        self.assertEqual(older.context['summary']['total'], Decimal('99'))
        self.assertEqual(self.client.get(reverse('expenses') + '?month=nonsense').status_code, 200)

    def test_clearing_a_budget_removes_it(self):
        self.client.post(reverse('budgets'), {'food': '40'})
        self.client.post(reverse('budgets'), {'food': ''})
        self.assertFalse(Budget.objects.exists())

    def test_dashboard_shows_this_month(self):
        self.goal()
        self.post(amount='12')
        self.assertEqual(self.client.get(reverse('home')).context['spending']['total'], Decimal('12'))


class PaidFromGoalTests(ExpenseTestCase):
    def test_records_a_matching_withdrawal_and_follows_edits(self):
        goal, other = self.goal(), self.goal(saved=100, name='Car')
        yesterday = self.today - timedelta(days=1)
        self.post(amount='200', goal=goal, spent_on=yesterday)
        expense = Expense.objects.get()
        self.assertEqual(goal.get_total_contributed(), 300)
        self.assertEqual(timezone.localtime(expense.withdrawal.date).date(), yesterday)

        url = reverse('edit_expense', args=[expense.id])
        self.post(url, amount='500', goal=goal)  # the old 200 is available again
        self.assertEqual(goal.get_total_contributed(), 0)
        self.post(url, amount='80', goal=other)
        self.assertEqual((goal.get_total_contributed(), other.get_total_contributed()), (500, 20))
        self.post(url, amount='80')  # no longer from savings
        self.assertEqual(other.get_total_contributed(), 100)
        self.assertEqual(Contribution.objects.filter(transaction_type='withdrawal').count(), 0)

    def test_cannot_overdraw_a_goal_or_use_someone_elses(self):
        goal = self.goal(saved=50)
        self.assertContains(self.post(amount='60', goal=goal), 'is saved towards Trip')
        stranger = User.objects.create_user('other', 'other@example.com', 'pw')
        theirs = SavingsGoal.objects.create(user=stranger, name='X', target_amount=10, target_date=self.today)
        Contribution.objects.create(savings_goal=theirs, amount=10)
        self.post(amount='5', goal=theirs)
        self.assertFalse(Expense.objects.exists())
        self.assertEqual(theirs.get_total_contributed(), 10)

    def test_deleting_the_expense_returns_the_money(self):
        goal = self.goal()
        self.post(amount='200', goal=goal)
        self.client.post(reverse('delete_expense', args=[Expense.objects.get().id]))
        self.assertEqual(goal.get_total_contributed(), 500)

    def test_linked_withdrawal_is_changed_through_its_expense(self):
        goal = self.goal()
        self.post(amount='200', goal=goal)
        expense = Expense.objects.get()
        for name in ('edit_transaction', 'delete_transaction'):
            response = self.client.post(reverse(name, args=[expense.withdrawal_id]))
            self.assertRedirects(response, reverse('edit_expense', args=[expense.id]))
        self.assertEqual(goal.get_total_contributed(), 300)

    def test_deleting_the_goal_keeps_the_expense(self):
        goal = self.goal()
        self.post(amount='200', goal=goal)
        self.client.post(reverse('delete_goals'), {'goals_to_delete': [goal.id], 'confirm': '1'})
        self.assertIsNone(Expense.objects.get().withdrawal)


class CompletedGoalTests(ExpenseTestCase):
    def toggle(self, goal):
        return self.client.post(reverse('toggle_goal_completed', args=[goal.id]), follow=True)

    def test_spending_a_completed_goal_keeps_its_progress(self):
        goal, other = self.goal(saved=1000), self.goal(saved=100, name='Car')
        goal.target_date = self.today - timedelta(days=3)
        goal.save()
        response = self.post(amount='900', goal=goal)
        self.assertContains(self.client.get(response.url), 'Finished with Trip?')
        self.toggle(goal)
        goal.refresh_from_db()
        self.assertEqual(goal.completed_on, self.today)
        self.assertEqual(goal.percentage_of_target(goal.get_total_contributed()), 100)

        home = self.client.get(reverse('manage_savings_goal')).context
        self.assertEqual(home['total_saved'], 200)  # the money really left
        self.assertEqual((home['overall_percentage'], home['goal_count']), (10, 1))  # only the open goal
        self.assertEqual(home['upcoming_goal']['goal'], other)
        self.assertEqual(home['also_overdue'], [])
        row = next(gp for gp in home['goal_progress'] if gp['goal'] == goal)
        self.assertEqual((row['percentage'], row['remaining']), (100, 0))

        self.toggle(goal)  # reopen
        goal.refresh_from_db()
        self.assertIsNone(goal.completed_on)
        self.assertEqual(goal.percentage_of_target(goal.get_total_contributed()), 10)

    def test_a_goal_paid_for_another_way_can_be_completed_and_is_listed_as_accomplished(self):
        goal, still_open = self.goal(saved=100), self.goal(saved=50, name='Car')
        self.assertContains(self.client.get(reverse('goal_details', args=[goal.id])), 'Mark as completed')
        self.toggle(goal)
        goal.refresh_from_db()
        self.assertEqual(goal.completed_on, self.today)
        # A category filter narrows the open goals only
        for query, open_goals in (('', [still_open]), ('?category=education', [])):
            response = self.client.get(reverse('manage_savings_goal') + query)
            self.assertEqual(response.context['goals'], open_goals)
            self.assertEqual(list(response.context['accomplished']), [goal])
            self.assertContains(response, 'Accomplished goals')
        self.toggle(goal)
        self.assertNotContains(self.client.get(reverse('manage_savings_goal')), 'Accomplished goals')

    def test_completed_goals_are_not_offered_for_new_transactions(self):
        done, still_open = self.goal(saved=100), self.goal(saved=50, name='Car')
        self.toggle(done)
        url = reverse('contribute')
        self.assertEqual(list(self.client.get(url).context['form'].fields['savings_goal'].queryset), [still_open])
        self.client.post(url, {'savings_goal': done.id, 'transaction_type': 'deposit', 'amount': '5'})
        self.assertEqual(done.get_total_contributed(), 100)
        # An entry already on the completed goal can still be corrected
        entry = done.contributions.get()
        self.client.post(reverse('edit_transaction', args=[entry.id]),
                         {'savings_goal': done.id, 'transaction_type': 'deposit', 'amount': '90'})
        self.assertEqual(done.get_total_contributed(), 90)
        # With every goal completed there is nothing to choose, so the form gives way to a prompt
        self.toggle(still_open)
        response = self.client.get(url)
        self.assertContains(response, 'Create a goal before recording')
        self.assertContains(response, 'Your transactions')  # the history stays

    def test_a_completed_goal_can_pay_for_an_expense_only_while_it_holds_money(self):
        goal = self.goal(saved=100)
        self.toggle(goal)
        offered = lambda url: goal in self.client.get(url).context['form'].fields['goal'].queryset
        self.assertTrue(offered(reverse('add_expense')))
        self.post(amount='100', goal=goal)
        self.assertFalse(offered(reverse('add_expense')))
        # The expense it paid for can still be edited
        self.assertTrue(offered(reverse('edit_expense', args=[Expense.objects.get().id])))

    def test_only_the_owner_can_complete_it(self):
        goal = self.goal(saved=1000)
        other = User.objects.create_user('other', 'other@example.com', 'pw')
        self.client.force_login(other, backend='django.contrib.auth.backends.ModelBackend')
        url = reverse('toggle_goal_completed', args=[goal.id])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)
        goal.refresh_from_db()
        self.assertIsNone(goal.completed_on)


class ChartDataTests(ExpenseTestCase):
    def test_charts_carry_only_the_users_own_expenses(self):
        other = User.objects.create_user('other', 'other@example.com', 'pw')
        Expense.objects.create(user=other, amount=99, category='food', note='Secret')
        mine = Expense.objects.create(user=self.user, amount=Decimal('12.50'), category='food', note='</script><b>')
        for name in ('expenses', 'insights'):
            response = self.client.get(reverse(name))
            rows = response.context['chart_data']['expenses']
            self.assertEqual([(r['id'], r['value']) for r in rows], [(mine.id, 12.5)])
            self.assertNotContains(response, 'Secret')
            self.assertNotContains(response, '</script><b>')

    def test_trend_compares_the_same_days_of_both_months(self):
        from .summary import recent_trend
        for day, amount in ((date(2026, 3, 1), 30), (date(2026, 3, 31), 500), (date(2026, 4, 2), 60), (date(2025, 4, 30), 7)):
            Expense.objects.create(user=self.user, amount=amount, category='food', spent_on=day)
        trend = recent_trend(self.user, date(2026, 4, 3))
        self.assertEqual(trend['change'], 100)
        self.assertEqual((trend['chart']['current'], trend['chart']['previous']), ([0, 60, 60], [30, 30, 30]))
        self.assertEqual([m['total'] for m in trend['chart']['year'][-2:]], [530, 60])
        self.assertEqual(sum(m['total'] for m in trend['chart']['year']), 590)
