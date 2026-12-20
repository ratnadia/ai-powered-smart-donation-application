from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
import re
from rest_framework import serializers

from .models import (
    AdminNotification,
    ApprovalEvent,
    DonorProfile,
    NgoProfile,
    User,
    UserNotification,
)


class DonorRegistrationSerializer(serializers.Serializer):
    firstName = serializers.CharField(max_length=80)
    lastName = serializers.CharField(max_length=80)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    language = serializers.CharField(max_length=10, required=False, default="en")
    address = serializers.CharField(max_length=180, required=False, allow_blank=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    state = serializers.CharField(max_length=80, required=False, allow_blank=True)
    pinCode = serializers.CharField(max_length=6, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirmPassword = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_phone(self, value):
        if value and not re.fullmatch(r"(?:\+91\s?)?[6-9]\d{9}", value):
            raise serializers.ValidationError("Enter a valid Indian mobile number.")
        return value

    def validate_pinCode(self, value):
        if value and not re.fullmatch(r"[1-9]\d{5}", value):
            raise serializers.ValidationError("Enter a six-digit PIN code that does not start with zero.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["confirmPassword"]:
            raise serializers.ValidationError({"confirmPassword": "Passwords do not match."})
        try:
            password_validation.validate_password(attrs["password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        validated_data.pop("confirmPassword")
        password = validated_data.pop("password")
        donor_fields = {
            "phone": validated_data.pop("phone", ""),
            "language": validated_data.pop("language", "en"),
            "address": validated_data.pop("address", ""),
            "city": validated_data.pop("city", ""),
            "state": validated_data.pop("state", ""),
            "pin_code": validated_data.pop("pinCode", ""),
        }
        first_name = validated_data.pop("firstName")
        last_name = validated_data.pop("lastName")
        user = User.objects.create_user(
            email=validated_data["email"],
            password=password,
            name=f"{first_name} {last_name}".strip(),
            first_name=first_name,
            last_name=last_name,
            role=User.Role.DONOR,
            approval_status=User.ApprovalStatus.PENDING,
        )
        DonorProfile.objects.create(user=user, **donor_fields)
        AdminNotification.objects.create(
            notification_type=AdminNotification.Type.DONOR_REGISTERED,
            message=f"New donor registration: {user.name}",
            related_user=user,
        )
        return user


class NgoRegistrationSerializer(serializers.Serializer):
    ngoName = serializers.CharField(max_length=160)
    contactPersonName = serializers.CharField(max_length=160)
    registrationNumber = serializers.CharField(max_length=60, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    website = serializers.URLField(max_length=2048, required=False, allow_blank=True)
    language = serializers.CharField(max_length=10, required=False, default="en")
    description = serializers.CharField(max_length=600, required=False, allow_blank=True)
    address = serializers.CharField(max_length=180, required=False, allow_blank=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    state = serializers.CharField(max_length=80, required=False, allow_blank=True)
    pinCode = serializers.CharField(max_length=6, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirmPassword = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_phone(self, value):
        if value and not re.fullmatch(r"(?:\+91\s?)?[6-9]\d{9}", value):
            raise serializers.ValidationError("Enter a valid Indian mobile number.")
        return value

    def validate_pinCode(self, value):
        if value and not re.fullmatch(r"[1-9]\d{5}", value):
            raise serializers.ValidationError("Enter a six-digit PIN code that does not start with zero.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["confirmPassword"]:
            raise serializers.ValidationError({"confirmPassword": "Passwords do not match."})
        try:
            password_validation.validate_password(attrs["password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        validated_data.pop("confirmPassword")
        password = validated_data.pop("password")
        profile_fields = {
            "organization_name": validated_data.pop("ngoName"),
            "contact_person_name": validated_data.pop("contactPersonName"),
            "registration_number": validated_data.pop("registrationNumber", ""),
            "phone": validated_data.pop("phone", ""),
            "website": validated_data.pop("website", ""),
            "language": validated_data.pop("language", "en"),
            "description": validated_data.pop("description", ""),
            "address": validated_data.pop("address", ""),
            "city": validated_data.pop("city", ""),
            "state": validated_data.pop("state", ""),
            "pin_code": validated_data.pop("pinCode", ""),
        }
        user = User.objects.create_user(
            email=validated_data["email"],
            password=password,
            name=profile_fields["contact_person_name"],
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.PENDING,
        )
        NgoProfile.objects.create(user=user, **profile_fields)
        AdminNotification.objects.create(
            notification_type=AdminNotification.Type.NGO_REGISTERED,
            message=f"New NGO registration: {profile_fields['organization_name']}",
            related_user=user,
        )
        return user


class SessionUserSerializer(serializers.ModelSerializer):
    organization_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "name", "email", "role", "approval_status", "organization_name")

    def get_organization_name(self, user):
        return user.ngo_profile.organization_name if user.role == User.Role.NGO else None


class UserProfileSerializer(serializers.ModelSerializer):
    decision_reason = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()
    language = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()
    pin_code = serializers.SerializerMethodField()
    organization_name = serializers.SerializerMethodField()
    contact_person_name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    website = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id", "name", "email", "role", "approval_status", "rejection_reason",
            "decision_reason", "phone", "language",
            "address", "city", "state", "pin_code", "organization_name",
            "contact_person_name", "description", "website",
        )
        read_only_fields = (
            "id", "email", "role", "approval_status", "rejection_reason",
            "decision_reason", "phone", "language",
            "address", "city", "state", "pin_code", "organization_name",
            "contact_person_name", "description", "website",
        )

    def update(self, instance, validated_data):
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        return instance

    def _profile(self, user):
        if user.role == User.Role.DONOR:
            return user.donor_profile
        if user.role == User.Role.NGO:
            return user.ngo_profile
        return None

    def get_decision_reason(self, user):
        decision = user.approval_events.filter(
            action__in=(ApprovalEvent.Action.APPROVED, ApprovalEvent.Action.REJECTED),
        ).first()
        return decision.reason if decision else ""

    def get_phone(self, user):
        profile = self._profile(user)
        return getattr(profile, "phone", "")

    def get_language(self, user):
        profile = self._profile(user)
        return getattr(profile, "language", "")

    def get_address(self, user):
        profile = self._profile(user)
        return getattr(profile, "address", "")

    def get_city(self, user):
        profile = self._profile(user)
        return getattr(profile, "city", "")

    def get_state(self, user):
        profile = self._profile(user)
        return getattr(profile, "state", "")

    def get_pin_code(self, user):
        profile = self._profile(user)
        return getattr(profile, "pin_code", "")

    def get_organization_name(self, user):
        return getattr(self._profile(user), "organization_name", "")

    def get_contact_person_name(self, user):
        return getattr(self._profile(user), "contact_person_name", "")

    def get_description(self, user):
        return getattr(self._profile(user), "description", "")

    def get_website(self, user):
        return getattr(self._profile(user), "website", "")


class DonorProfileUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=160, required=False)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    language = serializers.CharField(max_length=10, required=False)
    address = serializers.CharField(max_length=180, required=False, allow_blank=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    state = serializers.CharField(max_length=80, required=False, allow_blank=True)
    pin_code = serializers.RegexField(r"^[1-9]\d{5}$", required=False, allow_blank=True)

    def validate_phone(self, value):
        if value and not re.fullmatch(r"(?:\+91\s?)?[6-9]\d{9}", value):
            raise serializers.ValidationError("Enter a valid Indian mobile number.")
        return value


class NgoProfileUpdateSerializer(DonorProfileUpdateSerializer):
    organization_name = serializers.CharField(max_length=160, required=False)
    contact_person_name = serializers.CharField(max_length=160, required=False)
    description = serializers.CharField(max_length=600, required=False, allow_blank=True)
    website = serializers.URLField(max_length=2048, required=False, allow_blank=True)


class AdminUserSerializer(serializers.ModelSerializer):
    organization_name = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id", "name", "email", "role", "approval_status", "is_active",
            "date_joined", "approved_at", "reviewed_at", "rejection_reason", "organization_name", "phone", "city",
        )

    def get_organization_name(self, user):
        return user.ngo_profile.organization_name if user.role == User.Role.NGO else ""

    def get_phone(self, user):
        if user.role == User.Role.DONOR:
            return user.donor_profile.phone
        return user.ngo_profile.phone if user.role == User.Role.NGO else ""

    def get_city(self, user):
        if user.role == User.Role.DONOR:
            return user.donor_profile.city
        return user.ngo_profile.city if user.role == User.Role.NGO else ""


class AdminNotificationSerializer(serializers.ModelSerializer):
    related_user_name = serializers.CharField(source="related_user.name", read_only=True, default="")
    related_user_email = serializers.EmailField(source="related_user.email", read_only=True, default="")
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = AdminNotification
        fields = ("id", "notification_type", "message", "created_at", "read_at", "is_read", "related_user_name", "related_user_email")

    def get_is_read(self, notification):
        return notification.read_at is not None


class UserNotificationSerializer(serializers.ModelSerializer):
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = UserNotification
        fields = ("id", "notification_type", "message", "created_at", "read_at", "is_read", "related_type", "related_id")

    def get_is_read(self, notification):
        return notification.read_at is not None


class ApprovalEventSerializer(serializers.ModelSerializer):
    target_name = serializers.CharField(source="target_user.name", read_only=True)
    administrator_name = serializers.CharField(source="administrator.name", read_only=True)

    class Meta:
        model = ApprovalEvent
        fields = ("id", "target_name", "administrator_name", "action", "reason", "created_at")
