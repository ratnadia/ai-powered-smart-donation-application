from django.contrib import admin

from .models import CatalogCategory, CatalogItem, Donation, DonationMatch, NgoAddress, NgoRequest, Pickup, PlatformActivity


admin.site.register((CatalogCategory, CatalogItem, Donation, DonationMatch, NgoAddress, NgoRequest, Pickup, PlatformActivity))
