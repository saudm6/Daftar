from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from expenses.models import Expense

from .models import Debt, Payment
from .plan import Plan
from .summary import timeline, with_balance


class DebtTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('saver', 'saver@example.com', 'pw')
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        self.today = timezone.localdate()

    def debt(self, amount=300, lender='Salim', days_due=None, user=None):
        return Debt.objects.create(user=user or self.user, lender=lender, amount=amount,
                                   due_date=None if days_due is None else self.today + timedelta(days=days_due))

    def pay(self, debt, amount, url=None, as_expense=False, paid_on=None):
        data = {'amount': amount, 'paid_on': paid_on or self.today}
        if as_expense:
            data['count_as_expense'] = 'on'
        return self.client.post(url or reverse('add_payment', args=[debt.id]), data)


class DebtRecordTests(DebtTestCase):
    def post_debt(self, url=None, **changes):
        data = {'lender': 'Salim', 'amount': '300', 'borrowed_on': self.today, 'due_date': '', 'note': '', **changes}
        return self.client.post(url or reverse('add_debt'), data)

    def test_add_edit_delete(self):
        response = self.post_debt()
        debt = Debt.objects.get()
        self.assertRedirects(response, reverse('debt_details', args=[debt.id]))
        self.post_debt(reverse('edit_debt', args=[debt.id]), amount='350')
        self.assertEqual(Debt.objects.get().amount, Decimal('350'))
        url = reverse('delete_debt', args=[debt.id])
        self.assertContains(self.client.get(url), 'Delete the debt to Salim?')
        self.assertTrue(Debt.objects.exists())
        self.client.post(url)
        self.assertFalse(Debt.objects.exists())

    def test_bad_input_is_rejected(self):
        self.post_debt(amount='0')
        self.post_debt(lender='')
        self.post_debt(borrowed_on=self.today + timedelta(days=1))
        self.post_debt(due_date=self.today - timedelta(days=1))
        self.assertFalse(Debt.objects.exists())

    def test_amount_cannot_drop_below_what_is_paid(self):
        debt = self.debt()
        self.pay(debt, '200')
        self.post_debt(reverse('edit_debt', args=[debt.id]), amount='150')
        self.assertEqual(Debt.objects.get().amount, Decimal('300'))

    def test_private_to_its_owner(self):
        debt = self.debt()
        self.pay(debt, '10')
        payment = Payment.objects.get()
        other = User.objects.create_user('other', 'other@example.com', 'pw')
        self.client.force_login(other, backend='django.contrib.auth.backends.ModelBackend')
        urls = [reverse(n, args=[debt.id]) for n in ('debt_details', 'edit_debt', 'delete_debt', 'add_payment')]
        urls += [reverse(n, args=[payment.id]) for n in ('edit_payment', 'delete_payment')]
        for url in urls:
            self.assertEqual(self.client.post(url).status_code, 404, url)
        self.assertEqual(self.client.get(reverse('debts')).context['summary']['owed'], 0)
        self.client.logout()
        for url in urls + [reverse('debts'), reverse('add_debt')]:
            self.assertEqual(self.client.get(url).status_code, 302, url)


class PaymentTests(DebtTestCase):
    def test_part_payments_settle_the_debt(self):
        debt = self.debt()
        self.pay(debt, '100.10')
        self.assertEqual(debt.remaining(), Decimal('199.90'))
        self.pay(debt, '199.90')
        self.assertEqual(debt.remaining(), 0)
        summary = self.client.get(reverse('debts')).context['summary']
        self.assertEqual((summary['owed'], len(summary['open']), len(summary['settled'])), (0, 0, 1))

    def test_cannot_pay_more_than_is_left_or_in_the_future(self):
        debt = self.debt()
        self.assertContains(self.pay(debt, '301'), 'is left to pay. Enter that much or less.')
        self.pay(debt, '10', paid_on=self.today + timedelta(days=1))
        self.assertFalse(Payment.objects.exists())
        self.pay(debt, '250')
        edit = reverse('edit_payment', args=[Payment.objects.get().id])
        self.pay(debt, '300', url=edit)  # the old 250 is available again
        self.assertEqual(debt.remaining(), 0)

    def test_cannot_pay_before_the_debt_was_borrowed(self):
        debt = self.debt()
        response = self.pay(debt, '10', paid_on=self.today - timedelta(days=400), as_expense=True)
        self.assertContains(response, 'The payment cannot be before the date borrowed')
        self.assertFalse(Payment.objects.exists() or Expense.objects.exists())
        self.pay(debt, '10', paid_on=debt.borrowed_on)  # the same day is fine
        self.assertEqual(Payment.objects.count(), 1)

    def test_payment_counts_as_an_expense_only_when_asked(self):
        debt = self.debt()
        self.pay(debt, '50')
        self.assertFalse(Expense.objects.exists())
        self.pay(debt, '60', as_expense=True)
        expense = Expense.objects.get()
        self.assertEqual((expense.amount, expense.category, expense.note), (Decimal('60'), 'debt_repayment', 'Salim'))
        payment = expense.debt_payment
        edit = reverse('edit_payment', args=[payment.id])
        self.pay(debt, '70', url=edit, as_expense=True)
        self.assertEqual(Expense.objects.get().amount, Decimal('70'))
        self.pay(debt, '70', url=edit)  # unticked
        self.assertFalse(Expense.objects.exists())

    def test_expense_from_a_payment_is_changed_through_the_payment(self):
        debt = self.debt()
        self.pay(debt, '60', as_expense=True)
        expense = Expense.objects.get()
        for name in ('edit_expense', 'delete_expense'):
            response = self.client.post(reverse(name, args=[expense.id]))
            self.assertRedirects(response, reverse('edit_payment', args=[expense.debt_payment.id]))
        self.assertTrue(Expense.objects.exists())

    def test_deleting_a_payment_removes_its_expense_but_deleting_the_debt_keeps_it(self):
        debt = self.debt()
        self.pay(debt, '60', as_expense=True)
        self.client.post(reverse('delete_payment', args=[Payment.objects.get().id]))
        self.assertEqual((Payment.objects.count(), Expense.objects.count()), (0, 0))
        self.pay(debt, '60', as_expense=True)
        self.client.post(reverse('delete_debt', args=[debt.id]))
        self.assertEqual((Payment.objects.count(), Expense.objects.count()), (0, 1))


class DashboardTests(DebtTestCase):
    def test_what_you_owe_and_what_is_overdue(self):
        self.assertIsNone(self.client.get(reverse('home')).context['owing'])
        late = self.debt(100, 'Late lender', days_due=-3)
        self.debt(200, 'Later lender', days_due=30)
        self.pay(late, '40')
        owing = self.client.get(reverse('home')).context['owing']
        self.assertEqual(owing['owed'], Decimal('260'))
        self.assertEqual([(d.lender, d.days_overdue) for d in owing['overdue']], [('Late lender', 3)])


class PlanTests(TestCase):
    """The schedule alone, on fixed days, without saving anything."""

    def plan(self, paid=0, today=date(2026, 12, 29), **debt):
        return Plan.of(Debt(**{'amount': Decimal(12000), 'monthly_payment': Decimal(1000), 'borrowed_on': date(2026, 6, 1),
                               'first_payment_on': date(2026, 7, 1), **debt}), Decimal(paid), today)

    def test_behind_on_target_and_ahead(self):
        for paid, status, difference, left, finish in [
            (5500, 'behind', 500, 7, date(2027, 7, 1)),
            (6000, 'on-target', 0, 6, date(2027, 6, 1)),
            (6750, 'ahead', 750, 6, date(2027, 6, 1)),
            (7000, 'ahead', 1000, 5, date(2027, 5, 1)),
        ]:
            plan = self.plan(paid)
            self.assertEqual((plan.status, plan.difference, plan.payments_left, plan.finish), (status, difference, left, finish))

    def test_a_payment_counts_as_due_on_its_day_not_before(self):
        due = lambda *day: self.plan(first_payment_on=date(2026, 1, 31), today=date(*day)).due
        self.assertEqual(due(2026, 1, 30), 0)
        self.assertEqual(due(2026, 1, 31), 1000)
        self.assertEqual(due(2026, 2, 27), 1000)
        self.assertEqual(due(2026, 2, 28), 2000)  # the last day of a shorter month
        self.assertEqual(due(2040, 1, 1), 12000)

    def test_a_due_date_alone_is_split_into_equal_months(self):
        plan = self.plan(100, date(2026, 3, 15), amount=Decimal(1000), monthly_payment=None, first_payment_on=None,
                         borrowed_on=date(2026, 1, 15), due_date=date(2026, 4, 15))
        self.assertEqual((plan.term, plan.monthly, plan.due), (3, Decimal('333.33'), Decimal('666.67')))
        self.assertEqual([row['amount'] for row in plan.schedule(2026)], [Decimal('333.33'), Decimal('333.34'), Decimal('333.33')])
        self.assertEqual(plan.finish, date(2026, 6, 15))
        self.assertEqual(plan.payments_left, 3)
        self.assertIsNone(self.plan(monthly_payment=None))

    def test_the_schedule_adds_up_and_the_last_payment_is_what_remains(self):
        plan = self.plan(1200, amount=Decimal(2500))
        rows = plan.schedule(2026)
        self.assertEqual([(r['amount'], r['paid'], r['status']) for r in rows],
                         [(1000, 1000, 'paid'), (1000, 200, 'due'), (500, 0, 'due')])

    def test_absurd_terms_have_no_schedule(self):
        self.assertIsNone(self.plan(monthly_payment=Decimal('0.01')))
        self.assertIsNone(self.plan(monthly_payment=None, due_date=date(9999, 1, 1)))


class DebtPageTests(DebtTestCase):
    def add(self, **changes):
        return self.client.post(reverse('add_debt'), {
            'lender': 'Car', 'kind': 'car', 'icon': 'car', 'amount': '1200', 'monthly_payment': '100',
            'first_payment_on': '', 'borrowed_on': self.today, 'due_date': '', 'note': '', **changes})

    def test_the_icon_follows_the_kind_until_one_is_chosen(self):
        self.add()
        debt = Debt.objects.get()
        self.assertEqual((debt.icon, debt.symbol), ('', 'car'))
        self.add(lender='Jet ski', icon='boat')
        self.assertEqual(Debt.objects.get(lender='Jet ski').symbol, 'boat')

    def test_a_new_debt_starts_next_month_and_can_be_part_paid(self):
        self.add(already_paid='300')
        debt = with_balance(Debt.objects.get())
        self.assertGreater(debt.first_payment_on, self.today)
        self.assertEqual((debt.paid_amount, debt.plan.status, debt.plan.payments_left), (300, 'ahead', 9))

    def test_impossible_plans_are_rejected(self):
        self.add(monthly_payment='1300')
        self.add(already_paid='1300')
        self.add(amount='9000', monthly_payment='1')
        self.add(first_payment_on=self.today - timedelta(days=1))
        self.assertFalse(Debt.objects.exists())

    def test_overview_payment_goes_to_the_debt_that_is_behind(self):
        self.assertRedirects(self.client.get(reverse('record_payment')), reverse('debts'))
        self.debt(100, 'Soon', days_due=5)
        behind = Debt.objects.create(user=self.user, lender='Behind', amount=900, monthly_payment=100, first_payment_on=self.today)
        response = self.client.get(reverse('record_payment'), follow=True)
        self.assertRedirects(response, reverse('add_payment', args=[behind.id]))
        self.assertEqual(response.context['form']['amount'].value(), 100)
        overdue = self.debt(300, 'Overdue', days_due=-28)  # comes before one that is only behind
        response = self.client.get(reverse('record_payment'), follow=True)
        self.assertRedirects(response, reverse('add_payment', args=[overdue.id]))
        self.assertEqual(response.context['form']['amount'].value(), 300)

    def test_debts_with_and_without_a_plan_share_the_page(self):
        plain, late = self.debt(50, 'Plain'), self.debt(80, 'Late', days_due=-400)
        settled = self.debt(10, 'Settled')
        self.pay(settled, '10')
        for debt in (plain, late, settled):
            for year in ('', '?year=1', '?year=99999', '?year=x'):
                response = self.client.get(reverse('debt_details', args=[debt.id]) + year)
                self.assertEqual(response.context['debt'], debt)
        self.assertIsNone(with_balance(late).plan)  # overdue, so there are no equal months left to plan

    def test_the_timeline_holds_every_debt_and_today(self):
        plain, future = self.debt(50, 'Plain'), self.debt(80, 'Soon', days_due=300)
        future.monthly_payment, future.first_payment_on = 10, self.today + timedelta(days=150)
        line = timeline([with_balance(plain), with_balance(future)], self.today)
        self.assertNotIn('width', line['lanes'][0])
        lane = line['lanes'][1]
        self.assertTrue(0 <= line['now'] <= lane['left'] <= lane['left'] + lane['width'] <= 100.1, line)
