"""Intégration CMI — mode « 3D_PAY_HOSTING » (page de paiement hébergée par le CMI).

Parcours :
1. Le site affiche un formulaire caché signé (HASH) qui poste vers la passerelle CMI.
2. Le client saisit sa carte chez le CMI (3-D Secure par sa banque).
3. Le CMI appelle le serveur du site sur `callbackUrl` (serveur à serveur) : c'est CE retour
   qui fait foi pour valider la commande, après vérification de la signature et du montant.
4. Le navigateur du client revient sur `okUrl` ou `failUrl` (simple affichage).

Algorithme de signature « ver3 » (kit d'intégration CMI) :
- trier les paramètres par nom, sans tenir compte de la casse, en excluant `hash` et `encoding` ;
- échapper chaque valeur (`\\` -> `\\\\`, `|` -> `\\|`) ;
- joindre par `|`, ajouter `|` + clé du magasin (store key) échappée ;
- SHA-512, puis encodage Base64 du condensat binaire.

⚠️ Vérifie ces règles et les réponses attendues sur le callback avec la documentation
technique que te remettra ta banque / le CMI, et fais valider en environnement de test.
"""
import base64
import hashlib
import hmac
import secrets
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.urls import reverse

CURRENCY_MAD = "504"
EXCLUDED_FROM_HASH = {"hash", "encoding"}


def _escape(value) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|")


def compute_hash(params: dict, store_key: str) -> str:
    keys = sorted((k for k in params if k.lower() not in EXCLUDED_FROM_HASH), key=str.lower)
    plain = "|".join(_escape(params[k]) for k in keys) + "|" + _escape(store_key)
    digest = hashlib.sha512(plain.encode("utf-8")).digest()
    return base64.b64encode(digest).decode("ascii")


def verify_hash(params: dict, store_key: str) -> bool:
    received = ""
    for key, value in params.items():
        if key.lower() == "hash":
            received = value
            break
    if not received or not store_key:
        return False
    expected = compute_hash(params, store_key)
    return hmac.compare_digest(expected, received)


def format_amount(amount: Decimal) -> str:
    return f"{Decimal(amount).quantize(Decimal('0.01'))}"


def amount_matches(received, expected: Decimal) -> bool:
    try:
        return Decimal(str(received).replace(",", ".")).quantize(Decimal("0.01")) == Decimal(expected).quantize(
            Decimal("0.01")
        )
    except (InvalidOperation, TypeError):
        return False


def build_oid(order) -> str:
    """Identifiant unique par tentative : le CMI refuse un même `oid` deux fois."""
    return f"{order.reference}-{order.payment_attempts}"


def reference_from_oid(oid: str) -> str:
    return oid.rsplit("-", 1)[0] if oid.count("-") >= 2 else oid


def is_configured() -> bool:
    return bool(settings.CMI_CLIENT_ID and settings.CMI_STORE_KEY)


def build_payment_fields(order) -> dict:
    site = settings.SITE_URL
    token = f"?t={order.access_token}"
    fields = {
        "clientid": settings.CMI_CLIENT_ID,
        "amount": format_amount(order.total_mad),
        "currency": CURRENCY_MAD,
        "oid": build_oid(order),
        "okUrl": site + reverse("shop:payment_ok", args=[order.reference]) + token,
        "failUrl": site + reverse("shop:payment_fail", args=[order.reference]) + token,
        "callbackUrl": site + reverse("shop:cmi_callback"),
        "shopurl": site + "/",
        "TranType": settings.CMI_TRAN_TYPE,
        "storetype": "3D_PAY_HOSTING",
        "hashAlgorithm": "ver3",
        "lang": settings.CMI_LANG,
        "refreshtime": "5",
        "rnd": secrets.token_hex(10),
        "BillToName": order.full_name,
        "email": order.email,
        "tel": order.phone,
        "encoding": "UTF-8",
        "AutoRedirect": "true",
    }
    fields["HASH"] = compute_hash(fields, settings.CMI_STORE_KEY)
    return fields
