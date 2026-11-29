from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.throttling import ScopedThrottle

from transactions.signing import format_amount
from trustchain.errors import PermissionDenied
from wallet.services import get_wallet_for_user

from . import jobs, services
from .models import MiningReward


class MiningStatusView(APIView):
    def get(self, request):
        wallet = get_wallet_for_user(request.user)
        data = services.mining_status(wallet)
        job = jobs.active_job()
        data["active_job"] = {**job.to_dict(), "is_mine": job.user_id == request.user.pk} if job else None
        return Response(data)


class MineBlockView(APIView):
    """Start mining a block in the background. Poll the returned job for live progress."""

    def post(self, request):
        wallet = get_wallet_for_user(request.user)
        job = jobs.start_job(request.user, wallet)
        return Response(job.to_dict(), status=status.HTTP_202_ACCEPTED)


class MiningJobView(APIView):
    def get(self, request, job_id):
        job = jobs.get_job(job_id)
        if job.user_id != request.user.pk and not request.user.is_staff:
            raise PermissionDenied("This mining job belongs to another user.")
        return Response(job.to_dict())


class MiningRewardSerializer(serializers.ModelSerializer):
    block_index = serializers.IntegerField(source="block.index")
    block_hash = serializers.CharField(source="block.hash")
    miner_address = serializers.CharField(source="wallet.address")
    miner_username = serializers.CharField(source="wallet.user.username")
    tx_count = serializers.IntegerField(source="block.tx_count")
    nonce = serializers.IntegerField(source="block.nonce")
    difficulty = serializers.IntegerField(source="block.difficulty")
    mining_time_ms = serializers.IntegerField(source="block.mining_time_ms")
    hash_attempts = serializers.IntegerField(source="block.hash_attempts")
    timestamp = serializers.DateTimeField(source="block.timestamp")
    tx_hash = serializers.CharField(source="transaction.tx_hash")

    class Meta:
        model = MiningReward
        fields = [
            "block_index",
            "block_hash",
            "miner_address",
            "miner_username",
            "amount",
            "tx_count",
            "nonce",
            "difficulty",
            "mining_time_ms",
            "hash_attempts",
            "timestamp",
            "tx_hash",
        ]


class MiningHistoryView(generics.ListAPIView):
    serializer_class = MiningRewardSerializer

    def get_queryset(self):
        qs = MiningReward.objects.select_related("block", "wallet", "wallet__user", "transaction")
        if self.request.query_params.get("scope") == "mine":
            qs = qs.filter(wallet=get_wallet_for_user(self.request.user))
        return qs.order_by("-block__index")


class ValidateChainView(APIView):
    throttle_classes = [ScopedThrottle]
    throttle_scope = "heavy"

    def get(self, request):
        return Response(services.validate_ledger())


class TamperDemoSerializer(serializers.Serializer):
    block_index = serializers.IntegerField(min_value=1)
    field = serializers.ChoiceField(choices=list(services.TAMPER_FIELDS))
    value = serializers.CharField(max_length=140)
    tx_position = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    remine = serializers.BooleanField(default=False)


class TamperDemoView(APIView):
    """Run the tamper-detection demo on an isolated copy of the chain."""

    throttle_classes = [ScopedThrottle]
    throttle_scope = "heavy"

    def get(self, request):
        snapshot = services.chain_snapshot()
        return Response(
            {
                "fields": services.TAMPER_FIELDS,
                "blocks": [
                    {
                        "index": b["index"],
                        "hash": b["hash"],
                        "nonce": b["nonce"],
                        "transactions": [
                            {"position": i, "kind": t["kind"], "amount": t["amount"], "receiver": t["receiver"], "note": t["note"]}
                            for i, t in enumerate(b["transactions"])
                        ],
                    }
                    for b in snapshot
                    if b["index"] > 0
                ],
            }
        )

    def post(self, request):
        serializer = TamperDemoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.tamper_demo(**serializer.validated_data))


class SystemConfigView(APIView):
    def get(self, request):
        from django.conf import settings

        return Response(
            {
                "simulation_chain_id": settings.SIM_CHAIN_ID,
                "mining_difficulty": settings.MINING_DIFFICULTY,
                "block_reward": format_amount(settings.BLOCK_REWARD),
                "max_transactions_per_block": settings.MAX_TRANSACTIONS_PER_BLOCK,
                "signature_algorithm": "ECDSA secp256k1 + SHA-256",
                "hash_algorithm": "SHA-256",
                "consensus": "Proof-of-Work (SHA-256 hash <= target)",
                "eth_rpc_url": settings.ETH_RPC_URL,
                "eth_expected_chain_id": settings.ETH_EXPECTED_CHAIN_ID,
                "token_faucet_amount": settings.TOKEN_FAUCET_AMOUNT,
            }
        )
