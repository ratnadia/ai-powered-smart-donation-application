from django.db import migrations


CATALOG = {
    "Food & Groceries": {
        "Rice": "kg", "Wheat": "kg", "Flour": "kg", "Pulses": "kg",
        "Lentils": "kg", "Cooking oil": "L", "Salt": "kg", "Sugar": "kg",
        "Packaged food": "packs", "Canned food": "items", "Dry food": "kg",
        "Baby food": "packs", "Breakfast cereals": "packs", "Spices": "kg",
        "Other groceries": "items", "Other": "items",
    },
    "Clothing & Accessories": {
        "Shirts": "pieces", "T-shirts": "pieces", "Trousers": "pieces",
        "Jeans": "pieces", "Jackets": "pieces", "Sweaters": "pieces",
        "Sarees": "pieces", "Dresses": "pieces", "School uniforms": "pieces",
        "Winter clothing": "pieces", "Shoes": "pairs", "Sandals": "pairs",
        "Socks": "pairs", "Bags": "pieces", "Blankets": "pieces", "Other": "items",
    },
    "Books & Educational Materials": {
        "School textbooks": "pieces", "Storybooks": "pieces", "Notebooks": "pieces",
        "Reference books": "pieces", "Dictionaries": "pieces", "Children's books": "pieces",
        "Stationery": "packs", "Pens": "pieces", "Pencils": "pieces",
        "School bags": "pieces", "Geometry boxes": "sets", "Art supplies": "sets",
        "Educational learning materials": "pieces", "Other": "items",
    },
    "Household Essentials": {
        "Bedsheets": "pieces", "Pillows": "pieces", "Mattresses": "pieces",
        "Towels": "pieces", "Curtains": "sets", "Storage containers": "pieces",
        "Buckets": "pieces", "Mugs": "pieces", "Utensils": "sets",
        "Plates": "pieces", "Bowls": "pieces", "Cooking pots": "pieces",
        "Household essentials": "sets", "Hygiene kits": "sets", "Other": "items",
    },
    "Hygiene & Personal Care": {
        "Soap": "pieces", "Shampoo": "L", "Toothpaste": "pieces",
        "Toothbrushes": "pieces", "Sanitary products": "packs", "Diapers": "packs",
        "Baby wipes": "packs", "Handwash": "L", "Detergent": "kg",
        "Cleaning supplies": "sets", "Personal hygiene kits": "sets", "Other": "items",
    },
    "Medical & Healthcare Supplies": {
        "First-aid kits": "sets", "Bandages": "packs", "Gauze": "packs",
        "Medical consumables": "packs", "Wheelchairs": "pieces",
        "Walking sticks": "pieces", "Crutches": "pairs", "Mobility aids": "pieces",
        "Thermometers": "pieces", "Other": "items",
    },
    "Electronics & Technology": {
        "Laptops": "pieces", "Desktop computers": "pieces", "Tablets": "pieces",
        "Keyboards": "pieces", "Computer mice": "pieces", "Monitors": "pieces",
        "Printers": "pieces", "Chargers": "pieces", "Power banks": "pieces",
        "Educational electronic devices": "pieces", "Projectors": "pieces", "Other": "items",
    },
    "Furniture": {
        "Tables": "pieces", "Chairs": "pieces", "Desks": "pieces",
        "Bookshelves": "pieces", "Cupboards": "pieces", "Beds": "pieces",
        "Study tables": "pieces", "Office furniture": "pieces", "Other": "items",
    },
    "Toys & Children's Essentials": {
        "Toys": "pieces", "Board games": "sets", "Puzzles": "sets", "Dolls": "pieces",
        "Building blocks": "sets", "School supplies": "sets", "Baby clothing": "pieces",
        "Children's books": "pieces", "Baby-care essentials": "sets", "Other": "items",
    },
    "Sports & Recreation": {
        "Footballs": "pieces", "Cricket equipment": "sets",
        "Badminton rackets": "pieces", "Sports shoes": "pairs",
        "Sports uniforms": "pieces", "Yoga mats": "pieces",
        "Fitness equipment": "pieces", "Outdoor games equipment": "sets", "Other": "items",
    },
    "Kitchen & Appliances": {
        "Pressure cookers": "pieces", "Mixers": "pieces", "Electric kettles": "pieces",
        "Toasters": "pieces", "Cookware": "sets", "Refrigerators": "pieces",
        "Washing machines": "pieces", "Small kitchen appliances": "pieces", "Other": "items",
    },
    "Other Useful Resources": {
        "Gardening supplies": "sets", "Reusable bags": "pieces",
        "Sewing materials": "sets", "Art and craft supplies": "sets",
        "Emergency relief materials": "sets",
        "Other reusable household resources": "items", "Other": "items",
    },
}

CATEGORY_RENAMES = {
    "Food": "Food & Groceries",
    "Clothing": "Clothing & Accessories",
    "Education": "Books & Educational Materials",
    "Household": "Household Essentials",
}


def expand_catalogue(apps, schema_editor):
    database = schema_editor.connection.alias
    CatalogCategory = apps.get_model("donations", "CatalogCategory")
    CatalogItem = apps.get_model("donations", "CatalogItem")
    Donation = apps.get_model("donations", "Donation")
    NgoRequest = apps.get_model("donations", "NgoRequest")

    for old_name, new_name in CATEGORY_RENAMES.items():
        old_category = CatalogCategory.objects.using(database).filter(name=old_name).first()
        if not old_category:
            continue
        new_category = CatalogCategory.objects.using(database).filter(name=new_name).first()
        if not new_category:
            old_category.name = new_name
            old_category.save(update_fields=["name"])
            continue
        for item in CatalogItem.objects.using(database).filter(category_id=old_category.pk).iterator():
            replacement = CatalogItem.objects.using(database).filter(
                category_id=new_category.pk,
                name__iexact=item.name,
            ).first()
            if replacement:
                Donation.objects.using(database).filter(catalog_item_id=item.pk).update(
                    catalog_item_id=replacement.pk,
                )
                NgoRequest.objects.using(database).filter(catalog_item_id=item.pk).update(
                    catalog_item_id=replacement.pk,
                )
                item.delete(using=database)
            else:
                item.category_id = new_category.pk
                item.save(update_fields=["category"], using=database)
        old_category.delete(using=database)

    for category_name, items in CATALOG.items():
        category, _ = CatalogCategory.objects.using(database).get_or_create(name=category_name)
        for item_name, unit in items.items():
            item, created = CatalogItem.objects.using(database).get_or_create(
                category_id=category.pk,
                name=item_name,
                defaults={"unit": unit},
            )
            if not created and item.unit == "item":
                item.unit = unit
                item.save(update_fields=["unit"])


class Migration(migrations.Migration):

    dependencies = [
        ("donations", "0006_donation_custom_item_name_donation_donor_address_and_more"),
    ]

    operations = [
        migrations.RunPython(expand_catalogue, migrations.RunPython.noop),
    ]
