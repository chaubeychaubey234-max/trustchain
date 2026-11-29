from django.db import models
from django.db.models import Q

from wallet.models import Wallet


class Block(models.Model):
    """A block on the TrustChain Python simulation ledger (not Ethereum)."""

    index = models.PositiveIntegerField(unique=True)
    timestamp = models.DateTimeField()
    previous_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64, unique=True)
    merkle_root = models.CharField(max_length=64)
    nonce = models.PositiveBigIntegerField()
    difficulty = models.PositiveSmallIntegerField()
    # NULL only for the genesis block.
    miner = models.ForeignKey(Wallet, null=True, blank=True, on_delete=models.PROTECT, related_name="mined_blocks")
    tx_count = models.PositiveIntegerField(default=0)
    size_bytes = models.PositiveIntegerField(default=0)
    mining_time_ms = models.PositiveIntegerField(default=0)
    hash_attempts = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-index"]
        constraints = [
            models.CheckConstraint(condition=Q(index=0) | Q(miner__isnull=False), name="block_miner_required"),
            # Every block extends a different parent: the database itself refuses forks.
            models.UniqueConstraint(fields=["previous_hash"], name="block_unique_previous_hash"),
        ]

    def __str__(self):
        return f"Block #{self.index}"

    @property
    def miner_address(self):
        return self.miner.address if self.miner_id else "GENESIS"


class MiningReward(models.Model):
    block = models.OneToOneField(Block, on_delete=models.PROTECT, related_name="reward")
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="mining_rewards")
    transaction = models.OneToOneField("transactions.Transaction", on_delete=models.PROTECT, related_name="mining_reward")
    amount = models.DecimalField(max_digits=20, decimal_places=8)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-block__index"]
