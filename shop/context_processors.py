from django.conf import settings

from .cart import Cart


def shop(request):
    return {
        "SHOP_NAME": settings.SHOP_NAME,
        "SHOP_CONTACT_EMAIL": settings.SHOP_CONTACT_EMAIL,
        "SHOP_CONTACT_PHONE": settings.SHOP_CONTACT_PHONE,
        "cart_count": len(Cart(request)) if hasattr(request, "session") else 0,
    }
