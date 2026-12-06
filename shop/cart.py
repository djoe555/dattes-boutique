from dataclasses import dataclass
from decimal import Decimal

from .models import Product


@dataclass
class CartLine:
    product: Product
    quantity: int

    @property
    def line_total_mad(self) -> Decimal:
        return self.product.price_mad * self.quantity


class Cart:
    """Panier stocké en session : {product_id: quantité}."""

    SESSION_KEY = "cart"
    MAX_QTY = 20

    def __init__(self, request):
        self.session = request.session
        raw = self.session.get(self.SESSION_KEY) or {}
        self._data = {}
        for key, value in raw.items():
            try:
                pid, qty = int(key), int(value)
            except (TypeError, ValueError):
                continue
            if qty > 0:
                self._data[pid] = min(qty, self.MAX_QTY)
        self._lines = None

    def _save(self):
        self.session[self.SESSION_KEY] = {str(k): v for k, v in self._data.items()}
        self.session.modified = True
        self._lines = None

    def quantity(self, product_id) -> int:
        return self._data.get(int(product_id), 0)

    def quantities(self) -> dict:
        return dict(self._data)

    def add(self, product_id, qty=1):
        pid = int(product_id)
        self._data[pid] = min(self.quantity(pid) + qty, self.MAX_QTY)
        self._save()

    def set(self, product_id, qty):
        pid = int(product_id)
        if qty <= 0:
            self._data.pop(pid, None)
        else:
            self._data[pid] = min(qty, self.MAX_QTY)
        self._save()

    def remove(self, product_id):
        self._data.pop(int(product_id), None)
        self._save()

    def clear(self):
        self._data = {}
        self._save()

    def is_empty(self) -> bool:
        return not self._data

    def __len__(self):
        return sum(self._data.values())

    @property
    def lines(self):
        if self._lines is None:
            products = Product.objects.filter(pk__in=self._data.keys(), is_active=True).select_related("lot")
            found = {p.pk: p for p in products}
            # retire du panier les produits supprimés ou mis hors ligne
            missing = [pid for pid in self._data if pid not in found]
            if missing:
                for pid in missing:
                    self._data.pop(pid, None)
                self._save()
            self._lines = [CartLine(found[pid], qty) for pid, qty in self._data.items() if pid in found]
        return self._lines

    @property
    def subtotal_mad(self) -> Decimal:
        return sum((line.line_total_mad for line in self.lines), Decimal("0.00"))
