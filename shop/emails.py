import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _send(subject, template, order, extra_recipients=()):
    context = {"order": order, "items": order.items.all(), "site_url": settings.SITE_URL, "shop_name": settings.SHOP_NAME}
    body = render_to_string(template, context)
    recipients = [order.email, *[r for r in extra_recipients if r]]
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
    except Exception:  # un e-mail raté ne doit jamais bloquer une commande payée
        logger.exception("Échec d'envoi de l'e-mail « %s » pour %s", subject, order.reference)


def send_order_paid(order_id):
    from .models import Order

    order = Order.objects.select_related("city").get(pk=order_id)
    _send(
        f"{settings.SHOP_NAME} — Commande {order.reference} confirmée",
        "emails/order_paid.txt",
        order,
    )
    if settings.SHOP_ORDER_NOTIFICATION_EMAIL:
        try:
            send_mail(
                f"Nouvelle commande payée {order.reference} — {order.total_mad} MAD",
                render_to_string("emails/admin_new_order.txt", {"order": order, "items": order.items.all()}),
                settings.DEFAULT_FROM_EMAIL,
                [settings.SHOP_ORDER_NOTIFICATION_EMAIL],
            )
        except Exception:
            logger.exception("Échec de la notification interne pour %s", order.reference)


def send_order_shipped(order_id):
    from .models import Order

    order = Order.objects.select_related("city").get(pk=order_id)
    _send(f"{settings.SHOP_NAME} — Votre commande {order.reference} est en route", "emails/order_shipped.txt", order)
