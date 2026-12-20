from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.core.validators import RegexValidator


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email).strip().lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("approval_status", User.ApprovalStatus.APPROVED)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True or extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have staff and superuser privileges.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        DONOR = "DONOR", "Donor"
        NGO = "NGO", "NGO"

    class ApprovalStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    username = None
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=160)
    role = models.CharField(max_length=10, choices=Role.choices)
    approval_status = models.CharField(max_length=10, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING)
    approved_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_accounts")
    rejection_reason = models.CharField(max_length=500, blank=True)
    last_login_success = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]
    objects = UserManager()

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def is_portal_eligible(self):
        return self.is_active and self.approval_status == self.ApprovalStatus.APPROVED


class DonorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="donor_profile")
    phone = models.CharField(max_length=32, blank=True)
    language = models.CharField(max_length=10, default="en")
    address = models.CharField(max_length=180, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pin_code = models.CharField(max_length=6, blank=True)

    def __str__(self):
        return self.user.name


class DonorAddress(models.Model):
    class Label(models.TextChoices):
        HOME = "Home", "Home"
        OFFICE = "Office", "Office"
        WAREHOUSE = "Warehouse", "Warehouse"
        OTHER = "Other", "Other"

    donor = models.ForeignKey(DonorProfile, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=40, choices=Label.choices, default=Label.HOME)
    contact_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32)
    house_number = models.CharField(max_length=80, blank=True)
    building = models.CharField(max_length=120, blank=True)
    street_address = models.CharField(max_length=180)
    area = models.CharField(max_length=120, blank=True)
    landmark = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80)
    district = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80)
    pin_code = models.CharField(
        max_length=6,
        validators=[RegexValidator(r"^[1-9]\d{5}$", "Enter a valid six-digit PIN code.")],
    )
    country = models.CharField(max_length=80, default="India")
    instructions = models.CharField(max_length=500, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "label", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["donor"],
                condition=models.Q(is_default=True),
                name="unique_default_donor_address",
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


class NgoProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="ngo_profile")
    organization_name = models.CharField(max_length=160)
    contact_person_name = models.CharField(max_length=160)
    registration_number = models.CharField(max_length=60, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    website = models.URLField(max_length=2048, blank=True)
    language = models.CharField(max_length=10, default="en")
    description = models.CharField(max_length=600, blank=True)
    address = models.CharField(max_length=180, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pin_code = models.CharField(max_length=6, blank=True)

    def __str__(self):
        return self.organization_name


class AdminNotification(models.Model):
    class Type(models.TextChoices):
        DONOR_REGISTERED = "DONOR_REGISTERED", "Donor registered"
        NGO_REGISTERED = "NGO_REGISTERED", "NGO registered"
        ACCOUNT_APPROVED = "ACCOUNT_APPROVED", "Account approved"
        ACCOUNT_REJECTED = "ACCOUNT_REJECTED", "Account rejected"
        LOGIN_RESTRICTED = "LOGIN_RESTRICTED", "Restricted sign-in attempt"

    notification_type = models.CharField(max_length=24, choices=Type.choices)
    message = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    related_user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="admin_notifications")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["read_at", "-created_at"])]


class ApprovalEvent(models.Model):
    class Action(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        DEACTIVATED = "DEACTIVATED", "Deactivated"
        REACTIVATED = "REACTIVATED", "Reactivated"

    target_user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="approval_events")
    administrator = models.ForeignKey(User, on_delete=models.PROTECT, related_name="administered_approval_events")
    action = models.CharField(max_length=12, choices=Action.choices)
    reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]


class AuthenticationEvent(models.Model):
    class Outcome(models.TextChoices):
        SUCCESS = "SUCCESS", "Successful sign-in"
        FAILURE = "FAILURE", "Failed sign-in"
        BLOCKED = "BLOCKED", "Blocked sign-in"

    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="authentication_events")
    role_attempted = models.CharField(max_length=10, choices=User.Role.choices)
    outcome = models.CharField(max_length=8, choices=Outcome.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["outcome", "-created_at"])]


class UserNotification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=30)
    message = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    related_type = models.CharField(max_length=40, blank=True)
    related_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at", "-created_at"])]
