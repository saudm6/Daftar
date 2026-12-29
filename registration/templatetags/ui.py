from django import template
from django.utils.html import format_html, json_script
from django.utils.translation import get_language, gettext as _, pgettext

from registration.icons import CATEGORY_COLORS, ICONS

from .currency import symbol

register = template.Library()


@register.simple_tag
def icon(name):
    return format_html('<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="{}"/></svg>', ICONS[name])


@register.filter
def category_color(category):
    return CATEGORY_COLORS.get(category, CATEGORY_COLORS['other'])


def script_text():
    """The words the scripts put on the page. {} marks where a value goes."""
    return {
        'symbol': str(symbol()),
        'language': get_language() or 'en',
        'icons': {name: ICONS[name] for name in ('close', 'grip', 'swap', 'down', 'tick')},
        'close': _('Close'), 'total': _('Total'), 'spent': _('Spent'),
        'all_categories': _('All categories'),
        'last_3': _('Last 3 months'), 'last_6': _('Last 6 months'), 'last_12': _('Last 12 months'),
        'everything': _('Everything'), 'one_month': _('One month'),
        'bar': _('Bar'), 'pie': _('Pie'), 'line': _('Line'), 'by': _('By'),
        'day': _('Day'), 'week': _('Week'), 'week_of': _('Week of {}'),
        'more': _('{} more'), 'show_more': _('Show {} more'),
        'no_match': _('No expenses match these filters.'),
        'remove_filter': _('Remove filter {}'),
        'period': _('Period'), 'category_filter': _('Category'),
        'transactions': _('Transactions'), 'from_goal': _('from {}'),
        'line_chart': _('Line chart. Use the arrow keys to read values.'),
        'pie_chart': _('Pie chart. Its values are listed next to it.'),
        # Fields an expense can be grouped by
        'Category': _('Category'), 'Name': _('Name'), 'Month': _('Month'), 'Quarter': _('Quarter'),
        'Year': _('Year'), 'Weekday': _('Weekday'), 'Size': _('Size'), 'no_name': _('No name'),
        'quarter_name': _('Q{} {}'),
        'under_20': _('Under 20'), '20_to_50': _('20 to 50'), '50_to_100': _('50 to 100'), 'over_100': _('Over 100'),
        # Pivot table
        'pivot': _('Pivot table'), 'reset': _('Reset'), 'swap': _('Swap'),
        'table': _('Table'), 'heatmap': _('Heatmap'),
        'fields': _('Fields'), 'rows': _('Rows'), 'columns': _('Columns'), 'show': pgettext('pivot table: which calculation to show', 'Show'),
        'not_used': _('Not used'), 'drop_here': _('Drop a field here'), 'all_used': _('All fields are in use'),
        'filtered': _('filtered'), 'field_options': _('{}, in {}. Open options'), 'change_measure': _('Show {}. Change'),
        'place_in': _('Place in'), 'include': _('Include'), 'all': _('All'), 'none': _('None'), 'only': _('Only'),
        'find_value': _('Find a value'), 'move_earlier': _('Move earlier'), 'move_later': _('Move later'),
        'Sum': _('Sum'), 'Count': _('Count'), 'Average': _('Average'), 'Median': _('Median'),
        'Lowest': _('Lowest'), 'Highest': _('Highest'),
        '% of total': _('% of total'), '% of row': _('% of row'), '% of column': _('% of column'),
        'sort_rows': _('Sort rows by total'), 'sort_columns': _('Sort columns by total'),
        'too_big': _('That is {} cells. Take a field out of Rows or Columns, or filter one, to see a table.'),
        'largest_8': _('Showing the 8 largest rows.'),
        'pivot_result': _('Pivot table results'), 'all_expenses': _('All expenses'),
        # Forecast
        'forecast': _('{} forecast'), 'months_3': _('3 months'), 'months_6': _('6 months'), 'months_12': _('12 months'),
        'no_history': _('No completed months with spending'),
        # Payment and debt forms
        'on_target': _('On target'), 'ahead': _('{} ahead'), 'behind': _('{} behind'), 'paid_off': _('Paid off'),
        'left': _('{} left'), 'too_much': _('Enter a payment up to {}'),
        'payments_left': _('Payments left: {}'),
        'hide_debts': _('Hide debt amounts'), 'show_debts': _('Show debt amounts'),
    }


@register.simple_tag
def ui_text():
    return json_script(script_text(), 'ui-text')


@register.filter
def years_in(months):
    return months // 12


@register.filter
def months_in(months):
    return months % 12
