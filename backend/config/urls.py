from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts.views import (
    AdminNotificationViewSet,
    AdminOverviewView,
    AdminUserViewSet,
    ChangePasswordView,
    CurrentSessionView,
    CsrfView,
    DonorRegisterView,
    LogoutView,
    NgoRegisterView,
    RoleLoginView,
    UserProfileView,
)
from donations.views import (
    CatalogViewSet,
    DonationViewSet,
    DonorAddressViewSet,
    DonorDashboardView,
    DonationImageAnalysisView,
    MatchViewSet,
    NgoDiscoveryView,
    NgoDashboardView,
    NgoDonationDiscoveryView,
    NgoAddressViewSet,
    NgoRequestViewSet,
    NotificationViewSet,
    PickupViewSet,
    VoiceFormExtractionView,
    VoiceTranscriptionView,
)

admin.site.site_header = "AI-Powered Smart Donation Application administration"
admin.site.site_title = "AI-Powered Smart Donation Application"
admin.site.index_title = "AI-Powered Smart Donation Application"

router = DefaultRouter()
router.register("admin/users", AdminUserViewSet, basename="admin-users")
router.register("admin/notifications", AdminNotificationViewSet, basename="admin-notifications")
router.register("catalog", CatalogViewSet, basename="catalog")
router.register("donor/addresses", DonorAddressViewSet, basename="donor-addresses")
router.register("donations", DonationViewSet, basename="donations")
router.register("matches", MatchViewSet, basename="matches")
router.register("ngo/requests", NgoRequestViewSet, basename="ngo-requests")
router.register("ngo/addresses", NgoAddressViewSet, basename="ngo-addresses")
router.register("pickups", PickupViewSet, basename="pickups")
router.register("notifications", NotificationViewSet, basename="notifications")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("api/auth/donors/register/", DonorRegisterView.as_view(), name="donor-register"),
    path("api/auth/ngos/register/", NgoRegisterView.as_view(), name="ngo-register"),
    path("api/auth/donors/login/", RoleLoginView.as_view(), {"role": "DONOR"}, name="donor-login"),
    path("api/auth/ngos/login/", RoleLoginView.as_view(), {"role": "NGO"}, name="ngo-login"),
    path("api/auth/admin/login/", RoleLoginView.as_view(), {"role": "ADMIN"}, name="admin-login"),
    path("api/auth/session/", CurrentSessionView.as_view(), name="session"),
    path("api/auth/logout/", LogoutView.as_view(), name="logout"),
    path("api/profile/", UserProfileView.as_view(), name="profile"),
    path("api/profile/password/", ChangePasswordView.as_view(), name="profile-password"),
    path("api/admin/overview/", AdminOverviewView.as_view(), name="admin-overview"),
    path("api/donor/dashboard/", DonorDashboardView.as_view(), name="donor-dashboard"),
    path("api/donations/analyze-image/", DonationImageAnalysisView.as_view(), name="donation-image-analysis"),
    path("api/voice/transcribe/", VoiceTranscriptionView.as_view(), name="voice-transcription"),
    path("api/voice/extract-form/", VoiceFormExtractionView.as_view(), name="voice-form-extraction"),
    path("api/ngo/dashboard/", NgoDashboardView.as_view(), name="ngo-dashboard"),
    path("api/ngos/discovery/", NgoDiscoveryView.as_view(), name="ngo-discovery"),
    path("api/ngo/available-donations/", NgoDonationDiscoveryView.as_view(), name="ngo-available-donations"),
    path("api/", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
