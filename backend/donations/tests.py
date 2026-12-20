from io import BytesIO
import json
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.test import override_settings
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from types import SimpleNamespace
from rest_framework.test import APITransactionTestCase

from accounts.models import DonorAddress, DonorProfile, NgoProfile, UserNotification
from .models import CatalogCategory, CatalogItem, Donation, DonationMatch, NgoAddress, NgoRequest, Pickup
from .local_image_analysis import LocalImageAnalysisError, analyze_local_image


User = get_user_model()


class DonationWorkflowTests(APITransactionTestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.media_settings.enable()
        self.addCleanup(self.media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)
        self.donor = User.objects.create_user(
            email="donor@example.test", password="Strong!Password123", name="Donor",
            role=User.Role.DONOR, approval_status=User.ApprovalStatus.APPROVED,
        )
        self.donor_profile = DonorProfile.objects.create(user=self.donor, city="Pune")
        self.other_donor = User.objects.create_user(
            email="other@example.test", password="Strong!Password123", name="Other",
            role=User.Role.DONOR, approval_status=User.ApprovalStatus.APPROVED,
        )
        self.other_profile = DonorProfile.objects.create(user=self.other_donor)
        self.ngo_user = User.objects.create_user(
            email="ngo@example.test", password="Strong!Password123", name="Contact",
            role=User.Role.NGO, approval_status=User.ApprovalStatus.APPROVED,
        )
        self.ngo = NgoProfile.objects.create(user=self.ngo_user, organization_name="Care NGO", contact_person_name="Contact")
        self.category = CatalogCategory.objects.create(name="Food")
        self.item = CatalogItem.objects.create(category=self.category, name="Rice", unit="kg")
        self.donation = Donation.objects.create(donor=self.donor_profile, catalog_item=self.item, quantity=10, unit="kg", location="Donor home")
        self.request = NgoRequest.objects.create(ngo=self.ngo, catalog_item=self.item, quantity=7, unit="kg", location="Pune")

    def test_donors_only_see_their_own_inventory(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.get("/api/donations/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.donation.id)

        self.client.force_authenticate(user=self.other_donor)
        self.assertEqual(self.client.get(f"/api/donations/{self.donation.id}/").status_code, 404)

    def test_image_analysis_requires_auth_and_supports_donor_and_ngo_suggestions(self):
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="blue").save(image_buffer, format="PNG")

        self.client.force_authenticate(user=None)
        unauthorized = self.client.post(
            "/api/donations/analyze-image/",
            {"image": SimpleUploadedFile("item.png", image_buffer.getvalue(), content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(unauthorized.status_code, 403)

        furniture_category, _ = CatalogCategory.objects.get_or_create(name="Furniture")
        bed_item, _ = CatalogItem.objects.get_or_create(
            category=furniture_category,
            name="Beds",
            defaults={"unit": "pieces"},
        )
        suggestion = {
            "catalog_item": bed_item.id,
            "catalog_item_name": bed_item.name,
            "category": furniture_category.id,
            "category_name": furniture_category.name,
            "custom_item_name": "",
            "description": "A visible bed.",
            "quantity": None,
            "unit": "pieces",
            "condition": "Not assessed",
            "detected_objects": ["bed"],
        }
        analysis_result = {
            "items": [suggestion],
            "detected_objects": [{"label": "bed", "category_mapped": True}],
            "model": "gemini-3.1-flash-lite",
        }
        self.client.force_authenticate(user=self.donor)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.analyze_image.return_value = analysis_result
            response = self.client.post(
                "/api/donations/analyze-image/",
                {"image": SimpleUploadedFile("item.png", image_buffer.getvalue(), content_type="image/png")},
                format="multipart",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["category"], furniture_category.id)
        self.assertEqual(response.data["items"][0]["catalog_item"], bed_item.id)
        self.assertIsNone(response.data["items"][0]["quantity"])
        self.assertEqual(response.data["items"][0]["unit"], "pieces")
        self.assertEqual(response.data["items"][0]["condition"], "Not assessed")
        self.assertEqual(response.data["model"], "gemini-3.1-flash-lite")
        self.assertEqual(service_class.return_value.analyze_image.call_args.kwargs["mime_type"], "image/png")
        self.assertEqual(service_class.return_value.analyze_image.call_args.kwargs["image_bytes"][:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(service_class.return_value.analyze_image.call_args.kwargs["purpose"], "donation")
        self.assertEqual(Donation.objects.count(), 1)

        self.client.force_authenticate(user=self.ngo_user)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.analyze_image.return_value = analysis_result
            requirement_response = self.client.post(
                "/api/donations/analyze-image/",
                {
                    "image": SimpleUploadedFile(
                        "reference.png", image_buffer.getvalue(), content_type="image/png"
                    ),
                    "purpose": "requirement",
                },
                format="multipart",
            )
        self.assertEqual(requirement_response.status_code, 200)
        self.assertIsNone(requirement_response.data["items"][0]["quantity"])
        self.assertEqual(service_class.return_value.analyze_image.call_args.kwargs["purpose"], "requirement")
        self.assertEqual(service_class.return_value.analyze_image.call_args.kwargs["image_bytes"][:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(Donation.objects.count(), 1)

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_image_analysis_uses_the_configured_model_and_catalog(self):
        from .gemini_service import GeminiService

        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.return_value.text = json.dumps({
                "items": [{
                    "catalog_item_id": self.item.id,
                    "description": "A visible bag of rice.",
                    "quantity": None,
                    "condition": "Not assessed",
                    "detected_objects": ["rice bag"],
                }],
            })
            result = GeminiService().analyze_image(
                image_bytes=b"\x89PNG image bytes",
                mime_type="image/png",
                catalog=[{
                    "id": self.item.id,
                    "name": self.item.name,
                    "category_id": self.category.id,
                    "category_name": self.category.name,
                    "unit": self.item.unit,
                }],
                purpose="donation",
            )

        call = client_class.return_value.models.generate_content.call_args
        self.assertEqual(call.kwargs["model"], "gemini-3.1-flash-lite")
        image_part = call.kwargs["contents"][1]
        self.assertEqual(image_part.inline_data.mime_type, "image/png")
        self.assertEqual(result["items"][0]["catalog_item"], self.item.id)
        self.assertEqual(result["items"][0]["category"], self.category.id)
        self.assertIsNone(result["items"][0]["quantity"])
        self.assertEqual(result["model"], "gemini-3.1-flash-lite")

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_image_analysis_rejects_unverified_quantity_condition_and_catalog_item(self):
        from .gemini_service import GeminiService

        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.return_value.text = json.dumps({
                "items": [
                    {
                        "catalog_item_id": self.item.id,
                        "description": "Visible food donation.",
                        "quantity": 3,
                        "condition": "Good",
                        "condition_evidence": "",
                        "detected_objects": ["rice bag", "rice bag"],
                    },
                    {
                        "catalog_item_id": 999999,
                        "description": "Unsupported object.",
                        "quantity": None,
                        "condition": "Not assessed",
                        "condition_evidence": "",
                        "detected_objects": ["unmatched object"],
                    },
                ],
            })
            result = GeminiService().analyze_image(
                image_bytes=b"image",
                mime_type="image/png",
                catalog=[{
                    "id": self.item.id,
                    "name": self.item.name,
                    "category_id": self.category.id,
                    "category_name": self.category.name,
                    "unit": self.item.unit,
                }],
                purpose="donation",
            )

        self.assertEqual(len(result["items"]), 1)
        self.assertIsNone(result["items"][0]["quantity"])
        self.assertEqual(result["items"][0]["condition"], "Not assessed")
        self.assertEqual(result["detected_objects"][-1]["category_mapped"], False)

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_configures_bounded_exponential_retries_for_503_and_504(self):
        from .gemini_service import GeminiService

        with patch("google.genai.Client") as client_class:
            GeminiService()

        retry_options = client_class.call_args.kwargs["http_options"].retry_options
        self.assertEqual(retry_options.attempts, 3)
        self.assertEqual(retry_options.initial_delay, 0.5)
        self.assertEqual(retry_options.max_delay, 1.0)
        self.assertEqual(retry_options.exp_base, 2.0)
        self.assertEqual(retry_options.jitter, 0.0)
        self.assertEqual(retry_options.http_status_codes, [503, 504])

    def test_installed_gemini_sdk_retries_503_and_504_with_a_bounded_backoff(self):
        import tenacity
        from google.genai import errors, types
        from google.genai._api_client import retry_args

        options = types.HttpRetryOptions(
            attempts=3,
            initial_delay=0.5,
            max_delay=1.0,
            exp_base=2.0,
            jitter=0.0,
            http_status_codes=[503, 504],
        )
        retry_settings = retry_args(options)
        retry_delays = []
        retry_settings["sleep"] = retry_delays.append
        retrying = tenacity.Retrying(**retry_settings)
        call_count = 0

        def unavailable():
            nonlocal call_count
            call_count += 1
            raise errors.ServerError(503, {
                "error": {
                    "code": 503,
                    "status": "UNAVAILABLE",
                    "message": "Temporary high demand.",
                },
            })

        with self.assertRaises(errors.ServerError):
            retrying(unavailable)

        self.assertEqual(call_count, 3)
        self.assertEqual(retry_delays, [0.5, 1.0])

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_errors_are_mapped_without_model_fallback(self):
        from .gemini_service import GeminiService, GeminiServiceError

        class GeminiApiError(Exception):
            def __init__(self, code):
                self.code = code

        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.side_effect = GeminiApiError(429)
            with self.assertRaises(GeminiServiceError) as raised:
                GeminiService().transcribe_audio(
                    audio_bytes=b"\x1aE\xdf\xa3audio",
                    mime_type="audio/webm",
                )

        self.assertEqual(raised.exception.kind, "rate_limited")
        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(client_class.return_value.models.generate_content.call_count, 1)

    @override_settings(GEMINI_API_KEY="test-key")
    def test_gemini_rejects_malformed_structured_image_response(self):
        from .gemini_service import GeminiService, GeminiServiceError

        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.return_value.text = "not json"
            with self.assertRaises(GeminiServiceError) as raised:
                GeminiService().analyze_image(
                    image_bytes=b"image",
                    mime_type="image/png",
                    catalog=[],
                    purpose="donation",
                )
        self.assertEqual(raised.exception.kind, "invalid_response")

    def test_image_analysis_reports_gemini_unavailability_and_rejects_bad_uploads(self):
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="blue").save(image_buffer, format="PNG")
        self.client.force_authenticate(user=self.donor)
        from .gemini_service import GeminiServiceError

        with patch(
            "donations.views.GeminiService.analyze_image",
            side_effect=GeminiServiceError("unavailable", "Gemini is temporarily unavailable.", 503),
        ):
            unavailable = self.client.post(
                "/api/donations/analyze-image/",
                {"image": SimpleUploadedFile("item.png", image_buffer.getvalue(), content_type="image/png")},
                format="multipart",
            )
        self.assertEqual(unavailable.status_code, 503)
        self.assertIn("Gemini is temporarily unavailable", unavailable.data["detail"])

        invalid = self.client.post(
            "/api/donations/analyze-image/",
            {"image": SimpleUploadedFile("item.gif", b"not an image", content_type="image/gif")},
            format="multipart",
        )
        self.assertEqual(invalid.status_code, 400)
        oversized = self.client.post(
            "/api/donations/analyze-image/",
            {
                "image": SimpleUploadedFile(
                    "large.png",
                    b"x" * (5 * 1024 * 1024 + 1),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )
        self.assertEqual(oversized.status_code, 400)

    def test_audio_transcription_requires_auth_validates_audio_and_preserves_role_access(self):
        payload = b"\x1aE\xdf\xa3audio payload"
        def request_data():
            return {
                "audio": SimpleUploadedFile("voice.webm", payload, content_type="audio/webm;codecs=opus"),
                "duration_ms": "1200",
            }

        self.client.force_authenticate(user=None)
        unauthorized = self.client.post("/api/voice/transcribe/", request_data(), format="multipart")
        self.assertEqual(unauthorized.status_code, 403)

        self.client.force_authenticate(user=self.donor)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.transcribe_audio.return_value = "Donate five bags."
            response = self.client.post("/api/voice/transcribe/", request_data(), format="multipart")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"transcript": "Donate five bags."})
        self.assertEqual(service_class.return_value.transcribe_audio.call_args.kwargs["mime_type"], "audio/webm")
        self.assertEqual(service_class.return_value.transcribe_audio.call_args.kwargs["audio_bytes"], payload)

        self.client.force_authenticate(user=self.ngo_user)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.transcribe_audio.return_value = "We need food."
            response = self.client.post("/api/voice/transcribe/", {
                "audio": SimpleUploadedFile("request.webm", payload, content_type="audio/webm"),
                "duration_ms": "1000",
            }, format="multipart")
        self.assertEqual(response.status_code, 200)

        invalid_type = self.client.post("/api/voice/transcribe/", {
            "audio": SimpleUploadedFile("voice.wav", b"not audio", content_type="audio/wav"),
            "duration_ms": "1000",
        }, format="multipart")
        self.assertEqual(invalid_type.status_code, 400)
        too_long = self.client.post("/api/voice/transcribe/", {
            "audio": SimpleUploadedFile("voice.webm", payload, content_type="audio/webm"),
            "duration_ms": "45001",
        }, format="multipart")
        self.assertEqual(too_long.status_code, 400)
        empty = self.client.post("/api/voice/transcribe/", {
            "audio": SimpleUploadedFile("voice.webm", b"", content_type="audio/webm"),
            "duration_ms": "1000",
        }, format="multipart")
        self.assertEqual(empty.status_code, 400)
        unsupported = self.client.post("/api/voice/transcribe/", {
            "audio": SimpleUploadedFile("voice.xyz", payload, content_type="audio/unknown"),
            "duration_ms": "1000",
        }, format="multipart")
        self.assertEqual(unsupported.status_code, 400)
        oversized = self.client.post("/api/voice/transcribe/", {
            "audio": SimpleUploadedFile(
                "voice.webm",
                b"\x1aE\xdf\xa3" + b"x" * (8 * 1024 * 1024),
                content_type="audio/webm",
            ),
            "duration_ms": "1000",
        }, format="multipart")
        self.assertEqual(oversized.status_code, 400)

    def test_audio_transcription_reports_empty_speech_and_service_unavailability(self):
        payload = b"\x1aE\xdf\xa3audio payload"
        def request_data():
            return {
                "audio": SimpleUploadedFile("voice.webm", payload, content_type="audio/webm"),
                "duration_ms": "1000",
            }

        self.client.force_authenticate(user=self.donor)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.transcribe_audio.return_value = ""
            empty = self.client.post("/api/voice/transcribe/", request_data(), format="multipart")
        self.assertEqual(empty.status_code, 422)

        from .gemini_service import GeminiServiceError
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.transcribe_audio.side_effect = GeminiServiceError(
                "timeout", "Transcription timed out.", 504
            )
            unavailable = self.client.post("/api/voice/transcribe/", request_data(), format="multipart")
        self.assertEqual(unavailable.status_code, 504)
        self.assertIn("timed out", unavailable.data["detail"])

    def test_voice_form_extraction_uses_active_catalog_and_authenticated_role(self):
        self.client.force_authenticate(user=self.donor)
        fields = {
            "catalog_item": self.item.id,
            "category": self.category.id,
            "custom_item_name": "",
            "quantity": 5,
            "unit": self.item.unit,
            "details": "For school use.",
            "location": "",
        }
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.extract_form_fields.return_value = fields
            response = self.client.post(
                "/api/voice/extract-form/",
                {"transcript": "I want to donate five bags of rice."},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["fields"], fields)
        call = service_class.return_value.extract_form_fields.call_args.kwargs
        self.assertEqual(call["role"], User.Role.DONOR)
        self.assertEqual(call["catalog"][0]["id"], self.item.id)

        self.client.force_authenticate(user=self.ngo_user)
        with patch("donations.views.GeminiService") as service_class:
            service_class.return_value.extract_form_fields.return_value = fields
            ngo_response = self.client.post(
                "/api/voice/extract-form/",
                {"transcript": "We need five bags of rice."},
                format="json",
            )
        self.assertEqual(ngo_response.status_code, 200)
        self.assertEqual(
            service_class.return_value.extract_form_fields.call_args.kwargs["role"],
            User.Role.NGO,
        )

        invalid = self.client.post("/api/voice/extract-form/", {"transcript": " "}, format="json")
        self.assertEqual(invalid.status_code, 400)

    def test_local_image_analysis_maps_multiple_known_objects_conservatively(self):
        image_buffer = BytesIO()
        Image.new("RGB", (32, 24), color="white").save(image_buffer, format="PNG")

        class Scalar:
            def __init__(self, value):
                self.value = value

            def item(self):
                return self.value

        class Coordinates:
            def __init__(self, values):
                self.values = values

            def __getitem__(self, index):
                return self

            def tolist(self):
                return self.values

        def box(class_id, confidence, coords):
            return SimpleNamespace(
                cls=Scalar(class_id),
                conf=Scalar(confidence),
                xyxy=Coordinates(coords),
            )

        model = SimpleNamespace(
            predict=lambda **kwargs: [
                SimpleNamespace(
                    boxes=[
                        box(0, 0.81, [1, 2, 10, 12]),
                        box(0, 0.72, [14, 2, 24, 12]),
                        box(0, 0.42, [4, 4, 18, 19]),
                    ],
                    names={0: "chair"},
                )
            ]
        )
        furniture_category, _ = CatalogCategory.objects.get_or_create(name="Furniture")
        chairs, _ = CatalogItem.objects.get_or_create(
            category=furniture_category,
            name="Chairs",
            defaults={"unit": "pieces"},
        )
        catalog = [{
            "id": chairs.id,
            "name": chairs.name,
            "category_id": furniture_category.id,
            "category_name": furniture_category.name,
        }]

        with (
            override_settings(YOLO26_CONFIDENCE_THRESHOLD=0.55),
            patch("donations.local_image_analysis._MODEL", model),
        ):
            result = analyze_local_image(
                image_bytes=image_buffer.getvalue(),
                mime_type="image/png",
                catalog=catalog,
            )

        self.assertEqual(result["model"], "yolo26n")
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual(item["catalog_item"], chairs.id)
        self.assertEqual(item["category"], furniture_category.id)
        self.assertEqual(item["item_name"], "Chairs")
        self.assertEqual(item["quantity"], 2)
        self.assertIsNone(item["unit"])
        self.assertEqual(item["condition"], "Not assessed")
        self.assertEqual(len(item["bounding_boxes"]), 2)
        self.assertEqual([entry["label"] for entry in result["detected_objects"]], ["chair", "chair"])
        self.assertEqual(result["detected_objects"][0]["confidence"], 0.81)

    def test_local_image_analysis_handles_unmapped_and_invalid_images(self):
        class Scalar:
            def item(self):
                return 0

        class Coordinates:
            def __getitem__(self, index):
                return self

            def tolist(self):
                return [0, 0, 10, 10]

        model = SimpleNamespace(
            predict=lambda **kwargs: [
                SimpleNamespace(
                    boxes=[SimpleNamespace(cls=Scalar(), conf=SimpleNamespace(item=lambda: 0.9), xyxy=Coordinates())],
                    names={0: "person"},
                )
            ]
        )
        image_buffer = BytesIO()
        Image.new("RGB", (8, 8), color="white").save(image_buffer, format="PNG")
        with (
            override_settings(YOLO26_CONFIDENCE_THRESHOLD=0.55),
            patch("donations.local_image_analysis._MODEL", model),
        ):
            result = analyze_local_image(
                image_bytes=image_buffer.getvalue(),
                mime_type="image/png",
                catalog=[],
            )
        self.assertEqual(result["items"], [])
        self.assertEqual(result["detected_objects"][0]["label"], "person")
        self.assertFalse(result["detected_objects"][0]["category_mapped"])

        with self.assertRaises(LocalImageAnalysisError) as corrupted:
            analyze_local_image(image_bytes=b"not an image", mime_type="image/jpeg", catalog=[])
        self.assertEqual(corrupted.exception.kind, "invalid_image")

        with self.assertRaises(LocalImageAnalysisError) as unsupported:
            analyze_local_image(image_bytes=b"image", mime_type="image/webp", catalog=[])
        self.assertEqual(unsupported.exception.kind, "invalid_image")

    def test_donation_inventory_exposes_match_and_handover_statuses(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.get("/api/donations/")
        self.assertEqual(response.data["results"][0]["allocation_status"], "AVAILABLE")

        match = DonationMatch.objects.create(
            donation=self.donation,
            ngo_request=self.request,
            quantity=3,
            status=DonationMatch.Status.REQUESTED,
        )
        response = self.client.get("/api/donations/")
        self.assertEqual(response.data["results"][0]["allocation_status"], "AWAITING_RESPONSE")

        match.status = DonationMatch.Status.COMPLETED
        match.save(update_fields=["status"])
        response = self.client.get("/api/donations/")
        self.assertEqual(response.data["results"][0]["allocation_status"], "PARTIALLY_MATCHED")

        match.quantity = 10
        match.save(update_fields=["quantity"])
        response = self.client.get("/api/donations/")
        self.assertEqual(response.data["results"][0]["allocation_status"], "COMPLETED")

    def test_matching_is_catalog_compatible_and_quantity_bounded(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 6},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.donation.refresh_from_db()
        self.request.refresh_from_db()
        self.assertEqual(self.donation.available_quantity, 4)
        self.assertEqual(self.request.remaining_quantity, 7)
        self.assertEqual(self.request.available_to_match, 1)
        self.assertEqual(self.request.received_quantity, 0)
        self.assertEqual(self.request.status, NgoRequest.Status.OPEN)

        response = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_ngo_can_request_a_published_donation_and_donor_can_accept(self):
        self.client.force_authenticate(user=self.ngo_user)
        discovery = self.client.get("/api/ngo/available-donations/")
        self.assertEqual(discovery.status_code, 200)
        candidate = discovery.data["results"][0]
        self.assertEqual(candidate["donation"]["id"], self.donation.id)
        self.assertEqual(candidate["donation"]["available_quantity"], 10)

        response = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 3},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        match_id = response.data["id"]
        self.assertEqual(response.data["status"], DonationMatch.Status.REQUESTED)

        self.donation.refresh_from_db()
        self.request.refresh_from_db()
        self.assertEqual(self.donation.available_quantity, 7)
        self.assertEqual(self.request.allocated_quantity, 3)
        self.assertEqual(self.request.available_to_match, 4)
        self.assertEqual(self.request.received_quantity, 0)
        self.assertEqual(self.request.remaining_quantity, 7)
        self.assertEqual(
            self.client.get("/api/ngo/available-donations/").data["results"],
            [],
        )
        duplicate = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 1},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)

        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            f"/api/matches/{match_id}/respond/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], DonationMatch.Status.MATCHED)
        self.request.refresh_from_db()
        self.assertEqual(self.request.received_quantity, 0)
        self.assertEqual(
            UserNotification.objects.filter(
                user=self.ngo_user,
                notification_type="DONATION_REQUEST_ACCEPTED",
                related_id=match_id,
            ).count(),
            1,
        )

    def test_newly_published_donation_is_discoverable_by_matching_ngo(self):
        self.client.force_authenticate(user=self.donor)
        published = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 2,
                "unit": "kg",
                "location": "Donor collection point",
                "notes": "",
            },
            format="json",
        )
        self.assertEqual(published.status_code, 201)
        self.assertFalse(published.data["image"])

        self.client.force_authenticate(user=self.ngo_user)
        discovery = self.client.get("/api/ngo/available-donations/")
        self.assertEqual(discovery.status_code, 200)
        new_candidate = next(
            candidate for candidate in discovery.data["results"]
            if candidate["donation"]["id"] == published.data["id"]
        )
        self.assertEqual(new_candidate["request"]["id"], self.request.id)
        self.assertEqual(new_candidate["donation"]["available_quantity"], 2)

    def test_declined_donation_request_releases_quantity_and_is_visible_again(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 4},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            f"/api/matches/{response.data['id']}/respond/",
            {"decision": "decline"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], DonationMatch.Status.CANCELLED)
        self.donation.refresh_from_db()
        self.request.refresh_from_db()
        self.assertEqual(self.donation.available_quantity, 10)
        self.assertEqual(self.request.available_to_match, 7)
        self.assertEqual(self.request.received_quantity, 0)

        self.client.force_authenticate(user=self.ngo_user)
        discovery = self.client.get("/api/ngo/available-donations/")
        self.assertEqual(len(discovery.data["results"]), 1)

    def test_donation_opportunities_and_requests_are_role_and_ngo_scoped(self):
        other_user = User.objects.create_user(
            email="second-ngo@example.test",
            password="Strong!Password123",
            name="Second contact",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        other_ngo = NgoProfile.objects.create(
            user=other_user,
            organization_name="Second NGO",
            contact_person_name="Second contact",
        )
        other_request = NgoRequest.objects.create(
            ngo=other_ngo,
            catalog_item=self.item,
            quantity=5,
            unit="kg",
            location="Pune",
        )
        self.client.force_authenticate(user=self.donor)
        self.assertEqual(self.client.get("/api/ngo/available-donations/").status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/matches/request/",
                {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 1},
                format="json",
            ).status_code,
            403,
        )

        self.client.force_authenticate(user=other_user)
        response = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(DonationMatch.objects.filter(ngo_request=other_request).exists())

    def test_ngo_donation_request_cannot_exceed_available_quantity(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 8},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(DonationMatch.objects.count(), 0)

    def test_match_summary_is_scoped_to_the_current_participant(self):
        DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=2)
        self.client.force_authenticate(user=self.donor)
        summary = self.client.get("/api/matches/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data, {"total": 1, "completed": 0, "pending": 1})

        self.client.force_authenticate(user=self.other_donor)
        other_summary = self.client.get("/api/matches/summary/")
        self.assertEqual(other_summary.status_code, 200)
        self.assertEqual(other_summary.data["total"], 0)

    def test_donor_dashboard_reports_real_available_and_pending_donation_stats(self):
        DonationMatch.objects.create(
            donation=self.donation,
            ngo_request=self.request,
            quantity=2,
            status=DonationMatch.Status.REQUESTED,
        )
        self.client.force_authenticate(user=self.donor)
        response = self.client.get("/api/donor/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["donation_count"], 1)
        self.assertEqual(response.data["active_donation_count"], 1)
        self.assertEqual(response.data["pending_match_count"], 1)
        self.assertEqual(response.data["quantity_by_unit"], [{
            "unit": "kg",
            "total": 10,
            "matched": 2,
            "available": 8,
        }])

    def test_ngo_dashboard_separates_pending_and_completed_matches(self):
        DonationMatch.objects.create(
            donation=self.donation,
            ngo_request=self.request,
            quantity=2,
            status=DonationMatch.Status.REQUESTED,
        )
        completed_donation = Donation.objects.create(
            donor=self.donor_profile,
            catalog_item=self.item,
            quantity=3,
            unit="kg",
            location="Donor home",
        )
        DonationMatch.objects.create(
            donation=completed_donation,
            ngo_request=self.request,
            quantity=3,
            status=DonationMatch.Status.COMPLETED,
        )
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.get("/api/ngo/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["pending_matches"], 1)
        self.assertEqual(response.data["completed_donations"], 1)
        self.assertEqual(response.data["received_by_unit"], [{"unit": "kg", "quantity": 3}])

    def test_matching_rejects_incompatible_units_and_accepts_matching_custom_units(self):
        pieces_request = NgoRequest.objects.create(
            ngo=self.ngo,
            catalog_item=self.item,
            quantity=5,
            unit="pieces",
            location="Pune",
        )
        self.client.force_authenticate(user=self.donor)
        incompatible = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": pieces_request.id, "quantity": 1},
            format="json",
        )
        self.assertEqual(incompatible.status_code, 400)

        self.donation.unit = "other"
        self.donation.custom_unit = "Bags"
        self.donation.save(update_fields=["unit", "custom_unit"])
        self.request.unit = "other"
        self.request.custom_unit = "bags"
        self.request.save(update_fields=["unit", "custom_unit"])
        compatible = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 1},
            format="json",
        )
        self.assertEqual(compatible.status_code, 201)

    def test_match_retries_with_same_idempotency_key_do_not_allocate_twice(self):
        self.client.force_authenticate(user=self.donor)
        key = "c11b06a3-5407-4a02-8f9b-e4b72b4a9a19"
        response = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 3},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(response.status_code, 201)
        match_id = response.data["id"]

        retry = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 3},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.data["id"], match_id)
        self.assertEqual(DonationMatch.objects.filter(donation=self.donation).count(), 1)
        self.assertEqual(
            UserNotification.objects.filter(
                notification_type="DONATION_MATCHED",
                related_type="match",
                related_id=match_id,
            ).count(),
            2,
        )
        self.donation.refresh_from_db()
        self.request.refresh_from_db()
        self.assertEqual(self.donation.available_quantity, 7)
        self.assertEqual(self.request.remaining_quantity, 7)
        self.assertEqual(self.request.available_to_match, 4)

        conflict = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 4},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(conflict.status_code, 409)

    def test_request_is_fulfilled_only_after_pickup_completion(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/matches/request/",
            {"donation_id": self.donation.id, "request_id": self.request.id, "quantity": 7},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], DonationMatch.Status.REQUESTED)
        self.request.refresh_from_db()
        self.assertEqual(self.request.status, NgoRequest.Status.OPEN)
        self.assertEqual(self.request.allocated_quantity, 7)
        self.assertEqual(self.request.received_quantity, 0)

        self.client.force_authenticate(user=self.donor)
        accepted = self.client.post(
            f"/api/matches/{response.data['id']}/respond/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], DonationMatch.Status.MATCHED)

        discovery = self.client.get("/api/ngos/discovery/")
        self.assertEqual(discovery.status_code, 200)
        self.assertEqual(discovery.data["requests"], [])

        match = DonationMatch.objects.get(pk=response.data["id"])
        self.client.force_authenticate(user=self.ngo_user)
        pickup = self.client.post(
            "/api/pickups/",
            {
                "match": match.id,
                "scheduled_for": "2030-01-01T10:00:00Z",
                "street_address": "22 Care Street",
                "city": "Pune",
                "state": "Maharashtra",
                "pin_code": "411001",
            },
            format="json",
        )
        self.assertEqual(pickup.status_code, 201)
        self.client.patch(f"/api/pickups/{pickup.data['id']}/", {"status": "CONFIRMED"}, format="json")
        self.client.force_authenticate(user=self.donor)
        unauthorized_proof = self.client.post(
            f"/api/pickups/{pickup.data['id']}/delivery-proof/",
            {"image": self._image_upload("unauthorized.png")},
            format="multipart",
        )
        self.assertEqual(unauthorized_proof.status_code, 403)
        self.client.force_authenticate(user=self.ngo_user)
        submitted = self.client.post(
            f"/api/pickups/{pickup.data['id']}/delivery-proof/",
            {"image": self._image_upload("proof.png")},
            format="multipart",
        )
        self.assertEqual(submitted.status_code, 201)
        self.client.force_authenticate(user=self.other_donor)
        unrelated = self.client.get(f"/api/pickups/{pickup.data['id']}/delivery-proof/")
        self.assertEqual(unrelated.status_code, 404)
        self.client.force_authenticate(user=self.donor)
        authorized = self.client.get(f"/api/pickups/{pickup.data['id']}/delivery-proof/")
        self.assertEqual(authorized.status_code, 200)
        self.assertEqual(authorized["Content-Type"], "image/png")
        list(authorized.streaming_content)
        authorized.close()
        completed = self.client.post(
            f"/api/pickups/{pickup.data['id']}/confirm-delivery/",
            {},
            format="json",
        )
        self.assertEqual(completed.status_code, 200)
        self.request.refresh_from_db()
        self.assertEqual(self.request.received_quantity, 7)
        self.assertEqual(self.request.remaining_quantity, 0)
        self.assertEqual(self.request.available_to_match, 0)
        self.assertEqual(self.request.status, NgoRequest.Status.FULFILLED)

    def test_invalid_match_idempotency_key_is_rejected(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 1},
            format="json",
            HTTP_IDEMPOTENCY_KEY="not-a-uuid",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(DonationMatch.objects.count(), 0)

    def test_completed_match_is_reported_as_received_not_open_allocation(self):
        match = DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=3, status=DonationMatch.Status.COMPLETED)
        self.request.refresh_from_db()
        self.assertEqual(self.request.received_quantity, 3)
        self.assertEqual(self.request.allocated_quantity, 3)
        self.assertEqual(self.request.remaining_quantity, 4)
        self.assertEqual(self.request.available_to_match, 4)

    def test_ngo_discovery_hides_unapproved_organizations(self):
        pending_user = User.objects.create_user(
            email="pending-ngo@example.test", password="Strong!Password123", name="Pending",
            role=User.Role.NGO, approval_status=User.ApprovalStatus.PENDING,
        )
        pending_ngo = NgoProfile.objects.create(user=pending_user, organization_name="Pending NGO", contact_person_name="Contact")
        NgoRequest.objects.create(ngo=pending_ngo, catalog_item=self.item, quantity=5, location="Pune")
        self.client.force_authenticate(user=self.donor)
        response = self.client.get("/api/ngos/discovery/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([entry["organization_name"] for entry in response.data["requests"]], ["Care NGO"])

    def test_other_ngo_cannot_cancel_another_organization_request(self):
        other_user = User.objects.create_user(
            email="second-ngo@example.test", password="Strong!Password123", name="Second",
            role=User.Role.NGO, approval_status=User.ApprovalStatus.APPROVED,
        )
        NgoProfile.objects.create(user=other_user, organization_name="Other NGO", contact_person_name="Second")
        self.client.force_authenticate(user=other_user)
        response = self.client.post(f"/api/ngo/requests/{self.request.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_approved_ngo_can_create_request_and_only_its_data_is_listed(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/ngo/requests/",
            {
                "catalog_item": self.item.id,
                "quantity": 4,
                "unit": "kg",
                "urgency": "HIGH",
                "location": "Pune",
                "needed_by": "2030-01-01",
                "notes": "",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        saved_request = NgoRequest.objects.get(pk=response.data["id"])
        self.assertEqual(saved_request.ngo, self.ngo)
        self.assertEqual(saved_request.catalog_item, self.item)
        self.assertEqual(saved_request.quantity, 4)
        self.assertEqual(saved_request.urgency, NgoRequest.Urgency.HIGH)
        self.assertEqual(saved_request.needed_by.isoformat(), "2030-01-01")
        self.assertEqual(saved_request.notes, "")
        self.assertEqual(response.data["remaining_quantity"], 4)
        self.assertEqual(response.data["available_to_match"], 4)
        self.assertEqual(response.data["allocated_quantity"], 0)
        self.assertEqual(response.data["received_quantity"], 0)
        self.assertEqual(response.data["organization_name"], "Care NGO")

    def test_ngo_address_is_scoped_and_can_be_selected_for_a_requirement(self):
        self.client.force_authenticate(user=self.ngo_user)
        address_response = self.client.post(
            "/api/ngo/addresses/",
            {
                "label": "Community centre",
                "house_number": "22",
                "building": "Care House",
                "street_address": "22 Care Street",
                "landmark": "Near the clinic",
                "city": "Pune",
                "district": "Pune",
                "state": "Maharashtra",
                "pin_code": "411001",
                "is_primary": True,
            },
            format="json",
        )
        self.assertEqual(address_response.status_code, 201)
        address = NgoAddress.objects.get(pk=address_response.data["id"])
        self.assertTrue(address.is_primary)
        self.assertEqual(address_response.data["building"], "Care House")
        self.assertEqual(address_response.data["district"], "Pune")
        self.assertIn("Near the clinic", address_response.data["full_address"])

        request_response = self.client.post(
            "/api/ngo/requests/",
            {
                "catalog_item": self.item.id,
                "quantity": 4,
                "unit": "kg",
                "urgency": "HIGH",
                "delivery_address": address.id,
                "needed_by": "2030-01-01",
            },
            format="json",
        )
        self.assertEqual(request_response.status_code, 201)
        self.assertEqual(request_response.data["location"], address.full_address)
        self.assertEqual(request_response.data["delivery_address_details"]["id"], address.id)

        other_user = User.objects.create_user(
            email="second-ngo@example.test", password="test-password-123", name="Second",
            role=User.Role.NGO, approval_status=User.ApprovalStatus.APPROVED,
        )
        NgoProfile.objects.create(user=other_user, organization_name="Other NGO", contact_person_name="Second")
        self.client.force_authenticate(user=other_user)
        forbidden = self.client.patch(
            f"/api/ngo/addresses/{address.id}/",
            {"label": "Changed by another NGO"},
            format="json",
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_editing_ngo_address_does_not_change_a_scheduled_pickup_snapshot(self):
        address = NgoAddress.objects.create(
            ngo=self.ngo,
            label="Centre",
            street_address="22 Care Street",
            city="Pune",
            state="Maharashtra",
            pin_code="411001",
            is_primary=True,
        )
        self.request.delivery_address = address
        self.request.location = address.full_address
        self.request.save(update_fields=["delivery_address", "location"])
        match = DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=2)
        self.client.force_authenticate(user=self.ngo_user)
        pickup = self.client.post(
            "/api/pickups/",
            {
                "match": match.id,
                "scheduled_for": "2030-01-01T10:00:00Z",
                "street_address": "9 Donor Road",
                "city": "Pune",
                "state": "Maharashtra",
                "pin_code": "411002",
            },
            format="json",
        )
        self.assertEqual(pickup.status_code, 201)
        self.client.patch(
            f"/api/ngo/addresses/{address.id}/",
            {"street_address": "99 New Centre Road"},
            format="json",
        )
        stored_pickup = self.client.get(f"/api/pickups/{pickup.data['id']}/")
        self.assertEqual(stored_pickup.data["street_address"], "9 Donor Road")
        self.assertEqual(stored_pickup.data["pin_code"], "411002")

    def test_notifications_are_private_and_mark_all_read_is_scoped(self):
        donor_notification = UserNotification.objects.create(
            user=self.donor,
            notification_type="DONATION_SUBMITTED",
            message="Donation created",
        )
        other_notification = UserNotification.objects.create(
            user=self.other_donor,
            notification_type="DONATION_SUBMITTED",
            message="Another donor's private notification",
        )
        self.client.force_authenticate(user=self.donor)
        response = self.client.get("/api/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["results"]], [donor_notification.id])

        read_all = self.client.post("/api/notifications/read-all/", {}, format="json")
        self.assertEqual(read_all.status_code, 200)
        donor_notification.refresh_from_db()
        other_notification.refresh_from_db()
        self.assertIsNotNone(donor_notification.read_at)
        self.assertIsNone(other_notification.read_at)

    def test_donation_submission_requires_unit_and_location_and_notifies_donor(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 2,
                "unit": "kg",
                "location": "Donor home",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["unit_label"], "kg")
        self.assertTrue(
            UserNotification.objects.filter(
                user=self.donor,
                notification_type="DONATION_SUBMITTED",
                related_id=response.data["id"],
            ).exists()
        )

    def test_custom_detailed_addresses_persist_on_donations_and_ngo_requirements(self):
        location_details = {
            "house_number": "12A",
            "building": "Sunrise Apartments",
            "street_address": "Lake Road",
            "area": "Koregaon Park",
            "landmark": "Near Market",
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "pin_code": "411001",
        }
        full_address = ", ".join(location_details.values())

        self.client.force_authenticate(user=self.donor)
        donation_response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 2,
                "unit": "kg",
                "location_details": location_details,
            },
            format="json",
        )
        self.assertEqual(donation_response.status_code, 201)
        donation = Donation.objects.get(pk=donation_response.data["id"])
        self.assertEqual(donation.location_details, location_details)
        self.assertEqual(donation.location, full_address)
        self.assertEqual(donation_response.data["location_details"], location_details)

        multipart_response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location_details": json.dumps(location_details),
                "image": self._image_upload("addressed-donation.png"),
            },
            format="multipart",
        )
        self.assertEqual(multipart_response.status_code, 201)
        self.assertEqual(multipart_response.data["location_details"], location_details)

        incomplete = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location_details": {"house_number": "12A"},
            },
            format="json",
        )
        self.assertEqual(incomplete.status_code, 400)

        self.client.force_authenticate(user=self.ngo_user)
        request_response = self.client.post(
            "/api/ngo/requests/",
            {
                "catalog_item": self.item.id,
                "quantity": 2,
                "unit": "kg",
                "location_details": location_details,
            },
            format="json",
        )
        self.assertEqual(request_response.status_code, 201)
        ngo_request = NgoRequest.objects.get(pk=request_response.data["id"])
        self.assertEqual(ngo_request.location_details, location_details)
        self.assertEqual(ngo_request.location, full_address)
        self.assertEqual(request_response.data["delivery_address_details"]["full_address"], full_address)
        self.assertEqual(request_response.data["delivery_address_details"]["district"], "Pune")

        match = DonationMatch.objects.create(
            donation=donation,
            ngo_request=ngo_request,
            quantity=1,
        )
        self.client.force_authenticate(user=self.donor)
        match_response = self.client.get(f"/api/matches/{match.id}/")
        self.assertEqual(match_response.status_code, 200)
        self.assertEqual(match_response.data["donation_location_details"]["landmark"], "Near Market")
        self.assertEqual(match_response.data["request_location_details"]["house_number"], "12A")
        self.assertEqual(match_response.data["request_location_details"]["full_address"], full_address)

    def test_donor_publish_with_map_autofill_location_and_coordinates(self):
        map_location_details = {
            "street_address": "MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin_code": "560 001",
            "country": "India",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "full_address": "MG Road, Bengaluru, Karnataka, 560 001, India",
        }
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 5,
                "unit": "kg",
                "location_details": map_location_details,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        donation = Donation.objects.get(pk=response.data["id"])
        self.assertEqual(donation.location_details["pin_code"], "560001")
        self.assertEqual(donation.location_details["latitude"], 12.9716)
        self.assertEqual(donation.location_details["longitude"], 77.5946)
        self.assertIn("MG Road", donation.location)
        self.assertIn("Bengaluru", donation.location)

    def test_donor_publish_with_map_autofill_multipart_image(self):
        map_location_details = {
            "street_address": "JM Road",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411005",
            "latitude": 18.5204,
            "longitude": 73.8567,
        }
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 3,
                "unit": "kg",
                "location_details": json.dumps(map_location_details),
                "image": self._image_upload("map-donation.png"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201)
        donation = Donation.objects.get(pk=response.data["id"])
        self.assertEqual(donation.location_details["pin_code"], "411005")
        self.assertEqual(donation.location_details["latitude"], 18.5204)
        self.assertTrue(donation.image.name.endswith(".png"))

    def test_ngo_publish_with_map_autofill_location_and_coordinates(self):
        map_location_details = {
            "street_address": "FC Road",
            "area": "Shivajinagar",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411004",
            "country": "India",
            "latitude": 18.5314,
            "longitude": 73.8446,
        }
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/ngo/requests/",
            {
                "catalog_item": self.item.id,
                "quantity": 4,
                "unit": "kg",
                "location_details": map_location_details,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        ngo_request = NgoRequest.objects.get(pk=response.data["id"])
        self.assertEqual(ngo_request.location_details["pin_code"], "411004")
        self.assertEqual(ngo_request.location_details["latitude"], 18.5314)
        self.assertEqual(ngo_request.location_details["longitude"], 73.8446)
        self.assertIn("FC Road", ngo_request.location)

    def test_map_autofill_validation_rules(self):
        self.client.force_authenticate(user=self.donor)
        res_pin = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location_details": {
                    "street_address": "Main St",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "pin_code": "123",
                },
            },
            format="json",
        )
        self.assertEqual(res_pin.status_code, 400)
        self.assertIn("pin_code", res_pin.data["location_details"])

        res_lat = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location_details": {
                    "street_address": "Main St",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "pin_code": "411001",
                    "latitude": 95.0,
                    "longitude": 73.0,
                },
            },
            format="json",
        )
        self.assertEqual(res_lat.status_code, 400)
        self.assertIn("latitude", res_lat.data["location_details"])

        res_state = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location_details": {
                    "street_address": "Main St",
                    "city": "Pune",
                    "pin_code": "411001",
                },
            },
            format="json",
        )
        self.assertEqual(res_state.status_code, 400)
        self.assertIn("state", res_state.data["location_details"])

    def test_request_creation_rejects_invalid_item_and_priority(self):
        self.client.force_authenticate(user=self.ngo_user)
        invalid_item = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": 999999, "quantity": 2, "urgency": "NORMAL", "location": "Pune"},
            format="json",
        )
        self.assertEqual(invalid_item.status_code, 400)

        invalid_priority = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": self.item.id, "quantity": 2, "unit": "kg", "urgency": "CRITICAL", "location": "Pune"},
            format="json",
        )
        self.assertEqual(invalid_priority.status_code, 400)
        self.assertEqual(NgoRequest.objects.filter(ngo=self.ngo).count(), 1)

    def test_only_approved_ngo_can_create_requests(self):
        existing_requests = NgoRequest.objects.filter(ngo=self.ngo).count()
        self.client.force_authenticate(user=None)
        unauthenticated = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": self.item.id, "quantity": 1, "location": "Pune"},
            format="json",
        )
        self.assertIn(unauthenticated.status_code, (401, 403))

        self.client.force_authenticate(user=self.donor)
        wrong_role = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": self.item.id, "quantity": 1, "location": "Pune"},
            format="json",
        )
        self.assertEqual(wrong_role.status_code, 403)

        pending_user = User.objects.create_user(
            email="pending-ngo@example.test",
            password="Strong!Password123",
            name="Pending NGO",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.PENDING,
        )
        NgoProfile.objects.create(user=pending_user, organization_name="Pending NGO", contact_person_name="Pending NGO")
        self.client.force_authenticate(user=pending_user)
        pending = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": self.item.id, "quantity": 1, "location": "Pune"},
            format="json",
        )
        self.assertEqual(pending.status_code, 403)
        self.assertEqual(NgoRequest.objects.filter(ngo=self.ngo).count(), existing_requests)

    def test_ngo_request_rejects_zero_quantity(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/ngo/requests/",
            {"catalog_item": self.item.id, "quantity": 0, "location": "Pune"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(NgoRequest.objects.filter(ngo=self.ngo, quantity=0).exists())

    def test_ngo_can_edit_its_open_request_but_not_another_organizations_request(self):
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.patch(
            f"/api/ngo/requests/{self.request.id}/",
            {"quantity": 9, "notes": "Updated need"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["quantity"], 9)
        self.assertEqual(response.data["notes"], "Updated need")

        other_user = User.objects.create_user(
            email="second-ngo@example.test",
            password="Strong!Password123",
            name="Second",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        NgoProfile.objects.create(user=other_user, organization_name="Other NGO", contact_person_name="Second")
        self.client.force_authenticate(user=other_user)
        response = self.client.patch(
            f"/api/ngo/requests/{self.request.id}/",
            {"notes": "Unauthorized change"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_request_edits_preserve_existing_allocations_and_catalog_compatibility(self):
        DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=3)
        self.client.force_authenticate(user=self.ngo_user)

        response = self.client.patch(
            f"/api/ngo/requests/{self.request.id}/",
            {"quantity": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

        other_item = CatalogItem.objects.create(category=self.category, name="Beans", unit="kg")
        response = self.client.patch(
            f"/api/ngo/requests/{self.request.id}/",
            {"catalog_item": other_item.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.patch(
            f"/api/ngo/requests/{self.request.id}/",
            {"unit": "pieces"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.request.refresh_from_db()
        self.assertEqual(self.request.catalog_item_id, self.item.id)
        self.assertEqual(self.request.allocated_quantity, 3)

    def test_donation_catalog_item_and_unit_cannot_change_after_commitment(self):
        DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=3)
        self.client.force_authenticate(user=self.donor)
        other_item = CatalogItem.objects.create(category=self.category, name="Beans", unit="kg")

        for payload in ({"catalog_item": other_item.id}, {"unit": "pieces"}):
            response = self.client.patch(
                f"/api/donations/{self.donation.id}/",
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, 400)

        self.donation.refresh_from_db()
        self.assertEqual(self.donation.catalog_item_id, self.item.id)
        self.assertEqual(self.donation.unit, "kg")

    def test_active_request_cannot_be_cancelled_with_donor_commitments(self):
        self.client.force_authenticate(user=self.donor)
        self.client.post(
            f"/api/donations/{self.donation.id}/match/",
            {"request_id": self.request.id, "quantity": 3},
            format="json",
        )
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(f"/api/ngo/requests/{self.request.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.request.refresh_from_db()
        self.assertEqual(self.request.status, NgoRequest.Status.OPEN)

    def test_pickup_lifecycle_records_completion(self):
        match = DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=3)
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            "/api/pickups/",
            {
                "match": match.id,
                "scheduled_for": "2030-01-01T10:00:00Z",
                "street_address": "22 Care Street",
                "city": "Pune",
                "state": "Maharashtra",
                "pin_code": "411001",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        pickup_id = response.data["id"]
        self.client.force_authenticate(user=self.donor)
        donation_response = self.client.get(f"/api/donations/{self.donation.id}/")
        self.assertEqual(donation_response.data["allocation_status"], "AWAITING_PICKUP")
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.patch(f"/api/pickups/{pickup_id}/", {"status": "CONFIRMED"}, format="json")
        self.assertEqual(response.status_code, 200)
        completed_early = self.client.patch(f"/api/pickups/{pickup_id}/", {"status": "COMPLETED"}, format="json")
        self.assertEqual(completed_early.status_code, 400)
        self.assertEqual(DonationMatch.objects.get(pk=match.pk).status, DonationMatch.Status.PICKUP_SCHEDULED)

        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post(
            f"/api/pickups/{pickup_id}/delivery-proof/",
            {"image": self._image_upload("delivery.webp", "WEBP")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201)
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(f"/api/pickups/{pickup_id}/confirm-delivery/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.request.refresh_from_db()
        self.assertEqual(self.request.received_quantity, 3)
        self.assertEqual(self.request.remaining_quantity, 4)
        self.assertEqual(self.request.status, NgoRequest.Status.PARTIALLY_FULFILLED)
        self.client.force_authenticate(user=self.donor)
        donation_response = self.client.get(f"/api/donations/{self.donation.id}/")
        self.assertEqual(donation_response.data["allocation_status"], "PICKED_UP")

    def test_cancelling_match_releases_allocation(self):
        match = DonationMatch.objects.create(donation=self.donation, ngo_request=self.request, quantity=3)
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(f"/api/matches/{match.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.donation.refresh_from_db()
        self.request.refresh_from_db()
        self.assertEqual(self.donation.available_quantity, 10)
        self.assertEqual(self.request.remaining_quantity, 7)
        self.assertEqual(self.request.status, NgoRequest.Status.OPEN)

    def test_image_upload_rejects_non_image_content(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_authenticate(user=self.donor)
        upload = SimpleUploadedFile("fake.jpg", b"not really an image", content_type="image/jpeg")
        response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 1,
                "unit": "kg",
                "location": "Donor home",
                "image": upload,
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)

    def test_donation_image_upload_is_saved_and_exposed_as_media_url(self):
        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            "/api/donations/",
            {
                "catalog_item": self.item.id,
                "quantity": 2,
                "unit": "kg",
                "location": "Donor home",
                "image": self._image_upload("donation.png"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201)
        donation = Donation.objects.get(pk=response.data["id"])
        self.assertTrue(donation.image.name.startswith(f"donations/{self.donor_profile.id}/"))
        self.assertTrue(donation.image.storage.exists(donation.image.name))
        self.assertTrue(response.data["image"].endswith(f"/media/{donation.image.name}"))

    @staticmethod
    def _image_upload(filename, image_format="PNG"):
        image_bytes = BytesIO()
        Image.new("RGB", (4, 4), color="purple").save(image_bytes, format=image_format)
        content_type = {"PNG": "image/png", "WEBP": "image/webp"}[image_format]
        return SimpleUploadedFile(filename, image_bytes.getvalue(), content_type=content_type)

    def test_zero_quantity_is_rejected_by_database_constraint(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            Donation.objects.create(donor=self.donor_profile, catalog_item=self.item, quantity=0)

    def test_donors_can_manage_private_multiple_addresses_and_defaults(self):
        self.client.force_authenticate(user=self.donor)
        first = self.client.post("/api/donor/addresses/", {
            "label": "Home",
            "contact_name": "Donor",
            "phone": "9876543210",
            "house_number": "12A",
            "building": "12A",
            "street_address": "North Road",
            "area": "Central",
            "landmark": "Near Park",
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "pin_code": "411001",
            "country": "India",
            "is_default": True,
        }, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["house_number"], "12A")
        self.assertEqual(first.data["landmark"], "Near Park")
        self.assertEqual(first.data["district"], "Pune")
        self.assertIn("Near Park", first.data["full_address"])
        second = self.client.post("/api/donor/addresses/", {
            "label": "Warehouse",
            "contact_name": "Donor",
            "phone": "9876543210",
            "street_address": "Market Road",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411002",
            "country": "India",
            "is_default": True,
        }, format="json")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(DonorAddress.objects.filter(donor=self.donor_profile, is_default=True).count(), 1)
        self.assertFalse(DonorAddress.objects.get(pk=first.data["id"]).is_default)
        self.assertEqual(self.client.patch(
            f"/api/donor/addresses/{first.data['id']}/",
            {"street_address": "Updated Road"},
            format="json",
        ).status_code, 200)

        self.client.force_authenticate(user=self.other_donor)
        self.assertEqual(self.client.get("/api/donor/addresses/").data["count"], 0)
        self.assertEqual(self.client.patch(
            f"/api/donor/addresses/{first.data['id']}/",
            {"street_address": "Private"},
            format="json",
        ).status_code, 404)

    def test_donation_uses_only_the_donors_selected_saved_address(self):
        address = DonorAddress.objects.create(
            donor=self.donor_profile,
            label="Home",
            contact_name="Donor",
            phone="9876543210",
            street_address="North Road",
            city="Pune",
            state="Maharashtra",
            pin_code="411001",
            is_default=True,
        )
        self.client.force_authenticate(user=self.donor)
        response = self.client.post("/api/donations/", {
            "catalog_item": self.item.id,
            "quantity": 3,
            "unit": "kg",
            "donor_address": address.id,
            "location": address.full_address,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["donor_address"], address.id)
        self.assertEqual(response.data["location"], address.full_address)

        self.client.force_authenticate(user=self.other_donor)
        rejected = self.client.post("/api/donations/", {
            "catalog_item": self.item.id,
            "quantity": 1,
            "unit": "kg",
            "donor_address": address.id,
        }, format="json")
        self.assertEqual(rejected.status_code, 400)

    def test_ngo_locations_are_owned_and_selected_on_requirements(self):
        first = self.client
        first.force_authenticate(user=self.ngo_user)
        branch = first.post("/api/ngo/addresses/", {
            "label": "West Branch",
            "location_type": "BRANCH_OFFICE",
            "contact_name": "Branch contact",
            "phone": "9876543210",
            "house_number": "22",
            "building": "Care House",
            "street_address": "West Road",
            "area": "West",
            "landmark": "Near the clinic",
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "pin_code": "411003",
            "country": "India",
            "instructions": "Use the side entrance",
            "is_primary": True,
        }, format="json")
        self.assertEqual(branch.status_code, 201)
        self.assertEqual(self.ngo_user.approval_status, User.ApprovalStatus.APPROVED)
        requirement = first.post("/api/ngo/requests/", {
            "catalog_item": self.item.id,
            "quantity": 5,
            "unit": "kg",
            "delivery_address": branch.data["id"],
            "urgency": "NORMAL",
        }, format="json")
        self.assertEqual(requirement.status_code, 201)
        self.assertEqual(requirement.data["delivery_address_details"]["label"], "West Branch")
        self.assertIn("West Road", requirement.data["location"])

        other_ngo_user = User.objects.create_user(
            email="other-ngo@example.test",
            password="SecurePass123!",
            name="Other NGO",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        NgoProfile.objects.create(
            user=other_ngo_user,
            organization_name="Other NGO",
            contact_person_name="Other contact",
        )
        self.client.force_authenticate(user=other_ngo_user)
        self.assertEqual(self.client.get("/api/ngo/addresses/").data["count"], 0)

    def test_pickup_keeps_both_agreed_location_snapshots_after_address_edits(self):
        donor_address = DonorAddress.objects.create(
            donor=self.donor_profile,
            label="Home",
            contact_name="Donor",
            phone="9876543210",
            building="12A",
            street_address="Donor Road",
            city="Pune",
            state="Maharashtra",
            pin_code="411001",
            is_default=True,
        )
        ngo_address = NgoAddress.objects.create(
            ngo=self.ngo,
            label="Distribution Centre",
            location_type=NgoAddress.LocationType.DISTRIBUTION_CENTRE,
            contact_name="NGO contact",
            phone="9876543211",
            street_address="NGO Road",
            city="Pune",
            state="Maharashtra",
            pin_code="411002",
            is_primary=True,
        )
        self.donation.donor_address = donor_address
        self.donation.save(update_fields=["donor_address"])
        self.request.delivery_address = ngo_address
        self.request.location = ngo_address.full_address
        self.request.save(update_fields=["delivery_address", "location"])
        match = DonationMatch.objects.create(
            donation=self.donation,
            ngo_request=self.request,
            quantity=2,
            status=DonationMatch.Status.MATCHED,
        )
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post("/api/pickups/", {
            "match": match.id,
            "scheduled_for": (timezone.now() + timedelta(days=2)).isoformat(),
            "street_address": "Submitted pickup road",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411001",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["donor_location_snapshot"]["full_address"], donor_address.full_address)
        self.assertEqual(response.data["ngo_location_snapshot"]["full_address"], ngo_address.full_address)

        donor_address.street_address = "Changed donor road"
        donor_address.save(update_fields=["street_address"])
        ngo_address.street_address = "Changed NGO road"
        ngo_address.save(update_fields=["street_address"])
        self.client.force_authenticate(user=self.donor)
        persisted = self.client.get(f"/api/pickups/{response.data['id']}/")
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(persisted.data["donor_location_snapshot"]["full_address"], "12A, Donor Road, Pune, Maharashtra, 411001, India")
        self.assertEqual(persisted.data["ngo_location_snapshot"]["full_address"], "NGO Road, Pune, Maharashtra, 411002, India")
        blocked_delete = self.client.delete(f"/api/donor/addresses/{donor_address.id}/")
        self.assertEqual(blocked_delete.status_code, 400)
        Pickup.objects.filter(pk=response.data["id"]).update(status=Pickup.Status.CANCELLED)
        self.assertEqual(self.client.delete(f"/api/donor/addresses/{donor_address.id}/").status_code, 204)
        persisted = self.client.get(f"/api/pickups/{response.data['id']}/")
        self.assertEqual(persisted.data["donor_location_snapshot"]["full_address"], "12A, Donor Road, Pune, Maharashtra, 411001, India")

    def test_pickup_map_coordinates_are_validated_and_visible_to_both_participants(self):
        match = DonationMatch.objects.create(
            donation=self.donation,
            ngo_request=self.request,
            quantity=2,
            status=DonationMatch.Status.MATCHED,
        )
        self.client.force_authenticate(user=self.ngo_user)
        payload = {
            "match": match.id,
            "scheduled_for": (timezone.now() + timedelta(days=2)).isoformat(),
            "street_address": "Map-selected road",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411001",
            "location": "Map-selected road, Pune, Maharashtra, 411001, India",
            "pickup_latitude": "18.520000",
            "pickup_longitude": "73.850000",
        }
        response = self.client.post("/api/pickups/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["pickup_latitude"], "18.520000")
        self.assertEqual(response.data["pickup_longitude"], "73.850000")
        self.assertEqual(response.data["donor_location_snapshot"]["latitude"], "18.520000")
        self.assertEqual(
            response.data["donor_location_snapshot"]["full_address"],
            "Map-selected road, Pune, Maharashtra, 411001, India",
        )

        ngo_pickup = self.client.get(f"/api/pickups/{response.data['id']}/")
        self.assertEqual(ngo_pickup.status_code, 200)
        self.assertEqual(str(ngo_pickup.data["pickup_latitude"]), "18.520000")
        self.assertEqual(str(ngo_pickup.data["pickup_longitude"]), "73.850000")

        self.client.force_authenticate(user=self.donor)
        match_details = self.client.get(f"/api/matches/{match.id}/")
        self.assertEqual(match_details.status_code, 200)
        self.assertEqual(str(match_details.data["pickup"]["pickup_latitude"]), "18.520000")
        self.assertEqual(str(match_details.data["pickup"]["pickup_longitude"]), "73.850000")

        invalid_latitude = self.client.patch(
            f"/api/pickups/{response.data['id']}/",
            {"pickup_latitude": "90.000001", "pickup_longitude": "73.850000"},
            format="json",
        )
        self.assertEqual(invalid_latitude.status_code, 400)
        partial_coordinates = self.client.patch(
            f"/api/pickups/{response.data['id']}/",
            {"pickup_longitude": None},
            format="json",
        )
        self.assertEqual(partial_coordinates.status_code, 400)

    def test_custom_other_items_are_separate_and_medical_products_are_rejected(self):
        self.client.force_authenticate(user=self.donor)
        call_command("seed_catalog")
        catalog = self.client.get("/api/catalog/")
        category_names = {entry["category__name"] for entry in catalog.data["categories"]}
        self.assertTrue({
            "Food & Groceries",
            "Clothing & Accessories",
            "Books & Educational Materials",
            "Medical & Healthcare Supplies",
            "Kitchen & Appliances",
        }.issubset(category_names), category_names)
        self.assertIn("pairs", {entry["unit"] for entry in catalog.data["items"]})
        other_item = CatalogItem.objects.create(category=self.category, name="Other", unit="items")
        donation = self.client.post("/api/donations/", {
            "catalog_item": other_item.id,
            "custom_item_name": "Handwoven baskets",
            "quantity": 2,
            "unit": "pieces",
            "location": "Donor home",
        }, format="json")
        self.assertEqual(donation.status_code, 201)
        self.assertEqual(donation.data["catalog_item_name"], "Handwoven baskets")
        self.assertEqual(CatalogItem.objects.filter(category=self.category, name="Handwoven baskets").count(), 0)
        rejected = self.client.post("/api/donations/", {
            "catalog_item": other_item.id,
            "custom_item_name": "Prescription medicine",
            "quantity": 2,
            "unit": "items",
            "location": "Donor home",
        }, format="json")
        self.assertEqual(rejected.status_code, 400)

    def test_custom_other_item_matching_requires_the_same_name_and_unit(self):
        other_item = CatalogItem.objects.create(category=self.category, name="Other", unit="items")
        self.donation.catalog_item = other_item
        self.donation.custom_item_name = "Handwoven baskets"
        self.donation.unit = "pieces"
        self.donation.save(update_fields=["catalog_item", "custom_item_name", "unit"])
        self.request.catalog_item = other_item
        self.request.custom_item_name = "Storage baskets"
        self.request.unit = "pieces"
        self.request.save(update_fields=["catalog_item", "custom_item_name", "unit"])
        self.client.force_authenticate(user=self.ngo_user)
        response = self.client.post("/api/matches/request/", {
            "donation_id": self.donation.id,
            "request_id": self.request.id,
            "quantity": 1,
        }, format="json")
        self.assertEqual(response.status_code, 400)
