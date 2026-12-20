from importlib import import_module

from django.core.management.base import BaseCommand

from donations.models import CatalogCategory, CatalogItem


CATALOG = import_module("donations.migrations.0007_expand_catalogue").CATALOG


class Command(BaseCommand):
    help = "Ensure the expanded category and item catalogue exists."

    def handle(self, *args, **options):
        created = 0
        for category_name, item_names in CATALOG.items():
            category, _ = CatalogCategory.objects.get_or_create(name=category_name)
            for item_name, unit in item_names.items():
                item, was_created = CatalogItem.objects.get_or_create(
                    category=category,
                    name=item_name,
                    defaults={"unit": unit},
                )
                created += int(was_created)
                if not was_created and item.unit == "item":
                    item.unit = unit
                    item.save(update_fields=["unit"])
        self.stdout.write(self.style.SUCCESS(f"Catalog is ready; created {created} item(s)."))
