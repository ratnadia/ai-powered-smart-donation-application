import uuid
import mimetypes
import logging

from django.conf import settings
from django.http import FileResponse
from django.db import transaction
from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import AdminNotification, DonorAddress, DonorProfile, NgoProfile, User, UserNotification
from accounts.permissions import IsAdministrator, IsApprovedActive, IsDonor, IsNgo
from accounts.serializers import UserNotificationSerializer
from .models import CatalogItem, Donation, DonationMatch, NgoAddress, NgoRequest, Pickup, PlatformActivity
from .gemini_service import GeminiService, GeminiServiceError
from .serializers import (
    CatalogItemSerializer,
    DonationSerializer,
    DonationImageAnalysisSerializer,
    DonorAddressSerializer,
    MatchSerializer,
    NgoDiscoveryRequestSerializer,
    NgoAddressSerializer,
    NgoProfileSummarySerializer,
    NgoRequestSerializer,
    PickupSerializer,
    DeliveryProofSubmissionSerializer,
    VoiceFormExtractionSerializer,
    VoiceInputSerializer,
)

logger = logging.getLogger(__name__)


class DonationImageAnalysisView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [IsDonor | IsNgo]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "image_analysis"

    def post(self, request):
        serializer = DonationImageAnalysisSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        catalog = list(
            CatalogItem.objects.filter(is_active=True)
            .select_related("category")
            .values(
                "id",
                "name",
                "category_id",
                "category__name",
                "unit",
            )
        )
        catalog = [
            {
                **entry,
                "category_name": entry["category__name"],
            }
            for entry in catalog
        ]
        image = serializer.validated_data["image"]
        try:
            result = GeminiService().analyze_image(
                image_bytes=image.read(),
                mime_type=image.content_type,
                catalog=catalog,
                purpose=serializer.validated_data["purpose"],
            )
        except GeminiServiceError as error:
            return Response({"detail": str(error)}, status=error.status_code)
        except Exception as error:
            logger.error("Gemini image analysis failed (%s)", type(error).__name__)
            return Response(
                {"detail": "Image analysis could not be started. Please try again or enter the details manually."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(result)


class VoiceTranscriptionView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [IsDonor | IsNgo]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_input"

    def post(self, request):
        serializer = VoiceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        audio = serializer.validated_data["audio"]
        try:
            transcript = GeminiService().transcribe_audio(
                audio_bytes=audio.read(),
                mime_type=audio.gemini_mime_type,
            )
        except GeminiServiceError as error:
            return Response({"detail": str(error)}, status=error.status_code)
        except Exception as error:
            logger.error("Gemini speech transcription failed (%s)", type(error).__name__)
            return Response(
                {"detail": "Speech transcription failed. Your recording is unchanged; please retry or enter the text manually."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not transcript:
            return Response(
                {"detail": "No speech was detected. Try recording again or enter the text manually."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return Response({"transcript": transcript})


class VoiceFormExtractionView(APIView):
    permission_classes = [IsDonor | IsNgo]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "voice_input"

    def post(self, request):
        serializer = VoiceFormExtractionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        catalog = list(
            CatalogItem.objects.filter(is_active=True)
            .select_related("category")
            .values(
                "id",
                "name",
                "category_id",
                "category__name",
                "unit",
            )
        )
        catalog = [
            {**entry, "category_name": entry["category__name"]}
            for entry in catalog
        ]
        try:
            fields = GeminiService().extract_form_fields(
                transcript=serializer.validated_data["transcript"],
                catalog=catalog,
                role=request.user.role,
            )
        except GeminiServiceError as error:
            return Response({"detail": str(error)}, status=error.status_code)
        except Exception as error:
            logger.error("Gemini voice form extraction failed (%s)", type(error).__name__)
            return Response(
                {"detail": "Voice suggestions could not be generated. Your transcript is unchanged; retry or edit the form manually."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"fields": fields})


def refresh_request_status(ngo_request):
    if ngo_request.status == NgoRequest.Status.CANCELLED:
        return
    received = ngo_request.received_quantity
    if received >= ngo_request.quantity:
        new_status = NgoRequest.Status.FULFILLED
    elif received:
        new_status = NgoRequest.Status.PARTIALLY_FULFILLED
    else:
        new_status = NgoRequest.Status.OPEN
    if ngo_request.status != new_status:
        ngo_request.status = new_status
        ngo_request.save(update_fields=["status", "updated_at"])


def matching_units_compatible(donation, ngo_request):
    if donation.unit != ngo_request.unit:
        return False
    if donation.unit == "other":
        if donation.custom_unit.strip().casefold() != ngo_request.custom_unit.strip().casefold():
            return False
    if donation.catalog_item_id != ngo_request.catalog_item_id:
        return False
    if donation.catalog_item.name.casefold() == "other":
        return donation.custom_item_name.strip().casefold() == ngo_request.custom_item_name.strip().casefold()
    return True


def pickup_location_snapshot(address, location, contact_name="", phone=""):
    if address:
        return {
            "id": address.id,
            "label": address.label,
            "contact_name": address.contact_name,
            "phone": address.phone,
            "house_number": address.house_number,
            "building": address.building,
            "street_address": address.street_address,
            "area": address.area,
            "landmark": address.landmark,
            "city": address.city,
            "district": address.district,
            "state": address.state,
            "pin_code": address.pin_code,
            "country": address.country,
            "instructions": address.instructions,
            "latitude": str(address.latitude) if address.latitude is not None else None,
            "longitude": str(address.longitude) if address.longitude is not None else None,
            "full_address": address.full_address,
        }
    return {
        "label": "Agreed location",
        "contact_name": contact_name,
        "phone": phone,
        "full_address": location,
    }


def snapshot_pickup_locations(pickup, match):
    donation = match.donation
    donor = donation.donor
    ngo = match.ngo_request.ngo
    if donation.donor_address_id:
        address = donation.donor_address
        if pickup.pickup_latitude is None or pickup.pickup_longitude is None:
            pickup.location = address.full_address
            pickup.street_address = ", ".join(
                part for part in (address.building, address.street_address, address.area) if part
            )
            pickup.city = address.city
            pickup.state = address.state
            pickup.pin_code = address.pin_code
        pickup.donor_location_snapshot = pickup_location_snapshot(address, address.full_address)
        if pickup.pickup_latitude is not None and pickup.pickup_longitude is not None:
            pickup.donor_location_snapshot.update({
                "street_address": pickup.street_address,
                "city": pickup.city,
                "state": pickup.state,
                "pin_code": pickup.pin_code,
                "latitude": str(pickup.pickup_latitude),
                "longitude": str(pickup.pickup_longitude),
                "full_address": pickup.location,
            })
    else:
        pickup.donor_location_snapshot = {
            "label": "Agreed pickup location",
            "contact_name": donor.user.name,
            "phone": donor.phone,
            "street_address": pickup.street_address,
            "city": pickup.city,
            "state": pickup.state,
            "pin_code": pickup.pin_code,
            **(donation.location_details or {}),
            "label": "Agreed pickup location",
            "contact_name": donor.user.name,
            "phone": donor.phone,
            "full_address": pickup.location,
        }
        if pickup.pickup_latitude is not None and pickup.pickup_longitude is not None:
            pickup.donor_location_snapshot.update({
                "latitude": str(pickup.pickup_latitude),
                "longitude": str(pickup.pickup_longitude),
            })
    if match.ngo_request.delivery_address_id:
        address = match.ngo_request.delivery_address
        pickup.ngo_location_snapshot = pickup_location_snapshot(address, address.full_address)
    else:
        pickup.ngo_location_snapshot = {
            "label": "Receiving location",
            "contact_name": ngo.contact_person_name,
            "phone": ngo.phone,
            **(match.ngo_request.location_details or {}),
            "label": "Receiving location",
            "contact_name": ngo.contact_person_name,
            "phone": ngo.phone,
            "full_address": match.ngo_request.location,
        }
    pickup.save(update_fields=[
        "location", "street_address", "city", "state", "pin_code",
        "donor_location_snapshot", "ngo_location_snapshot", "updated_at",
    ])


def notify_pickup_participants(match, notification_type, message):
    for participant in (match.donation.donor.user, match.ngo_request.ngo.user):
        UserNotification.objects.create(
            user=participant,
            notification_type=notification_type,
            message=message,
            related_type="pickup",
            related_id=match.pickup.id,
        )


class CatalogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsApprovedActive]
    serializer_class = CatalogItemSerializer
    queryset = CatalogItem.objects.filter(is_active=True).select_related("category")

    def list(self, request, *args, **kwargs):
        items = self.get_queryset()
        return Response({
            "categories": list(items.values("category_id", "category__name").distinct().order_by("category__name")),
            "items": self.get_serializer(items, many=True).data,
        })


class DonationViewSet(viewsets.ModelViewSet):
    serializer_class = DonationSerializer
    permission_classes = [IsDonor]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Donation.objects.filter(donor__user=self.request.user).select_related(
            "catalog_item", "catalog_item__category", "donor__user", "donor_address",
        ).prefetch_related("matches__pickup")
        status_filter = self.request.query_params.get("status", "").upper()
        search = self.request.query_params.get("search", "").strip()
        if status_filter in Donation.Status.values:
            queryset = queryset.filter(status=status_filter)
        if search:
            queryset = queryset.filter(Q(catalog_item__name__icontains=search) | Q(custom_item_name__icontains=search))
        return queryset

    def perform_create(self, serializer):
        with transaction.atomic():
            donor = get_object_or_404(DonorProfile, user=self.request.user)
            donation = serializer.save(donor=donor)
            UserNotification.objects.create(
                user=self.request.user,
                notification_type="DONATION_SUBMITTED",
                message=f"Your donation of {donation.quantity} {donation.unit_label} {donation.item_name} was submitted.",
                related_type="donation",
                related_id=donation.id,
            )
            PlatformActivity.objects.create(actor=self.request.user, event_type="DONATION_CREATED", message=f"{self.request.user.name} added a donation.")

    def perform_update(self, serializer):
        with transaction.atomic():
            donation = get_object_or_404(
                Donation.objects.select_for_update().filter(donor__user=self.request.user),
                pk=serializer.instance.pk,
            )
            serializer.instance = donation
            if donation.status != Donation.Status.AVAILABLE:
                raise ValidationError({"detail": "Only active donations can be edited."})
            if "quantity" in serializer.validated_data and serializer.validated_data["quantity"] < donation.matched_quantity:
                raise ValidationError({"quantity": "Quantity cannot be less than the already matched amount."})
            if donation.matched_quantity:
                catalog_item = serializer.validated_data.get("catalog_item", donation.catalog_item)
                custom_item_name = serializer.validated_data.get("custom_item_name", donation.custom_item_name)
                unit = serializer.validated_data.get("unit", donation.unit)
                custom_unit = serializer.validated_data.get("custom_unit", donation.custom_unit)
                if (
                    catalog_item.id != donation.catalog_item_id
                    or custom_item_name != donation.custom_item_name
                    or unit != donation.unit
                    or custom_unit != donation.custom_unit
                ):
                    raise ValidationError({"detail": "The catalog item and unit cannot change after a donor commitment."})
            if donation.matches.filter(status__in=DonationMatch.ACTIVE_STATUSES).exists():
                address_fields = {"donor_address", "location"}
                if address_fields.intersection(serializer.validated_data):
                    raise ValidationError({"donor_address": "The pickup location cannot change while a donation match is active."})
            serializer.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            donation = get_object_or_404(
                Donation.objects.select_for_update().filter(donor__user=self.request.user),
                pk=instance.pk,
            )
            if donation.matched_quantity:
                raise ValidationError({"detail": "A donation with active matches cannot be deleted; cancel it after resolving its matches."})
            donation.status = Donation.Status.CANCELLED
            donation.save(update_fields=["status", "updated_at"])
            PlatformActivity.objects.create(actor=self.request.user, event_type="DONATION_CANCELLED", message=f"{self.request.user.name} cancelled a donation.")

    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        donation = self.get_object()
        matches = donation.matches.select_related("donation__catalog_item", "donation__donor__user", "ngo_request__ngo", "ngo_request__catalog_item")
        return Response(MatchSerializer(matches, many=True).data)

    @action(detail=True, methods=["post"])
    def match(self, request, pk=None):
        quantity = request.data.get("quantity")
        try:
            if isinstance(quantity, bool):
                raise ValueError
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise ValidationError({"quantity": "Enter a positive whole number."})
        if quantity < 1:
            raise ValidationError({"quantity": "Enter a positive whole number."})
        raw_key = request.headers.get("Idempotency-Key")
        idempotency_key = None
        if raw_key:
            try:
                idempotency_key = uuid.UUID(raw_key)
            except (AttributeError, TypeError, ValueError):
                raise ValidationError({"detail": "Idempotency-Key must be a valid UUID."})

        with transaction.atomic():
            donation = get_object_or_404(Donation.objects.select_for_update().select_related("catalog_item", "donor__user"), pk=pk, donor__user=request.user)
            ngo_request = get_object_or_404(
                NgoRequest.objects.select_for_update().select_related("ngo__user", "catalog_item"),
                pk=request.data.get("request_id"),
            )
            if idempotency_key is not None:
                prior_match = DonationMatch.objects.filter(
                    donation=donation,
                    idempotency_key=idempotency_key,
                ).first()
                if prior_match:
                    if prior_match.ngo_request_id != ngo_request.id or prior_match.quantity != quantity:
                        return Response(
                            {"detail": "This idempotency key was already used for a different match."},
                            status=status.HTTP_409_CONFLICT,
                        )
                    return Response(MatchSerializer(prior_match).data, status=status.HTTP_200_OK)
            if donation.status != Donation.Status.AVAILABLE:
                raise ValidationError({"detail": "This donation is not available for matching."})
            if not ngo_request.ngo.user.is_portal_eligible() or ngo_request.status not in (NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED):
                raise ValidationError({"detail": "This NGO request is no longer eligible."})
            if not matching_units_compatible(donation, ngo_request):
                raise ValidationError({"detail": "Donation item and quantity unit must match the NGO request."})
            if quantity > donation.available_quantity or quantity > ngo_request.available_to_match:
                raise ValidationError({"quantity": "The requested match exceeds available or outstanding quantity."})
            match = DonationMatch.objects.create(
                donation=donation,
                ngo_request=ngo_request,
                quantity=quantity,
                idempotency_key=idempotency_key,
            )
            refresh_request_status(ngo_request)
            UserNotification.objects.create(
                user=ngo_request.ngo.user,
                notification_type="DONATION_MATCHED",
                message=f"A donor matched {quantity} {donation.unit_label} of {donation.item_name} for your request.",
                related_type="match",
                related_id=match.id,
            )
            UserNotification.objects.create(
                user=donation.donor.user,
                notification_type="DONATION_MATCHED",
                message=f"Your {donation.catalog_item.name} donation was matched to {ngo_request.ngo.organization_name}.",
                related_type="match",
                related_id=match.id,
            )
            PlatformActivity.objects.create(actor=request.user, event_type="DONATION_MATCHED", message=f"{request.user.name} matched a donation to {ngo_request.ngo.organization_name}.")
        return Response(MatchSerializer(match).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            donation = get_object_or_404(
                Donation.objects.select_for_update().filter(donor__user=request.user),
                pk=pk,
            )
            if donation.matched_quantity:
                raise ValidationError({"detail": "Resolve active matches before cancelling this donation."})
            donation.status = Donation.Status.CANCELLED
            donation.save(update_fields=["status", "updated_at"])
            PlatformActivity.objects.create(actor=request.user, event_type="DONATION_CANCELLED", message=f"{request.user.name} cancelled a donation.")
        return Response(self.get_serializer(donation).data)


class NgoRequestViewSet(viewsets.ModelViewSet):
    serializer_class = NgoRequestSerializer
    permission_classes = [IsNgo]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = NgoRequest.objects.filter(ngo__user=self.request.user).select_related(
            "catalog_item", "catalog_item__category", "ngo", "delivery_address",
        )
        status_filter = self.request.query_params.get("status", "").upper()
        search = self.request.query_params.get("search", "").strip()
        if status_filter in NgoRequest.Status.values:
            queryset = queryset.filter(status=status_filter)
        if search:
            queryset = queryset.filter(Q(catalog_item__name__icontains=search) | Q(custom_item_name__icontains=search))
        return queryset

    def perform_create(self, serializer):
        with transaction.atomic():
            profile = get_object_or_404(NgoProfile, user=self.request.user)
            serializer.save(ngo=profile)
            PlatformActivity.objects.create(actor=self.request.user, event_type="REQUEST_CREATED", message=f"{profile.organization_name} created a donation request.")

    def perform_update(self, serializer):
        with transaction.atomic():
            current = get_object_or_404(
                NgoRequest.objects.select_for_update().filter(ngo__user=self.request.user),
                pk=serializer.instance.pk,
            )
            serializer.instance = current
            if current.status in (NgoRequest.Status.FULFILLED, NgoRequest.Status.CANCELLED):
                raise ValidationError({"detail": "Completed or cancelled requests cannot be edited."})
            if "quantity" in serializer.validated_data and serializer.validated_data["quantity"] < current.allocated_quantity:
                raise ValidationError({"quantity": "Required quantity cannot be less than the amount already matched."})
            if "catalog_item" in serializer.validated_data and current.allocated_quantity:
                if serializer.validated_data["catalog_item"].id != current.catalog_item_id:
                    raise ValidationError({"catalog_item": "The requested item cannot change after a donor commitment."})
            if current.allocated_quantity and "custom_item_name" in serializer.validated_data:
                if serializer.validated_data["custom_item_name"] != current.custom_item_name:
                    raise ValidationError({"custom_item_name": "The requested item cannot change after a donor commitment."})
            if current.allocated_quantity:
                unit = serializer.validated_data.get("unit", current.unit)
                custom_unit = serializer.validated_data.get("custom_unit", current.custom_unit)
                if unit != current.unit or custom_unit != current.custom_unit:
                    raise ValidationError({"unit": "The requested unit cannot change after a donor commitment."})
            address_fields = {"delivery_address", "location"}
            if current.allocated_quantity and address_fields.intersection(serializer.validated_data):
                raise ValidationError({"delivery_address": "The delivery location cannot change after a donor commitment."})
            updated = serializer.save()
            refresh_request_status(updated)

    def perform_destroy(self, instance):
        with transaction.atomic():
            ngo_request = get_object_or_404(
                NgoRequest.objects.select_for_update().filter(ngo__user=self.request.user),
                pk=instance.pk,
            )
            if ngo_request.matches.filter(status__in=DonationMatch.ALLOCATED_STATUSES).exists():
                raise ValidationError({"detail": "Resolve active donation matches before cancelling this request."})
            ngo_request.status = NgoRequest.Status.CANCELLED
            ngo_request.save(update_fields=["status", "updated_at"])

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            instance = get_object_or_404(
                NgoRequest.objects.select_for_update().filter(ngo__user=request.user),
                pk=pk,
            )
            if instance.matches.filter(status__in=DonationMatch.ALLOCATED_STATUSES).exists():
                raise ValidationError({"detail": "Resolve active donation matches before cancelling this request."})
            instance.status = NgoRequest.Status.CANCELLED
            instance.save(update_fields=["status", "updated_at"])
            PlatformActivity.objects.create(actor=request.user, event_type="REQUEST_CANCELLED", message=f"{instance.ngo.organization_name} cancelled a donation request.")
        return Response(self.get_serializer(instance).data)

    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        ngo_request = self.get_object()
        return Response(MatchSerializer(ngo_request.matches.select_related("donation__catalog_item", "donation__donor__user", "ngo_request__ngo").prefetch_related("pickup"), many=True).data)


class NgoDiscoveryView(APIView):
    permission_classes = [IsDonor]

    def get(self, request):
        search = request.query_params.get("search", "").strip()
        category = request.query_params.get("category", "").strip()
        urgency = request.query_params.get("urgency", "").upper()
        eligible_ngos = NgoProfile.objects.filter(user__role=User.Role.NGO, user__approval_status=User.ApprovalStatus.APPROVED, user__is_active=True)
        ngos = eligible_ngos
        if search:
            ngos = ngos.filter(Q(organization_name__icontains=search) | Q(city__icontains=search) | Q(description__icontains=search))
        requests = NgoRequest.objects.filter(
            ngo__in=eligible_ngos,
            status__in=[NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED],
        ).filter(
            Q(needed_by__isnull=True) | Q(needed_by__gte=timezone.localdate())
        ).annotate(
            _allocated=Coalesce(
                Sum("matches__quantity", filter=Q(matches__status__in=DonationMatch.ALLOCATED_STATUSES)),
                0,
            ),
        ).filter(quantity__gt=F("_allocated")).select_related(
            "ngo", "catalog_item", "catalog_item__category", "delivery_address",
        ).order_by("-created_at", "-id")
        if search:
            requests = requests.filter(
                Q(catalog_item__name__icontains=search) |
                Q(custom_item_name__icontains=search) |
                Q(catalog_item__category__name__icontains=search) |
                Q(ngo__organization_name__icontains=search) |
                Q(ngo__city__icontains=search) |
                Q(ngo__description__icontains=search)
            )
        if category:
            requests = requests.filter(catalog_item__category__name__iexact=category)
        if urgency in NgoRequest.Urgency.values:
            requests = requests.filter(urgency=urgency)
        active_requests = NgoRequest.objects.filter(
            ngo__in=eligible_ngos,
            status__in=[NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED],
        ).filter(Q(needed_by__isnull=True) | Q(needed_by__gte=timezone.localdate()))
        active_requests = active_requests.annotate(
            _allocated=Coalesce(
                Sum("matches__quantity", filter=Q(matches__status__in=DonationMatch.ALLOCATED_STATUSES)),
                0,
            ),
        ).filter(quantity__gt=F("_allocated"))
        paginator = PageNumberPagination()
        request_page = paginator.paginate_queryset(requests, request, view=self)
        return Response({
            "organizations": NgoProfileSummarySerializer(ngos, many=True).data,
            "requests": NgoDiscoveryRequestSerializer(request_page, many=True).data,
            "request_count": paginator.page.paginator.count,
            "request_next": paginator.page.next_page_number() if paginator.page.has_next() else None,
            "request_previous": paginator.page.previous_page_number() if paginator.page.has_previous() else None,
            "categories": list(
                active_requests.values_list("catalog_item__category__name", flat=True).distinct().order_by("catalog_item__category__name")
            ),
            "summary": {
                "active_needs": active_requests.count(),
                "verified_ngos": eligible_ngos.count(),
                "high_priority": active_requests.filter(urgency__in=[NgoRequest.Urgency.HIGH, NgoRequest.Urgency.URGENT]).count(),
            },
        })


class NgoDonationDiscoveryView(APIView):
    permission_classes = [IsNgo]

    def get(self, request):
        active_requests = NgoRequest.objects.filter(
            ngo__user=request.user,
            status__in=[NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED],
        ).filter(Q(needed_by__isnull=True) | Q(needed_by__gte=timezone.localdate()))
        candidates = []

        for ngo_request in active_requests.select_related("ngo", "catalog_item", "catalog_item__category"):
            if ngo_request.available_to_match < 1:
                continue
            donations = Donation.objects.filter(
                status=Donation.Status.AVAILABLE,
                donor__user__is_active=True,
                donor__user__approval_status=User.ApprovalStatus.APPROVED,
                catalog_item_id=ngo_request.catalog_item_id,
                unit=ngo_request.unit,
                custom_item_name__iexact=ngo_request.custom_item_name,
            ).annotate(
                _allocated=Coalesce(
                    Sum("matches__quantity", filter=Q(matches__status__in=DonationMatch.ALLOCATED_STATUSES)),
                    0,
                ),
            ).filter(quantity__gt=F("_allocated")).exclude(
                matches__ngo_request=ngo_request,
                matches__status__in=DonationMatch.ACTIVE_STATUSES,
            ).select_related("catalog_item", "catalog_item__category").distinct()

            if ngo_request.unit == "other":
                donations = donations.filter(custom_unit__iexact=ngo_request.custom_unit.strip())

            for donation in donations:
                available_quantity = donation.quantity - donation._allocated
                if available_quantity < 1:
                    continue
                candidates.append({
                    "request": NgoDiscoveryRequestSerializer(ngo_request).data,
                    "donation": {
                        "id": donation.id,
                        "item": donation.item_name,
                        "category": donation.catalog_item.category.name,
                        "quantity": donation.quantity,
                        "unit_label": donation.unit_label,
                        "available_quantity": available_quantity,
                        "location": donation.donor_address.full_address if donation.donor_address else donation.location,
                        "created_at": donation.created_at,
                    },
                })

        return Response({"results": candidates})


class MatchViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsApprovedActive]
    serializer_class = MatchSerializer

    def base_queryset(self):
        user = self.request.user
        if user.role == User.Role.DONOR:
            matches = DonationMatch.objects.filter(donation__donor__user=user)
        elif user.role == User.Role.NGO:
            matches = DonationMatch.objects.filter(ngo_request__ngo__user=user)
        elif user.is_staff:
            matches = DonationMatch.objects.all()
        else:
            raise PermissionDenied("This account cannot access donation matches.")
        return matches.select_related(
            "donation__catalog_item", "donation__donor__user", "ngo_request__ngo",
            "ngo_request__ngo__user", "ngo_request__catalog_item", "pickup",
        )

    def get_queryset(self):
        matches = self.base_queryset()
        status_filter = self.request.query_params.get("status", "").upper()
        search = self.request.query_params.get("search", "").strip()
        if status_filter in DonationMatch.Status.values:
            matches = matches.filter(status=status_filter)
        if search:
            matches = matches.filter(
                Q(donation__catalog_item__name__icontains=search)
            | Q(donation__custom_item_name__icontains=search)
            | Q(donation__donor__user__name__icontains=search)
                | Q(ngo_request__ngo__organization_name__icontains=search)
            )
        return matches

    @action(detail=False, methods=["get"])
    def summary(self, request):
        matches = self.base_queryset()
        return Response({
            "total": matches.count(),
            "completed": matches.filter(status=DonationMatch.Status.COMPLETED).count(),
            "pending": matches.filter(status__in=DonationMatch.ACTIVE_STATUSES).count(),
        })

    @action(detail=False, methods=["post"], url_path="request")
    def request_donation(self, request):
        if request.user.role != User.Role.NGO:
            raise PermissionDenied("Only an NGO can request a donation.")
        raw_quantity = request.data.get("quantity")
        try:
            if isinstance(raw_quantity, bool):
                raise ValueError
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            raise ValidationError({"quantity": "Enter a positive whole number."})
        if quantity < 1:
            raise ValidationError({"quantity": "Enter a positive whole number."})

        with transaction.atomic():
            donation = get_object_or_404(
                Donation.objects.select_for_update().select_related(
                    "catalog_item", "donor__user",
                ),
                pk=request.data.get("donation_id"),
            )
            ngo_request = get_object_or_404(
                NgoRequest.objects.select_for_update().select_related(
                    "ngo__user", "catalog_item",
                ).filter(ngo__user=request.user),
                pk=request.data.get("request_id"),
            )
            if donation.status != Donation.Status.AVAILABLE or not donation.donor.user.is_portal_eligible():
                raise ValidationError({"detail": "This donation is no longer available."})
            if ngo_request.status not in (NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED):
                raise ValidationError({"detail": "This requirement is no longer active."})
            if ngo_request.needed_by and ngo_request.needed_by < timezone.localdate():
                raise ValidationError({"detail": "This requirement has expired."})
            if not matching_units_compatible(donation, ngo_request):
                raise ValidationError({"detail": "The donation does not match this requirement."})
            if not matching_units_compatible(donation, ngo_request):
                raise ValidationError({"detail": "Donation and requirement quantities must use the same compatible unit."})
            if quantity > donation.available_quantity or quantity > ngo_request.available_to_match:
                raise ValidationError({"quantity": "The requested quantity exceeds the available donation or requirement amount."})
            if DonationMatch.objects.filter(
                donation=donation,
                ngo_request=ngo_request,
                status__in=DonationMatch.ACTIVE_STATUSES,
            ).exists():
                return Response(
                    {"detail": "A request for this donation and requirement is already active."},
                    status=status.HTTP_409_CONFLICT,
                )

            match = DonationMatch.objects.create(
                donation=donation,
                ngo_request=ngo_request,
                quantity=quantity,
                status=DonationMatch.Status.REQUESTED,
            )
            refresh_request_status(ngo_request)
            UserNotification.objects.create(
                user=donation.donor.user,
                notification_type="DONATION_REQUESTED",
                message=f"An NGO requested part of your {donation.catalog_item.name} donation.",
                related_type="match",
                related_id=match.id,
            )
            UserNotification.objects.create(
                user=ngo_request.ngo.user,
                notification_type="DONATION_REQUESTED",
                message=f"Your request for {donation.catalog_item.name} was sent to the donor.",
                related_type="match",
                related_id=match.id,
            )
            PlatformActivity.objects.create(
                actor=request.user,
                event_type="DONATION_REQUESTED",
                message=f"An NGO requested a {donation.catalog_item.name} donation.",
            )
        return Response(self.get_serializer(match).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="respond")
    def respond_to_request(self, request, pk=None):
        if request.user.role != User.Role.DONOR:
            raise PermissionDenied("Only the donor can respond to a donation request.")
        decision = request.data.get("decision")
        if decision not in ("accept", "decline"):
            raise ValidationError({"decision": "Choose whether to accept or decline the request."})

        match_snapshot = get_object_or_404(
            self.get_queryset().filter(donation__donor__user=request.user),
            pk=pk,
        )
        with transaction.atomic():
            get_object_or_404(Donation.objects.select_for_update(), pk=match_snapshot.donation_id)
            get_object_or_404(NgoRequest.objects.select_for_update(), pk=match_snapshot.ngo_request_id)
            match = get_object_or_404(
                self.get_queryset().select_for_update(of=("self",)).select_related(
                    "donation__donor__user", "donation__catalog_item",
                    "ngo_request__ngo__user", "ngo_request__ngo",
                ),
                pk=pk,
            )
            if match.status != DonationMatch.Status.REQUESTED:
                return Response(
                    {"detail": "This request has already been resolved."},
                    status=status.HTTP_409_CONFLICT,
                )

            if decision == "accept":
                if (
                    match.donation.status != Donation.Status.AVAILABLE
                    or match.ngo_request.status not in (
                        NgoRequest.Status.OPEN,
                        NgoRequest.Status.PARTIALLY_FULFILLED,
                    )
                    or not match.ngo_request.ngo.user.is_portal_eligible()
                    or (
                        match.ngo_request.needed_by
                        and match.ngo_request.needed_by < timezone.localdate()
                    )
                ):
                    raise ValidationError({"detail": "The donation or requirement is no longer available."})
                match.status = DonationMatch.Status.MATCHED
                notification_type = "DONATION_REQUEST_ACCEPTED"
                ngo_message = f"The donor accepted your request for {match.donation.catalog_item.name}."
                activity_type = "DONATION_REQUEST_ACCEPTED"
                decision_message = "accepted"
            else:
                match.status = DonationMatch.Status.CANCELLED
                notification_type = "DONATION_REQUEST_DECLINED"
                ngo_message = f"The donor declined your request for {match.donation.catalog_item.name}; the quantity is available again."
                activity_type = "DONATION_REQUEST_DECLINED"
                decision_message = "declined"

            match.save(update_fields=["status"])
            refresh_request_status(match.ngo_request)
            UserNotification.objects.create(
                user=match.ngo_request.ngo.user,
                notification_type=notification_type,
                message=ngo_message,
                related_type="match",
                related_id=match.id,
            )
            UserNotification.objects.create(
                user=match.donation.donor.user,
                notification_type=notification_type,
                message=f"You {decision_message} the request for {match.donation.catalog_item.name}.",
                related_type="match",
                related_id=match.id,
            )
            PlatformActivity.objects.create(
                actor=request.user,
                event_type=activity_type,
                message=f"{request.user.name} {decision_message} a donation request.",
            )
        return Response(self.get_serializer(match).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            match = get_object_or_404(
                DonationMatch.objects.select_for_update().select_related("donation__donor__user", "ngo_request__ngo__user"),
                pk=pk,
            )
            if not (
                request.user.is_staff
                or match.donation.donor.user_id == request.user.id
                or match.ngo_request.ngo.user_id == request.user.id
            ):
                raise PermissionDenied("You are not a participant in this match.")
            if match.status in (DonationMatch.Status.CANCELLED, DonationMatch.Status.COMPLETED):
                raise ValidationError({"detail": "This match can no longer be cancelled."})
            pickup = getattr(match, "pickup", None)
            if pickup and pickup.status in (Pickup.Status.CONFIRMED, Pickup.Status.COMPLETED):
                raise ValidationError({"detail": "A confirmed pickup must be resolved before cancelling this match."})
            if pickup and pickup.status == Pickup.Status.SCHEDULED:
                pickup.status = Pickup.Status.CANCELLED
                pickup.save(update_fields=["status", "updated_at"])
            match.status = DonationMatch.Status.CANCELLED
            match.save(update_fields=["status"])
            request_record = match.ngo_request
            if request_record.status != NgoRequest.Status.CANCELLED:
                refresh_request_status(request_record)
            donor_user = match.donation.donor.user
            ngo_user = match.ngo_request.ngo.user
            UserNotification.objects.create(user=donor_user, notification_type="MATCH_CANCELLED", message="A donation match was cancelled.", related_type="match", related_id=match.id)
            UserNotification.objects.create(user=ngo_user, notification_type="MATCH_CANCELLED", message="A donation match was cancelled; the request quantity is available again.", related_type="match", related_id=match.id)
            PlatformActivity.objects.create(actor=request.user, event_type="MATCH_CANCELLED", message=f"A donation match for {request_record.ngo.organization_name} was cancelled.")
        return Response(self.get_serializer(match).data)


class PickupViewSet(viewsets.ModelViewSet):
    serializer_class = PickupSerializer
    permission_classes = [IsApprovedActive]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = Pickup.objects.select_related(
            "match__donation__donor__user", "match__ngo_request__ngo__user",
            "match__donation__catalog_item", "match__ngo_request__ngo",
        )
        if self.request.user.is_staff:
            return qs
        if self.request.user.role == User.Role.DONOR:
            return qs.filter(match__donation__donor__user=self.request.user)
        if self.request.user.role == User.Role.NGO:
            return qs.filter(match__ngo_request__ngo__user=self.request.user)
        return qs.none()

    def create(self, request, *args, **kwargs):
        with transaction.atomic():
            match = get_object_or_404(
                DonationMatch.objects.select_for_update(of=("self",)).select_related(
                    "donation__donor__user",
                    "ngo_request__ngo__user", "ngo_request__ngo",
                    "donation__catalog_item",
                ),
                pk=request.data.get("match"),
            )
            if not (request.user.is_staff or match.donation.donor.user_id == request.user.id or match.ngo_request.ngo.user_id == request.user.id):
                raise PermissionDenied("You are not a participant in this donation match.")
            if match.status not in (DonationMatch.Status.MATCHED, DonationMatch.Status.PICKUP_SCHEDULED):
                raise ValidationError({"match": "This match cannot be scheduled for pickup."})
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            previous = getattr(match, "pickup", None)
            if previous and previous.status != Pickup.Status.CANCELLED:
                raise ValidationError({"match": "A pickup is already scheduled for this match."})
            if previous:
                pickup = serializer.update(previous, serializer.validated_data)
                pickup.status = Pickup.Status.SCHEDULED
                pickup.created_by = request.user
                pickup.save()
            else:
                pickup = serializer.save(match=match, created_by=request.user)
            snapshot_pickup_locations(pickup, match)
            match.status = DonationMatch.Status.PICKUP_SCHEDULED
            match.save(update_fields=["status"])
            notify_pickup_participants(
                match,
                "PICKUP_SCHEDULED",
                "A pickup was scheduled for a matched donation.",
            )
            PlatformActivity.objects.create(actor=request.user, event_type="PICKUP_SCHEDULED", message=f"A pickup was scheduled for {match.donation.catalog_item.name}.")
        return Response(self.get_serializer(pickup).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        pickup_snapshot = get_object_or_404(self.get_queryset(), pk=kwargs["pk"])
        with transaction.atomic():
            match = get_object_or_404(
                DonationMatch.objects.filter(pk=pickup_snapshot.match_id),
            )
            get_object_or_404(Donation.objects.select_for_update(), pk=match.donation_id)
            get_object_or_404(NgoRequest.objects.select_for_update(), pk=match.ngo_request_id)
            match = get_object_or_404(DonationMatch.objects.select_for_update(of=("self",)), pk=match.pk)
            pickup = get_object_or_404(self.get_queryset().select_for_update(of=("self",)), pk=kwargs["pk"])
            self.check_object_permissions(request, pickup)
            target = request.data.get("status")
            if target is None:
                if pickup.status != Pickup.Status.SCHEDULED:
                    raise ValidationError({"detail": "Only a scheduled pickup can be rescheduled."})
                serializer = self.get_serializer(pickup, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                serializer.save()
                snapshot_pickup_locations(pickup, pickup.match)
                notify_pickup_participants(
                    match,
                    "PICKUP_UPDATED",
                    "The scheduled pickup details were updated.",
                )
                PlatformActivity.objects.create(
                    actor=request.user,
                    event_type="PICKUP_UPDATED",
                    message=f"A pickup for {match.donation.catalog_item.name} was rescheduled.",
                )
                return Response(serializer.data)
            allowed = {
                Pickup.Status.SCHEDULED: {Pickup.Status.CONFIRMED, Pickup.Status.CANCELLED},
                Pickup.Status.CONFIRMED: {Pickup.Status.COMPLETED, Pickup.Status.CANCELLED},
            }
            allowed[Pickup.Status.CONFIRMED].discard(Pickup.Status.COMPLETED)
            if target not in allowed.get(pickup.status, set()):
                raise ValidationError({"status": "This pickup status transition is not allowed. Submit delivery proof and request donor confirmation to complete a delivery."})
            if target == Pickup.Status.CANCELLED and pickup.delivery_proof:
                raise ValidationError({"status": "A pickup with submitted delivery proof cannot be cancelled while awaiting donor confirmation."})
            if target == Pickup.Status.CONFIRMED and (
                not pickup.donor_location_snapshot or not pickup.ngo_location_snapshot
            ):
                snapshot_pickup_locations(pickup, pickup.match)
            pickup.status = target
            pickup.save(update_fields=["status", "updated_at"])
            match = pickup.match
            if target == Pickup.Status.CANCELLED:
                match.status = DonationMatch.Status.MATCHED
                match.save(update_fields=["status"])
            elif target == Pickup.Status.COMPLETED:
                raise ValidationError({"status": "Complete delivery using the proof and donor confirmation workflow."})
            notify_pickup_participants(match, f"PICKUP_{target}", f"The pickup was marked {target.lower()}.")
            PlatformActivity.objects.create(actor=request.user, event_type=f"PICKUP_{target}", message=f"A pickup was marked {target.lower()}.")
        return Response(self.get_serializer(pickup).data)

    @action(detail=True, methods=["get", "post"], url_path="delivery-proof")
    def delivery_proof(self, request, pk=None):
        pickup = self.get_object()
        if request.method == "GET":
            if not pickup.delivery_proof:
                raise ValidationError({"detail": "No delivery proof has been submitted."})
            proof = pickup.delivery_proof.open("rb")
            content_type = mimetypes.guess_type(pickup.delivery_proof.name)[0] or "application/octet-stream"
            response = FileResponse(proof, content_type=content_type)
            extension = pickup.delivery_proof.name.rsplit(".", 1)[-1]
            response["Content-Disposition"] = f'inline; filename="delivery-proof.{extension}"'
            response["X-Content-Type-Options"] = "nosniff"
            return response
        if request.user.role != User.Role.NGO or pickup.match.ngo_request.ngo.user_id != request.user.id:
            raise PermissionDenied("Only the receiving NGO can submit delivery proof.")
        with transaction.atomic():
            pickup = get_object_or_404(
                Pickup.objects.select_for_update().select_related(
                    "match__donation__donor__user", "match__ngo_request__ngo__user"
                ),
                pk=pickup.pk,
            )
            if pickup.status != Pickup.Status.CONFIRMED:
                raise ValidationError({"detail": "Confirm the pickup before submitting delivery proof."})
            if pickup.delivery_proof:
                raise ValidationError({"image": "Delivery proof has already been submitted and cannot be replaced."})
            serializer = DeliveryProofSubmissionSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            pickup.delivery_proof = serializer.validated_data["image"]
            pickup.proof_submitted_at = timezone.now()
            pickup.save(update_fields=["delivery_proof", "proof_submitted_at", "updated_at"])
            donor = pickup.match.donation.donor.user
            UserNotification.objects.create(
                user=donor,
                notification_type="DELIVERY_PROOF_SUBMITTED",
                message="The NGO submitted delivery proof. Review it and confirm receipt.",
                related_type="pickup",
                related_id=pickup.id,
            )
            UserNotification.objects.create(
                user=request.user,
                notification_type="DELIVERY_PROOF_SUBMITTED",
                message="Delivery proof was submitted and is waiting for donor confirmation.",
                related_type="pickup",
                related_id=pickup.id,
            )
            PlatformActivity.objects.create(
                actor=request.user,
                event_type="DELIVERY_PROOF_SUBMITTED",
                message=f"Delivery proof was submitted for {pickup.match.donation.catalog_item.name}.",
            )
        return Response(self.get_serializer(pickup).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="confirm-delivery")
    def confirm_delivery(self, request, pk=None):
        if request.user.role != User.Role.DONOR:
            raise PermissionDenied("Only the donating user can confirm receipt.")
        with transaction.atomic():
            pickup = get_object_or_404(
                self.get_queryset().select_for_update().select_related(
                    "match__donation__donor__user", "match__ngo_request__ngo__user",
                    "match__ngo_request",
                ),
                pk=pk,
            )
            if pickup.status == Pickup.Status.COMPLETED:
                return Response(self.get_serializer(pickup).data)
            if pickup.status != Pickup.Status.CONFIRMED or not pickup.delivery_proof:
                raise ValidationError({"detail": "A confirmed pickup with submitted delivery proof is required."})
            pickup.status = Pickup.Status.COMPLETED
            pickup.delivery_confirmed_at = timezone.now()
            pickup.save(update_fields=["status", "delivery_confirmed_at", "updated_at"])
            match = pickup.match
            match.status = DonationMatch.Status.COMPLETED
            match.save(update_fields=["status"])
            refresh_request_status(match.ngo_request)
            notify_pickup_participants(
                match,
                "DELIVERY_CONFIRMED",
                "Delivery was confirmed by the donor.",
            )
            PlatformActivity.objects.create(
                actor=request.user,
                event_type="DELIVERY_CONFIRMED",
                message=f"Delivery of {match.donation.catalog_item.name} was confirmed.",
            )
        return Response(self.get_serializer(pickup).data)

class DonorAddressViewSet(viewsets.ModelViewSet):
    serializer_class = DonorAddressSerializer
    permission_classes = [IsDonor]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return DonorAddress.objects.filter(donor__user=self.request.user).select_related("donor__user")

    def perform_create(self, serializer):
        with transaction.atomic():
            donor = get_object_or_404(
                DonorProfile.objects.select_for_update(),
                user=self.request.user,
            )
            make_default = serializer.validated_data.get("is_default", False) or not donor.addresses.exists()
            if make_default:
                donor.addresses.filter(is_default=True).update(is_default=False)
            serializer.save(donor=donor, is_default=make_default)

    def perform_update(self, serializer):
        with transaction.atomic():
            address = get_object_or_404(self.get_queryset().select_for_update(), pk=serializer.instance.pk)
            serializer.instance = address
            if serializer.validated_data.get("is_default", False):
                address.donor.addresses.exclude(pk=address.pk).filter(is_default=True).update(is_default=False)
            elif address.is_default and serializer.validated_data.get("is_default") is False:
                replacement = address.donor.addresses.exclude(pk=address.pk).first()
                if replacement:
                    replacement.is_default = True
                    replacement.save(update_fields=["is_default"])
                else:
                    serializer.validated_data["is_default"] = True
            serializer.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            address = get_object_or_404(self.get_queryset().select_for_update(), pk=instance.pk)
            if Donation.objects.filter(
                donor_address=address,
                matches__pickup__status__in=(Pickup.Status.SCHEDULED, Pickup.Status.CONFIRMED),
            ).exists():
                raise ValidationError({"detail": "This address is used by an active pickup. Update or resolve the pickup before removing it."})
            was_default = address.is_default
            donor = address.donor
            address.delete()
            if was_default:
                replacement = donor.addresses.first()
                if replacement:
                    replacement.is_default = True
                    replacement.save(update_fields=["is_default"])


class NgoAddressViewSet(viewsets.ModelViewSet):
    serializer_class = NgoAddressSerializer
    permission_classes = [IsNgo]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return NgoAddress.objects.filter(ngo__user=self.request.user).select_related("ngo")

    def perform_create(self, serializer):
        with transaction.atomic():
            ngo = get_object_or_404(NgoProfile.objects.select_for_update(), user=self.request.user)
            make_primary = serializer.validated_data.get("is_primary", False) or not ngo.addresses.exists()
            if make_primary:
                ngo.addresses.filter(is_primary=True).update(is_primary=False)
            serializer.save(ngo=ngo, is_primary=make_primary)

    def perform_update(self, serializer):
        with transaction.atomic():
            address = get_object_or_404(
                self.get_queryset().select_for_update(),
                pk=serializer.instance.pk,
            )
            serializer.instance = address
            if serializer.validated_data.get("is_primary", False):
                address.ngo.addresses.exclude(pk=address.pk).filter(is_primary=True).update(is_primary=False)
            elif address.is_primary and serializer.validated_data.get("is_primary") is False:
                replacement = address.ngo.addresses.exclude(pk=address.pk).first()
                if replacement:
                    replacement.is_primary = True
                    replacement.save(update_fields=["is_primary"])
                else:
                    serializer.validated_data["is_primary"] = True
            serializer.save()

    def perform_destroy(self, instance):
        with transaction.atomic():
            address = get_object_or_404(self.get_queryset().select_for_update(), pk=instance.pk)
            if address.requests.exists():
                raise ValidationError({"detail": "This address is used by a requirement. Change that requirement's location before removing it."})
            was_primary = address.is_primary
            ngo = address.ngo
            address.delete()
            if was_primary:
                replacement = ngo.addresses.first()
                if replacement:
                    replacement.is_primary = True
                    replacement.save(update_fields=["is_primary"])


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsApprovedActive]
    serializer_class = UserNotificationSerializer

    def get_queryset(self):
        return UserNotification.objects.filter(user=self.request.user)

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = self.get_object()
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(UserNotificationSerializer(notification).data)

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread_count": self.get_queryset().filter(read_at__isnull=True).count()})

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        updated = self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": updated})


class DonorDashboardView(APIView):
    permission_classes = [IsDonor]

    def get(self, request):
        donations = Donation.objects.filter(donor__user=request.user)
        matches = DonationMatch.objects.filter(donation__donor__user=request.user)
        pickups = Pickup.objects.filter(match__donation__donor__user=request.user, status__in=[Pickup.Status.SCHEDULED, Pickup.Status.CONFIRMED])
        totals = {
            (row["unit"], row["custom_unit"]): row["total"]
            for row in donations.filter(status=Donation.Status.AVAILABLE)
            .values("unit", "custom_unit")
            .annotate(total=Sum("quantity"))
        }
        matched = {
            (row["donation__unit"], row["donation__custom_unit"]): row["total"]
            for row in matches.filter(
                donation__status=Donation.Status.AVAILABLE,
                status__in=DonationMatch.ALLOCATED_STATUSES,
            )
            .values("donation__unit", "donation__custom_unit")
            .annotate(total=Sum("quantity"))
        }
        quantity_by_unit = [
            {
                "unit": custom_unit.strip() if unit == "other" else unit,
                "total": total,
                "matched": matched.get((unit, custom_unit), 0),
                "available": max(0, total - matched.get((unit, custom_unit), 0)),
            }
            for (unit, custom_unit), total in sorted(totals.items())
        ]
        return Response({
            "donation_count": donations.count(),
            "active_donation_count": donations.filter(status=Donation.Status.AVAILABLE).count(),
            "pending_match_count": matches.filter(status=DonationMatch.Status.REQUESTED).count(),
            "quantity_by_unit": quantity_by_unit,
            "upcoming_pickups": PickupSerializer(pickups, many=True).data,
        })


class NgoDashboardView(APIView):
    permission_classes = [IsNgo]

    def get(self, request):
        requests = NgoRequest.objects.filter(ngo__user=request.user)
        matches = DonationMatch.objects.filter(ngo_request__ngo__user=request.user)
        pickups = Pickup.objects.filter(match__ngo_request__ngo__user=request.user, status__in=[Pickup.Status.SCHEDULED, Pickup.Status.CONFIRMED])
        received_by_unit = [
            {
                "unit": row["ngo_request__custom_unit"].strip() if row["ngo_request__unit"] == "other" else row["ngo_request__unit"],
                "quantity": row["total"],
            }
            for row in matches.filter(status=DonationMatch.Status.COMPLETED)
            .values("ngo_request__unit", "ngo_request__custom_unit")
            .annotate(total=Sum("quantity"))
        ]
        return Response({
            "total_requests": requests.count(),
            "pending_requests": requests.filter(status=NgoRequest.Status.OPEN).count(),
            "active_requests": requests.filter(status__in=[NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED]).count(),
            "matched_donations": matches.filter(status__in=DonationMatch.ACTIVE_STATUSES).count(),
            "pending_matches": matches.filter(status=DonationMatch.Status.REQUESTED).count(),
            "completed_donations": matches.filter(status=DonationMatch.Status.COMPLETED).count(),
            "received_by_unit": received_by_unit,
            "upcoming_pickups": PickupSerializer(pickups, many=True).data,
        })
