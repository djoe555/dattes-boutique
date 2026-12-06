from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from shop import cmi
from shop.models import City, Order, PaymentTransaction, Product, ShippingZone

CMI_SETTINGS = {
    "CMI_CLIENT_ID": "600000000",
    "CMI_STORE_KEY": "TEST_STORE_KEY",
    "CMI_GATEWAY_URL": "https://testpayment.cmi.co.ma/fim/est3Dgate",
    "SITE_URL": "https://boutique.test",
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
}


@override_settings(**CMI_SETTINGS)
class CheckoutFlowTests(TestCase):
    def setUp(self):
        zone = ShippingZone.objects.create(name="Grandes villes", fee_mad=Decimal("35.00"))
        self.city = City.objects.create(name="Casablanca", zone=zone)
        self.product = Product.objects.create(
            name="Majhoul 1 kg", slug="majhoul-1kg", price_mad=Decimal("120.00"), stock=5
        )

    def _checkout(self, qty=2):
        self.client.post(reverse("shop:cart_add", args=[self.product.pk]), {"quantity": qty})
        response = self.client.post(
            reverse("shop:checkout"),
            {
                "full_name": "Test Client",
                "phone": "06 12 34 56 78",
                "email": "client@example.com",
                "city": self.city.pk,
                "address": "12 rue des Palmiers",
                "accept_terms": "on",
            },
        )
        order = Order.objects.get()
        self.assertRedirects(response, order.get_payment_url(), fetch_redirect_response=False)
        return order

    def _callback(self, order, code="00", amount=None, store_key="TEST_STORE_KEY"):
        data = {
            "oid": cmi.build_oid(order),
            "amount": amount or cmi.format_amount(order.total_mad),
            "ProcReturnCode": code,
            "Response": "Approved" if code == "00" else "Declined",
            "clientid": "600000000",
        }
        data["HASH"] = cmi.compute_hash(data, store_key)
        return self.client.post(reverse("shop:cmi_callback"), data)

    def test_full_paid_flow(self):
        order = self._checkout(qty=2)
        self.assertEqual(order.phone, "+212612345678")
        self.assertEqual(order.total_mad, Decimal("275.00"))  # 2 x 120 + 35

        pay_page = self.client.get(order.get_payment_url())
        self.assertContains(pay_page, 'name="HASH"')
        self.assertContains(pay_page, "testpayment.cmi.co.ma")
        order.refresh_from_db()
        self.assertEqual(order.payment_attempts, 1)

        with self.captureOnCommitCallbacks(execute=True):
            response = self._callback(order)
        self.assertEqual(response.content.decode(), "ACTION=POSTAUTH")
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(self.product.stock, 3)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(order.reference, mail.outbox[0].subject)

        # idempotence : un second callback ne redécrémente pas le stock
        self._callback(order)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_invalid_signature_is_rejected(self):
        order = self._checkout()
        self.client.get(order.get_payment_url())
        order.refresh_from_db()
        response = self._callback(order, store_key="WRONG")
        self.assertEqual(response.content.decode(), "FAILURE")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        self.assertFalse(PaymentTransaction.objects.filter(kind="callback").first().hash_valid)

    def test_amount_mismatch_is_rejected_and_flagged(self):
        order = self._checkout()
        self.client.get(order.get_payment_url())
        order.refresh_from_db()
        response = self._callback(order, amount="1.00")
        self.assertEqual(response.content.decode(), "FAILURE")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        self.assertTrue(order.needs_attention)

    def test_declined_payment_marks_failed_and_allows_retry(self):
        order = self._checkout()
        self.client.get(order.get_payment_url())
        order.refresh_from_db()
        self._callback(order, code="05")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAYMENT_FAILED)
        retry = self.client.get(order.get_payment_url())
        self.assertEqual(retry.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.payment_attempts, 2)
        self.assertTrue(cmi.build_oid(order).endswith("-2"))

    def test_stock_is_checked_at_checkout(self):
        self.client.post(reverse("shop:cart_add", args=[self.product.pk]), {"quantity": 9})
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.client.session.get("cart", {}), {})

    def test_order_pages_require_token(self):
        order = self._checkout()
        url = reverse("shop:order_status", args=[order.reference])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url + "?t=wrong").status_code, 404)
        self.assertEqual(self.client.get(order.get_absolute_url()).status_code, 200)

    def test_invalid_phone_rejected(self):
        self.client.post(reverse("shop:cart_add", args=[self.product.pk]), {"quantity": 1})
        response = self.client.post(
            reverse("shop:checkout"),
            {"full_name": "X", "phone": "12345", "email": "a@b.ma", "city": self.city.pk,
             "address": "x", "accept_terms": "on"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_pages_render(self):
        for name in ["shop:home", "shop:cart_detail", "shop:cgv", "shop:mentions", "shop:privacy", "shop:delivery"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 200)
