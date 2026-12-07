from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from products.forms import ItemForm
from products.models import Item
from .forms import MerchantProfileForm
from .models import Merchant


def _get_merchant(user):
    if user.role != user.Role.MERCHANT:
        raise PermissionDenied
    return Merchant.objects.filter(user=user).first()


@login_required(login_url="accounts_login")
def merchant_profile_setup(request):
    if request.user.role != request.user.Role.MERCHANT:
        raise PermissionDenied
    if Merchant.objects.filter(user=request.user).exists():
        return redirect("merchant_dashboard")

    form = MerchantProfileForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        merchant = form.save(commit=False)
        merchant.user = request.user
        merchant.save()
        return redirect("merchant_dashboard")
    return render(request, "merchants/profile_setup.html", {"form": form})


@login_required(login_url="accounts_login")
def merchant_dashboard(request):
    merchant = _get_merchant(request.user)
    if merchant is None:
        return redirect("merchant_profile_setup")
    items = Item.objects.filter(merchant=merchant).select_related("category")
    return render(request, "merchants/dashboard.html", {"items": items})


@login_required(login_url="accounts_login")
def product_create(request):
    merchant = _get_merchant(request.user)
    if merchant is None:
        return redirect("merchant_profile_setup")
    form = ItemForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.merchant = merchant
        item.save()
        return redirect("merchant_dashboard")
    return render(request, "merchants/product_form.html", {"form": form})


@login_required(login_url="accounts_login")
def product_update(request, item_id):
    merchant = _get_merchant(request.user)
    if merchant is None:
        return redirect("merchant_profile_setup")
    item = get_object_or_404(Item, item_id=item_id, merchant=merchant)
    form = ItemForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("merchant_dashboard")
    return render(
        request,
        "merchants/product_form.html",
        {"form": form, "item": item},
    )


@login_required(login_url="accounts_login")
def product_delete(request, item_id):
    merchant = _get_merchant(request.user)
    if merchant is None:
        return redirect("merchant_profile_setup")
    item = get_object_or_404(Item, item_id=item_id, merchant=merchant)
    if request.method == "POST":
        item.delete()
        return redirect("merchant_dashboard")
    return render(request, "merchants/product_confirm_delete.html", {"item": item})