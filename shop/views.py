import io
import logging

from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from . import cmi
from .cart import Cart
from .forms import CheckoutForm
from .models import Lot, Order, PaymentTransaction, Product, ShippingZone
from .services import (
    OutOfStock,
    create_order,
    flag_order,
    free_shipping_threshold,
    mark_order_failed,
    mark_order_paid,
)

logger = logging.getLogger(__name__)


# --- Catalogue ------------------------------------------------------------------

def home(request):
    products = Product.objects.filter(is_active=True).select_related("lot")
    return render(request, "shop/home.html", {"products": products})


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.select_related("lot"), slug=slug, is_active=True)
    return render(request, "shop/product_detail.html", {"product": product})


# --- Panier ---------------------------------------------------------------------

def _parse_qty(raw, default, minimum=1):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(value, Cart.MAX_QTY))


def cart_detail(request):
    return render(request, "shop/cart.html", {"cart": Cart(request)})


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    qty = _parse_qty(request.POST.get("quantity"), default=1)
    cart = Cart(request)
    if cart.quantity(product.pk) + qty > product.stock:
        messages.error(request, f"Stock insuffisant pour « {product.name} ».")
        return redirect(product)
    cart.add(product.pk, qty)
    messages.success(request, f"« {product.name} » ajouté au panier.")
    return redirect("shop:cart_detail")


@require_POST
def cart_update(request, product_id):
    cart = Cart(request)
    qty = _parse_qty(request.POST.get("quantity"), default=0, minimum=0)
    if qty == 0:
        cart.remove(product_id)
        return redirect("shop:cart_detail")
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    if qty > product.stock:
        qty = max(product.stock, 0)
        messages.warning(request, f"Quantité ajustée au stock disponible pour « {product.name} ».")
    cart.set(product.pk, qty)
    return redirect("shop:cart_detail")


# --- Commande -------------------------------------------------------------------

def checkout(request):
    cart = Cart(request)
    if cart.is_empty() or not cart.lines:
        messages.info(request, "Votre panier est vide.")
        return redirect("shop:home")

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = create_order(cart, form.cleaned_data)
            except OutOfStock as exc:
                messages.error(request, str(exc))
                return redirect("shop:cart_detail")
            cart.clear()
            return redirect(order.get_payment_url())
    else:
        form = CheckoutForm()

    context = {
        "form": form,
        "cart": cart,
        "zones": ShippingZone.objects.all(),
        "free_shipping_threshold": free_shipping_threshold(),
    }
    return render(request, "shop/checkout.html", context)


def _get_order_for_customer(request, reference):
    order = get_object_or_404(Order.objects.select_related("city__zone"), reference=reference)
    token = request.GET.get("t", "")
    if not token or not constant_time_compare(token, order.access_token):
        raise Http404("Commande introuvable")
    return order


def order_status(request, reference):
    order = _get_order_for_customer(request, reference)
    return render(request, "shop/order_status.html", {"order": order, "items": order.items.all()})


def order_pay(request, reference):
    order = _get_order_for_customer(request, reference)
    if not order.is_payable:
        return redirect(order.get_absolute_url())

    context = {
        "order": order,
        "items": order.items.all(),
        "cmi_ready": cmi.is_configured(),
        "allow_fake_payment": settings.SHOP_ALLOW_FAKE_PAYMENT,
    }
    if cmi.is_configured():
        order.payment_attempts += 1
        order.save(update_fields=["payment_attempts", "updated_at"])
        fields = cmi.build_payment_fields(order)
        PaymentTransaction.objects.create(
            order=order,
            kind=PaymentTransaction.Kind.REQUEST,
            oid=fields["oid"],
            amount=fields["amount"],
            raw={k: v for k, v in fields.items() if k != "HASH"},
        )
        context.update({"gateway_url": settings.CMI_GATEWAY_URL, "fields": fields})
    else:
        logger.error("Paiement CMI non configuré (CMI_CLIENT_ID / CMI_STORE_KEY manquants).")
    return render(request, "shop/order_pay.html", context)


# --- Paiement CMI ------------------------------------------------------------------

def _cmi_reply(success):
    body = settings.CMI_CALLBACK_SUCCESS_RESPONSE if success else settings.CMI_CALLBACK_FAILURE_RESPONSE
    return HttpResponse(body, content_type="text/plain")


@csrf_exempt
@require_POST
def cmi_callback(request):
    """Appel serveur à serveur du CMI : seule source de vérité pour valider un paiement."""
    data = request.POST.dict()
    oid = data.get("oid", "")
    hash_ok = cmi.verify_hash(data, settings.CMI_STORE_KEY)
    order = Order.objects.filter(reference=cmi.reference_from_oid(oid)).first()

    PaymentTransaction.objects.create(
        order=order,
        kind=PaymentTransaction.Kind.CALLBACK,
        oid=oid[:40],
        amount=data.get("amount", "")[:20],
        proc_return_code=data.get("ProcReturnCode", "")[:10],
        response=data.get("Response", "")[:50],
        hash_valid=hash_ok,
        raw=data,
    )

    if not hash_ok:
        logger.warning("Callback CMI rejeté : signature invalide (oid=%s)", oid)
        return _cmi_reply(False)
    if order is None:
        logger.warning("Callback CMI : commande inconnue (oid=%s)", oid)
        return _cmi_reply(False)
    if not cmi.amount_matches(data.get("amount"), order.total_mad):
        flag_order(order.pk, f"Montant CMI ({data.get('amount')}) différent du total ({order.total_mad})")
        logger.error("Callback CMI : montant incohérent pour %s", order.reference)
        return _cmi_reply(False)

    if data.get("ProcReturnCode") == "00":
        mark_order_paid(order.pk)
        return _cmi_reply(True)

    mark_order_failed(order.pk)
    return _cmi_reply(False)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def payment_ok(request, reference):
    # Simple affichage : le statut réel vient du callback serveur.
    order = _get_order_for_customer(request, reference)
    return render(request, "shop/payment_result.html", {"order": order, "returned_ok": True})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def payment_fail(request, reference):
    order = _get_order_for_customer(request, reference)
    return render(request, "shop/payment_result.html", {"order": order, "returned_ok": False})


@require_POST
def fake_payment(request, reference):
    """Développement uniquement : simule un paiement accepté (désactivé en production)."""
    if not settings.SHOP_ALLOW_FAKE_PAYMENT:
        raise Http404
    order = _get_order_for_customer(request, reference)
    mark_order_paid(order.pk)
    messages.success(request, "Paiement simulé (mode développement).")
    return redirect(order.get_absolute_url())


# --- Traçabilité ------------------------------------------------------------------

def lot_detail(request, code):
    lot = get_object_or_404(Lot, code=code)
    return render(request, "shop/lot_detail.html", {"lot": lot})


def lot_qr(request, code):
    import qrcode

    lot = get_object_or_404(Lot, code=code)
    image = qrcode.make(settings.SITE_URL + lot.get_absolute_url(), box_size=10, border=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    response = HttpResponse(buffer.getvalue(), content_type="image/png")
    response["Content-Disposition"] = f'inline; filename="qr-{lot.code}.png"'
    return response
