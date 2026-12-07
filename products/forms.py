from django import forms

from .models import Item


class ItemForm(forms.ModelForm):
    photo_url = forms.URLField(widget=forms.URLInput())
    expires_at = forms.DateTimeField(
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )

    class Meta:
        model = Item
        fields = [
            "category",
            "title",
            "photo_url",
            "base_price",
            "current_price",
            "qty_available",
            "expires_at",
            "gamma",
        ]
