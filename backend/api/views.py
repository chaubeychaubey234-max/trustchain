from django.db.models import Q, Sum
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from blockchain import services as chain
from blockchain.models import MiningReward
from explorer.views import network_stats
from transactions.models import Transaction
from transactions.serializers import TransactionSerializer
from transactions.signing import format_amount
from wallet import services as wallets


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        tip = chain.latest_block()
        return Response({"status": "ok", "service": "trustchain-api", "block_height": tip.index})


class DashboardView(APIView):
    """Everything the main dashboard needs in one request."""

    def get(self, request):
        wallet = wallets.get_wallet_for_user(request.user)
        summary = wallets.balance_summary(wallet)
        recent = (
            Transaction.objects.filter(Q(sender=wallet) | Q(receiver=wallet))
            .select_related("sender", "receiver", "block", "sender__user", "receiver__user")
            .order_by("-timestamp")[:6]
        )
        report = chain.validate_ledger()
        rewards = MiningReward.objects.filter(wallet=wallet).aggregate(s=Sum("amount"))["s"]
        return Response(
            {
                "wallet": {
                    "address": wallet.address,
                    "confirmed_balance": format_amount(summary["confirmed_balance"]),
                    "available_balance": format_amount(summary["available_balance"]),
                    "pending_outgoing": format_amount(summary["pending_outgoing"]),
                    "pending_incoming": format_amount(summary["pending_incoming"]),
                },
                "transactions": summary["transaction_counts"],
                "mining": {
                    "blocks_mined": wallet.mined_blocks.count(),
                    "total_rewards": format_amount(rewards or 0),
                },
                "recent_transactions": TransactionSerializer(recent, many=True, context={"wallet": wallet}).data,
                "activity": wallets.activity_series(wallet, 14),
                "network": network_stats(),
                "health": {
                    "valid": report["valid"],
                    "status": report["status"],
                    "blocks_checked": report["blocks_checked"],
                    "transactions_checked": report["transactions_checked"],
                    "error_count": len(report["errors"]),
                    "first_invalid_block": report["first_invalid_block"],
                    "checks": report["checks"],
                    "validated_at": report["validated_at"],
                    "duration_ms": report["duration_ms"],
                },
            }
        )
