"""
Canonical transaction payloads, hashing and signature checks.

The payload is serialised as canonical JSON (sorted keys, no whitespace).
tx_hash = SHA-256(payload) and the signature is ECDSA(secp256k1, SHA-256)
over the same bytes. Any change to any field changes the hash and breaks
the signature. These functions are pure so the chain validator can run them
over an isolated copy of the ledger.
"""
import hashlib
import json
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal

from django.conf import settings

from wallet import crypto

COINBASE = "COINBASE"
AMOUNT_QUANTUM = Decimal("0.00000001")


def canonical_json(data) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def format_amount(amount) -> str:
    return f"{Decimal(str(amount)).quantize(AMOUNT_QUANTUM, rounding=ROUND_DOWN):f}"


def format_timestamp(value) -> str:
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_timestamp(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def build_payload(*, kind, sender, receiver, amount, note, nonce, timestamp, chain_id=None) -> dict:
    return {
        "chain": chain_id or settings.SIM_CHAIN_ID,
        "kind": kind,
        "sender": sender,
        "receiver": receiver,
        "amount": format_amount(amount),
        "note": note or "",
        "nonce": int(nonce),
        "timestamp": format_timestamp(timestamp),
    }


def payload_bytes(payload: dict) -> bytes:
    return canonical_json(payload).encode("utf-8")


def hash_payload(payload: dict) -> str:
    return hashlib.sha256(payload_bytes(payload)).hexdigest()


def payload_from_record(record: dict) -> dict:
    """Build the payload from a plain-dict transaction record (as used by the validator)."""
    return build_payload(
        kind=record["kind"],
        sender=record["sender"],
        receiver=record["receiver"],
        amount=record["amount"],
        note=record.get("note", ""),
        nonce=record["nonce"],
        timestamp=record["timestamp"],
        chain_id=record.get("chain"),
    )


def payload_from_model(tx) -> dict:
    return build_payload(
        kind=tx.kind,
        sender=tx.sender_address,
        receiver=tx.receiver_address,
        amount=tx.amount,
        note=tx.note,
        nonce=tx.nonce,
        timestamp=tx.timestamp,
    )


def sign_payload(private_key, payload: dict) -> str:
    return crypto.sign_message(private_key, payload_bytes(payload))


def verify_payload_signature(public_key_hex: str, payload: dict, signature_hex: str) -> bool:
    if not public_key_hex or not signature_hex:
        return False
    if crypto.address_from_public_key(public_key_hex) != payload.get("sender"):
        return False
    return crypto.verify_signature(public_key_hex, payload_bytes(payload), signature_hex)
