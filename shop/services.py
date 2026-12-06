"""Logique métier : création de commande, paiement, expédition."""
import logging
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import emails
from .models import Order, OrderItem, Product

logger = logging.getLogger(__name__)


class OutOfStock(Exception):
    pass


def free_shipping_threshold() -> Decimal:
    try:
        return Decimal(str(settings.SHOP_FREE_SHIPPING_THRESHOLD_MAD))
    except Exception:  # valeur mal saisie dans .env : on désactive l'offre
        return Decimal("0")


def compute_shipping(city, subtotal: Decimal) -> Decimal:
    threshold = free_shipping_threshold()
    if threshold > 0 and subtotal >= threshold:
        return Decimal("0.00")
    return city.zone.fee_mad


def create_order(cart, data) -> Order:
    """Crée la commande à partir du panier, en vérifiant le stock sous verrou."""
    quantities = cart.quantities()
    with transaction.atomic():
        products = {
            p.pk: p for p in Product.objects.select_for_update().select_related("lot").filter(
                pk__in=quantities.keys(), is_active=True
            )
        }
        if len(products) != len(quantities):
            raise OutOfStock("Un produit de votre panier n'est plus disponible.")
        subtotal = Decimal("0.00")
        for pid, qty in quantities.items():
            product = products[pid]
            if product.stock < qty:
                raise OutOfStock(f"Stock insuffisant pour « {product.name} » ({max(product.stock, 0)} disponible(s)).")
            subtotal += product.price_mad * qty

        city = data["city"]
        shipping = compute_shipping(city, subtotal)
        order = Order.objects.create(
            full_name=data["full_name"],
            phone=data["phone"],
            email=data["email"],
            city=city,
            address=data["address"],
            notes=data.get("notes", ""),
            subtotal_mad=subtotal,
            shipping_mad=shipping,
            total_mad=subtotal + shipping,
            accepted_terms_at=timezone.now(),
        )
        OrderItem.objects.bulk_create(
            [
                OrderItem(
                    order=order,
                    product=products[pid],
                    product_name=products[pid].name,
                    unit_price_mad=products[pid].price_mad,
                    quantity=qty,
                    weight_g=products[pid].weight_g,
                    lot_code=products[pid].lot.code if products[pid].lot else "",
                )
                for pid, qty in quantities.items()
            ]
        )
    return order


def mark_order_paid(order_id: int) -> bool:
    """Valide le paiement (idempotent) et décrémente le stock. Retourne True si la commande vient d'être payée."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status not in Order.PAYABLE_STATUSES:
            return False
        order.status = Order.Status.PAID
        order.paid_at = timezone.now()

        product_ids = []
        for item in order.items.all():
            if item.product_id:
                Product.objects.filter(pk=item.product_id).update(stock=F("stock") - item.quantity)
                product_ids.append(item.product_id)
        oversold = list(Product.objects.filter(pk__in=product_ids, stock__lt=0).values_list("name", flat=True))
        if oversold:
            order.needs_attention = True
            order.attention_reason = "Stock négatif après paiement : " + ", ".join(oversold)
            logger.warning("Commande %s payée avec stock insuffisant : %s", order.reference, oversold)

        order.save(update_fields=["status", "paid_at", "needs_attention", "attention_reason", "updated_at"])
        transaction.on_commit(lambda: emails.send_order_paid(order.pk))
    return True


def mark_order_failed(order_id: int) -> None:
    Order.objects.filter(pk=order_id, status=Order.Status.PENDING_PAYMENT).update(
        status=Order.Status.PAYMENT_FAILED, updated_at=timezone.now()
    )


def flag_order(order_id: int, reason: str) -> None:
    Order.objects.filter(pk=order_id).update(needs_attention=True, attention_reason=reason[:255])
