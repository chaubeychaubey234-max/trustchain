"""Read-only explorer over the Python simulation ledger."""
import re
import uuid
from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from blockchain import services as chain
from blockchain.models import Block, MiningReward
from transactions.models import Transaction
from transactions.serializers import TransactionSerializer
from transactions.signing import format_amount
from trustchain.errors import NotFound, ValidationFailed
from wallet import crypto
from wallet.models import Wallet


class BlockSummarySerializer(serializers.ModelSerializer):
    miner_address = serializers.CharField(read_only=True)
    miner_username = serializers.SerializerMethodField()
    reward = serializers.SerializerMethodField()

    class Meta:
        model = Block
        fields = [
            "index",
            "hash",
            "previous_hash",
            "merkle_root",
            "nonce",
            "difficulty",
            "timestamp",
            "miner_address",
            "miner_username",
            "tx_count",
            "size_bytes",
            "mining_time_ms",
            "hash_attempts",
            "reward",
        ]

    def get_miner_username(self, block):
        return block.miner.user.username if block.miner_id else None

    def get_reward(self, block):
        reward = getattr(block, "reward", None) if block.index > 0 else None
        return format_amount(reward.amount) if reward else None


class BlockListView(generics.ListAPIView):
    serializer_class = BlockSummarySerializer

    def get_queryset(self):
        chain.ensure_genesis()
        return Block.objects.select_related("miner", "miner__user", "reward").order_by("-index")


class BlockDetailView(APIView):
    def get(self, request, index):
        block = chain.get_block(index)
        data = BlockSummarySerializer(block).data
        txs = block.transactions.select_related("sender", "receiver", "sender__user", "receiver__user", "block").order_by("position")
        data["transactions"] = TransactionSerializer(txs, many=True).data
        data["next_index"] = index + 1 if Block.objects.filter(index=index + 1).exists() else None
        data["previous_index"] = index - 1 if index > 0 else None
        data["confirmations"] = chain.latest_block().index - index + 1
        return Response(data)


class ChainVisualView(APIView):
    """The most recent blocks with their hash links, for the connected-chain visual."""

    def get(self, request):
        try:
            limit = max(2, min(int(request.query_params.get("limit", 8)), 30))
        except ValueError:
            limit = 8
        chain.ensure_genesis()
        blocks = list(Block.objects.select_related("miner").order_by("-index")[:limit])[::-1]
        return Response(
            [
                {
                    "index": b.index,
                    "hash": b.hash,
                    "previous_hash": b.previous_hash,
                    "nonce": b.nonce,
                    "tx_count": b.tx_count,
                    "timestamp": b.timestamp,
                    "miner_address": b.miner_address,
                }
                for b in blocks
            ]
        )


HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
MAX_INDEX = 2**31 - 1


class SearchView(APIView):
    """Search by block number, block hash, transaction hash, transaction ID or wallet address."""

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if not q:
            raise ValidationFailed("Enter a block number, hash, transaction ID or wallet address.")
        if q.lstrip("#").isdigit():
            number = int(q.lstrip("#"))
            block = Block.objects.filter(index=number).first() if number <= MAX_INDEX else None
            if block:
                return Response({"type": "block", "block_index": block.index})
        elif HEX64.match(q):
            tx = Transaction.objects.filter(tx_hash=q.lower()).first()
            if tx:
                return Response({"type": "transaction", "tx_id": str(tx.tx_id), "tx_hash": tx.tx_hash})
            block = Block.objects.filter(hash=q.lower()).first()
            if block:
                return Response({"type": "block", "block_index": block.index})
        elif crypto.is_valid_address(q):
            wallet = Wallet.objects.select_related("user").filter(address=q).first()
            if wallet:
                sent = wallet.sent_transactions.count()
                received = wallet.received_transactions.count()
                recent = (
                    Transaction.objects.filter(sender=wallet) | Transaction.objects.filter(receiver=wallet)
                ).select_related("sender", "receiver", "block", "sender__user", "receiver__user")[:10]
                return Response(
                    {
                        "type": "wallet",
                        "address": wallet.address,
                        "username": wallet.user.username,
                        "balance": format_amount(wallet.balance),
                        "transactions_sent": sent,
                        "transactions_received": received,
                        "blocks_mined": wallet.mined_blocks.count(),
                        "recent_transactions": TransactionSerializer(recent, many=True).data,
                    }
                )
        else:
            try:
                tx = Transaction.objects.filter(tx_id=uuid.UUID(q)).first()
            except ValueError:
                tx = None
            if tx:
                return Response({"type": "transaction", "tx_id": str(tx.tx_id), "tx_hash": tx.tx_hash})
        raise NotFound(f"Nothing on the ledger matches '{q[:80]}'.")


def network_stats() -> dict:
    tip = chain.latest_block()
    blocks = Block.objects.filter(index__gt=0)
    recent = list(Block.objects.order_by("-index").values_list("timestamp", flat=True)[:11])
    intervals = [(recent[i] - recent[i + 1]).total_seconds() for i in range(len(recent) - 1)]
    agg = blocks.aggregate(avg_ms=Avg("mining_time_ms"), attempts=Sum("hash_attempts"), total_ms=Sum("mining_time_ms"))
    tx_counts = Transaction.objects.aggregate(
        total=Count("id"),
        transfers=Count("id", filter=Q(kind="transfer")),
        confirmed=Count("id", filter=Q(status=Transaction.Status.CONFIRMED)),
        pending=Count("id", filter=Q(status=Transaction.Status.PENDING)),
        failed=Count("id", filter=Q(status=Transaction.Status.FAILED)),
    )
    day_ago = timezone.now() - timedelta(hours=24)
    supply = MiningReward.objects.aggregate(s=Sum("amount"))["s"] or Decimal("0")
    return {
        "block_height": tip.index,
        "total_blocks": tip.index + 1,
        "total_transactions": tx_counts["total"],
        "total_transfers": tx_counts["transfers"],
        "confirmed_transactions": tx_counts["confirmed"],
        "pending_transactions": tx_counts["pending"],
        "failed_transactions": tx_counts["failed"],
        "wallets": Wallet.objects.count(),
        "circulating_supply": format_amount(supply),
        "transfer_volume_24h": format_amount(
            Transaction.objects.filter(kind="transfer", status="confirmed", confirmed_at__gte=day_ago).aggregate(s=Sum("amount"))["s"]
            or Decimal("0")
        ),
        "average_block_interval_s": round(sum(intervals) / len(intervals), 1) if intervals else None,
        "average_mining_time_ms": round(agg["avg_ms"] or 0),
        "average_hash_rate": int((agg["attempts"] or 0) / ((agg["total_ms"] or 0) / 1000)) if agg["total_ms"] else 0,
        "latest_block_hash": tip.hash,
        "latest_block_time": tip.timestamp,
    }


class NetworkStatsView(APIView):
    def get(self, request):
        return Response(network_stats())
