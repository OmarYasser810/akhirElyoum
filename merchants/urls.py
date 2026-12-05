from django.urls import include, path
from merchants.views import merchant_dashboard


urlpatterns = [
    path("", merchant_dashboard, name="merchant_dashboard"),
]