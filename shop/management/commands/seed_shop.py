"""Remplit les zones de livraison, les villes et (option) des produits d'exemple.

Usage :
    python manage.py seed_shop                 # zones + villes
    python manage.py seed_shop --demo-products # + lot et produits d'exemple

Les frais de livraison sont des valeurs de départ : remplace-les par les tarifs
négociés avec ton transporteur (Gestion > Zones de livraison).
"""
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from shop.models import City, Lot, Product, ShippingZone

ZONES = {
    "Grandes villes": (Decimal("35"), 1, 2, [
        "Casablanca", "Rabat", "Salé", "Témara", "Mohammedia", "Kénitra", "Marrakech", "Fès", "Meknès",
        "Tanger", "Agadir", "Oujda", "El Jadida",
    ]),
    "Autres villes": (Decimal("45"), 2, 4, [
        "Errachidia", "Erfoud", "Rissani", "Ouarzazate", "Tinghir", "Midelt", "Béni Mellal", "Khouribga",
        "Settat", "Berrechid", "Safi", "Essaouira", "Nador", "Al Hoceïma", "Tétouan", "Larache", "Ksar El Kébir",
        "Taza", "Khémisset", "Ifrane", "Azrou", "Khénifra", "Taroudant", "Tiznit", "Inezgane", "Guelmim",
        "Berkane", "Sidi Kacem", "Sidi Slimane", "Fquih Ben Salah", "Zagora", "Chefchaouen",
    ]),
    "Zones éloignées": (Decimal("60"), 3, 6, ["Laâyoune", "Dakhla", "Tan-Tan", "Smara", "Boujdour", "Figuig"]),
}


class Command(BaseCommand):
    help = "Crée les zones de livraison, les villes et éventuellement des produits d'exemple."

    def add_arguments(self, parser):
        parser.add_argument("--demo-products", action="store_true", help="Ajoute un lot et 4 produits d'exemple")

    @transaction.atomic
    def handle(self, *args, **options):
        for zone_name, (fee, dmin, dmax, cities) in ZONES.items():
            zone, _ = ShippingZone.objects.update_or_create(
                name=zone_name, defaults={"fee_mad": fee, "delay_days_min": dmin, "delay_days_max": dmax}
            )
            for city in cities:
                City.objects.get_or_create(name=city, defaults={"zone": zone})
        self.stdout.write(self.style.SUCCESS(f"{ShippingZone.objects.count()} zones, {City.objects.count()} villes."))

        if options["demo_products"]:
            lot, _ = Lot.objects.get_or_create(
                code="L26-DEMO1",
                defaults={
                    "cooperative": "Coopérative exemple (à remplacer)",
                    "village": "Oasis du Tafilalet",
                    "harvest_date": date(2026, 10, 15),
                    "packing_date": date(2026, 11, 20),
                    "igp": True,
                    "notes": "Lot de démonstration.",
                },
            )
            demo = [
                ("Majhoul calibre moyen — 1 kg", "majhoul-moyen-1kg", Product.Variety.MAJHOUL, 1000, "120.00", 1),
                ("Majhoul gros calibre — 1 kg", "majhoul-gros-1kg", Product.Variety.MAJHOUL, 1000, "165.00", 2),
                ("Boufeggous — 1 kg", "boufeggous-1kg", Product.Variety.BOUFEGGOUS, 1000, "80.00", 3),
                ("Coffret Ramadan — Majhoul & Boufeggous 1 kg", "coffret-ramadan-1kg", Product.Variety.MIX, 1000,
                 "140.00", 0),
            ]
            for name, slug, variety, weight, price, position in demo:
                Product.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "name": name,
                        "variety": variety,
                        "weight_g": weight,
                        "price_mad": Decimal(price),
                        "stock": 50,
                        "lot": lot,
                        "position": position,
                        "short_description": "Récoltées dans les oasis du Tafilalet.",
                    },
                )
            self.stdout.write(self.style.SUCCESS("Produits de démonstration créés."))
