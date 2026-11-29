from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

ethereum_address_validator = RegexValidator(
    regex=r"^0x[a-fA-F0-9]{40}$", message="Enter a valid Ethereum address (0x followed by 40 hex characters)."
)


class User(AbstractUser):
    """Login identity. Email is unique so it can be used for account recovery later."""

    email = models.EmailField(unique=True)
    # Every JWT carries this number as the "sv" claim. Changing the password
    # increments it, so all previously issued tokens stop working at once.
    session_version = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["id"]


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=60, blank=True)
    bio = models.CharField(max_length=280, blank=True)
    # Public MetaMask address the user linked from the Smart Contract dashboard.
    # This is never a key: MetaMask keys stay inside MetaMask.
    ethereum_address = models.CharField(max_length=42, blank=True, validators=[ethereum_address_validator])
    auto_refresh = models.BooleanField(default=True)
    compact_hashes = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile<{self.user.username}>"
