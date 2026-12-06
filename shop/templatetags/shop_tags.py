from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def mad(value):
    """Affiche un montant au format marocain : 1 250,00 MAD."""
    try:
        amount = Decimal(value).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return value
    integer, decimals = f"{amount:,.2f}".split(".")
    return f"{integer.replace(',', ' ')},{decimals} MAD"


@register.filter
def weight(grams):
    try:
        grams = int(grams)
    except (TypeError, ValueError):
        return grams
    if grams >= 1000:
        kg = grams / 1000
        return f"{kg:g} kg".replace(".", ",")
    return f"{grams} g"
