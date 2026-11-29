"""Wallet business logic: creation, unlocking, re-keying and balance summaries."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction as db_transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from trustchain.errors import NotFound, WalletLocked

from . import crypto
from .models import Wallet

ZERO = Decimal("0")


def _aad(wallet_address: str) -> bytes:
    # Binds the ciphertext to its wallet so it cannot be swapped between rows.
    return f"trustchain-wallet:{wallet_address}".encode()


def _blob(wallet: Wallet) -> crypto.EncryptedKey:
    return crypto.EncryptedKey(
        ciphertext=wallet.encrypted_private_key,
        salt=wallet.key_salt,
        nonce=wallet.key_nonce,
        n=wallet.kdf_n,
        r=wallet.kdf_r,
        p=wallet.kdf_p,
    )


def _apply_encrypted(wallet: Wallet, blob: crypto.EncryptedKey) -> None:
    wallet.encrypted_private_key = blob.ciphertext
    wallet.key_salt = blob.salt
    wallet.key_nonce = blob.nonce
    wallet.kdf_n, wallet.kdf_r, wallet.kdf_p = blob.n, blob.r, blob.p


def create_wallet(user, password: str) -> Wallet:
    """Generate a fresh secp256k1 key pair and store it encrypted with the user's password."""
    existing = Wallet.objects.filter(user=user).first()
    if existing:
        return existing
    private_key = crypto.generate_private_key()
    public_hex = crypto.public_key_hex(private_key)
    address = crypto.address_from_public_key(public_hex)
    blob = crypto.encrypt_private_key(
        private_key, password, associated_data=_aad(address), n=settings.WALLET_SCRYPT_N, pepper=settings.WALLET_KEY_PEPPER
    )
    wallet = Wallet(user=user, address=address, public_key=public_hex)
    _apply_encrypted(wallet, blob)
    wallet.save()
    return wallet


def unlock_private_key(wallet: Wallet, password: str):
    """Decrypt the private key in memory for a single signing operation."""
    try:
        return crypto.decrypt_private_key(
            _blob(wallet), password, associated_data=_aad(wallet.address), pepper=settings.WALLET_KEY_PEPPER
        )
    except crypto.KeyDecryptionError as exc:
        raise WalletLocked("Incorrect password. The wallet key could not be unlocked for signing.") from exc


@db_transaction.atomic
def rekey_wallet(wallet: Wallet, old_password: str, new_password: str) -> None:
    """Re-encrypt the private key after a password change. The key pair itself never changes."""
    private_key = unlock_private_key(wallet, old_password)
    blob = crypto.encrypt_private_key(
        private_key,
        new_password,
        associated_data=_aad(wallet.address),
        n=settings.WALLET_SCRYPT_N,
        pepper=settings.WALLET_KEY_PEPPER,
    )
    _apply_encrypted(wallet, blob)
    wallet.save(update_fields=["encrypted_private_key", "key_salt", "key_nonce", "kdf_n", "kdf_r", "kdf_p"])


def get_wallet_for_user(user) -> Wallet:
    try:
        return user.wallet
    except Wallet.DoesNotExist as exc:
        raise NotFound("This account does not have a wallet yet. Log in again to create one.") from exc


def get_wallet_by_address(address: str) -> Wallet:
    wallet = Wallet.objects.select_related("user").filter(address=address).first()
    if wallet is None:
        raise NotFound("No TrustChain wallet exists with this address.")
    return wallet


def pending_outgoing(wallet: Wallet) -> Decimal:
    from transactions.models import Transaction

    total = Transaction.objects.filter(sender=wallet, status=Transaction.Status.PENDING).aggregate(s=Sum("amount"))["s"]
    return total or ZERO


def balance_summary(wallet: Wallet) -> dict:
    from transactions.models import Transaction

    pending = Transaction.objects.filter(status=Transaction.Status.PENDING)
    out_pending = pending.filter(sender=wallet).aggregate(s=Sum("amount"))["s"] or ZERO
    in_pending = pending.filter(receiver=wallet).aggregate(s=Sum("amount"))["s"] or ZERO
    counts = Transaction.objects.filter(Q(sender=wallet) | Q(receiver=wallet)).aggregate(
        total=Count("id"),
        confirmed=Count("id", filter=Q(status=Transaction.Status.CONFIRMED)),
        pending=Count("id", filter=Q(status=Transaction.Status.PENDING)),
        failed=Count("id", filter=Q(status=Transaction.Status.FAILED)),
    )
    return {
        "confirmed_balance": wallet.balance,
        "pending_outgoing": out_pending,
        "pending_incoming": in_pending,
        "available_balance": wallet.balance - out_pending,
        "transaction_counts": counts,
    }


def activity_series(wallet: Wallet, days: int = 14) -> list[dict]:
    """Daily confirmed sent/received/mined totals for charts (zero-filled)."""
    from transactions.models import Transaction

    days = max(1, min(days, 90))
    start = (timezone.now() - timedelta(days=days - 1)).date()
    confirmed = Transaction.objects.filter(status=Transaction.Status.CONFIRMED, confirmed_at__date__gte=start)

    def grouped(qs):
        rows = qs.annotate(day=TruncDate("confirmed_at")).values("day").annotate(total=Sum("amount"), n=Count("id"))
        return {row["day"]: row for row in rows}

    sent = grouped(confirmed.filter(sender=wallet))
    received = grouped(confirmed.filter(receiver=wallet, kind=Transaction.Kind.TRANSFER))
    mined = grouped(confirmed.filter(receiver=wallet, kind=Transaction.Kind.REWARD))
    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        series.append(
            {
                "date": day.isoformat(),
                "sent": str(sent.get(day, {}).get("total") or ZERO),
                "received": str(received.get(day, {}).get("total") or ZERO),
                "mined": str(mined.get(day, {}).get("total") or ZERO),
                "transactions": sum(d.get(day, {}).get("n", 0) for d in (sent, received, mined)),
            }
        )
    return series
