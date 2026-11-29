from django.db.models import Q
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from api.throttling import ScopedThrottle
from transactions.services import find_transaction
from trustchain.errors import NotFound, ValidationFailed

from . import services
from .models import BlockchainEvent, ContractTransaction, SmartContract


class ContractTransactionSerializer(serializers.ModelSerializer):
    contract_name = serializers.CharField(source="contract.name", default=None)
    contract_address = serializers.CharField(source="contract.address", default=None)
    username = serializers.CharField(source="user.username", default=None)
    related_tx_hash = serializers.CharField(source="related_transaction.tx_hash", default=None)
    related_tx_id = serializers.UUIDField(source="related_transaction.tx_id", default=None)

    class Meta:
        model = ContractTransaction
        fields = [
            "tx_hash",
            "contract_name",
            "contract_address",
            "function",
            "origin",
            "username",
            "from_address",
            "to_address",
            "amount",
            "chain_id",
            "status",
            "block_number",
            "gas_used",
            "error",
            "related_tx_hash",
            "related_tx_id",
            "created_at",
            "confirmed_at",
        ]


class BlockchainEventSerializer(serializers.ModelSerializer):
    contract_name = serializers.CharField(source="contract.name")
    contract_address = serializers.CharField(source="contract.address")

    class Meta:
        model = BlockchainEvent
        fields = ["id", "contract_name", "contract_address", "event_name", "tx_hash", "log_index", "block_number", "args", "created_at"]


class ContractStatusView(APIView):
    def get(self, request):
        return Response(services.contracts_status(request.user))


class TokenBalanceView(APIView):
    def get(self, request, address):
        return Response(services.token_balance(address))


class AddressSerializer(serializers.Serializer):
    address = serializers.CharField(max_length=42)


class FaucetView(APIView):
    throttle_classes = [ScopedThrottle]
    throttle_scope = "faucet"

    def post(self, request):
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ct = services.faucet(request.user, serializer.validated_data["address"])
        return Response(ContractTransactionSerializer(ct).data, status=status.HTTP_201_CREATED)


class MintSerializer(serializers.Serializer):
    to = serializers.CharField(max_length=42)
    amount = serializers.CharField(max_length=40)


class MintView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        serializer = MintSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ct = services.mint_tokens(request.user, serializer.validated_data["to"], serializer.validated_data["amount"])
        return Response(ContractTransactionSerializer(ct).data, status=status.HTTP_201_CREATED)


class UnauthorizedMintCheckView(APIView):
    """Security demo: dry-run mint() from a non-owner account and show the revert."""

    def post(self, request):
        return Response(services.simulate_unauthorized_mint(request.data.get("from_address")))


class TrackTransactionView(APIView):
    def post(self, request):
        tx_hash = (request.data.get("tx_hash") or "").strip()
        ct = services.track_user_transaction(request.user, tx_hash)
        return Response(ContractTransactionSerializer(ct).data, status=status.HTTP_201_CREATED)


class ContractTransactionListView(generics.ListAPIView):
    serializer_class = ContractTransactionSerializer

    def get_queryset(self):
        qs = ContractTransaction.objects.select_related("contract", "user", "related_transaction")
        params = self.request.query_params
        if params.get("scope") == "mine":
            linked = getattr(getattr(self.request.user, "profile", None), "ethereum_address", "")
            cond = Q(user=self.request.user)
            if linked:
                cond |= Q(from_address__iexact=linked) | Q(to_address__iexact=linked)
            qs = qs.filter(cond)
        if params.get("contract") in SmartContract.Name.values:
            qs = qs.filter(contract__name=params["contract"])
        if params.get("status") in ContractTransaction.Status.values:
            qs = qs.filter(status=params["status"])
        if params.get("related"):
            qs = qs.filter(related_transaction__tx_hash=params["related"])
        return qs


class ContractTransactionDetailView(APIView):
    def get(self, request, tx_hash):
        ct = ContractTransaction.objects.select_related("contract", "user", "related_transaction").filter(tx_hash__iexact=tx_hash).first()
        if not ct:
            raise NotFound("No tracked contract transaction with this hash.")
        if ct.status == ContractTransaction.Status.PENDING:
            ct = services.refresh_transaction(ct)
        return Response(ContractTransactionSerializer(ct).data)


def _sim_tx(identifier):
    tx = find_transaction(identifier)
    if not tx:
        raise NotFound("Simulation-ledger transaction not found.")
    return tx


class RegistryRegisterView(APIView):
    def post(self, request):
        identifier = request.data.get("tx_id") or request.data.get("tx_hash")
        if not identifier:
            raise ValidationFailed("Provide tx_id or tx_hash of a simulation-ledger transaction.")
        ct = services.register_on_chain(request.user, _sim_tx(identifier))
        return Response(ContractTransactionSerializer(ct).data, status=status.HTTP_201_CREATED)


class RegistryUpdateStatusView(APIView):
    def post(self, request):
        identifier = request.data.get("tx_id") or request.data.get("tx_hash")
        if not identifier:
            raise ValidationFailed("Provide tx_id or tx_hash of a simulation-ledger transaction.")
        ct = services.update_status_on_chain(request.user, _sim_tx(identifier))
        return Response(ContractTransactionSerializer(ct).data)


class RegistryVerifyView(APIView):
    def get(self, request, identifier):
        return Response(services.verify_on_chain(_sim_tx(identifier)))


class EventListView(generics.ListAPIView):
    serializer_class = BlockchainEventSerializer

    def get_queryset(self):
        qs = BlockchainEvent.objects.select_related("contract").filter(contract__is_active=True)
        if self.request.query_params.get("contract") in SmartContract.Name.values:
            qs = qs.filter(contract__name=self.request.query_params["contract"])
        return qs


class EventSyncView(APIView):
    def post(self, request):
        return Response(services.sync_events())


class DeployContractsView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        return Response(services.deploy_contracts(user=request.user), status=status.HTTP_201_CREATED)
