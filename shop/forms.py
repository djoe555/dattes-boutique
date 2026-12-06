import re

from django import forms

from .models import City

PHONE_RE = re.compile(r"^(?:\+212|00212|0)([5-7]\d{8})$")


class CheckoutForm(forms.Form):
    full_name = forms.CharField(label="Nom complet", max_length=150)
    phone = forms.CharField(label="Téléphone", max_length=20, help_text="Ex. : 06 12 34 56 78")
    email = forms.EmailField(label="E-mail", help_text="Pour recevoir la confirmation et le suivi")
    city = forms.ModelChoiceField(
        label="Ville",
        queryset=City.objects.filter(is_active=True).select_related("zone"),
        empty_label="Choisissez votre ville",
    )
    address = forms.CharField(label="Adresse complète", widget=forms.Textarea(attrs={"rows": 3}))
    notes = forms.CharField(
        label="Instructions de livraison (facultatif)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    accept_terms = forms.BooleanField(
        label="J'ai lu et j'accepte les conditions générales de vente",
        error_messages={"required": "Vous devez accepter les conditions générales de vente."},
    )

    def clean_phone(self):
        raw = re.sub(r"[\s.\-()]", "", self.cleaned_data["phone"])
        match = PHONE_RE.match(raw)
        if not match:
            raise forms.ValidationError("Numéro marocain invalide (ex. : 0612345678 ou +212612345678).")
        return f"+212{match.group(1)}"

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())
