"""Configuration Django de la boutique.

Toute la configuration sensible passe par des variables d'environnement
(voir .env.example). Ne jamais mettre de secret dans ce fichier.
"""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


# --- Base -----------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-change-me")
if not DEBUG and SECRET_KEY.startswith("dev-"):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY doit être défini en production.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "shop",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "shop.context_processors.shop",
            ],
        },
    },
]

# --- Base de données (PostgreSQL en production, SQLite en local) -----------
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Langue / fuseau ----------------------------------------------------------
LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Casablanca"
USE_I18N = True
USE_TZ = True

# --- Fichiers statiques et médias -----------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("DJANGO_MEDIA_ROOT", str(BASE_DIR / "media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# --- E-mails -------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Boutique <no-reply@example.com>")
SHOP_ORDER_NOTIFICATION_EMAIL = env("SHOP_ORDER_NOTIFICATION_EMAIL")

# --- Sécurité en production ---------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env("DJANGO_SECURE_HSTS_SECONDS", "3600"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # panier conservé 14 jours

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", "INFO")},
}

# --- Paramètres de la boutique -----------------------------------------------------
ADMIN_URL = env("DJANGO_ADMIN_URL", "gestion/")
SITE_URL = env("SITE_URL", "http://localhost:8000").rstrip("/")
SHOP_NAME = env("SHOP_NAME", "Dattes du Tafilalet")
SHOP_CONTACT_EMAIL = env("SHOP_CONTACT_EMAIL", "contact@example.com")
SHOP_CONTACT_PHONE = env("SHOP_CONTACT_PHONE", "")
# 0 = pas de livraison offerte
SHOP_FREE_SHIPPING_THRESHOLD_MAD = env("SHOP_FREE_SHIPPING_THRESHOLD_MAD", "0")
# Bouton « simuler le paiement » : uniquement en développement, jamais en production
SHOP_ALLOW_FAKE_PAYMENT = DEBUG and env_bool("SHOP_ALLOW_FAKE_PAYMENT", False)

# --- CMI (Centre Monétique Interbancaire) ---------------------------------------
# Identifiants fournis par ta banque / le CMI lors de l'adhésion au paiement en ligne.
CMI_CLIENT_ID = env("CMI_CLIENT_ID")
CMI_STORE_KEY = env("CMI_STORE_KEY")
# Environnement de test par défaut ; mettre l'URL de production fournie par le CMI à la mise en ligne.
CMI_GATEWAY_URL = env("CMI_GATEWAY_URL", "https://testpayment.cmi.co.ma/fim/est3Dgate")
CMI_TRAN_TYPE = env("CMI_TRAN_TYPE", "PreAuth")
CMI_LANG = env("CMI_LANG", "fr")
# Réponses attendues par le CMI sur l'URL de callback : à confirmer avec le kit d'intégration CMI.
CMI_CALLBACK_SUCCESS_RESPONSE = env("CMI_CALLBACK_SUCCESS_RESPONSE", "ACTION=POSTAUTH")
CMI_CALLBACK_FAILURE_RESPONSE = env("CMI_CALLBACK_FAILURE_RESPONSE", "FAILURE")
