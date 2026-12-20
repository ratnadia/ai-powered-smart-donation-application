import uuid

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from accounts.models import DonorAddress, DonorProfile, NgoProfile, User


QUANTITY_UNITS = (
    ("items", "Items"),
    ("pieces", "Pieces"),
    ("kg", "Kilograms (kg)"),
    ("g", "Grams (g)"),
    ("L", "Litres (L)"),
    ("mL", "Millilitres (mL)"),
    ("boxes", "Boxes"),
    ("packs", "Packs"),
    ("pairs", "Pairs"),
    ("sets", "Sets"),
    ("other", "Other"),
)

PIN_CODE_VALIDATOR = RegexValidator(r"^[1-9]\d{5}$", "Enter a valid six-digit PIN code.")


def donation_image_path(instance, filename):
    candidate = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    uploaded_file = getattr(instance.image, "file", None)
    content_type = getattr(uploaded_file, "content_type", "")
    extension = {"image/jpeg": "jpg", "image/png": "png"}.get(content_type)
    if extension is None:
        extension = candidate if candidate in {"jpg", "jpeg", "png"} else "img"
    return f"donations/{instance.donor_id}/{uuid.uuid4().hex}.{extension}"


def delivery_proof_path(instance, filename):
    uploaded_file = getattr(instance.delivery_proof, "file", None)
    content_type = getattr(uploaded_file, "content_type", "")
    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(content_type)
    if extension is None:
        candidate = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        extension = {"jpeg": "jpg"}.get(candidate, candidate)
    if extension not in {"jpg", "png", "webp"}:
        extension = "img"
    return f"delivery-proofs/{instance.match.ngo_request.ngo_id}/{uuid.uuid4().hex}.{extension}"


class CatalogCategory(models.Model):
    name = models.CharField(max_length=80, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class CatalogItem(models.Model):
    category = models.ForeignKey(CatalogCategory, on_delete=models.PROTECT, related_name="items")
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=24, default="item")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category__name", "name"]
        constraints = [models.UniqueConstraint(fields=["category", "name"], name="unique_catalog_item_in_category")]

    def __str__(self):
        return self.name


class Donation(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        CANCELLED = "CANCELLED", "Cancelled"

    donor = models.ForeignKey(DonorProfile, on_delete=models.PROTECT, related_name="donations")
    donor_address = models.ForeignKey(
        DonorAddress,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="donations",
    )
    catalog_item = models.ForeignKey(CatalogItem, on_delete=models.PROTECT, related_name="donations")
    custom_item_name = models.CharField(max_length=120, blank=True)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit = models.CharField(max_length=16, choices=QUANTITY_UNITS, default="items")
    custom_unit = models.CharField(max_length=24, blank=True)
    location = models.CharField(max_length=1000, blank=True)
    location_details = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.AVAILABLE)
    image = models.ImageField(upload_to=donation_image_path, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["donor", "status", "-created_at"])]
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gt=0), name="donation_quantity_positive")]

    @property
    def matched_quantity(self):
        return sum(match.quantity for match in self.matches.filter(status__in=DonationMatch.ALLOCATED_STATUSES))

    @property
    def available_quantity(self):
        return max(0, self.quantity - self.matched_quantity)

    @property
    def unit_label(self):
        return self.custom_unit.strip() if self.unit == "other" else self.unit

    @property
    def item_name(self):
        return self.custom_item_name.strip() or self.catalog_item.name


class NgoRequest(models.Model):
    class Urgency(models.TextChoices):
        LOW = "LOW", "Low"
        NORMAL = "NORMAL", "Normal"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        PARTIALLY_FULFILLED = "PARTIALLY_FULFILLED", "Partially fulfilled"
        FULFILLED = "FULFILLED", "Fulfilled"
        CANCELLED = "CANCELLED", "Cancelled"

    ngo = models.ForeignKey(NgoProfile, on_delete=models.PROTECT, related_name="requests")
    catalog_item = models.ForeignKey(CatalogItem, on_delete=models.PROTECT, related_name="ngo_requests")
    custom_item_name = models.CharField(max_length=120, blank=True)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit = models.CharField(max_length=16, choices=QUANTITY_UNITS, default="items")
    custom_unit = models.CharField(max_length=24, blank=True)
    urgency = models.CharField(max_length=8, choices=Urgency.choices, default=Urgency.NORMAL)
    needed_by = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=1000)
    location_details = models.JSONField(default=dict, blank=True)
    delivery_address = models.ForeignKey(
        "NgoAddress",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="requests",
    )
    notes = models.CharField(max_length=1000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["ngo", "status", "-created_at"])]
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gt=0), name="ngo_request_quantity_positive")]

    @property
    def allocated_quantity(self):
        return sum(match.quantity for match in self.matches.filter(status__in=DonationMatch.ALLOCATED_STATUSES))

    @property
    def received_quantity(self):
        return sum(match.quantity for match in self.matches.filter(status=DonationMatch.Status.COMPLETED))

    @property
    def remaining_quantity(self):
        return max(0, self.quantity - self.received_quantity)

    @property
    def available_to_match(self):
        return max(0, self.quantity - self.allocated_quantity)

    @property
    def unit_label(self):
        return self.custom_unit.strip() if self.unit == "other" else self.unit


class NgoAddress(models.Model):
    class LocationType(models.TextChoices):
        HEAD_OFFICE = "HEAD_OFFICE", "Head Office"
        BRANCH_OFFICE = "BRANCH_OFFICE", "Branch Office"
        WAREHOUSE = "WAREHOUSE", "Warehouse"
        COLLECTION_CENTRE = "COLLECTION_CENTRE", "Collection Centre"
        DISTRIBUTION_CENTRE = "DISTRIBUTION_CENTRE", "Distribution Centre"
        OTHER = "OTHER", "Other"

    ngo = models.ForeignKey(NgoProfile, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=80, default="Delivery location")
    location_type = models.CharField(
        max_length=24,
        choices=LocationType.choices,
        default=LocationType.OTHER,
    )
    contact_name = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    house_number = models.CharField(max_length=80, blank=True)
    building = models.CharField(max_length=120, blank=True)
    street_address = models.CharField(max_length=180)
    area = models.CharField(max_length=120, blank=True)
    landmark = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80)
    district = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80)
    pin_code = models.CharField(max_length=6, validators=[PIN_CODE_VALIDATOR])
    country = models.CharField(max_length=80, default="India")
    instructions = models.CharField(max_length=500, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "label", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["ngo"],
                condition=models.Q(is_primary=True),
                name="unique_primary_ngo_address",
            ),
        ]

    @property
    def full_address(self):
        return ", ".join(
            part for part in (
                self.house_number, self.building, self.street_address, self.area,
                self.landmark, self.city, self.district, self.state,
                self.pin_code, self.country,
            ) if part
        )

    def __str__(self):
        return f"{self.label} — {self.full_address}"

class DonationMatch(models.Model):
    ACTIVE_STATUSES = ("REQUESTED", "MATCHED", "PICKUP_SCHEDULED")
    ALLOCATED_STATUSES = ("REQUESTED", "MATCHED", "PICKUP_SCHEDULED", "COMPLETED")

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        MATCHED = "MATCHED", "Matched"
        PICKUP_SCHEDULED = "PICKUP_SCHEDULED", "Pickup scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    donation = models.ForeignKey(Donation, on_delete=models.PROTECT, related_name="matches")
    ngo_request = models.ForeignKey(NgoRequest, on_delete=models.PROTECT, related_name="matches")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    idempotency_key = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.MATCHED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="match_quantity_positive"),
            models.UniqueConstraint(
                fields=["donation", "idempotency_key"],
                name="unique_match_donation_idempotency_key",
            ),
        ]
        indexes = [models.Index(fields=["donation", "status"]), models.Index(fields=["ngo_request", "status"])]


class Pickup(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        CONFIRMED = "CONFIRMED", "Confirmed"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    match = models.OneToOneField(DonationMatch, on_delete=models.PROTECT, related_name="pickup")
    scheduled_for = models.DateTimeField()
    location = models.CharField(max_length=1000)
    street_address = models.CharField(max_length=180, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pin_code = models.CharField(max_length=6, blank=True)
    pickup_latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    pickup_longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    donor_location_snapshot = models.JSONField(default=dict, blank=True)
    ngo_location_snapshot = models.JSONField(default=dict, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="created_pickups")
    delivery_proof = models.ImageField(upload_to=delivery_proof_path, blank=True)
    proof_submitted_at = models.DateTimeField(null=True, blank=True)
    delivery_confirmed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_for"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(pickup_latitude__isnull=True)
                    | models.Q(pickup_latitude__gte=-90, pickup_latitude__lte=90)
                ),
                name="pickup_latitude_valid_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(pickup_longitude__isnull=True)
                    | models.Q(pickup_longitude__gte=-180, pickup_longitude__lte=180)
                ),
                name="pickup_longitude_valid_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(pickup_latitude__isnull=True, pickup_longitude__isnull=True)
                    | models.Q(pickup_latitude__isnull=False, pickup_longitude__isnull=False)
                ),
                name="pickup_coordinates_paired",
            ),
        ]


class PlatformActivity(models.Model):
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=40)
    message = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["-created_at"])]
