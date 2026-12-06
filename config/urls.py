from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = f"{settings.SHOP_NAME} — Gestion"
admin.site.site_title = settings.SHOP_NAME
admin.site.index_title = "Tableau de bord"

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("", include("shop.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
