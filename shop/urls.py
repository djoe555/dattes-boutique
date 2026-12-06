from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.home, name="home"),
    path("produit/<slug:slug>/", views.product_detail, name="product_detail"),
    path("panier/", views.cart_detail, name="cart_detail"),
    path("panier/ajouter/<int:product_id>/", views.cart_add, name="cart_add"),
    path("panier/modifier/<int:product_id>/", views.cart_update, name="cart_update"),
    path("commande/", views.checkout, name="checkout"),
    path("commande/<str:reference>/", views.order_status, name="order_status"),
    path("commande/<str:reference>/paiement/", views.order_pay, name="order_pay"),
    path("paiement/cmi/callback/", views.cmi_callback, name="cmi_callback"),
    path("paiement/<str:reference>/ok/", views.payment_ok, name="payment_ok"),
    path("paiement/<str:reference>/echec/", views.payment_fail, name="payment_fail"),
    path("paiement/<str:reference>/simuler/", views.fake_payment, name="fake_payment"),
    path("lot/<str:code>/", views.lot_detail, name="lot_detail"),
    path("lot/<str:code>/qr.png", views.lot_qr, name="lot_qr"),
    path("cgv/", TemplateView.as_view(template_name="pages/cgv.html"), name="cgv"),
    path("mentions-legales/", TemplateView.as_view(template_name="pages/mentions.html"), name="mentions"),
    path("confidentialite/", TemplateView.as_view(template_name="pages/confidentialite.html"), name="privacy"),
    path("livraison/", TemplateView.as_view(template_name="pages/livraison.html"), name="delivery"),
]
