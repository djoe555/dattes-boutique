import secrets
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O/1/I pour éviter les confusions


def _random_code(length):
    return "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(length))


def _new_access_token():
    return secrets.token_urlsafe(16)


class ShippingZone(models.Model):
    name = models.CharField("nom", max_length=100, unique=True)
    fee_mad = models.DecimalField(
        "frais de livraison (MAD)", max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    delay_days_min = models.PositiveSmallIntegerField("délai min. (jours)", default=1)
    delay_days_max = models.PositiveSmallIntegerField("délai max. (jours)", default=3)

    class Meta:
        ordering = ["fee_mad", "name"]
        verbose_name = "zone de livraison"
        verbose_name_plural = "zones de livraison"

    def __str__(self):
        return f"{self.name} ({self.fee_mad} MAD)"


class City(models.Model):
    name = models.CharField("ville", max_length=100, unique=True)
    zone = models.ForeignKey(ShippingZone, on_delete=models.PROTECT, related_name="cities", verbose_name="zone")
    is_active = models.BooleanField("livrée", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "ville"
        verbose_name_plural = "villes"

    def __str__(self):
        return self.name


class Lot(models.Model):
    """Lot de récolte : sert à la traçabilité (page publique + QR code sur la boîte)."""

    code = models.CharField("code du lot", max_length=20, unique=True, blank=True)
    cooperative = models.CharField("coopérative / producteur", max_length=150)
    village = models.CharField("village / oasis", max_length=150)
    harvest_date = models.DateField("date de récolte", null=True, blank=True)
    packing_date = models.DateField("date de conditionnement", null=True, blank=True)
    onssa_authorization = models.CharField("n° autorisation ONSSA du conditionneur", max_length=80, blank=True)
    igp = models.BooleanField("IGP « Dattes Majhoul de Tafilalet »", default=False)
    notes = models.TextField("informations publiques", blank=True)

    class Meta:
        ordering = ["-harvest_date", "code"]
        verbose_name = "lot (traçabilité)"
        verbose_name_plural = "lots (traçabilité)"

    def __str__(self):
        return f"{self.code} — {self.cooperative}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self._generate_code()
        super().save(*args, **kwargs)

    @classmethod
    def _generate_code(cls):
        while True:
            code = f"L{timezone.now():%y}-{_random_code(5)}"
            if not cls.objects.filter(code=code).exists():
                return code

    def get_absolute_url(self):
        return reverse("shop:lot_detail", args=[self.code])


class Product(models.Model):
    class Variety(models.TextChoices):
        MAJHOUL = "majhoul", "Majhoul"
        BOUFEGGOUS = "boufeggous", "Boufeggous"
        MIX = "mix", "Assortiment"
        OTHER = "autre", "Autre"

    name = models.CharField("nom", max_length=150)
    slug = models.SlugField(unique=True)
    variety = models.CharField("variété", max_length=20, choices=Variety.choices, default=Variety.MAJHOUL)
    short_description = models.CharField("accroche", max_length=200, blank=True)
    description = models.TextField("description", blank=True)
    weight_g = models.PositiveIntegerField("poids net (g)", default=1000)
    price_mad = models.DecimalField(
        "prix TTC (MAD)", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    compare_at_price_mad = models.DecimalField(
        "ancien prix (MAD)", max_digits=10, decimal_places=2, null=True, blank=True
    )
    stock = models.IntegerField("stock (unités)", default=0)
    image = models.ImageField("photo", upload_to="products/", blank=True)
    lot = models.ForeignKey(
        Lot, on_delete=models.SET_NULL, null=True, blank=True, related_name="products", verbose_name="lot actuel"
    )
    is_active = models.BooleanField("en ligne", default=True)
    position = models.PositiveIntegerField("ordre d'affichage", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "name"]
        verbose_name = "produit"
        verbose_name_plural = "produits"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shop:product_detail", args=[self.slug])

    @property
    def in_stock(self):
        return self.stock > 0


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "En attente de paiement"
        PAYMENT_FAILED = "payment_failed", "Paiement échoué"
        PAID = "paid", "Payée"
        PREPARING = "preparing", "En préparation"
        SHIPPED = "shipped", "Expédiée"
        DELIVERED = "delivered", "Livrée"
        CANCELLED = "cancelled", "Annulée"

    PAYABLE_STATUSES = (Status.PENDING_PAYMENT, Status.PAYMENT_FAILED)

    reference = models.CharField("référence", max_length=20, unique=True, editable=False)
    access_token = models.CharField(max_length=40, default=_new_access_token, editable=False)
    status = models.CharField("statut", max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)

    full_name = models.CharField("nom complet", max_length=150)
    phone = models.CharField("téléphone", max_length=20)
    email = models.EmailField("e-mail")
    city = models.ForeignKey(City, on_delete=models.PROTECT, verbose_name="ville")
    address = models.TextField("adresse")
    notes = models.TextField("instructions de livraison", blank=True)

    subtotal_mad = models.DecimalField("sous-total", max_digits=10, decimal_places=2)
    shipping_mad = models.DecimalField("livraison", max_digits=8, decimal_places=2)
    total_mad = models.DecimalField("total", max_digits=10, decimal_places=2)

    payment_attempts = models.PositiveSmallIntegerField("tentatives de paiement", default=0)
    accepted_terms_at = models.DateTimeField("CGV acceptées le")
    paid_at = models.DateTimeField("payée le", null=True, blank=True)
    shipped_at = models.DateTimeField("expédiée le", null=True, blank=True)
    delivered_at = models.DateTimeField("livrée le", null=True, blank=True)
    carrier = models.CharField("transporteur", max_length=60, blank=True)
    tracking_number = models.CharField("n° de suivi", max_length=80, blank=True)

    needs_attention = models.BooleanField("à vérifier", default=False)
    attention_reason = models.CharField("raison", max_length=255, blank=True)
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "commande"
        verbose_name_plural = "commandes"

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self._generate_reference()
        super().save(*args, **kwargs)

    @classmethod
    def _generate_reference(cls):
        while True:
            ref = f"DT{timezone.now():%y%m}-{_random_code(5)}"
            if not cls.objects.filter(reference=ref).exists():
                return ref

    def _with_token(self, url):
        return f"{url}?t={self.access_token}"

    def get_absolute_url(self):
        return self._with_token(reverse("shop:order_status", args=[self.reference]))

    def get_payment_url(self):
        return self._with_token(reverse("shop:order_pay", args=[self.reference]))

    @property
    def is_payable(self):
        return self.status in self.PAYABLE_STATUSES


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="produit")
    product_name = models.CharField("produit", max_length=150)
    unit_price_mad = models.DecimalField("prix unitaire", max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField("quantité")
    weight_g = models.PositiveIntegerField("poids unitaire (g)", default=0)
    lot_code = models.CharField("lot", max_length=20, blank=True)

    class Meta:
        verbose_name = "article"
        verbose_name_plural = "articles"

    def __str__(self):
        return f"{self.quantity} × {self.product_name}"

    @property
    def line_total_mad(self):
        return self.unit_price_mad * self.quantity


class PaymentTransaction(models.Model):
    class Kind(models.TextChoices):
        REQUEST = "request", "Envoi vers le CMI"
        CALLBACK = "callback", "Retour serveur CMI"

    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments")
    provider = models.CharField(max_length=20, default="cmi")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    oid = models.CharField("n° de transaction marchand", max_length=40, blank=True)
    amount = models.CharField("montant", max_length=20, blank=True)
    proc_return_code = models.CharField("code retour", max_length=10, blank=True)
    response = models.CharField("réponse", max_length=50, blank=True)
    hash_valid = models.BooleanField("signature valide", null=True)
    raw = models.JSONField("données brutes", default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "transaction de paiement"
        verbose_name_plural = "transactions de paiement"

    def __str__(self):
        return f"{self.get_kind_display()} {self.oid}"
