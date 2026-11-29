from rest_framework.response import Response
from rest_framework.views import APIView

from transactions.signing import format_amount
from trustchain.errors import ValidationFailed

from . import crypto, services


class MyWalletView(APIView):
    """Wallet details for the signed-in user. Private key material is never returned."""

    def get(self, request):
        wallet = services.get_wallet_for_user(request.user)
        summary = services.balance_summary(wallet)
        return Response(
            {
                "address": wallet.address,
                "public_key": wallet.public_key,
                "key_algorithm": "ECDSA secp256k1",
                "key_storage": "AES-256-GCM encrypted with a scrypt key derived from your password",
                "next_nonce": wallet.next_nonce,
                "created_at": wallet.created_at,
                "owner": request.user.username,
                "confirmed_balance": format_amount(summary["confirmed_balance"]),
                "pending_outgoing": format_amount(summary["pending_outgoing"]),
                "pending_incoming": format_amount(summary["pending_incoming"]),
                "available_balance": format_amount(summary["available_balance"]),
                "transaction_counts": summary["transaction_counts"],
                "blocks_mined": wallet.mined_blocks.count(),
            }
        )


class WalletActivityView(APIView):
    def get(self, request):
        wallet = services.get_wallet_for_user(request.user)
        try:
            days = int(request.query_params.get("days", 14))
        except ValueError:
            days = 14
        return Response({"days": days, "series": services.activity_series(wallet, days)})


class WalletLookupView(APIView):
    """Check that a receiver address belongs to a registered wallet (used by the send form)."""

    def get(self, request, address):
        if not crypto.is_valid_address(address):
            raise ValidationFailed("Invalid TrustChain address format.")
        wallet = services.get_wallet_by_address(address)
        profile = getattr(wallet.user, "profile", None)
        return Response(
            {
                "address": wallet.address,
                "username": wallet.user.username,
                "display_name": profile.display_name if profile else wallet.user.username,
                "is_self": wallet.user_id == request.user.pk,
            }
        )
