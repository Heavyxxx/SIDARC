from django import forms

from cuentas.models import DatosEmergencia

SANGRE = [(s, s) for s in ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]]


class ContactoForm(forms.ModelForm):
    telefono_propio = forms.CharField(label="Tu teléfono", max_length=20)
    tipo_sangre = forms.ChoiceField(label="Tipo de sangre", choices=SANGRE)

    class Meta:
        model = DatosEmergencia
        fields = ["tipo_sangre", "alergias", "contacto", "telefono"]
        labels = {"alergias": "Alergias o condiciones", "contacto": "Avisar a", "telefono": "Teléfono de esa persona"}
