"""
Transaction lifecycle: validation, signing, duplicate/double-spend protection.

Double-spend protection works at two levels:
1. Admission: inside one DB transaction we first atomically claim the
   sender's next nonce (an UPDATE, which takes the row/DB write lock on both
   PostgreSQL and SQLite), then check that confirmed balance minus pending
   outgoing amounts covers the new amount. Concurrent requests serialise.
2. Mining: every pending transaction is re-validated (hash, signature,
   running balance) before it is put in a block, and balances are moved with
   conditional UPDATEs that cannot go below zero.
"""
from datetime import timedelta
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError
from django.db import transaction as db_transaction
from django.db.models import F
from django.utils import timezone

from trustchain.errors import DuplicateTransaction, InsufficientBalance, InvalidSignature, NotFound, ValidationFailed
from wallet import crypto
from wallet.models import Wallet
from wallet.services import get_wallet_by_address, get_wallet_for_user, pending_outgoing, unlock_private_key

from . import signing
from .models import MIN_AMOUNT, Transaction

MAX_AMOUNT = Decimal("100000000000")
CLOCK_SKEW = timedelta(minutes=5)


def parse_amount(raw) -> Decimal:
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationFailed("Amount must be a number.", details={"amount": ["Enter a valid number."]})
    if not amount.is_finite() or amount < MIN_AMOUNT:
        raise ValidationFailed("Amount must be greater than zero.", details={"amount": ["Minimum is 0.00000001 MYC."]})
    if amount > MAX_AMOUNT:
        raise ValidationFailed("Amount is too large.", details={"amount": ["Maximum is 100,000,000,000 MYC."]})
    if amount.as_tuple().exponent < -8:
        raise ValidationFailed("Too many decimals.", details={"amount": ["MyCoin supports up to 8 decimal places."]})
    return amount


def resolve_receiver(sender: Wallet, receiver_address: str) -> Wallet:
    receiver_address = (receiver_address or "").strip()
    if not crypto.is_valid_address(receiver_address):
        raise ValidationFailed(
            "Invalid receiver address.",
            details={"receiver_address": ["A TrustChain address starts with MYC followed by 40 lowercase hex characters."]},
        )
    if receiver_address == sender.address:
        raise ValidationFailed("You cannot send MyCoin to your own wallet.", details={"receiver_address": ["Choose a different wallet."]})
    try:
        return get_wallet_by_address(receiver_address)
    except NotFound:
        raise ValidationFailed("Receiver not found.", details={"receiver_address": ["No registered wallet has this address."]})


def clean_note(note) -> str:
    note = (note or "").strip()
    if len(note) > 140:
        raise ValidationFailed("Note is too long.", details={"note": ["Keep the note under 140 characters."]})
    return note


def preview_transfer(user, *, receiver_address, amount, note="") -> dict:
    """Validate a transfer and describe it for the review step without signing anything."""
    sender = get_wallet_for_user(user)
    amount = parse_amount(amount)
    receiver = resolve_receiver(sender, receiver_address)
    note = clean_note(note)
    available = sender.balance - pending_outgoing(sender)
    return {
        "sender_address": sender.address,
        "receiver_address": receiver.address,
        "receiver_username": receiver.user.username,
        "amount": signing.format_amount(amount),
        "fee": "0.00000000",
        "note": note,
        "nonce": sender.next_nonce,
        "available_balance": signing.format_amount(available),
        "balance_after": signing.format_amount(available - amount),
        "sufficient_balance": available >= amount,
        "chain": settings.SIM_CHAIN_ID,
    }


def _check_duplicate_reference(sender: Wallet, client_reference):
    if not client_reference:
        return
    existing = Transaction.objects.filter(sender=sender, client_reference=client_reference).first()
    if existing:
        raise DuplicateTransaction(
            "This transaction was already submitted.",
            details={"tx_id": str(existing.tx_id), "tx_hash": existing.tx_hash, "status": existing.status},
        )


def _admit(sender: Wallet, *, receiver: Wallet, amount: Decimal, note: str, build_signed) -> Transaction:
    """Atomically claim a nonce, check spendable balance and store the signed transaction.

    ``build_signed(nonce)`` returns (payload, signature) for the claimed nonce.
    """
    with db_transaction.atomic():
        # Claiming the nonce first takes the write lock and serialises concurrent sends.
        Wallet.objects.filter(pk=sender.pk).update(next_nonce=F("next_nonce") + 1)
        locked = Wallet.objects.get(pk=sender.pk)
        nonce = locked.next_nonce - 1
        available = locked.balance - pending_outgoing(locked)
        if amount > available:
            raise InsufficientBalance(
                "Insufficient balance for this transaction.",
                details={
                    "available_balance": signing.format_amount(available),
                    "requested": signing.format_amount(amount),
                    "confirmed_balance": signing.format_amount(locked.balance),
                },
            )
        payload, signature = build_signed(nonce)
        if payload["nonce"] != nonce:
            raise ValidationFailed(
                "Transaction nonce is out of sequence.",
                details={"nonce": [f"Expected nonce {nonce}."], "expected_nonce": nonce},
            )
        if not signing.verify_payload_signature(locked.public_key, payload, signature):
            raise InvalidSignature("Digital signature verification failed. The transaction was rejected.")
        tx_hash = signing.hash_payload(payload)
        try:
            return Transaction.objects.create(
                kind=Transaction.Kind.TRANSFER,
                sender=locked,
                receiver=receiver,
                amount=amount,
                note=note,
                nonce=nonce,
                timestamp=signing.parse_timestamp(payload["timestamp"]),
                tx_hash=tx_hash,
                signature=signature,
                client_reference=build_signed.client_reference,
            )
        except IntegrityError as exc:
            raise DuplicateTransaction("A transaction with the same hash, nonce or reference already exists.") from exc


def create_signed_transfer(user, *, receiver_address, amount, note="", password, client_reference=None) -> Transaction:
    """Sign a transfer with the sender's private key (unlocked with their password) and queue it."""
    sender = get_wallet_for_user(user)
    amount = parse_amount(amount)
    receiver = resolve_receiver(sender, receiver_address)
    note = clean_note(note)
    _check_duplicate_reference(sender, client_reference)
    private_key = unlock_private_key(sender, password)

    def build_signed(nonce):
        payload = signing.build_payload(
            kind=Transaction.Kind.TRANSFER,
            sender=sender.address,
            receiver=receiver.address,
            amount=amount,
            note=note,
            nonce=nonce,
            timestamp=timezone.now(),
        )
        return payload, signing.sign_payload(private_key, payload)

    build_signed.client_reference = client_reference
    try:
        return _admit(sender, receiver=receiver, amount=amount, note=note, build_signed=build_signed)
    finally:
        del private_key


def submit_presigned_transfer(
    user, *, sender_address, receiver_address, amount, note, nonce, timestamp, signature, client_reference=None
) -> Transaction:
    """Accept a transaction that was signed outside the server (e.g. by a script holding the key)."""
    sender = get_wallet_for_user(user)
    if sender_address != sender.address:
        raise ValidationFailed("You can only broadcast transactions from your own wallet.")
    amount = parse_amount(amount)
    receiver = resolve_receiver(sender, receiver_address)
    note = clean_note(note)
    try:
        ts = signing.parse_timestamp(timestamp)
    except (TypeError, ValueError):
        raise ValidationFailed("Invalid timestamp.", details={"timestamp": ["Use the format YYYY-MM-DDTHH:MM:SS.ffffffZ (UTC)."]})
    if abs(timezone.now() - ts) > CLOCK_SKEW:
        raise ValidationFailed("Transaction timestamp is too far from the server time.")
    _check_duplicate_reference(sender, client_reference)
    payload = signing.build_payload(
        kind=Transaction.Kind.TRANSFER,
        sender=sender_address,
        receiver=receiver.address,
        amount=amount,
        note=note,
        nonce=nonce,
        timestamp=timestamp,
    )
    if not signing.verify_payload_signature(sender.public_key, payload, signature or ""):
        raise InvalidSignature("Digital signature verification failed. The transaction was rejected.")
    if Transaction.objects.filter(tx_hash=signing.hash_payload(payload)).exists():
        raise DuplicateTransaction("This exact signed transaction was already submitted.")

    def build_signed(_nonce):
        return payload, signature

    build_signed.client_reference = client_reference
    return _admit(sender, receiver=receiver, amount=amount, note=note, build_signed=build_signed)


def verify_transaction(tx: Transaction) -> dict:
    """Recompute the hash and verify the signature of a stored transaction."""
    payload = signing.payload_from_model(tx)
    recomputed = signing.hash_payload(payload)
    if tx.kind == Transaction.Kind.REWARD:
        signature_valid = None
        signature_message = "Coinbase rewards are created by the protocol and carry no signature."
    else:
        signature_valid = signing.verify_payload_signature(tx.sender.public_key, payload, tx.signature)
        signature_message = (
            "Signature matches the sender's public key." if signature_valid else "Signature does NOT match the payload."
        )
    return {
        "tx_hash": tx.tx_hash,
        "recomputed_hash": recomputed,
        "hash_valid": recomputed == tx.tx_hash,
        "signature_valid": signature_valid,
        "signature_message": signature_message,
        "signer_public_key": tx.sender.public_key if tx.sender_id else None,
        "signed_payload": payload,
        "algorithm": "ECDSA secp256k1 / SHA-256",
    }


def find_transaction(identifier: str) -> Transaction | None:
    identifier = (identifier or "").strip()
    qs = Transaction.objects.select_related("sender", "receiver", "block", "sender__user", "receiver__user")
    if len(identifier) == 64:
        return qs.filter(tx_hash=identifier.lower()).first()
    try:
        return qs.filter(tx_id=uuid.UUID(identifier)).first()
    except ValueError:
        return None
