import csv

from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from . import emails
from .models import City, Lot, Order, OrderItem, PaymentTransaction, Product, ShippingZone


class CityInline(admin.TabularInline):
    model = City
    extra = 1


@admin.register(ShippingZone)
class ShippingZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "fee_mad", "delay_days_min", "delay_days_max", "city_count")
    inlines = [CityInline]

    @admin.display(description="villes")
    def city_count(self, obj):
        return obj.cities.count()


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "zone", "is_active")
    list_filter = ("zone", "is_active")
    list_editable = ("zone", "is_active")
    search_fields = ("name",)


@admin.register(Lot)
class LotAdmin(admin.ModelAdmin):
    list_display = ("code", "cooperative", "village", "harvest_date", "igp", "qr_link")
    search_fields = ("code", "cooperative", "village")
    readonly_fields = ("qr_preview",)

    @admin.display(description="QR code")
    def qr_link(self, obj):
        if not obj.pk:
            return "-"
        from django.urls import reverse

        return format_html('<a href="{}" target="_blank">Télécharger</a>', reverse("shop:lot_qr", args=[obj.code]))

    @admin.display(description="aperçu du QR code")
    def qr_preview(self, obj):
        if not obj.pk:
            return "Enregistrez le lot pour générer le QR code."
        from django.urls import reverse

        return format_html('<img src="{}" width="160" alt="QR">', reverse("shop:lot_qr", args=[obj.code]))


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "variety", "weight_g", "price_mad", "stock", "is_active", "position")
    list_filter = ("variety", "is_active")
    list_editable = ("price_mad", "stock", "is_active", "position")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("lot",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ("product_name", "quantity", "unit_price_mad", "weight_g", "lot_code")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class PaymentTransactionInline(admin.TabularInline):
    model = PaymentTransaction
    extra = 0
    can_delete = False
    fields = ("created_at", "kind", "oid", "amount", "proc_return_code", "response", "hash_valid")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "created_at", "full_name", "city", "total_mad", "status_badge", "needs_attention")
    list_filter = ("status", "needs_attention", "city__zone", "created_at")
    search_fields = ("reference", "full_name", "phone", "email", "tracking_number")
    date_hierarchy = "created_at"
    inlines = [OrderItemInline, PaymentTransactionInline]
    actions = ["mark_preparing", "mark_delivered", "mark_cancelled", "export_shipping_csv"]
    readonly_fields = (
        "reference", "created_at", "paid_at", "shipped_at", "delivered_at", "subtotal_mad", "shipping_mad",
        "total_mad", "payment_attempts", "accepted_terms_at", "customer_link",
    )
    fieldsets = (
        ("Commande", {"fields": ("reference", "status", "created_at", "paid_at", "customer_link")}),
        ("Client", {"fields": ("full_name", "phone", "email", "city", "address", "notes")}),
        ("Montants", {"fields": ("subtotal_mad", "shipping_mad", "total_mad", "payment_attempts", "accepted_terms_at")}),
        (
            "Expédition",
            {
                "fields": ("carrier", "tracking_number", "shipped_at", "delivered_at"),
                "description": "Saisir le n° de suivi passe automatiquement la commande en « Expédiée » "
                "et envoie un e-mail au client.",
            },
        ),
        ("Contrôle", {"fields": ("needs_attention", "attention_reason")}),
    )

    STATUS_COLORS = {
        "pending_payment": "#9a6700",
        "payment_failed": "#cf222e",
        "paid": "#1a7f37",
        "preparing": "#0969da",
        "shipped": "#8250df",
        "delivered": "#57606a",
        "cancelled": "#57606a",
    }

    @admin.display(description="statut", ordering="status")
    def status_badge(self, obj):
        color = self.STATUS_COLORS.get(obj.status, "#57606a")
        return format_html('<b style="color:{}">{}</b>', color, obj.get_status_display())

    @admin.display(description="lien client")
    def customer_link(self, obj):
        if not obj.pk:
            return "-"
        return format_html('<a href="{}" target="_blank">Page de suivi client</a>', obj.get_absolute_url())

    def save_model(self, request, obj, form, change):
        became_shipped = False
        if change and "tracking_number" in form.changed_data and obj.tracking_number:
            if obj.status in (Order.Status.PAID, Order.Status.PREPARING):
                obj.status = Order.Status.SHIPPED
                obj.shipped_at = timezone.now()
                became_shipped = True
            elif obj.status in Order.PAYABLE_STATUSES:
                messages.warning(request, "Attention : cette commande n'est pas payée.")
        if change and "status" in form.changed_data and obj.status == Order.Status.DELIVERED and not obj.delivered_at:
            obj.delivered_at = timezone.now()
        super().save_model(request, obj, form, change)
        if became_shipped:
            transaction.on_commit(lambda: emails.send_order_shipped(obj.pk))
            messages.info(request, "Commande passée en « Expédiée » ; e-mail de suivi envoyé au client.")

    @admin.action(description="Passer en préparation (commandes payées)")
    def mark_preparing(self, request, queryset):
        count = queryset.filter(status=Order.Status.PAID).update(status=Order.Status.PREPARING)
        self.message_user(request, f"{count} commande(s) en préparation.")

    @admin.action(description="Marquer comme livrées")
    def mark_delivered(self, request, queryset):
        count = queryset.filter(status=Order.Status.SHIPPED).update(
            status=Order.Status.DELIVERED, delivered_at=timezone.now()
        )
        self.message_user(request, f"{count} commande(s) livrée(s).")

    @admin.action(description="Annuler (commandes non payées uniquement)")
    def mark_cancelled(self, request, queryset):
        count = queryset.filter(status__in=Order.PAYABLE_STATUSES).update(status=Order.Status.CANCELLED)
        self.message_user(request, f"{count} commande(s) annulée(s). Les commandes payées se remboursent via le CMI.")

    @admin.action(description="Exporter pour le transporteur (CSV)")
    def export_shipping_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="expeditions-{timezone.now():%Y%m%d-%H%M}.csv"'
        response.write("﻿")  # BOM pour Excel
        writer = csv.writer(response, delimiter=";")
        writer.writerow(["Référence", "Nom", "Téléphone", "Ville", "Adresse", "Instructions", "Articles",
                         "Poids total (kg)", "Montant à encaisser (MAD)"])
        for order in queryset.filter(status__in=[Order.Status.PAID, Order.Status.PREPARING]).prefetch_related("items"):
            items = list(order.items.all())
            weight_kg = sum(i.weight_g * i.quantity for i in items) / 1000
            writer.writerow([
                order.reference, order.full_name, order.phone, order.city.name,
                " ".join(order.address.split()), " ".join(order.notes.split()),
                " + ".join(f"{i.quantity}x {i.product_name}" for i in items),
                f"{weight_kg:.2f}".replace(".", ","), "0",  # déjà payé en ligne
            ])
        return response


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "oid", "amount", "proc_return_code", "response", "hash_valid", "order")
    list_filter = ("kind", "hash_valid", "proc_return_code")
    search_fields = ("oid", "order__reference")
    readonly_fields = [f.name for f in PaymentTransaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
