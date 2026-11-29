import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from wallet.models import Wallet

MIN_AMOUNT = Decimal("0.00000001")


class Transaction(models.Model):
    """A MyCoin transfer or a block (coinbase) reward on the Python simulation ledger."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        FAILED = "failed", "Failed"

    class Kind(models.TextChoices):
        TRANSFER = "transfer", "Transfer"
        REWARD = "reward", "Mining reward"

    tx_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TRANSFER)
    # sender is NULL only for coinbase rewards (new coins created by mining).
    sender = models.ForeignKey(Wallet, null=True, blank=True, on_delete=models.PROTECT, related_name="sent_transactions")
    receiver = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="received_transactions")
    amount = models.DecimalField(max_digits=20, decimal_places=8, validators=[MinValueValidator(MIN_AMOUNT)])
    note = models.CharField(max_length=140, blank=True)
    # Sender sequence number (transfers) or block index (rewards); part of the signed payload.
    nonce = models.PositiveIntegerField()
    timestamp = models.DateTimeField()
    tx_hash = models.CharField(max_length=64, unique=True)
    signature = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    block = models.ForeignKey(
        "blockchain.Block", null=True, blank=True, on_delete=models.PROTECT, related_name="transactions"
    )
    position = models.PositiveIntegerField(null=True, blank=True)
    # Client-generated idempotency key: protects against double-clicks / retries.
    client_reference = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="tx_amount_positive"),
            models.UniqueConstraint(
                fields=["sender", "nonce"], condition=Q(sender__isnull=False), name="tx_unique_sender_nonce"
            ),
            models.UniqueConstraint(
                fields=["sender", "client_reference"],
                condition=Q(client_reference__isnull=False),
                name="tx_unique_client_reference",
            ),
            models.UniqueConstraint(fields=["block", "position"], name="tx_unique_block_position"),
            models.CheckConstraint(
                condition=Q(kind="reward", sender__isnull=True) | Q(kind="transfer", sender__isnull=False),
                name="tx_sender_matches_kind",
            ),
            # Confirmed <=> included in a block at a position; pending/failed are never in a block.
            models.CheckConstraint(
                condition=Q(status="confirmed", block__isnull=False, position__isnull=False)
                | Q(status__in=["pending", "failed"], block__isnull=True),
                name="tx_block_matches_status",
            ),
            models.UniqueConstraint(fields=["block"], condition=Q(kind="reward"), name="tx_one_reward_per_block"),
        ]
        indexes = [
            models.Index(fields=["status", "timestamp"]),
            models.Index(fields=["sender", "status"]),
            models.Index(fields=["receiver", "status"]),
        ]

    def __str__(self):
        return f"{self.kind}:{self.tx_hash[:12]}"

    @property
    def sender_address(self):
        return self.sender.address if self.sender_id else "COINBASE"

    @property
    def receiver_address(self):
        return self.receiver.address
