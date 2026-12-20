from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import AdminNotification, ApprovalEvent, AuthenticationEvent, DonorAddress, DonorProfile, NgoProfile, User, UserNotification


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("email",)
    list_display = ("email", "name", "role", "approval_status", "is_active", "is_staff")
    list_filter = ("role", "approval_status", "is_active", "is_staff")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("name", "first_name", "last_name")}),
        ("Access", {"fields": ("role", "approval_status", "is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Review", {"fields": ("approved_at", "reviewed_at", "reviewed_by", "rejection_reason")}),
        ("Dates", {"fields": ("last_login", "last_login_success", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "name", "password1", "password2", "role")}),)
    search_fields = ("email", "name")
    readonly_fields = ("approval_status", "approved_at", "reviewed_at", "reviewed_by", "rejection_reason", "last_login", "last_login_success", "date_joined")

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, "role") if obj else fields


admin.site.register((DonorProfile, DonorAddress, NgoProfile, AdminNotification, ApprovalEvent, AuthenticationEvent, UserNotification))
