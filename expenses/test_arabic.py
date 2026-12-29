import re
from datetime import timedelta
from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from registration.models import Contribution, Preferences, SavingsGoal, WishlistItem

from debts.models import Debt, Payment
from registration.templatetags.ui import script_text

from .models import Budget, Expense


class VisibleText(HTMLParser):
    """Everything a person reads or hears: text nodes and labelling attributes."""

    def __init__(self):
        super().__init__()
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skipping += 1
        self.parts += [v for k, v in attrs if v and k in ('aria-label', 'title', 'placeholder', 'alt')]

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.skipping -= 1

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def english_left(response):
    parser = VisibleText()
    parser.feed(response.content.decode())
    text = ' '.join(parser.parts)
    text = re.sub(r'\bEnglish\b|https?://\S+|\S+@\S+', '', text)  # the switch, links, addresses
    return sorted(set(re.findall(r'[A-Za-z]{2,}', text)))


class ArabicTests(TestCase):
    def setUp(self):
        self.client.cookies['django_language'] = 'ar'
        self.today = timezone.localdate()
        self.user = User.objects.create_user('مستخدم', 'saver@example.com', 'pw')
        self.goal = SavingsGoal.objects.create(user=self.user, name='رحلة', category='travel', target_amount=2000,
                                               target_date=self.today + timedelta(days=60))
        self.deposit = Contribution.objects.create(savings_goal=self.goal, amount=1500)
        Contribution.objects.create(savings_goal=self.goal, amount=250, transaction_type='withdrawal')
        late = SavingsGoal.objects.create(user=self.user, name='سيارة', category='vehicle', target_amount=100,
                                          target_date=self.today - timedelta(days=5))
        Contribution.objects.create(savings_goal=late, amount=40)
        SavingsGoal.objects.create(user=self.user, name='إطارات', category='vehicle', target_amount=220,
                                   target_date=self.today, completed_on=self.today)
        self.item = WishlistItem.objects.create(user=self.user, name='كاميرا', estimated_cost=500, link='https://example.com')
        WishlistItem.objects.create(user=self.user, name='مكتب', is_achieved=True)
        Budget.objects.create(user=self.user, category='food', limit=10)
        self.expense = Expense.objects.create(user=self.user, amount=25, category='food', note='غداء')
        self.debt = Debt.objects.create(user=self.user, lender='سالم', amount=300, note='قرض',
                                        due_date=self.today - timedelta(days=2))
        self.payment = Payment.objects.create(debt=self.debt, amount=50)
        settled = Debt.objects.create(user=self.user, lender='ليلى', amount=20)
        Payment.objects.create(debt=settled, amount=20)

    def login(self):
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')

    def assert_arabic(self, response, name):
        self.assertEqual(response.status_code, 200, name)
        self.assertEqual(english_left(response), [], name)

    def test_signed_out_pages(self):
        for name in ('login', 'register', 'password_reset', 'password_reset_done', 'password_reset_complete'):
            response = self.client.get(reverse(name))
            self.assertContains(response, '<html lang="ar" dir="rtl">')
            self.assert_arabic(response, name)
        self.assert_arabic(self.client.get('/reset/bad/token/'), 'expired link')
        failed = self.client.post(reverse('login'), {'email': 'no@example.com', 'password': 'x'})
        self.assert_arabic(failed, 'failed login')
        invalid = self.client.post(reverse('register'), {'username': 'مستخدم', 'email': 'saver@example.com',
                                                         'password1': '1', 'password2': '1'})
        self.assert_arabic(invalid, 'sign-up errors')

    def test_signed_in_pages(self):
        self.login()
        urls = [reverse(n) for n in ('home', 'preferences', 'manage_savings_goal', 'manage_wishlist', 'contribute', 'debts', 'add_debt',
                                     'expenses', 'insights', 'add_expense', 'budgets')]
        urls += [reverse('goal_details', args=[self.goal.id]), reverse('manage_savings_goal', args=[self.goal.id]),
                 reverse('edit_transaction', args=[self.deposit.id]), reverse('delete_transaction', args=[self.deposit.id]),
                 reverse('edit_expense', args=[self.expense.id]), reverse('delete_expense', args=[self.expense.id]),
                 reverse('manage_wishlist', args=[self.item.id]),
                 reverse('start_saving_for_wishlist_item', args=[self.item.id])]
        urls += [reverse(n, args=[self.debt.id]) for n in ('debt_details', 'edit_debt', 'delete_debt', 'add_payment')]
        urls += [reverse(n, args=[self.payment.id]) for n in ('edit_payment', 'delete_payment')]
        for url in urls:
            self.assert_arabic(self.client.get(url), url)

    def test_a_planned_debt_and_its_schedule(self):
        self.login()
        for start in (-3, 40):  # behind, and not started yet
            Debt.objects.create(user=self.user, lender='بنك', kind='car', amount=1500, monthly_payment=100,
                                first_payment_on=self.today + timedelta(days=start))
        for debt in Debt.objects.filter(lender='بنك'):
            self.assert_arabic(self.client.get(reverse('debt_details', args=[debt.id])), 'schedule')
        self.assert_arabic(self.client.get(reverse('home')), 'overview')

    def test_words_added_by_scripts(self):
        with translation.override('ar'):
            words = script_text()
        for name in ('symbol', 'language', 'icons'):
            del words[name]
        self.assertEqual({k: v for k, v in words.items() if re.search('[A-Za-z]', v)}, {})

    def test_below_monthly_target_warning(self):
        self.login()
        Contribution.objects.all().delete()
        Preferences.objects.create(user=self.user, salary_day=25, monthly_target=190)
        self.assert_arabic(self.client.get(reverse('manage_savings_goal')), 'below target')
        self.assert_arabic(self.client.post(reverse('preferences'), {'salary_day': 40, 'monthly_target': 0}), 'settings errors')
        self.assert_arabic(self.client.post(reverse('preferences'), {'salary_day': 5}, follow=True), 'settings saved')

    def test_messages_errors_and_confirmations(self):
        self.login()
        save = self.client.post(reverse('contribute'), {
            'savings_goal': self.goal.id, 'transaction_type': 'deposit', 'amount': '5'}, follow=True)
        self.assert_arabic(save, 'saved message')
        overdraw = self.client.post(reverse('contribute'), {
            'savings_goal': self.goal.id, 'transaction_type': 'withdrawal', 'amount': '99999'})
        self.assert_arabic(overdraw, 'overdraw error')
        spend = self.client.post(reverse('add_expense'), {
            'amount': '5', 'category': 'food', 'spent_on': self.today}, follow=True)
        self.assert_arabic(spend, 'expense message')
        empty = self.client.post(reverse('add_expense'), {'amount': '0', 'category': '', 'spent_on': ''})
        self.assert_arabic(empty, 'expense errors')
        for name, field, value in (('delete_goals', 'goals_to_delete', self.goal.id),
                                   ('delete_wishlist_items', 'items_to_delete', self.item.id)):
            self.assert_arabic(self.client.post(reverse(name), {field: [value]}), name)
            self.assert_arabic(self.client.post(reverse(name), follow=True), name + ' nothing selected')

    def test_debt_messages_and_errors(self):
        self.login()
        paid = self.client.post(reverse('add_payment', args=[self.debt.id]),
                                {'amount': '5', 'paid_on': self.today, 'count_as_expense': 'on'}, follow=True)
        self.assert_arabic(paid, 'payment message')
        too_much = self.client.post(reverse('add_payment', args=[self.debt.id]), {'amount': '999', 'paid_on': self.today})
        self.assert_arabic(too_much, 'overpayment error')
        empty = self.client.post(reverse('add_debt'), {'lender': '', 'amount': '0', 'borrowed_on': ''})
        self.assert_arabic(empty, 'debt errors')

    def test_amounts_keep_western_digits_and_separators(self):
        self.login()
        response = self.client.get(reverse('goal_details', args=[self.goal.id]))
        self.assertContains(response, '1,250.00')

    def test_switching_language_is_remembered(self):
        del self.client.cookies['django_language']
        self.assertContains(self.client.get(reverse('login')), '<html lang="en" dir="ltr">')
        response = self.client.post(reverse('set_language'), {'language': 'ar', 'next': reverse('login')})
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)
        self.assertGreater(int(response.cookies['django_language']['max-age']), 86400)
        self.assertContains(self.client.get(reverse('login')), '<html lang="ar" dir="rtl">')
