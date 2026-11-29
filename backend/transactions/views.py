from django.db.models import Q
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from trustchain.errors import NotFound
from wallet.services import get_wallet_for_user

from . import services
from .models import Transaction
from .serializers import BroadcastSerializer, PreviewSerializer, SendSerializer, TransactionSerializer

SELECT = ("sender", "receiver", "block", "sender__user", "receiver__user")


class TransactionListCreateView(generics.ListAPIView):
    """GET: the signed-in user's transactions. POST: sign and submit a transfer."""

    serializer_class = TransactionSerializer

    def get_queryset(self):
        wallet = get_wallet_for_user(self.request.user)
        qs = Transaction.objects.filter(Q(sender=wallet) | Q(receiver=wallet)).select_related(*SELECT)
        params = self.request.query_params
        if params.get("status") in Transaction.Status.values:
            qs = qs.filter(status=params["status"])
        direction = params.get("direction")
        if direction == "sent":
            qs = qs.filter(sender=wallet)
        elif direction == "received":
            qs = qs.filter(receiver=wallet, kind=Transaction.Kind.TRANSFER)
        elif direction == "mined":
            qs = qs.filter(receiver=wallet, kind=Transaction.Kind.REWARD)
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(tx_hash__istartswith=search)
                | Q(note__icontains=search)
                | Q(sender__address__istartswith=search)
                | Q(receiver__address__istartswith=search)
            )
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["wallet"] = get_wallet_for_user(self.request.user)
        return ctx

    def post(self, request):
        serializer = SendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        tx = services.create_signed_transfer(
            request.user,
            receiver_address=data["receiver_address"],
            amount=data["amount"],
            note=data.get("note", ""),
            password=data["password"],
            client_reference=data.get("client_reference"),
        )
        tx = Transaction.objects.select_related(*SELECT).get(pk=tx.pk)
        return Response(TransactionSerializer(tx, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


class TransactionPreviewView(APIView):
    def post(self, request):
        serializer = PreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.preview_transfer(request.user, **serializer.validated_data))


class TransactionBroadcastView(APIView):
    """Submit a transaction that was signed outside the server."""

    def post(self, request):
        serializer = BroadcastSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = services.submit_presigned_transfer(request.user, **serializer.validated_data)
        tx = Transaction.objects.select_related(*SELECT).get(pk=tx.pk)
        return Response(TransactionSerializer(tx).data, status=status.HTTP_201_CREATED)


class TransactionDetailView(APIView):
    """Any transaction on the public simulation ledger, by tx ID (UUID) or tx hash."""

    def get(self, request, identifier):
        tx = services.find_transaction(identifier)
        if not tx:
            raise NotFound("Transaction not found.")
        wallet = getattr(request.user, "wallet", None)
        data = TransactionSerializer(tx, context={"wallet": wallet}).data
        data["verification"] = services.verify_transaction(tx)
        data["is_participant"] = bool(wallet and wallet.pk in (tx.sender_id, tx.receiver_id))
        from smartcontracts.models import ContractTransaction

        anchor = (
            ContractTransaction.objects.filter(related_transaction=tx, function__in=["registerTransaction", "updateStatus"])
            .order_by("-created_at")
            .first()
        )
        data["registry_anchor"] = (
            {"eth_tx_hash": anchor.tx_hash, "status": anchor.status, "block_number": anchor.block_number, "function": anchor.function}
            if anchor
            else None
        )
        return Response(data)


class TransactionVerifyView(APIView):
    def get(self, request, identifier):
        tx = services.find_transaction(identifier)
        if not tx:
            raise NotFound("Transaction not found.")
        return Response(services.verify_transaction(tx))


class PendingPoolView(generics.ListAPIView):
    """The mempool: every pending transaction waiting to be mined."""

    serializer_class = TransactionSerializer

    def get_queryset(self):
        return Transaction.objects.filter(status=Transaction.Status.PENDING).select_related(*SELECT).order_by("timestamp")
