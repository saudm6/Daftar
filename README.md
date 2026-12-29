# Daftar

Daftar is a Django app that tracks spending, debts and savings goals in Omani rial. The name دفتر means a ledger notebook. The app works in English and in right-to-left Arabic.

![The Daftar overview](docs/screenshots/dashboard.png)

*The screenshots and the video use made-up sample data.*

## Video

[![A walkthrough of Daftar](docs/video/walkthrough.gif)](docs/video/walkthrough.mp4)

Select the preview to open the [full video with captions](docs/video/walkthrough.mp4) (1 min 17 s).

## Features

**Spending**
- Log expenses by category, such as food, transport, car repairs and bills, and look back month by month.
- See them as a bar, pie or line chart. Select a bar or a slice to filter the list.
- Build a pivot table by dragging fields between rows and columns, with nine calculations, a heatmap and charts. Select a number to see the expenses behind it.
- Get a forecast for this month from the months before it.
- Set a monthly budget for each category and see what is left, or how far over you are.
- Pay an expense from a savings goal. The app records a matching withdrawal on that goal.

**Debts**
- Record money you owe with a type, an icon of your choice and a monthly payment. A due date and a note are optional.
- See whether you are behind, on target or ahead, how many payments and how much time are left, and when each debt ends.
- Pay it back in parts and look through the schedule year by year. Overdue debts are marked, and settled debts are listed separately.
- Count a payment as an expense if you want it in your monthly spending.
- Hide debt amounts from the account menu when someone is looking at your screen.

**Savings**
- Set goals with a target amount and date, and log deposits and withdrawals.
- Each goal has a balance chart and a progress bar with notches at 25, 50 and 75%.
- Mark a goal as completed at any time, even if you paid for it another way. Spending from it no longer lowers its progress, and it moves to the accomplished goals at the bottom of the Goals page.
- Set your payday and a monthly saving target. The Savings page groups deposits by salary month and warns you when a month is below target.
- Keep a wishlist, and turn an item into a savings goal with a suggested target date.

**Overview, accounts and display**
- The overview shows every open debt, this month's spending against last month and your budget, and recent expenses.
- Sign up and log in with an email address. Reset a forgotten password by email.
- Switch between English and Arabic on any page. Amounts use Western digits and the Central Bank of Oman's rial symbol.
- The layout adapts to phone and desktop screens.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/expenses.png" alt="Expenses, with a chart that filters the list"><br><sub>Expenses, with a chart that filters the list</sub></td>
    <td width="50%"><img src="docs/screenshots/insights.png" alt="Insights, a pivot table shown as a heatmap"><br><sub>Insights, a pivot table shown as a heatmap</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/debts.png" alt="Debts, and when each one ends"><br><sub>Debts, and when each one ends</sub></td>
    <td width="50%"><img src="docs/screenshots/add-debt.png" alt="Adding a debt with its own icon"><br><sub>Adding a debt with its own icon</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/savings.png" alt="Savings goals and what you save each month"><br><sub>Savings goals and what you save each month</sub></td>
    <td width="50%"><img src="docs/screenshots/goal.png" alt="A savings goal and its balance chart"><br><sub>A savings goal and its balance chart</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/arabic.png" alt="The overview in Arabic, right to left"><br><sub>The overview in Arabic, right to left</sub></td>
  </tr>
</table>

On a phone:

<img src="docs/screenshots/phone.png" alt="The overview on a phone" width="300">

## Built with

- Python and Django 5.2, with SQLite as the database
- Django HTML templates, one stylesheet and plain JavaScript, with no framework or build step
- The system font, and IBM Plex Sans Arabic from Google Fonts for Arabic

## Getting started

You need Python 3.10 or newer and Git. On Ubuntu or Debian, first run `sudo apt install python3-venv`.

1. Clone the repository and open it:
   ```
   git clone https://github.com/Faisal-Abdo/Daftar.git
   cd Daftar
   ```
2. Create and activate a virtual environment:
   ```
   python3 -m venv venv            # on Windows: python -m venv venv
   source venv/bin/activate        # on Windows: .\venv\Scripts\activate
   ```
3. Install the dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Create a `.env` file with your own secret key. Git ignores it, so never commit it:
   ```
   python -c "import secrets; open('.env', 'w').write('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50) + '\n')"
   ```
5. Create your own empty database, a `db.sqlite3` file that Git ignores:
   ```
   python manage.py migrate
   ```
6. Start the server and open http://127.0.0.1:8000:
   ```
   python manage.py runserver
   ```

Choose **Sign up** on the login page to create your account. To use the admin site at `/admin/`, create an administrator with `python manage.py createsuperuser`.

## Notes

- Password reset emails print in the terminal where the server runs. To send real email, set `EMAIL_BACKEND` and the other `EMAIL_*` settings in `savings_app/settings.py`.
- The app is set up for development. Before you put it online, turn off `DEBUG`, set `ALLOWED_HOSTS`, and switch to a production database and web server.
- Amounts are stored with two decimal places, so 0.001 OMR cannot be recorded.

## Tests

```
python manage.py test
```

The tests cover accounts, goals, expenses, debts and the Arabic screens, including a check that no English is left on them.

## Translations

The Arabic text is in `locale/ar/LC_MESSAGES/django.po`. After you add or change messages, run these commands with GNU gettext installed:

```
django-admin makemessages -l ar
django-admin compilemessages
```

## Project layout

| Folder | What is in it |
| --- | --- |
| `registration/` | Accounts, the overview, savings goals, transactions, the wishlist, and the shared templates, styles and scripts |
| `expenses/` | Expenses, monthly budgets and the pivot table |
| `debts/` | Debts, their schedules and payments |
| `locale/` | Arabic translations |
| `savings_app/` | Project settings and URLs |

## License

Daftar is released under the [MIT License](LICENSE).

## Contact

For questions or issues, email faisalalbusaidy2015@gmail.com.
