from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import transaction
from django.db.models import Q
from django.db.utils import IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from donations.models import Donation, DonationMatch, NgoRequest, PlatformActivity
from donations.serializers import NgoRequestSerializer
from .models import AdminNotification, ApprovalEvent, AuthenticationEvent, NgoProfile, User, UserNotification
from .permissions import IsAdministrator, IsApprovedActive
from .serializers import (
    AdminNotificationSerializer,
    AdminUserSerializer,
    ApprovalEventSerializer,
    DonorRegistrationSerializer,
    DonorProfileUpdateSerializer,
    NgoRegistrationSerializer,
    NgoProfileUpdateSerializer,
    SessionUserSerializer,
    UserNotificationSerializer,
    UserProfileSerializer,
)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from django.middleware.csrf import get_token

        return Response({"csrfToken": get_token(request)})


class RegistrationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    serializer_class = None
    role_label = ""

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = serializer.save()
        except IntegrityError:
            return Response({"email": ["An account with this email already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "message": f"Your {self.role_label} account is registered and awaiting administrator approval.",
                "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "approval_status": user.approval_status},
            },
            status=status.HTTP_201_CREATED,
        )


class DonorRegisterView(RegistrationView):
    serializer_class = DonorRegistrationSerializer
    role_label = "donor"


class NgoRegisterView(RegistrationView):
    serializer_class = NgoRegistrationSerializer
    role_label = "NGO"


class RoleLoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, role):
        email = str(request.data.get("email", "")).strip().lower()
        password = request.data.get("password")
        if not email or not isinstance(password, str) or not password:
            return Response({"detail": "Enter a valid email address and password."}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(request, email=email, password=password)
        account = User.objects.filter(email__iexact=email, role=role).first()
        if user is None or user.role != role:
            AuthenticationEvent.objects.create(
                user=account,
                role_attempted=role,
                outcome=AuthenticationEvent.Outcome.BLOCKED if account and (not account.is_active or account.approval_status != User.ApprovalStatus.APPROVED) else AuthenticationEvent.Outcome.FAILURE,
            )
            if account is not None and (not account.is_active or account.approval_status != User.ApprovalStatus.APPROVED):
                AdminNotification.objects.create(
                    notification_type=AdminNotification.Type.LOGIN_RESTRICTED,
                    message=f"Restricted sign-in attempt for {account.role.lower()} account {account.email}.",
                    related_user=account,
                )
            return Response({"detail": "Email or password is incorrect."}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_active:
            AuthenticationEvent.objects.create(user=user, role_attempted=role, outcome=AuthenticationEvent.Outcome.BLOCKED)
            AdminNotification.objects.create(
                notification_type=AdminNotification.Type.LOGIN_RESTRICTED,
                message=f"Sign-in blocked for deactivated account {user.email}.",
                related_user=user,
            )
            return Response({"detail": "This account is unavailable. Contact the platform administrator."}, status=status.HTTP_403_FORBIDDEN)
        if user.approval_status != User.ApprovalStatus.APPROVED:
            AuthenticationEvent.objects.create(user=user, role_attempted=role, outcome=AuthenticationEvent.Outcome.BLOCKED)
            notification_message = "Sign-in blocked for an account awaiting review." if user.approval_status == User.ApprovalStatus.PENDING else "Sign-in blocked for a rejected account."
            AdminNotification.objects.create(
                notification_type=AdminNotification.Type.LOGIN_RESTRICTED,
                message=f"{notification_message} Account email: {user.email}.",
                related_user=user,
            )
            if user.approval_status == User.ApprovalStatus.PENDING:
                return Response({"detail": "Your account is awaiting administrator approval."}, status=status.HTTP_403_FORBIDDEN)
            if role == User.Role.NGO and user.approval_status == User.ApprovalStatus.REJECTED:
                reason = user.rejection_reason.strip()
                detail = "Verification status: Rejected."
                if reason:
                    detail = f"{detail} Administrator's explanation: {reason}"
                return Response({"detail": detail}, status=status.HTTP_403_FORBIDDEN)
            return Response({"detail": "This account is unavailable. Contact the platform administrator."}, status=status.HTTP_403_FORBIDDEN)

        login(request, user)
        user.last_login_success = timezone.now()
        user.save(update_fields=["last_login_success"])
        AuthenticationEvent.objects.create(user=user, role_attempted=role, outcome=AuthenticationEvent.Outcome.SUCCESS)
        return Response({"authenticated": True, "user": SessionUserSerializer(user).data})


class CurrentSessionView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user
        if not user.is_authenticated:
            return Response({"authenticated": False, "user": None})
        if not user.is_active or (user.role != User.Role.ADMIN and user.approval_status != User.ApprovalStatus.APPROVED):
            logout(request)
            return Response({"authenticated": False, "user": None})
        return Response({"authenticated": True, "user": SessionUserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserProfileView(APIView):
    permission_classes = [IsAuthenticated, IsApprovedActive]

    def get(self, request):
        return Response(UserProfileSerializer(request.user).data)

    def patch(self, request):
        user = request.user
        if user.role not in (User.Role.DONOR, User.Role.NGO):
            return Response({"detail": "Administrator profile changes must use the Django admin."}, status=status.HTTP_403_FORBIDDEN)
        profile = user.donor_profile if user.role == User.Role.DONOR else user.ngo_profile
        serializer_class = DonorProfileUpdateSerializer if user.role == User.Role.DONOR else NgoProfileUpdateSerializer
        serializer = serializer_class(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        contact_person_name = values.pop("contact_person_name", None)
        if contact_person_name is not None:
            profile.contact_person_name = contact_person_name.strip()
            user.name = profile.contact_person_name
            user.save(update_fields=["name"])
        if "name" in values:
            user.name = values.pop("name").strip()
            user.save(update_fields=["name"])
        for field, value in values.items():
            setattr(profile, field, value)
        profile.save()
        return Response(UserProfileSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated, IsApprovedActive]

    def post(self, request):
        current_password = request.data.get("current_password")
        new_password = request.data.get("new_password")
        if not isinstance(current_password, str) or not request.user.check_password(current_password):
            return Response({"current_password": ["Current password is incorrect."]}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(new_password, str):
            return Response({"new_password": ["Enter a new password."]}, status=status.HTTP_400_BAD_REQUEST)
        from django.contrib.auth import password_validation
        from django.core.exceptions import ValidationError

        try:
            password_validation.validate_password(new_password, request.user)
        except ValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(new_password)
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        return Response({"detail": "Password updated."})


class AdminOverviewView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        users = User.objects.exclude(role=User.Role.ADMIN)
        donations = Donation.objects.all()
        active_requests = NgoRequest.objects.filter(status__in=[NgoRequest.Status.OPEN, NgoRequest.Status.PARTIALLY_FULFILLED]).count()
        active_matches = DonationMatch.objects.filter(status__in=DonationMatch.ACTIVE_STATUSES).count()
        recent_users = list(users.order_by("-date_joined").values("id", "name", "email", "role", "approval_status", "date_joined")[:8])
        approval_activity = [
            {
                "id": f"approval-{event.id}",
                "event_type": event.action,
                "message": f"{event.administrator.name} {event.action.lower()} {event.target_user.name}'s account.",
                "created_at": event.created_at,
            }
            for event in ApprovalEvent.objects.select_related("target_user", "administrator")[:10]
        ]
        platform_activity = [
            {
                "id": f"activity-{event.id}",
                "event_type": event.event_type,
                "message": event.message,
                "created_at": event.created_at,
            }
            for event in PlatformActivity.objects.select_related("actor")[:10]
        ]
        activity = sorted(approval_activity + platform_activity, key=lambda event: event["created_at"], reverse=True)[:10]
        security_events = list(AuthenticationEvent.objects.select_related("user")[:10])
        return Response({
            "donors": {
                "total": users.filter(role=User.Role.DONOR).count(),
                "pending": users.filter(role=User.Role.DONOR, approval_status=User.ApprovalStatus.PENDING).count(),
                "approved": users.filter(role=User.Role.DONOR, approval_status=User.ApprovalStatus.APPROVED).count(),
            },
            "ngos": {
                "total": users.filter(role=User.Role.NGO).count(),
                "pending": users.filter(role=User.Role.NGO, approval_status=User.ApprovalStatus.PENDING).count(),
                "approved": users.filter(role=User.Role.NGO, approval_status=User.ApprovalStatus.APPROVED).count(),
            },
            "rejected_accounts": users.filter(approval_status=User.ApprovalStatus.REJECTED).count(),
            "deactivated_accounts": users.filter(is_active=False).count(),
            "total_donations": donations.count(),
            "active_ngo_requests": active_requests,
            "active_matches": active_matches,
            "recent_registrations": recent_users,
            "recent_activity": activity,
            "recent_sign_in_events": [
                {
                    "id": event.id,
                    "role": event.role_attempted,
                    "outcome": event.outcome,
                    "user_email": event.user.email if event.user else "",
                    "created_at": event.created_at,
                }
                for event in security_events
            ],
        })


class AdminUserViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = AdminUserSerializer
    queryset = User.objects.exclude(role=User.Role.ADMIN).select_related("donor_profile", "ngo_profile").order_by("-date_joined", "-id")

    def get_queryset(self):
        queryset = super().get_queryset()
        role = self.request.query_params.get("role", "").upper()
        approval = self.request.query_params.get("status", "").upper()
        active = self.request.query_params.get("active")
        search = self.request.query_params.get("search", "").strip()
        if role in (User.Role.DONOR, User.Role.NGO):
            queryset = queryset.filter(role=role)
        if approval in User.ApprovalStatus.values:
            queryset = queryset.filter(approval_status=approval)
        if active in ("true", "false"):
            queryset = queryset.filter(is_active=active == "true")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(email__icontains=search) |
                Q(ngo_profile__organization_name__icontains=search)
            )
        return queryset

    @action(detail=False, methods=["get"], url_path="activity")
    def activity(self, request):
        events = ApprovalEvent.objects.select_related("target_user", "administrator")
        page = self.paginate_queryset(events)
        return self.get_paginated_response(ApprovalEventSerializer(page, many=True).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        reason = request.data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError({"reason": "Provide a reason for approving this application."})
        reason = reason.strip()
        if len(reason) > 500:
            raise ValidationError({"reason": "The reason must be 500 characters or fewer."})
        with transaction.atomic():
            target = get_object_or_404(User.objects.select_for_update(), pk=pk)
            if target.role == User.Role.ADMIN or target.approval_status != User.ApprovalStatus.PENDING:
                return Response({"detail": "Only pending donor or NGO accounts can be approved."}, status=status.HTTP_409_CONFLICT)
            target.approval_status = User.ApprovalStatus.APPROVED
            target.approved_at = timezone.now()
            target.reviewed_at = target.approved_at
            target.reviewed_by = request.user
            target.rejection_reason = ""
            target.save(update_fields=["approval_status", "approved_at", "reviewed_at", "reviewed_by", "rejection_reason"])
            ApprovalEvent.objects.create(target_user=target, administrator=request.user, action=ApprovalEvent.Action.APPROVED, reason=reason)
            AdminNotification.objects.create(notification_type=AdminNotification.Type.ACCOUNT_APPROVED, message=f"Account approved: {target.name}", related_user=target)
            UserNotification.objects.create(user=target, notification_type="ACCOUNT_APPROVED", message="Your AI-Powered Smart Donation Application account has been approved.")
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = request.data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError({"reason": "Provide an explanation for rejecting this application."})
        reason = reason.strip()
        if len(reason) > 500:
            raise ValidationError({"reason": "The explanation must be 500 characters or fewer."})
        with transaction.atomic():
            target = get_object_or_404(User.objects.select_for_update(), pk=pk)
            if target.role == User.Role.ADMIN or target.approval_status != User.ApprovalStatus.PENDING:
                return Response({"detail": "Only pending donor or NGO accounts can be rejected."}, status=status.HTTP_409_CONFLICT)
            target.approval_status = User.ApprovalStatus.REJECTED
            target.approved_at = None
            target.reviewed_at = timezone.now()
            target.reviewed_by = request.user
            target.rejection_reason = reason
            target.save(update_fields=["approval_status", "approved_at", "reviewed_at", "reviewed_by", "rejection_reason"])
            ApprovalEvent.objects.create(target_user=target, administrator=request.user, action=ApprovalEvent.Action.REJECTED, reason=reason)
            AdminNotification.objects.create(notification_type=AdminNotification.Type.ACCOUNT_REJECTED, message=f"Account rejected: {target.name}", related_user=target)
            UserNotification.objects.create(user=target, notification_type="ACCOUNT_REJECTED", message="Your AI-Powered Smart Donation Application account was not approved. Please contact the platform administrator.")
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(request, pk, active=False)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        return self._set_active(request, pk, active=True)

    def _set_active(self, request, pk, active):
        with transaction.atomic():
            target = get_object_or_404(User.objects.select_for_update(), pk=pk)
            if target.role == User.Role.ADMIN:
                return Response({"detail": "Administrator accounts cannot be managed here."}, status=status.HTTP_400_BAD_REQUEST)
            if target.is_active == active:
                return Response({"detail": "The account already has the requested active status."}, status=status.HTTP_409_CONFLICT)
            target.is_active = active
            target.save(update_fields=["is_active"])
            action_value = ApprovalEvent.Action.REACTIVATED if active else ApprovalEvent.Action.DEACTIVATED
            ApprovalEvent.objects.create(target_user=target, administrator=request.user, action=action_value)
        return Response(self.get_serializer(target).data)


class AdminNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdministrator]
    serializer_class = AdminNotificationSerializer
    queryset = AdminNotification.objects.select_related("related_user")

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = self.get_object()
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        AdminNotification.objects.filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": True})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread_count": AdminNotification.objects.filter(read_at__isnull=True).count()})
