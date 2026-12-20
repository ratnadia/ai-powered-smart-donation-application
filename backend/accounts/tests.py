from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from accounts.models import AdminNotification, ApprovalEvent, AuthenticationEvent, DonorProfile, NgoProfile


User = get_user_model()


class RegistrationAndSessionTests(APITestCase):
    def donor_payload(self, email="donor@example.test"):
        return {
            "firstName": "Asha",
            "lastName": "Donor",
            "email": email,
            "password": "Strong!Password123",
            "confirmPassword": "Strong!Password123",
            "city": "Pune",
            "role": "ADMIN",
            "approval_status": "APPROVED",
            "is_staff": True,
        }

    def test_donor_signup_creates_pending_hashed_account_and_admin_notification(self):
        response = self.client.post(reverse("donor-register"), self.donor_payload(), format="json")
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="donor@example.test")
        self.assertEqual(user.role, User.Role.DONOR)
        self.assertEqual(user.approval_status, User.ApprovalStatus.PENDING)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password("Strong!Password123"))
        self.assertNotEqual(user.password, "Strong!Password123")
        self.assertTrue(DonorProfile.objects.filter(user=user, city="Pune").exists())
        self.assertEqual(AdminNotification.objects.filter(related_user=user).count(), 1)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.client.post(reverse("donor-register"), self.donor_payload(), format="json")
        response = self.client.post(reverse("donor-register"), self.donor_payload("DONOR@example.test"), format="json")
        self.assertEqual(response.status_code, 400)

    def test_weak_password_is_rejected_as_a_validation_error(self):
        payload = self.donor_payload()
        payload["password"] = "password"
        payload["confirmPassword"] = "password"
        response = self.client.post(reverse("donor-register"), payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_unsafe_public_registration_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.post(reverse("donor-register"), self.donor_payload(), format="json")
        self.assertEqual(response.status_code, 403)
        for origin, email in (
            ("http://localhost:5173", "localhost-origin@example.test"),
            ("http://127.0.0.1:5173", "loopback-origin@example.test"),
            ("http://localhost:5174", "localhost-fallback-origin@example.test"),
            ("http://127.0.0.1:5174", "loopback-fallback-origin@example.test"),
        ):
            csrf_response = client.get(reverse("csrf"), HTTP_ORIGIN=origin)
            token = csrf_response.data["csrfToken"]
            response = client.post(
                reverse("donor-register"),
                self.donor_payload(email=email),
                format="json",
                HTTP_ORIGIN=origin,
                HTTP_X_CSRFTOKEN=token,
            )
            self.assertEqual(response.status_code, 201, origin)

    def test_pending_account_cannot_sign_in(self):
        self.client.post(reverse("donor-register"), self.donor_payload(), format="json")
        response = self.client.post(
            reverse("donor-login"),
            {"email": "donor@example.test", "password": "Strong!Password123"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("awaiting", response.data["detail"])
        self.assertEqual(self.client.get("/api/donor/dashboard/").status_code, 403)
        self.assertEqual(AuthenticationEvent.objects.filter(outcome=AuthenticationEvent.Outcome.BLOCKED).count(), 1)

    def test_rejected_and_deactivated_accounts_cannot_sign_in(self):
        self.client.post(reverse("donor-register"), self.donor_payload(), format="json")
        user = User.objects.get(email="donor@example.test")
        user.approval_status = User.ApprovalStatus.REJECTED
        user.save(update_fields=["approval_status"])
        response = self.client.post(reverse("donor-login"), {"email": user.email, "password": "Strong!Password123"}, format="json")
        self.assertEqual(response.status_code, 403)
        user.is_active = False
        user.save(update_fields=["is_active"])
        response = self.client.post(reverse("donor-login"), {"email": user.email, "password": "Strong!Password123"}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self.client.get(reverse("session")).data["authenticated"])

    def test_approved_donor_can_sign_in_and_logout(self):
        self.client.post(reverse("donor-register"), self.donor_payload(), format="json")
        user = User.objects.get(email="donor@example.test")
        user.approval_status = User.ApprovalStatus.APPROVED
        user.save(update_fields=["approval_status"])
        response = self.client.post(
            reverse("donor-login"),
            {"email": "donor@example.test", "password": "Strong!Password123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["role"], User.Role.DONOR)
        self.assertTrue(self.client.get(reverse("session")).data["authenticated"])
        self.assertEqual(self.client.post(reverse("logout")).status_code, 204)
        self.assertFalse(self.client.get(reverse("session")).data["authenticated"])

    def test_ngo_registration_creates_pending_account_and_profile(self):
        response = self.client.post(
            reverse("ngo-register"),
            {
                "ngoName": "Community Kitchen",
                "contactPersonName": "Riya Rao",
                "email": "riya@example.test",
                "password": "Strong!Password123",
                "confirmPassword": "Strong!Password123",
                "city": "Pune",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="riya@example.test")
        self.assertEqual(user.role, User.Role.NGO)
        self.assertEqual(user.approval_status, User.ApprovalStatus.PENDING)
        self.assertEqual(user.ngo_profile.organization_name, "Community Kitchen")
        self.assertEqual(AdminNotification.objects.filter(related_user=user).count(), 1)

    def test_donor_cannot_access_admin_approval_api(self):
        user = User.objects.create_user(
            email="donor@example.test",
            password="Strong!Password123",
            name="Asha",
            role=User.Role.DONOR,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        DonorProfile.objects.create(user=user)
        self.client.force_authenticate(user=user)
        response = self.client.get("/api/admin/users/")
        self.assertEqual(response.status_code, 403)

    def test_admin_login_requires_server_side_admin_privileges(self):
        ordinary = User.objects.create_user(
            email="ordinary@example.test",
            password="Strong!Password123",
            name="Ordinary",
            role=User.Role.ADMIN,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        self.client.force_authenticate(user=ordinary)
        response = self.client.get("/api/admin/overview/")
        self.assertEqual(response.status_code, 403)

class AdminApprovalTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="admin@example.test", password="Strong!Password123", name="Admin")
        self.pending = User.objects.create_user(
            email="pending@example.test",
            password="Strong!Password123",
            name="Pending Donor",
            role=User.Role.DONOR,
            approval_status=User.ApprovalStatus.PENDING,
        )
        DonorProfile.objects.create(user=self.pending)
        self.client.force_authenticate(user=self.admin)

    def test_admin_overview_counts_pending_accounts_even_when_inactive(self):
        inactive_pending = User.objects.create_user(
            email="inactive-pending@example.test",
            password="Strong!Password123",
            name="Inactive pending donor",
            role=User.Role.DONOR,
            approval_status=User.ApprovalStatus.PENDING,
            is_active=False,
        )
        response = self.client.get("/api/admin/overview/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["donors"]["pending"], 2)
        self.assertEqual(response.data["deactivated_accounts"], 1)
        self.assertEqual(inactive_pending.approval_status, User.ApprovalStatus.PENDING)

    def test_admin_can_reject_and_deactivate_pending_account(self):
        response = self.client.post(
            f"/api/admin/users/{self.pending.pk}/reject/",
            {"reason": "Please provide more information."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.REJECTED)
        self.assertTrue(self.pending.reviewed_at)
        self.assertEqual(self.pending.rejection_reason, "Please provide more information.")
        response = self.client.post(f"/api/admin/users/{self.pending.pk}/deactivate/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.is_active)

    def test_rejection_requires_a_nonblank_reason(self):
        for reason in ("", " \t\n "):
            response = self.client.post(
                f"/api/admin/users/{self.pending.pk}/reject/",
                {"reason": reason},
                format="json",
            )
            self.assertEqual(response.status_code, 400)
            self.pending.refresh_from_db()
            self.assertEqual(self.pending.approval_status, User.ApprovalStatus.PENDING)
            self.assertEqual(self.pending.rejection_reason, "")

    def test_approval_requires_and_persists_a_reason(self):
        for reason in ("", " \t\n "):
            response = self.client.post(
                f"/api/admin/users/{self.pending.pk}/approve/",
                {"reason": reason},
                format="json",
            )
            self.assertEqual(response.status_code, 400)
            self.pending.refresh_from_db()
            self.assertEqual(self.pending.approval_status, User.ApprovalStatus.PENDING)

        response = self.client.post(
            f"/api/admin/users/{self.pending.pk}/approve/",
            {"reason": "Verified the donor registration."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        event = ApprovalEvent.objects.get(target_user=self.pending, action="APPROVED")
        self.assertEqual(event.reason, "Verified the donor registration.")
        self.assertEqual(event.administrator, self.admin)
        self.pending.refresh_from_db()
        self.client.force_authenticate(user=self.pending)
        profile = self.client.get("/api/profile/")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["decision_reason"], "Verified the donor registration.")

    def test_rejected_ngo_sees_status_and_reason_on_login(self):
        ngo = User.objects.create_user(
            email="ngo@example.test",
            password="Strong!Password123",
            name="Community NGO",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.PENDING,
        )
        NgoProfile.objects.create(user=ngo, organization_name="Community NGO", contact_person_name="Community NGO")
        self.client.post(
            f"/api/admin/users/{ngo.pk}/reject/",
            {"reason": "Please update your registration details."},
            format="json",
        )
        self.client.force_authenticate(user=None)
        response = self.client.post(
            "/api/auth/ngos/login/",
            {"email": ngo.email, "password": "Strong!Password123"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("Verification status: Rejected.", response.data["detail"])
        self.assertIn("Please update your registration details.", response.data["detail"])
        self.assertFalse(self.client.get("/api/auth/session/").data["authenticated"])

    def test_ngo_cannot_change_approval_status_or_rejection_reason(self):
        ngo = User.objects.create_user(
            email="approved-ngo@example.test",
            password="Strong!Password123",
            name="Approved NGO",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        NgoProfile.objects.create(user=ngo, organization_name="Approved NGO", contact_person_name="Approved NGO")
        self.client.force_authenticate(user=ngo)
        response = self.client.patch(
            "/api/profile/",
            {"approval_status": "REJECTED", "rejection_reason": "self-approved"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        ngo.refresh_from_db()
        self.assertEqual(ngo.approval_status, User.ApprovalStatus.APPROVED)
        self.assertEqual(ngo.rejection_reason, "")

    def test_ngo_profile_sections_update_only_submitted_fields(self):
        ngo = User.objects.create_user(
            email="profile-ngo@example.test",
            password="Strong!Password123",
            name="Original contact",
            role=User.Role.NGO,
            approval_status=User.ApprovalStatus.APPROVED,
        )
        profile = NgoProfile.objects.create(
            user=ngo,
            organization_name="Original organization",
            contact_person_name="Original contact",
            city="Pune",
            state="Maharashtra",
        )
        self.client.force_authenticate(user=ngo)
        response = self.client.patch(
            "/api/profile/",
            {"organization_name": "Updated organization", "description": "Community food support"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.organization_name, "Updated organization")
        self.assertEqual(profile.description, "Community food support")
        self.assertEqual(profile.city, "Pune")
        self.assertEqual(profile.state, "Maharashtra")
        self.assertEqual(profile.contact_person_name, "Original contact")

        response = self.client.patch(
            "/api/profile/",
            {"contact_person_name": "New contact"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        profile.refresh_from_db()
        ngo.refresh_from_db()
        self.assertEqual(profile.contact_person_name, "New contact")
        self.assertEqual(ngo.name, "New contact")

    def test_non_administrator_cannot_reject_an_account(self):
        self.client.force_authenticate(user=self.pending)
        response = self.client.post(
            f"/api/admin/users/{self.pending.pk}/reject/",
            {"reason": "No."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.PENDING)

    def test_django_admin_can_render_custom_user_add_form(self):
        self.client.force_login(self.admin)
        response = self.client.get("/admin/accounts/user/add/")
        self.assertEqual(response.status_code, 200)

    def test_admin_approval_records_actor_and_notifies_user(self):
        response = self.client.post(
            f"/api/admin/users/{self.pending.pk}/approve/",
            {"reason": "Registration verified."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.APPROVED)
        self.assertEqual(self.pending.reviewed_by, self.admin)
        self.assertTrue(self.pending.approved_at)
        self.assertEqual(ApprovalEvent.objects.filter(target_user=self.pending, action="APPROVED").count(), 1)
        self.assertEqual(self.pending.notifications.count(), 1)

    def test_pending_filter_and_search(self):
        response = self.client.get("/api/admin/users/?status=PENDING&role=DONOR&search=Pending")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["email"], "pending@example.test")

    def test_account_cannot_be_approved_twice(self):
        reason = {"reason": "Registration verified."}
        self.client.post(f"/api/admin/users/{self.pending.pk}/approve/", reason, format="json")
        response = self.client.post(f"/api/admin/users/{self.pending.pk}/approve/", reason, format="json")
        self.assertEqual(response.status_code, 409)
