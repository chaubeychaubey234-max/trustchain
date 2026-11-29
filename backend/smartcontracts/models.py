from django.conf import settings
from django.db import models


class SmartContract(models.Model):
    """A deployed Solidity contract on an Ethereum-compatible network (Ganache)."""

    class Name(models.TextChoices):
        MYCOIN = "MyCoin", "MyCoin (ERC-20)"
        REGISTRY = "TransactionRegistry", "TransactionRegistry"

    class Source(models.TextChoices):
        DJANGO = "django", "Deployed by Django (Web3.py)"
        ENV = "env", "Configured by environment variable"

    name = models.CharField(max_length=40, choices=Name.choices)
    address = models.CharField(max_length=42)
    chain_id = models.PositiveBigIntegerField()
    deployer_address = models.CharField(max_length=42, blank=True)
    deploy_tx_hash = models.CharField(max_length=66, blank=True)
    deploy_block = models.PositiveBigIntegerField(null=True, blank=True)
    abi_sha256 = models.CharField(max_length=64, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.DJANGO)
    is_active = models.BooleanField(default=True)
    last_synced_block = models.BigIntegerField(default=-1)
    deployed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-deployed_at"]
        constraints = [models.UniqueConstraint(fields=["name", "chain_id", "address"], name="contract_unique_deployment")]
        indexes = [models.Index(fields=["name", "chain_id", "is_active"])]

    def __str__(self):
        return f"{self.name}@{self.address} (chain {self.chain_id})"


class ContractTransaction(models.Model):
    """An Ethereum transaction that interacted with a TrustChain contract.

    Status only becomes ``confirmed`` after a receipt with status=1 is read
    from the node; ``failed`` means the receipt reported a revert.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        FAILED = "failed", "Failed"

    class Origin(models.TextChoices):
        BACKEND = "backend", "Backend operator (Web3.py)"
        METAMASK = "metamask", "User wallet (MetaMask)"

    tx_hash = models.CharField(max_length=66, unique=True)
    contract = models.ForeignKey(SmartContract, null=True, blank=True, on_delete=models.SET_NULL, related_name="transactions")
    function = models.CharField(max_length=40)
    origin = models.CharField(max_length=10, choices=Origin.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="contract_transactions")
    from_address = models.CharField(max_length=42)
    to_address = models.CharField(max_length=42, blank=True)
    # Token amount in base units (wei-style integer as string) or registry amount.
    amount = models.CharField(max_length=80, blank=True)
    chain_id = models.PositiveBigIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    block_number = models.PositiveBigIntegerField(null=True, blank=True)
    gas_used = models.PositiveBigIntegerField(null=True, blank=True)
    error = models.CharField(max_length=500, blank=True)
    related_transaction = models.ForeignKey(
        "transactions.Transaction", null=True, blank=True, on_delete=models.SET_NULL, related_name="contract_transactions"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["function", "to_address", "created_at"])]

    def __str__(self):
        return f"{self.function}:{self.tx_hash[:12]} ({self.status})"


class BlockchainEvent(models.Model):
    """A decoded event log emitted by one of the TrustChain contracts."""

    contract = models.ForeignKey(SmartContract, on_delete=models.CASCADE, related_name="events")
    event_name = models.CharField(max_length=60)
    tx_hash = models.CharField(max_length=66)
    log_index = models.PositiveIntegerField()
    block_number = models.PositiveBigIntegerField()
    args = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-block_number", "-log_index"]
        constraints = [models.UniqueConstraint(fields=["tx_hash", "log_index"], name="event_unique_log")]
        indexes = [models.Index(fields=["contract", "event_name"])]

    def __str__(self):
        return f"{self.event_name}@{self.block_number}"
