from datetime import date, datetime, timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Contribution, Preferences, SavingsGoal, WishlistItem


class GoalOwnershipTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', 'owner@example.com', 'pw')
        self.other = User.objects.create_user('other', 'other@example.com', 'pw')
        self.goal = SavingsGoal.objects.create(
            user=self.owner, name='Trip', target_amount=100, target_date=date(2030, 1, 1))

    def _attempt_all(self):
        """Try to view, edit, delete and bulk delete the owner's goal."""
        edit_url = reverse('manage_savings_goal', args=[self.goal.id])
        return [
            self.client.get(reverse('goal_details', args=[self.goal.id])),
            self.client.get(edit_url),
            self.client.post(edit_url, {'name': 'Hijacked', 'category': 'other',
                                        'target_amount': 1, 'target_date': '2030-01-01'}),
            self.client.post(edit_url, {'delete': '1'}),
            self.client.post(reverse('delete_goals'), {'goals_to_delete': [self.goal.id], 'confirm': '1'}),
        ]

    def _assert_goal_untouched(self):
        self.assertEqual(SavingsGoal.objects.get(pk=self.goal.pk).name, 'Trip')

    def test_another_user_cannot_view_edit_or_delete(self):
        self.client.force_login(self.other, backend='django.contrib.auth.backends.ModelBackend')
        responses = self._attempt_all()
        self._assert_goal_untouched()
        self.assertEqual([r.status_code for r in responses[:4]], [404] * 4)

    def test_anonymous_visitor_is_sent_to_login(self):
        responses = self._attempt_all()
        self._assert_goal_untouched()
        for response in responses:
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse('login')))

    def test_owner_can_still_view_and_delete(self):
        self.client.force_login(self.owner, backend='django.contrib.auth.backends.ModelBackend')
        self.assertEqual(self.client.get(reverse('goal_details', args=[self.goal.id])).status_code, 200)
        self.client.post(reverse('delete_goals'), {'goals_to_delete': [self.goal.id], 'confirm': '1'})
        self.assertFalse(SavingsGoal.objects.filter(pk=self.goal.pk).exists())


class ScreenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('saver', 'saver@example.com', 'pw')
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        self.goal = SavingsGoal.objects.create(
            user=self.user, name='Trip', target_amount=2000, target_date=date(2030, 1, 1))
        Contribution.objects.create(savings_goal=self.goal, amount=1500)
        Contribution.objects.create(savings_goal=self.goal, amount=250, transaction_type='withdrawal')

    def test_every_screen_renders(self):
        item = WishlistItem.objects.create(user=self.user, name='Camera', estimated_cost=500)
        urls = [reverse(n) for n in ('home', 'manage_savings_goal', 'manage_wishlist',
                                     'contribute', 'login', 'register')]
        urls += [reverse('goal_details', args=[self.goal.id]),
                 reverse('start_saving_for_wishlist_item', args=[item.id])]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_amounts_are_grouped_and_chart_follows_the_balance(self):
        response = self.client.get(reverse('goal_details', args=[self.goal.id]))
        self.assertContains(response, '1,250.00')
        chart = response.context['chart']
        self.assertEqual(len(chart['points']), 2)
        self.assertEqual(len(chart['drops']), 1)
        # 1250 of a 2000 target sits between the 50% and 75% gridlines
        grid = {line['value']: line['y'] for line in chart['grid']}
        self.assertTrue(grid[1500] < chart['last_y'] < grid[1000])

    def test_goals_page_carries_the_progress_details(self):
        self.assertRedirects(self.client.get('/progress/'), reverse('manage_savings_goal'))
        goal = self.client.get(reverse('manage_savings_goal')).context['goals'][0]
        self.assertEqual((goal.saved, goal.remaining_amount, goal.progress_percentage), (1250, 750, 62))
        self.assertGreater(goal.days_left, 0)
        self.assertEqual(str(goal.milestone), 'Past halfway')

    def test_edit_goal_has_cancel_and_save_feedback(self):
        url = reverse('manage_savings_goal', args=[self.goal.id])
        self.assertContains(self.client.get(url), 'Edit goal')
        self.assertContains(self.client.get(url), 'Cancel editing')
        response = self.client.post(url, {
            'name': 'Trip', 'category': 'other', 'target_amount': '2000',
            'target_date': '2030-01-01',
        }, follow=True)
        self.assertContains(response, 'Goal updated.')

    def test_funded_goal_does_not_show_negative_remaining_or_overdue(self):
        Contribution.objects.create(savings_goal=self.goal, amount=1000)
        response = self.client.get(reverse('manage_savings_goal'))
        self.assertContains(response, 'Funded')
        self.assertNotContains(response, 'overdue')
        self.assertEqual(response.context['goals'][0].remaining_amount, 0)

    def test_contribute_without_goals_guides_user_to_create_one(self):
        self.goal.delete()
        response = self.client.get(reverse('contribute'))
        self.assertContains(response, 'Create a goal before recording')
        self.assertNotContains(response, 'Save transaction')


class SignInTests(TestCase):
    password = 'a-long-passphrase-42'

    def _register(self, username, email):
        return self.client.post(reverse('register'), {
            'username': username, 'email': email,
            'password1': self.password, 'password2': self.password})

    def test_email_is_required_and_unique_ignoring_case(self):
        self.assertEqual(self._register('noemail', '').status_code, 200)
        self._register('first', 'Saver@example.com')
        self.assertContains(self._register('second', 'saver@EXAMPLE.com'), 'already exists')
        self.assertEqual(list(User.objects.values_list('username', flat=True)), ['first'])

    def test_shared_email_does_not_crash_login(self):
        User.objects.create_user('one', 'same@example.com', 'first-password')
        two = User.objects.create_user('two', 'same@example.com', 'second-password')
        response = self.client.post(reverse('login'), {'email': 'SAME@example.com', 'password': 'second-password'})
        self.assertRedirects(response, reverse('home'))
        self.assertEqual(int(self.client.session['_auth_user_id']), two.pk)

    def test_deactivated_accounts_cannot_sign_in_or_stay_signed_in(self):
        user = User.objects.create_user('gone', 'gone@example.com', self.password)
        self.assertTrue(self.client.login(username='gone@example.com', password=self.password))
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        user.is_active = False
        user.save()
        self.assertRedirects(self.client.get(reverse('home')), reverse('login') + '?next=/home/')
        response = self.client.post(reverse('login'), {'email': 'gone@example.com', 'password': self.password})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse('home')).status_code, 302)

    def test_logging_out_needs_a_post(self):
        User.objects.create_user('saver', 'saver@example.com', self.password)
        self.client.login(username='saver@example.com', password=self.password)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        self.assertRedirects(self.client.post(reverse('logout')), reverse('login'))
        self.assertEqual(self.client.get(reverse('home')).status_code, 302)

    def test_signed_out_visitors_are_sent_to_login(self):
        urls = [reverse(n) for n in ('home', 'contribute', 'manage_wishlist', 'delete_wishlist_items')]
        urls += [reverse(n, args=[1]) for n in ('toggle_wishlist_achieved', 'start_saving_for_wishlist_item',
                                                 'edit_transaction', 'delete_transaction')]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response.url.startswith(reverse('login')), url)

    def test_password_reset_round_trip(self):
        user = User.objects.create_user('saver', 'saver@example.com', 'old-password')
        self.assertContains(self.client.get(reverse('login')), reverse('password_reset'))
        self.client.post(reverse('password_reset'), {'email': 'saver@example.com'})
        link = next(w for w in mail.outbox[0].body.split() if '/reset/' in w)
        form_page = self.client.get(link, follow=True)
        self.client.post(form_page.redirect_chain[-1][0],
                         {'new_password1': self.password, 'new_password2': self.password})
        user.refresh_from_db()
        self.assertTrue(user.check_password(self.password))


class MoneyRecordTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('saver', 'saver@example.com', 'pw')
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        self.goal = SavingsGoal.objects.create(
            user=self.user, name='Trip', target_amount=500, target_date=date(2030, 1, 1))
        self.deposit = Contribution.objects.create(savings_goal=self.goal, amount=100)
        self.withdrawal = Contribution.objects.create(
            savings_goal=self.goal, amount=80, transaction_type='withdrawal')

    def _edit(self, tx, amount, goal=None):
        return self.client.post(reverse('edit_transaction', args=[tx.id]), {
            'savings_goal': (goal or self.goal).id, 'transaction_type': tx.transaction_type, 'amount': amount})

    def test_target_must_be_above_zero(self):
        for value in ('0', '-500'):
            self.client.post(reverse('manage_savings_goal'), {
                'name': 'Bad', 'category': 'other', 'target_amount': value, 'target_date': '2030-01-01'})
        self.assertFalse(SavingsGoal.objects.filter(name='Bad').exists())

    def test_edit_a_transaction(self):
        self.assertRedirects(self._edit(self.deposit, '150'), reverse('goal_details', args=[self.goal.id]))
        self.assertEqual(self.goal.get_total_contributed(), 70)

    def test_edit_cannot_take_a_balance_below_zero(self):
        other = SavingsGoal.objects.create(
            user=self.user, name='Car', target_amount=500, target_date=date(2030, 1, 1))
        self.assertEqual(self._edit(self.deposit, '50').status_code, 200)
        self.assertEqual(self._edit(self.deposit, '100', goal=other).status_code, 200)
        self.assertEqual(self._edit(self.withdrawal, '120').status_code, 200)
        self.assertEqual(self.goal.get_total_contributed(), 20)

    def test_delete_asks_first_and_protects_the_balance(self):
        url = reverse('delete_transaction', args=[self.withdrawal.id])
        self.assertContains(self.client.get(url), 'Delete this withdrawal')
        self.assertTrue(Contribution.objects.filter(pk=self.withdrawal.pk).exists())
        # Removing the deposit would leave -80
        self.client.post(reverse('delete_transaction', args=[self.deposit.id]))
        self.assertTrue(Contribution.objects.filter(pk=self.deposit.pk).exists())
        self.client.post(url)
        self.assertFalse(Contribution.objects.filter(pk=self.withdrawal.pk).exists())

    def test_cannot_touch_another_users_transaction(self):
        other = User.objects.create_user('other', 'other@example.com', 'pw')
        self.client.force_login(other, backend='django.contrib.auth.backends.ModelBackend')
        for name in ('edit_transaction', 'delete_transaction'):
            self.assertEqual(self.client.post(reverse(name, args=[self.deposit.id])).status_code, 404)

    def test_goal_deletion_asks_first(self):
        response = self.client.post(reverse('delete_goals'), {'goals_to_delete': [self.goal.id]})
        self.assertContains(response, 'Trip')
        self.assertContains(response, '2 transactions')
        self.assertTrue(SavingsGoal.objects.filter(pk=self.goal.pk).exists())

    def test_goal_is_carried_into_the_transaction_form(self):
        link = f"{reverse('contribute')}?goal={self.goal.id}"
        self.assertContains(self.client.get(reverse('goal_details', args=[self.goal.id])), link)
        self.assertEqual(self.client.get(link).context['form']['savings_goal'].value(), str(self.goal.id))
        response = self.client.post(link, {
            'savings_goal': self.goal.id, 'transaction_type': 'deposit', 'amount': '5'})
        self.assertRedirects(response, link)


class PolishTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('saver', 'saver@example.com', 'pw')
        self.client.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        self.today = date.today()

    def _goal(self, name='Trip', target=1000, days=30, saved=0):
        goal = SavingsGoal.objects.create(user=self.user, name=name, target_amount=target,
                                          target_date=self.today + timedelta(days=days))
        if saved:
            Contribution.objects.create(savings_goal=goal, amount=saved)
        return goal

    def _post_goal(self, url, name, target_date):
        return self.client.post(url, {'name': name, 'category': 'other', 'target_amount': '100',
                                      'target_date': target_date})

    def test_past_dates_are_rejected_but_an_overdue_goal_stays_editable(self):
        yesterday = self.today - timedelta(days=1)
        self._post_goal(reverse('manage_savings_goal'), 'Past', yesterday)
        self.assertFalse(SavingsGoal.objects.filter(name='Past').exists())
        old = self._goal(days=-5)
        self._post_goal(reverse('manage_savings_goal', args=[old.id]), 'Renamed', old.target_date)
        self.assertTrue(SavingsGoal.objects.filter(name='Renamed').exists())

    def test_new_goals_open_on_their_own_page(self):
        response = self._post_goal(reverse('manage_savings_goal'), 'New', self.today)
        self.assertRedirects(response, reverse('goal_details', args=[SavingsGoal.objects.get(name='New').id]))
        item = WishlistItem.objects.create(user=self.user, name='Camera')
        url = reverse('start_saving_for_wishlist_item', args=[item.id])
        self.assertIsNone(self.client.get(url).context['form']['target_amount'].value())
        response = self._post_goal(url, 'Camera', self.today + timedelta(days=9))
        self.assertRedirects(response, reverse('goal_details', args=[SavingsGoal.objects.get(name='Camera').id]))

    def test_percentages_never_overstate(self):
        self._goal('Almost', saved=996)
        self._goal('Over', target=100, saved=900)
        response = self.client.get(reverse('manage_savings_goal'))
        # 996 + 100 (surplus ignored) of 1100
        self.assertEqual(response.context['overall_percentage'], 99)
        almost = next(g for g in response.context['goal_progress'] if g['goal'].name == 'Almost')
        self.assertEqual(almost['percentage'], 99)

    def test_overdue_goal_does_not_hide_the_next_one(self):
        self._goal('Late', days=-40)
        self._goal('Soon', days=10)
        response = self.client.get(reverse('manage_savings_goal'))
        self.assertEqual(response.context['upcoming_goal']['goal'].name, 'Soon')
        self.assertContains(response, 'Move date')

    def test_saving_says_what_happened(self):
        goal = self._goal(saved=100)
        data = {'savings_goal': goal.id, 'transaction_type': 'deposit', 'amount': '50'}
        response = self.client.post(reverse('contribute'), data, follow=True)
        self.assertContains(response, '+50.00 to Trip.')
        self.assertContains(response, '850.00 to go.')
        self.assertContains(response, 'aria-label="Omani rials"')

    def test_one_hundredth_of_a_rial_can_be_saved(self):
        goal = self._goal()
        self.client.post(reverse('contribute'), {
            'savings_goal': goal.id, 'transaction_type': 'deposit', 'amount': '0.01'})
        self.assertEqual(goal.contributions.count(), 1)

    def test_overdraw_error_sits_on_the_amount(self):
        goal = self._goal(saved=100)
        response = self.client.post(reverse('contribute'), {
            'savings_goal': goal.id, 'transaction_type': 'withdrawal', 'amount': '500'})
        self.assertIn('amount', response.context['form'].errors)
        self.assertContains(response, 'aria-invalid="true"')

    def test_wishlist_deletion_asks_first(self):
        item = WishlistItem.objects.create(user=self.user, name='Camera')
        url = reverse('delete_wishlist_items')
        self.assertContains(self.client.post(url, {'items_to_delete': [item.id]}), 'Delete Camera?')
        self.assertTrue(WishlistItem.objects.filter(pk=item.pk).exists())
        self.client.post(url, {'items_to_delete': [item.id], 'confirm': '1'})
        self.assertFalse(WishlistItem.objects.filter(pk=item.pk).exists())

    def test_delete_page_shows_local_time_like_the_ledger(self):
        goal = self._goal()
        late = timezone.make_aware(datetime(2026, 3, 4, 23, 30))  # 19:30 UTC
        entry = Contribution.objects.create(savings_goal=goal, amount=5)
        Contribution.objects.filter(pk=entry.pk).update(date=late)
        page = self.client.get(reverse('delete_transaction', args=[entry.pk]))
        self.assertContains(page, '4 Mar 2026, 23:30')
        self.assertNotContains(page, '19:30')

    def test_history_is_short_until_asked_for(self):
        goal = self._goal()
        for _ in range(12):
            Contribution.objects.create(savings_goal=goal, amount=1)
        self.assertEqual(len(self.client.get(reverse('contribute')).context['contributions']), 10)
        self.assertEqual(len(self.client.get(reverse('contribute') + '?all=1').context['contributions']), 12)

    def test_login_returns_to_the_requested_page_but_not_off_site(self):
        self.client.logout()
        data = {'email': 'saver@example.com', 'password': 'pw'}
        self.assertRedirects(self.client.post(reverse('login') + '?next=/wishlist/', data), '/wishlist/')
        self.client.logout()
        self.assertRedirects(self.client.post(reverse('login') + '?next=https://example.org/', data), reverse('home'))


class MonthlySavingsTests(TestCase):
    def test_money_before_payday_counts_toward_the_month_before(self):
        from .views import salary_month
        at = lambda *d: timezone.make_aware(datetime(*d, 12))
        self.assertEqual(salary_month(at(2026, 12, 24), 25), date(2026, 11, 1))
        self.assertEqual(salary_month(at(2026, 12, 25), 25), date(2026, 12, 1))
        self.assertEqual(salary_month(at(2026, 1, 3), 25), date(2025, 12, 1))
        self.assertEqual(salary_month(at(2026, 1, 3), 1), date(2026, 1, 1))  # payday on the 1st is the calendar month

    def test_dashboard_compares_the_latest_salary_month_with_the_one_before(self):
        user = User.objects.create_user('saver', 's@example.com', 'pw')
        self.client.force_login(user, backend='django.contrib.auth.backends.ModelBackend')
        Preferences.objects.create(user=user, salary_day=25)
        goal = SavingsGoal.objects.create(user=user, name='Trip', target_amount=1000, target_date=date.today() + timedelta(days=90))
        first = date.today().replace(day=1)
        two_ago = ((first - timedelta(days=1)).replace(day=1) - timedelta(days=1)).replace(day=1)
        at = lambda d, day: timezone.make_aware(datetime(d.year, d.month, day, 12))
        for amount, kind, when in [(100, 'deposit', at(two_ago, 26)), (30, 'withdrawal', at(two_ago, 27)), (50, 'deposit', at(two_ago, 10))]:
            c = Contribution.objects.create(savings_goal=goal, amount=amount, transaction_type=kind)
            Contribution.objects.filter(pk=c.pk).update(date=when)
        response = self.client.get(reverse('manage_savings_goal'))
        rows = {m['month']: (m['deposited'], m['withdrawn'], m['net']) for m in response.context['monthly']}
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[two_ago], (100, 30, 70))  # paid on the 26th, so the 10th went to the month before
        self.assertEqual(rows[first], (0, 0, 0))
        self.assertIn(response.context['net_change'], (0, -70))  # the latest paid month is empty either way

    def test_deposits_to_any_goal_count_toward_the_monthly_target(self):
        user = User.objects.create_user('saver', 's@example.com', 'pw')
        self.client.force_login(user, backend='django.contrib.auth.backends.ModelBackend')
        Preferences.objects.create(user=user, monthly_target=190)
        trip, car = [SavingsGoal.objects.create(user=user, name=name, target_amount=1000, target_date=date.today() + timedelta(days=90))
                     for name in ('Trip', 'Car')]
        Contribution.objects.create(savings_goal=trip, amount=100)
        Contribution.objects.create(savings_goal=car, amount=50)
        Contribution.objects.create(savings_goal=car, amount=30, transaction_type='withdrawal')
        response = self.client.get(reverse('manage_savings_goal'))
        self.assertEqual(response.context['monthly_target_left'], 40)
        self.assertContains(response, '78% of the monthly target deposited')
        self.assertContains(response, 'Below target in')
        Contribution.objects.create(savings_goal=car, amount=45)
        response = self.client.get(reverse('manage_savings_goal'))
        self.assertContains(response, 'reached')
        self.assertNotContains(response, 'Below target in')
        self.assertContains(response, '100% of the monthly target deposited')

    def test_each_user_sets_their_own_payday_and_target(self):
        user, other = [User.objects.create_user(name, f'{name}@example.com', 'pw') for name in ('saver', 'other')]
        for u in (user, other):
            SavingsGoal.objects.create(user=u, name='Trip', target_amount=1000, target_date=date.today() + timedelta(days=90))
        self.client.force_login(user, backend='django.contrib.auth.backends.ModelBackend')
        self.assertContains(self.client.get(reverse('manage_savings_goal')), 'Set a monthly saving target')  # nothing is imposed on a new account
        for bad in ({'salary_day': 29, 'monthly_target': 50}, {'salary_day': 0}, {'salary_day': 5, 'monthly_target': 0}):
            self.assertEqual(self.client.post(reverse('preferences'), bad).status_code, 200)
        self.assertFalse(Preferences.objects.exists())
        self.client.post(reverse('preferences'), {'salary_day': 5, 'monthly_target': '75'})
        self.client.post(reverse('preferences'), {'salary_day': 10, 'monthly_target': '80'})  # saving again updates it
        home = self.client.get(reverse('manage_savings_goal'))
        self.assertEqual((home.context['salary_day'], home.context['monthly_target_left']), (10, 80))
        self.assertContains(home, 'payday on day 10')
        self.client.post(reverse('preferences'), {'salary_day': 10, 'monthly_target': ''})
        self.assertNotContains(self.client.get(reverse('manage_savings_goal')), 'Below target in')
        self.assertEqual(Preferences.objects.get().user, user)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('preferences')).status_code, 302)
