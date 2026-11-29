from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q


class Wallet(models.Model):
    """A MyCoin simulation wallet. One per user.

    ``balance`` is the confirmed on-chain balance. It is only changed inside the
    atomic block-commit step of mining, so it always equals the result of
    replaying the confirmed blocks (the validator checks this).
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wallet")
    address = models.CharField(max_length=43, unique=True)
    public_key = models.CharField(max_length=66, unique=True)
    # AES-256-GCM ciphertext of the private key; the encryption key is derived
    # from the user's password with scrypt. Never serialised by any API.
    encrypted_private_key = models.TextField()
    key_salt = models.CharField(max_length=44)
    key_nonce = models.CharField(max_length=24)
    kdf_n = models.PositiveIntegerField()
    kdf_r = models.PositiveSmallIntegerField(default=8)
    kdf_p = models.PositiveSmallIntegerField(default=1)
    balance = models.DecimalField(max_digits=20, decimal_places=8, default=Decimal("0"))
    # Next sequence number for transactions sent from this wallet (replay protection).
    next_nonce = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0), name="wallet_balance_non_negative")]

    def __str__(self):
        return self.address
