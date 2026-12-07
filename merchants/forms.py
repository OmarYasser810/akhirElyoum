from django import forms

from .models import Merchant


class MerchantProfileForm(forms.ModelForm):
    class Meta:
        model = Merchant
        fields = ["business_name", "tax_number"]
