from django.shortcuts import render

# Create your views here.
def merchant_dashboard(request):
    return render(request, "merchants/dashboard.html")