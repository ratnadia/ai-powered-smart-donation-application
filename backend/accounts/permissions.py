from rest_framework.permissions import BasePermission


class IsApprovedActive(BasePermission):
    message = "An approved, active account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_portal_eligible())


class IsAdministrator(BasePermission):
    message = "Administrator access is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and (user.is_superuser or (user.is_staff and user.role == "ADMIN")))


class IsDonor(IsApprovedActive):
    message = "An approved, active donor account is required."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == "DONOR"


class IsNgo(IsApprovedActive):
    message = "An approved, active NGO account is required."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == "NGO"
