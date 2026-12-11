# Tmerti — boutique de dattes (Django + PostgreSQL + paiement CMI)

Site e-commerce autonome pour vendre des dattes du Tafilalet partout au Maroc :
catalogue, panier, commande, **paiement par carte via le CMI**, back-office, e-mails,
traçabilité des lots avec **QR code**, pages légales.

## Ce que fait la plateforme

| Côté client | Côté gestion (`/<DJANGO_ADMIN_URL>`) |
|---|---|
| Catalogue et fiche produit | Produits, prix, stock, photos |
| Panier (session) | Lots de récolte + QR code à imprimer sur les boîtes |
| Formulaire de livraison (téléphone marocain vérifié) | Zones et frais de livraison, villes desservies |
| Récapitulatif + paiement CMI (3-D Secure) | Commandes : statuts, filtres, recherche |
| E-mail de confirmation et de suivi | Saisie du n° de suivi → passage en « Expédiée » + e-mail |
| Page de suivi de commande (lien privé) | Export CSV pour le transporteur |
| Page de traçabilité du lot | Journal des transactions CMI (signature, code retour) |

### Sécurité du paiement
- Le client paie sur la **page hébergée du CMI** : aucune donnée bancaire ne passe par le site.
- Une commande n'est validée **que** par l'appel serveur à serveur du CMI (`/paiement/cmi/callback/`),
  après vérification de la **signature SHA-512** et du **montant**. Le retour du navigateur ne fait que s'afficher.
- Validation idempotente : un double appel du CMI ne décompte pas deux fois le stock.
- Chaque tentative a un identifiant unique (`REF-1`, `REF-2`…) pour permettre de réessayer après un échec.

## Lancer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1 SHOP_ALLOW_FAKE_PAYMENT=1
python manage.py migrate
python manage.py seed_shop --demo-products
python manage.py createsuperuser
python manage.py runserver
```

- Site : http://localhost:8000 — Gestion : http://localhost:8000/gestion/
- Sans identifiants CMI, un bouton « Simuler un paiement » apparaît (développement uniquement ;
  il est impossible de l'activer en production).
- Tests : `DJANGO_DEBUG=1 python manage.py test shop`

## Mettre en ligne sur un VPS

Prérequis : un VPS Ubuntu (2 Go de RAM suffisent), un nom de domaine dont les enregistrements
DNS `A` (`@` et `www`) pointent vers l'IP du VPS.

```bash
# 1. Sur le VPS : installer Docker
curl -fsSL https://get.docker.com | sh

# 2. Copier le projet (git clone ou scp), puis :
cd dattes
cp .env.example .env
nano .env            # remplir domaine, secrets, SMTP, CMI

# 3. Démarrer (HTTPS automatique via Caddy)
docker compose up -d --build

# 4. Initialiser
docker compose exec web python manage.py seed_shop
docker compose exec web python manage.py createsuperuser
```

Pare-feu : n'ouvrir que les ports 22, 80 et 443 (`ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable`).

Mise à jour du code : `git pull && docker compose up -d --build`.

### Sauvegardes (indispensable)
Ajouter au crontab du VPS (`crontab -e`) une sauvegarde quotidienne de la base :

```cron
0 3 * * * cd /root/dattes && docker compose exec -T db pg_dump -U dattes dattes | gzip > /root/backups/dattes-$(date +\%F).sql.gz
```

Copier régulièrement `/root/backups` ailleurs (autre serveur, stockage cloud) et sauvegarder aussi le volume `media` (photos).

## Activer le paiement CMI

1. **Ta banque** ouvre le dossier d'adhésion au paiement en ligne (statut auto-entrepreneur ou société,
   compte bancaire professionnel, site en ligne avec CGV, mentions légales et politique de confidentialité).
2. Le CMI te remet : `clientid`, **store key**, l'URL de la passerelle de test et de production, et un **kit d'intégration**.
3. Indique au CMI l'URL de callback : `https://<ton-domaine>/paiement/cmi/callback/`
4. Renseigne `CMI_CLIENT_ID`, `CMI_STORE_KEY`, `CMI_GATEWAY_URL` (test) dans `.env`, puis `docker compose up -d`.
5. **Compare avec le kit CMI** les points suivants et ajuste si besoin (`.env` ou `shop/cmi.py`) :
   - l'algorithme de signature (ver3, SHA-512 + Base64) ;
   - les réponses attendues sur le callback (`CMI_CALLBACK_SUCCESS_RESPONSE` / `..._FAILURE_RESPONSE`) ;
   - le type de transaction (`PreAuth` ou `Auth`).
6. Fais les tests d'homologation avec les cartes de test du CMI (paiement accepté, refusé, annulé),
   vérifie dans Gestion > Transactions de paiement que `signature valide = oui`.
7. Une fois homologué : passe `CMI_GATEWAY_URL` sur l'URL de production.

Compte 3 à 6 semaines pour l'homologation : **lance la demande auprès de ta banque dès maintenant.**

## Utilisation quotidienne

1. **Nouvelle commande payée** → e-mail sur `SHOP_ORDER_NOTIFICATION_EMAIL`.
2. Gestion > Commandes → filtrer « Payée » → action « Passer en préparation ».
3. Action « Exporter pour le transporteur (CSV) » → déposer les colis (Amana ou transporteur privé).
4. Ouvrir chaque commande, saisir **transporteur + n° de suivi** → le client reçoit l'e-mail de suivi.
5. Commande livrée → action « Marquer comme livrées ».
6. Commandes « à vérifier » (stock négatif, montant incohérent) : filtre dédié dans la liste.

Remboursement d'une commande payée : à faire depuis l'espace marchand CMI, puis passer la commande en « Annulée ».

## Avant le lancement

- [ ] Compléter les passages `[entre crochets]` des pages CGV, mentions légales, confidentialité
      (`templates/pages/`) et les faire relire.
- [ ] Déclaration du traitement de données auprès de la CNDP (loi 09-08).
- [ ] Frais et délais réels du transporteur dans Gestion > Zones de livraison.
- [ ] Photos des produits, descriptions, lots avec n° d'autorisation ONSSA du conditionneur.
- [ ] SMTP configuré et testé (passer une vraie commande test).
- [ ] Sauvegardes automatiques en place.

## Structure

```
config/            réglages Django (tout passe par les variables d'environnement)
shop/models.py     zones, villes, lots, produits, commandes, transactions
shop/cmi.py        signature et champs du formulaire CMI
shop/services.py   création de commande, validation du paiement, stock
shop/views.py      pages, panier, commande, callback CMI, QR code
shop/admin.py      back-office (actions, export CSV, e-mail d'expédition)
templates/         pages HTML, pages légales, e-mails
```
