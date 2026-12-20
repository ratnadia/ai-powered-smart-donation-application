from datetime import date
from io import BytesIO
import re

from PIL import Image
from django.conf import settings
from rest_framework import serializers

from accounts.models import DonorAddress, DonorProfile, NgoProfile, UserNotification
from .models import (
    CatalogItem,
    Donation,
    DonationMatch,
    NgoAddress,
    NgoRequest,
    Pickup,
)

LOCATION_DETAIL_LIMITS = {
    "house_number": 80,
    "building": 120,
    "street_address": 180,
    "area": 120,
    "landmark": 120,
    "city": 80,
    "district": 80,
    "state": 80,
    "pin_code": 6,
    "country": 80,
    "latitude": 32,
    "longitude": 32,
    "full_address": 1000,
}
REQUIRED_LOCATION_DETAILS = {"street_address", "city", "state", "pin_code"}


def validate_detailed_location(value):
    if not isinstance(value, dict):
        raise serializers.ValidationError("Enter the detailed address as an object.")
    unknown_fields = set(value) - set(LOCATION_DETAIL_LIMITS)
    if unknown_fields:
        raise serializers.ValidationError(
            {field: "Unknown address component." for field in sorted(unknown_fields)}
        )
    details = {}
    errors = {}
    for field in LOCATION_DETAIL_LIMITS:
        if field not in value:
            if field in REQUIRED_LOCATION_DETAILS:
                errors[field] = "This address component is required."
            continue

        raw = value.get(field)
        if field in ("latitude", "longitude"):
            if raw is None or raw == "":
                details[field] = None
                continue
            try:
                coord = float(raw)
            except (ValueError, TypeError):
                errors[field] = f"Enter a valid numeric coordinate for {field}."
                continue
            if field == "latitude" and not (-90 <= coord <= 90):
                errors[field] = "Latitude must be between -90 and 90."
                continue
            if field == "longitude" and not (-180 <= coord <= 180):
                errors[field] = "Longitude must be between -180 and 180."
                continue
            details[field] = coord
            continue

        max_length = LOCATION_DETAIL_LIMITS[field]
        if raw is None:
            component = ""
        elif isinstance(raw, (int, float)):
            component = str(raw).strip()
        elif isinstance(raw, str):
            component = raw.strip()
        else:
            errors[field] = "Enter text for this address component."
            continue

        if field == "pin_code":
            component = component.replace(" ", "")

        if field in REQUIRED_LOCATION_DETAILS and not component:
            errors[field] = "This address component is required."
        elif len(component) > max_length:
            errors[field] = f"Ensure this field has no more than {max_length} characters."
        details[field] = component

    if details.get("pin_code") and not re.fullmatch(r"[1-9]\d{5}", str(details["pin_code"])):
        errors["pin_code"] = "Enter a valid six-digit PIN code."
    if errors:
        raise serializers.ValidationError(errors)
    return details


def format_detailed_location(details):
    fields_order = (
        "house_number", "building", "street_address", "area", "landmark",
        "city", "district", "state", "pin_code", "country",
    )
    parts = [str(details[field]).strip() for field in fields_order if details.get(field)]
    return ", ".join(part for part in parts if part)


class CatalogItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = CatalogItem
        fields = ("id", "name", "category", "category_name", "unit")


def validate_donation_image_upload(value):
    if value.size > 5 * 1024 * 1024:
        raise serializers.ValidationError("Image must be 5 MB or smaller.")
    if value.content_type not in {"image/jpeg", "image/png"}:
        raise serializers.ValidationError("Upload a JPG, JPEG, or PNG image.")
    try:
        with Image.open(BytesIO(value.read())) as image:
            expected_format = {"image/jpeg": "JPEG", "image/png": "PNG"}[value.content_type]
            if image.format != expected_format:
                raise serializers.ValidationError("The uploaded file is not a supported image.")
            if image.width * image.height > 20_000_000:
                raise serializers.ValidationError("Image dimensions must not exceed 20 megapixels.")
            image.verify()
    except (OSError, ValueError):
        raise serializers.ValidationError("The uploaded file is not a valid image.")
    finally:
        value.seek(0)
    return value


class DonationImageAnalysisSerializer(serializers.Serializer):
    image = serializers.ImageField()
    purpose = serializers.ChoiceField(
        choices=("donation", "requirement"),
        required=False,
        default="donation",
    )

    def validate_image(self, value):
        return validate_donation_image_upload(value)


class VoiceInputSerializer(serializers.Serializer):
    MAX_AUDIO_SIZE = 8 * 1024 * 1024
    SUPPORTED_AUDIO_TYPES = {
        "audio/webm": "audio/webm",
        "audio/ogg": "audio/ogg",
        "audio/mp4": "audio/mp4",
        "audio/wav": "audio/wav",
        "audio/x-wav": "audio/wav",
        "audio/mpeg": "audio/mpeg",
        "audio/mp3": "audio/mpeg",
        "audio/aac": "audio/aac",
    }

    audio = serializers.FileField()
    duration_ms = serializers.IntegerField(min_value=1, max_value=45000)

    def validate_audio(self, value):
        if value.size == 0:
            raise serializers.ValidationError("The audio recording is empty. Please record again.")
        if value.size > self.MAX_AUDIO_SIZE:
            raise serializers.ValidationError("Audio recordings must be 8 MB or smaller.")

        submitted_type = (value.content_type or "").split(";", 1)[0].strip().lower()
        mime_type = self.SUPPORTED_AUDIO_TYPES.get(submitted_type)
        if not mime_type:
            raise serializers.ValidationError(
                "This audio format is not supported. Record using WebM, Ogg, MP4, WAV, MP3, or AAC audio."
            )

        header = value.read(16)
        value.seek(0)
        valid_header = (
            (mime_type == "audio/webm" and header.startswith(b"\x1aE\xdf\xa3"))
            or (mime_type == "audio/ogg" and header.startswith(b"OggS"))
            or (mime_type == "audio/wav" and header.startswith(b"RIFF") and header[8:12] == b"WAVE")
            or (mime_type == "audio/mp4" and len(header) >= 8 and header[4:8] == b"ftyp")
            or (
                mime_type == "audio/mpeg"
                and (header.startswith(b"ID3") or (len(header) > 1 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0))
            )
            or (mime_type == "audio/aac" and len(header) > 1 and header[0] == 0xFF and header[1] & 0xF6 == 0xF0)
        )
        if not valid_header:
            raise serializers.ValidationError("The recording does not match its declared audio format.")

        value.gemini_mime_type = mime_type
        return value


class VoiceFormExtractionSerializer(serializers.Serializer):
    transcript = serializers.CharField(
        allow_blank=False,
        max_length=5000,
        trim_whitespace=True,
    )


class DonationSerializer(serializers.ModelSerializer):
    catalog_item_name = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="catalog_item.category.name", read_only=True)
    unit_label = serializers.CharField(read_only=True)
    matched_quantity = serializers.IntegerField(read_only=True)
    available_quantity = serializers.IntegerField(read_only=True)
    allocation_status = serializers.SerializerMethodField()
    image = serializers.ImageField(required=False, allow_null=True)
    donor_address = serializers.PrimaryKeyRelatedField(
        queryset=DonorAddress.objects.all(), required=False, allow_null=True
    )
    donor_address_details = serializers.SerializerMethodField()
    location_details = serializers.JSONField(required=False, allow_null=True)

    class Meta:
        model = Donation
        fields = (
            "id", "catalog_item", "catalog_item_name", "custom_item_name",
            "category_name", "unit", "custom_unit", "unit_label", "quantity",
            "location", "location_details", "donor_address", "donor_address_details",
            "matched_quantity", "available_quantity",
            "allocation_status", "status", "image", "notes", "created_at",
        )
        read_only_fields = ("id", "status", "created_at")
        extra_kwargs = {
            "unit": {"required": True},
            "location": {"required": False},
        }

    def get_allocation_status(self, donation):
        if donation.status == Donation.Status.CANCELLED:
            return "CANCELLED"
        matches = list(donation.matches.all())
        if not matches:
            return "AVAILABLE"
        if sum(
            match.quantity
            for match in matches
            if match.status == DonationMatch.Status.COMPLETED
        ) >= donation.quantity:
            return "COMPLETED"
        if any(
            getattr(match, "pickup", None)
            and match.pickup.status == Pickup.Status.COMPLETED
            for match in matches
        ):
            return "PICKED_UP"
        if any(
            getattr(match, "pickup", None)
            and match.pickup.status == Pickup.Status.CONFIRMED
            for match in matches
        ):
            return "PICKED_UP"
        if any(
            getattr(match, "pickup", None)
            and match.pickup.status == Pickup.Status.SCHEDULED
            for match in matches
        ):
            return "AWAITING_PICKUP"
        if any(match.status == DonationMatch.Status.REQUESTED for match in matches):
            return "AWAITING_RESPONSE"
        if donation.available_quantity == 0:
            return "FULLY_MATCHED"
        if donation.matched_quantity:
            return "PARTIALLY_MATCHED"
        return "AVAILABLE"

    def get_catalog_item_name(self, donation):
        return donation.item_name

    def get_donor_address_details(self, donation):
        if not donation.donor_address:
            return None
        return DonorAddressSerializer(donation.donor_address).data

    def validate_donor_address(self, value):
        request = self.context.get("request")
        if value and (request is None or value.donor.user_id != request.user.id):
            raise serializers.ValidationError("Choose one of your saved addresses.")
        return value

    def validate_location_details(self, value):
        return None if value is None else validate_detailed_location(value)

    def validate(self, attrs):
        item = attrs.get("catalog_item", self.instance.catalog_item if self.instance else None)
        custom_name = attrs.get(
            "custom_item_name",
            self.instance.custom_item_name if self.instance else "",
        ).strip()
        if item and item.name.casefold() == "other":
            if not custom_name:
                raise serializers.ValidationError({"custom_item_name": "Enter the donated item name."})
            prohibited = ["prescription", "medicine", "medication", "drug", "expired"]
            if item.category.name.casefold() == "medical & healthcare supplies":
                prohibited.extend(["tablet", "capsule", "syrup", "injection", "pharmaceutical", "pill"])
            if any(word in custom_name.casefold() for word in prohibited):
                raise serializers.ValidationError(
                    {"custom_item_name": "Prescription medicines and expired medical products cannot be donated."}
                )
            attrs["custom_item_name"] = custom_name
        elif custom_name:
            raise serializers.ValidationError(
                {"custom_item_name": "Custom names are only allowed with the Other catalogue item."}
            )
        unit = attrs.get("unit", self.instance.unit if self.instance else "items")
        custom_unit = attrs.get("custom_unit", self.instance.custom_unit if self.instance else "")
        if unit == "other" and not custom_unit.strip():
            raise serializers.ValidationError({"custom_unit": "Enter the custom quantity unit."})
        if unit != "other":
            attrs["custom_unit"] = ""
        address = attrs.get(
            "donor_address",
            self.instance.donor_address if self.instance else None,
        )
        if address:
            if "donor_address" in attrs or self.instance is None:
                attrs["location"] = address.full_address
                attrs["location_details"] = {}
        elif attrs.get("location_details") is not None:
            if "location_details" in attrs:
                formatted = format_detailed_location(attrs["location_details"])
                attrs["location"] = formatted or attrs.get("location", "")
        elif "location" in attrs and not attrs["location"].strip():
            raise serializers.ValidationError({"location": "Enter where the donation is currently located."})
        elif self.instance is None and not attrs.get("location", "").strip():
            raise serializers.ValidationError({"location": "Select a saved address or enter the donation location."})
        return attrs

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value

    def validate_image(self, value):
        if value is None:
            return value
        return validate_donation_image_upload(value)

    def validate_catalog_item(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Select an active catalog item.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.donor_address_id:
            data["location"] = instance.donor_address.full_address
        return data


class NgoRequestSerializer(serializers.ModelSerializer):
    catalog_item_name = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="catalog_item.category.name", read_only=True)
    unit_label = serializers.CharField(read_only=True)
    organization_name = serializers.CharField(source="ngo.organization_name", read_only=True)
    allocated_quantity = serializers.IntegerField(read_only=True)
    received_quantity = serializers.IntegerField(read_only=True)
    remaining_quantity = serializers.IntegerField(read_only=True)
    available_to_match = serializers.IntegerField(read_only=True)
    delivery_address_details = serializers.SerializerMethodField()
    location_details = serializers.JSONField(required=False, allow_null=True)
    delivery_address = serializers.PrimaryKeyRelatedField(
        queryset=NgoAddress.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = NgoRequest
        fields = (
            "id", "catalog_item", "catalog_item_name", "custom_item_name",
            "category_name", "unit", "custom_unit",
            "unit_label",
            "quantity", "allocated_quantity", "received_quantity", "remaining_quantity",
            "available_to_match", "urgency",
            "needed_by", "location", "location_details", "delivery_address", "delivery_address_details", "notes",
            "status", "created_at", "organization_name",
        )
        read_only_fields = (
            "id", "allocated_quantity", "received_quantity", "remaining_quantity",
            "available_to_match", "status", "created_at",
        )
        extra_kwargs = {
            "unit": {"required": True},
            "location": {"required": False},
        }

    def validate_delivery_address(self, value):
        request = self.context.get("request")
        if value and (request is None or value.ngo.user_id != request.user.id):
            raise serializers.ValidationError("Choose one of your organization's addresses.")
        return value

    def validate_location_details(self, value):
        return None if value is None else validate_detailed_location(value)

    def validate(self, attrs):
        item = attrs.get("catalog_item", self.instance.catalog_item if self.instance else None)
        custom_name = attrs.get(
            "custom_item_name",
            self.instance.custom_item_name if self.instance else "",
        ).strip()
        if item and item.name.casefold() == "other":
            if not custom_name:
                raise serializers.ValidationError({"custom_item_name": "Enter the required item name."})
            prohibited = ["prescription", "medicine", "medication", "drug", "expired"]
            if item.category.name.casefold() == "medical & healthcare supplies":
                prohibited.extend(["tablet", "capsule", "syrup", "injection", "pharmaceutical", "pill"])
            if any(word in custom_name.casefold() for word in prohibited):
                raise serializers.ValidationError(
                    {"custom_item_name": "Prescription medicines and expired medical products cannot be requested."}
                )
            attrs["custom_item_name"] = custom_name
        elif custom_name:
            raise serializers.ValidationError(
                {"custom_item_name": "Custom names are only allowed with the Other catalogue item."}
            )
        unit = attrs.get("unit", self.instance.unit if self.instance else "items")
        custom_unit = attrs.get("custom_unit", self.instance.custom_unit if self.instance else "")
        if unit == "other" and not custom_unit.strip():
            raise serializers.ValidationError({"custom_unit": "Enter the custom quantity unit."})
        if unit != "other":
            attrs["custom_unit"] = ""
        address = attrs.get(
            "delivery_address",
            self.instance.delivery_address if self.instance else None,
        )
        if address:
            if "delivery_address" in attrs or self.instance is None:
                attrs["location"] = address.full_address
                attrs["location_details"] = {}
        elif attrs.get("location_details") is not None:
            if "location_details" in attrs:
                formatted = format_detailed_location(attrs["location_details"])
                attrs["location"] = formatted or attrs.get("location", "")
        elif self.instance is None and not attrs.get("location", "").strip():
            raise serializers.ValidationError(
                {"delivery_address": "Select an address or enter a delivery location."}
            )
        elif "location" in attrs and not attrs["location"].strip():
            raise serializers.ValidationError({"location": "Enter a delivery location."})
        return attrs

    def get_catalog_item_name(self, request):
        return request.custom_item_name.strip() or request.catalog_item.name

    def get_delivery_address_details(self, request):
        address = request.delivery_address
        if address:
            return NgoAddressSerializer(address).data
        return {
            **(request.location_details or {}),
            "full_address": request.location,
        }

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError("Required quantity must be greater than zero.")
        return value

    def validate_needed_by(self, value):
        if value and value < date.today():
            raise serializers.ValidationError("Needed-by date cannot be in the past.")
        return value

    def validate_catalog_item(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Select an active catalog item.")
        return value


class NgoDiscoveryRequestSerializer(serializers.ModelSerializer):
    catalog_item = serializers.IntegerField(source="catalog_item_id", read_only=True)
    custom_item_name = serializers.CharField(read_only=True)
    item = serializers.SerializerMethodField()
    category = serializers.CharField(source="catalog_item.category.name", read_only=True)
    unit = serializers.CharField(read_only=True)
    unit_label = serializers.CharField(read_only=True)
    location = serializers.SerializerMethodField()
    organization_name = serializers.CharField(source="ngo.organization_name", read_only=True)
    city = serializers.CharField(source="ngo.city", read_only=True)
    description = serializers.CharField(source="ngo.description", read_only=True)
    allocated_quantity = serializers.IntegerField(read_only=True)
    received_quantity = serializers.IntegerField(read_only=True)
    remaining_quantity = serializers.IntegerField(read_only=True)
    available_to_match = serializers.IntegerField(read_only=True)
    delivery_address_details = serializers.SerializerMethodField()

    class Meta:
        model = NgoRequest
        fields = (
            "id", "catalog_item", "custom_item_name", "item", "category", "unit",
            "unit_label", "quantity",
            "allocated_quantity", "received_quantity", "remaining_quantity",
            "available_to_match", "urgency",
            "needed_by", "location", "delivery_address_details", "organization_name", "city",
            "description",
        )

    def get_delivery_address_details(self, request):
        if request.delivery_address:
            return NgoAddressSerializer(request.delivery_address).data
        return {
            **(request.location_details or {}),
            "full_address": request.location,
        }

    def get_item(self, request):
        return request.custom_item_name.strip() or request.catalog_item.name

    def get_location(self, request):
        return request.delivery_address.full_address if request.delivery_address else request.location


class NgoAddressSerializer(serializers.ModelSerializer):
    full_address = serializers.CharField(read_only=True)

    class Meta:
        model = NgoAddress
        fields = (
            "id", "label", "location_type", "contact_name", "phone",
            "house_number", "building", "street_address", "area", "landmark",
            "city", "district", "state", "pin_code", "country",
            "instructions", "latitude", "longitude", "is_primary", "full_address",
        )
        read_only_fields = ("id", "full_address")

    def validate_pin_code(self, value):
        if len(value) != 6 or not value.isdigit() or value.startswith("0"):
            raise serializers.ValidationError("Enter a valid six-digit PIN code.")
        return value

    def validate_phone(self, value):
        if value and not re.fullmatch(r"(?:\+91\s?)?[6-9]\d{9}", value):
            raise serializers.ValidationError("Enter a valid Indian mobile number.")
        return value


class DonorAddressSerializer(serializers.ModelSerializer):
    full_address = serializers.CharField(read_only=True)

    class Meta:
        model = DonorAddress
        fields = (
            "id", "label", "contact_name", "phone", "house_number", "building",
            "street_address", "area", "landmark", "city", "district", "state",
            "pin_code", "country", "instructions",
            "latitude", "longitude", "is_default", "full_address",
        )
        read_only_fields = ("id", "full_address")

    def validate_phone(self, value):
        if not re.fullmatch(r"(?:\+91\s?)?[6-9]\d{9}", value):
            raise serializers.ValidationError("Enter a valid Indian mobile number.")
        return value

    def validate_pin_code(self, value):
        if len(value) != 6 or not value.isdigit() or value.startswith("0"):
            raise serializers.ValidationError("Enter a valid six-digit PIN code.")
        return value


class MatchSerializer(serializers.ModelSerializer):
    item = serializers.SerializerMethodField()
    unit = serializers.CharField(source="donation.unit_label", read_only=True)
    donor_name = serializers.CharField(source="donation.donor.user.name", read_only=True)
    organization_name = serializers.CharField(source="ngo_request.ngo.organization_name", read_only=True)
    ngo_contact_phone = serializers.CharField(source="ngo_request.ngo.phone", read_only=True)
    donation_location = serializers.SerializerMethodField()
    donation_location_details = serializers.SerializerMethodField()
    request_location_details = serializers.SerializerMethodField()
    request_id = serializers.IntegerField(source="ngo_request_id", read_only=True)
    request_location = serializers.SerializerMethodField()
    pickup = serializers.SerializerMethodField()

    class Meta:
        model = DonationMatch
        fields = (
            "id", "item", "unit", "donor_name", "organization_name", "ngo_contact_phone",
            "donation_location", "donation_location_details", "quantity", "status",
            "created_at", "request_id", "request_location", "request_location_details",
            "pickup",
        )

    def get_pickup(self, match):
        if not hasattr(match, "pickup"):
            return None
        pickup = match.pickup
        return {
            "id": pickup.id,
            "scheduled_for": pickup.scheduled_for,
            "location": pickup.location,
            "street_address": pickup.street_address,
            "city": pickup.city,
            "state": pickup.state,
            "pin_code": pickup.pin_code,
            "pickup_latitude": pickup.pickup_latitude,
            "pickup_longitude": pickup.pickup_longitude,
            "donor_location_snapshot": pickup.donor_location_snapshot,
            "ngo_location_snapshot": pickup.ngo_location_snapshot,
            "notes": pickup.notes,
            "status": pickup.status,
            "has_delivery_proof": bool(pickup.delivery_proof),
            "proof_submitted_at": pickup.proof_submitted_at,
            "delivery_confirmed_at": pickup.delivery_confirmed_at,
        }

    def get_item(self, match):
        return match.donation.item_name

    def get_donation_location(self, match):
        address = match.donation.donor_address
        return address.full_address if address else match.donation.location

    def get_request_location(self, match):
        address = match.ngo_request.delivery_address
        return address.full_address if address else match.ngo_request.location

    def get_donation_location_details(self, match):
        address = match.donation.donor_address
        if address:
            return DonorAddressSerializer(address).data
        return {
            **(match.donation.location_details or {}),
            "full_address": match.donation.location,
        }

    def get_request_location_details(self, match):
        address = match.ngo_request.delivery_address
        if address:
            return NgoAddressSerializer(address).data
        return {
            **(match.ngo_request.location_details or {}),
            "full_address": match.ngo_request.location,
        }


class PickupSerializer(serializers.ModelSerializer):
    match_details = MatchSerializer(source="match", read_only=True)
    ngo_contact_phone = serializers.CharField(
        source="match.ngo_request.ngo.phone",
        read_only=True,
    )
    has_delivery_proof = serializers.SerializerMethodField()

    class Meta:
        model = Pickup
        fields = (
            "id", "match", "match_details", "scheduled_for", "location", "street_address",
            "city", "state", "pin_code", "pickup_latitude", "pickup_longitude",
            "notes", "status", "ngo_contact_phone",
            "donor_location_snapshot", "ngo_location_snapshot",
            "has_delivery_proof", "proof_submitted_at", "delivery_confirmed_at", "updated_at",
        )
        read_only_fields = (
            "id", "match", "status", "proof_submitted_at", "delivery_confirmed_at",
            "donor_location_snapshot", "ngo_location_snapshot", "updated_at",
        )
        extra_kwargs = {
            "location": {"required": False},
            "street_address": {"required": True},
            "city": {"required": True},
            "state": {"required": True},
            "pin_code": {"required": True},
        }

    def validate(self, attrs):
        address_fields = ("street_address", "city", "state", "pin_code")
        address = {
            field: attrs.get(field, getattr(self.instance, field, "") if self.instance else "")
            for field in address_fields
        }
        if any(not value.strip() for value in address.values()):
            raise serializers.ValidationError(
                {field: "Complete the pickup address." for field, value in address.items() if not value.strip()}
            )
        pin_code = address["pin_code"]
        if len(pin_code) != 6 or not pin_code.isdigit() or pin_code.startswith("0"):
            raise serializers.ValidationError({"pin_code": "Enter a valid six-digit PIN code."})
        latitude = attrs.get(
            "pickup_latitude",
            self.instance.pickup_latitude if self.instance else None,
        )
        longitude = attrs.get(
            "pickup_longitude",
            self.instance.pickup_longitude if self.instance else None,
        )
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError(
                "Provide both pickup coordinates or leave both blank."
            )
        scheduled_for = attrs.get("scheduled_for", self.instance.scheduled_for if self.instance else None)
        if scheduled_for:
            from django.utils import timezone

            if scheduled_for <= timezone.now():
                raise serializers.ValidationError({"scheduled_for": "Pickup time must be in the future."})
        selected_location = attrs.get("location", "").strip()
        if latitude is not None and longitude is not None and selected_location:
            if len(selected_location) > 1000:
                raise serializers.ValidationError({"location": "Ensure this field has no more than 1000 characters."})
            attrs["location"] = selected_location
        else:
            attrs["location"] = ", ".join(address[field].strip() for field in address_fields)
        return attrs

    def get_has_delivery_proof(self, pickup):
        return bool(pickup.delivery_proof)


class DeliveryProofSubmissionSerializer(serializers.Serializer):
    image = serializers.FileField()

    def validate_image(self, value):
        maximum_size = settings.DELIVERY_PROOF_MAX_SIZE_MB * 1024 * 1024
        if value.size > maximum_size:
            raise serializers.ValidationError(
                f"Delivery proof must be {settings.DELIVERY_PROOF_MAX_SIZE_MB} MB or smaller."
            )
        expected_formats = {
            "image/jpeg": "JPEG",
            "image/png": "PNG",
            "image/webp": "WEBP",
        }
        expected_format = expected_formats.get(value.content_type)
        if expected_format is None:
            raise serializers.ValidationError("Upload a JPEG, PNG, or WebP image.")
        try:
            with Image.open(value) as image:
                if image.format != expected_format:
                    raise serializers.ValidationError("The uploaded file content does not match its image type.")
                if image.width * image.height > 20_000_000:
                    raise serializers.ValidationError("Image dimensions must not exceed 20 megapixels.")
                image.verify()
        except (OSError, ValueError):
            raise serializers.ValidationError("The uploaded file is not a valid image.")
        finally:
            value.seek(0)
        return value


class NgoProfileSummarySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="organization_name", read_only=True)

    class Meta:
        model = NgoProfile
        fields = ("id", "name", "description", "address", "city", "state", "pin_code", "website")


class UserNotificationSerializerForApi(serializers.ModelSerializer):
    class Meta:
        model = UserNotification
        fields = ("id", "notification_type", "message", "created_at", "read_at", "related_type", "related_id")
