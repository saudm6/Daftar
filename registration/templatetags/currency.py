import re

from django import template
from django.template.defaultfilters import floatformat
from django.templatetags.static import static
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import mark_safe
from django.utils.translation import get_language_bidi, gettext as _

register = template.Library()


def symbol():
    return format_html('<span class="rial-symbol" role="img" aria-label="{}" style="--rial-icon: url(\'{}\')"></span>', _('Omani rials'), static('registration/images/omani-rial.svg'))


@register.simple_tag
def rial():
    return symbol()


@register.filter
def money(value, places='2g'):
    """The symbol and figure as one left-to-right unit, so they never swap in Arabic."""
    return format_html('<bdi dir="ltr">{} {}</bdi>', symbol(), floatformat(value, places))


@register.filter
def rial_text(value):
    text = str(conditional_escape(value))
    icon = str(symbol())
    text = re.sub(r'([+−-]?[\d,]+(?:\.\d+)?)\s+OMR\b', lambda m: (f'<bdi dir="ltr">{icon} {m.group(1)}</bdi>' if get_language_bidi()
                              else f'{icon} {m.group(1)}'), text)
    return mark_safe(re.sub(r'\bOMR\b', lambda m: icon, text))


@register.filter
def card_money(value):
    """For the narrow debt cards: from 10,000 up, whole rials."""
    return money(value, '0g') if value >= 10000 else short_money(value)


@register.filter
def short_money(value):
    """Like money, without the decimals of a whole amount."""
    return money(value, '-2g')
