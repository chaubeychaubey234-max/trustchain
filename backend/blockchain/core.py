"""
Pure blockchain logic (no database access).

Block hash = SHA-256( canonical_header_json + ":" + nonce )
where the header holds index, timestamp, previous_hash, merkle_root,
difficulty, miner and tx_count. Proof-of-Work uses a Bitcoin-style target:
read as a 256-bit number, the hash must have at least ``difficulty`` leading
zero bits (hash <= target). Every extra bit doubles the expected work.

Everything here works on plain dicts, so the validator can check either the
real ledger or an isolated, deliberately tampered copy of it.
"""
import hashlib
import time
from decimal import Decimal, InvalidOperation

from transactions import signing

GENESIS_PREVIOUS_HASH = "0" * 64
COINBASE = signing.COINBASE


def sha256_hex(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def merkle_root(tx_hashes: list[str]) -> str:
    if not tx_hashes:
        return sha256_hex("")
    level = list(tx_hashes)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [sha256_hex(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def block_header(*, index, timestamp, previous_hash, merkle, difficulty, miner, tx_count) -> dict:
    return {
        "index": int(index),
        "timestamp": signing.format_timestamp(timestamp),
        "previous_hash": previous_hash,
        "merkle_root": merkle,
        "difficulty": int(difficulty),
        "miner": miner,
        "tx_count": int(tx_count),
    }


def header_prefix(header: dict) -> str:
    return signing.canonical_json(header) + ":"


def compute_block_hash(header: dict, nonce: int) -> str:
    return sha256_hex(header_prefix(header) + str(nonce))


def target_hex(difficulty: int) -> str:
    """Largest hash (64 hex chars) with ``difficulty`` leading zero bits."""
    return format((1 << (256 - difficulty)) - 1, "064x")


def meets_difficulty(block_hash: str, difficulty: int) -> bool:
    return 1 <= difficulty <= 255 and len(block_hash) == 64 and block_hash.lower() <= target_hex(difficulty)


class MiningCancelled(Exception):
    pass


def proof_of_work(header: dict, difficulty: int, *, progress=None, report_every=25_000, should_stop=None):
    """Search nonces until the hash is at or below the difficulty target.

    ``progress(nonce, last_hash, elapsed_seconds)`` is called every ``report_every``
    attempts so callers can show a live nonce counter. Returns (nonce, hash, attempts, seconds).
    """
    target = target_hex(difficulty)
    base = hashlib.sha256(header_prefix(header).encode("utf-8"))
    started = time.perf_counter()
    nonce = 0
    while True:
        h = base.copy()
        h.update(str(nonce).encode("ascii"))
        digest = h.hexdigest()
        if digest <= target:  # equal-length lowercase hex compares like the numbers
            return nonce, digest, nonce + 1, time.perf_counter() - started
        nonce += 1
        if nonce % report_every == 0:
            if progress:
                progress(nonce, digest, time.perf_counter() - started)
            if should_stop and should_stop():
                raise MiningCancelled()


def block_size_bytes(header: dict, transactions: list[dict]) -> int:
    return len(signing.canonical_json({"header": header, "transactions": transactions}).encode("utf-8"))


# ---------------------------------------------------------------------------
# Chain validation
# ---------------------------------------------------------------------------
CHECKS = {
    "block_order": "Block ordering",
    "previous_hash": "Previous hash references",
    "block_hash": "Block hashes",
    "proof_of_work": "Proof-of-Work difficulty",
    "merkle_root": "Merkle roots",
    "transaction_hash": "Transaction validity",
    "signature": "Transaction signatures",
    "duplicate": "Duplicate transactions",
    "balance": "Balance consistency",
}


def _tx_payload(tx: dict) -> dict:
    return signing.payload_from_record(tx)


def _parse_amount(value):
    """Return a finite Decimal or None (corrupted data must be reported, never crash the validator)."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return amount if amount.is_finite() else None


def _parse_time(value):
    try:
        return signing.parse_timestamp(signing.format_timestamp(value))
    except (TypeError, ValueError, AttributeError):
        return None


def validate_chain(blocks: list[dict], *, recorded_balances: dict | None = None, chain_id: str | None = None) -> dict:
    """Validate a full chain given as plain dicts ordered by index.

    Each block dict: index, timestamp, previous_hash, hash, merkle_root, nonce,
    difficulty, miner, transactions (list), reward_amount (str or None).
    Each tx dict: tx_hash, kind, sender, receiver, amount, note, nonce,
    timestamp, signature, sender_public_key, status.
    """
    started = time.perf_counter()
    errors: list[dict] = []
    failures = {key: 0 for key in CHECKS}
    seen_hashes: set[str] = set()
    seen_sender_nonces: set[tuple] = set()
    balances: dict[str, Decimal] = {}
    tx_checked = 0

    def fail(check, block_index, message, *, expected=None, actual=None, tx_hash=None):
        failures[check] += 1
        errors.append(
            {
                "check": check,
                "check_label": CHECKS[check],
                "block_index": block_index,
                "tx_hash": tx_hash,
                "message": message,
                "expected": expected,
                "actual": actual,
            }
        )

    previous = None
    for position, block in enumerate(blocks):
        idx = block["index"]
        if idx != position:
            fail("block_order", idx, f"Block at position {position} has index {idx}.", expected=str(position), actual=str(idx))
        block_time = _parse_time(block["timestamp"])
        if block_time is None:
            fail("block_order", idx, f"Block timestamp '{block['timestamp']}' is not a valid UTC timestamp.")
        elif previous is not None and _parse_time(previous["timestamp"]) and block_time < _parse_time(previous["timestamp"]):
            fail("block_order", idx, "Block timestamp is earlier than the previous block.")

        expected_prev = previous["hash"] if previous else GENESIS_PREVIOUS_HASH
        if block["previous_hash"] != expected_prev:
            fail(
                "previous_hash",
                idx,
                "previous_hash does not match the hash of the preceding block.",
                expected=expected_prev,
                actual=block["previous_hash"],
            )

        recomputed_tx_hashes = []
        reward_txs = 0
        for tx in block["transactions"]:
            tx_checked += 1
            amount = _parse_amount(tx.get("amount"))
            try:
                payload = _tx_payload({**tx, "chain": chain_id})
                recomputed = signing.hash_payload(payload)
            except (InvalidOperation, ValueError, TypeError, KeyError) as exc:
                payload, recomputed = None, sha256_hex(f"malformed:{tx.get('tx_hash')}")
                fail("transaction_hash", idx, f"Transaction data is malformed and cannot be hashed ({exc.__class__.__name__}).", tx_hash=tx.get("tx_hash"))
            recomputed_tx_hashes.append(recomputed)
            if payload is not None and recomputed != tx["tx_hash"]:
                fail(
                    "transaction_hash",
                    idx,
                    "Transaction data does not match its recorded hash (the transaction was modified).",
                    expected=tx["tx_hash"],
                    actual=recomputed,
                    tx_hash=tx["tx_hash"],
                )
            if tx.get("status") != "confirmed":
                fail("transaction_hash", idx, f"Transaction inside a block has status '{tx.get('status')}'.", tx_hash=tx["tx_hash"])
            if tx["tx_hash"] in seen_hashes:
                fail("duplicate", idx, "Transaction hash appears more than once in the chain.", tx_hash=tx["tx_hash"])
            seen_hashes.add(tx["tx_hash"])

            if amount is None:
                fail("transaction_hash", idx, f"Transaction amount '{tx.get('amount')}' is not a valid number.", tx_hash=tx["tx_hash"])
                continue
            if amount <= 0:
                fail("transaction_hash", idx, "Transaction amount must be positive.", tx_hash=tx["tx_hash"])

            if tx["kind"] == "reward":
                reward_txs += 1
                if tx["sender"] != COINBASE or tx["receiver"] != block["miner"]:
                    fail("transaction_hash", idx, "Reward must come from COINBASE and pay the block's miner.", tx_hash=tx["tx_hash"])
                if block.get("reward_amount") is not None and Decimal(str(block["reward_amount"])) != amount:
                    fail(
                        "transaction_hash",
                        idx,
                        "Coinbase amount differs from the recorded mining reward.",
                        expected=str(block["reward_amount"]),
                        actual=str(amount),
                        tx_hash=tx["tx_hash"],
                    )
            else:
                if payload is None or not signing.verify_payload_signature(tx.get("sender_public_key") or "", payload, tx.get("signature") or ""):
                    fail("signature", idx, "Digital signature is invalid for this transaction.", tx_hash=tx["tx_hash"])
                key = (tx["sender"], tx["nonce"])
                if key in seen_sender_nonces:
                    fail("duplicate", idx, "Sender reused a nonce (replayed transaction).", tx_hash=tx["tx_hash"])
                seen_sender_nonces.add(key)
                sender_balance = balances.get(tx["sender"], Decimal("0"))
                if sender_balance < amount:
                    fail(
                        "balance",
                        idx,
                        "Sender spent more than their balance at this point in the chain (double spend).",
                        expected=f"<= {sender_balance}",
                        actual=str(amount),
                        tx_hash=tx["tx_hash"],
                    )
                balances[tx["sender"]] = sender_balance - amount
            balances[tx["receiver"]] = balances.get(tx["receiver"], Decimal("0")) + amount

        if idx > 0 and reward_txs != 1:
            fail("transaction_hash", idx, f"Block must contain exactly one coinbase reward (found {reward_txs}).")

        recomputed_merkle = merkle_root(recomputed_tx_hashes)
        if recomputed_merkle != block["merkle_root"]:
            fail("merkle_root", idx, "Merkle root does not match the block's transactions.", expected=block["merkle_root"], actual=recomputed_merkle)

        header = block_header(
            index=block["index"],
            timestamp=block["timestamp"],
            previous_hash=block["previous_hash"],
            merkle=recomputed_merkle,
            difficulty=block["difficulty"],
            miner=block["miner"],
            tx_count=len(block["transactions"]),
        )
        recomputed_hash = compute_block_hash(header, block["nonce"])
        if recomputed_hash != block["hash"]:
            fail(
                "block_hash",
                idx,
                "Recalculated block hash does not match the stored hash.",
                expected=block["hash"],
                actual=recomputed_hash,
            )
        if block["difficulty"] < 1 or not meets_difficulty(block["hash"], block["difficulty"]):
            fail(
                "proof_of_work",
                idx,
                f"Stored hash does not meet the target for difficulty {block['difficulty']} (leading zero bits).",
                expected=f"<= {target_hex(block['difficulty'])}" if 1 <= block["difficulty"] <= 255 else "difficulty >= 1",
                actual=block["hash"],
            )
        previous = block

    if recorded_balances is not None:
        for address in sorted(set(recorded_balances) | set(balances)):
            replayed = balances.get(address, Decimal("0"))
            stored = Decimal(str(recorded_balances.get(address, "0")))
            if replayed != stored:
                fail(
                    "balance",
                    None,
                    f"Wallet {address} balance differs from the chain replay.",
                    expected=f"{replayed}",
                    actual=f"{stored}",
                )

    invalid_blocks = sorted({e["block_index"] for e in errors if e["block_index"] is not None})
    return {
        "valid": not errors,
        "status": "valid" if not errors else "invalid",
        "chain_length": len(blocks),
        "blocks_checked": len(blocks),
        "transactions_checked": tx_checked,
        "first_invalid_block": invalid_blocks[0] if invalid_blocks else None,
        "invalid_blocks": invalid_blocks,
        "checks": [
            {"key": key, "label": label, "passed": failures[key] == 0, "failures": failures[key]} for key, label in CHECKS.items()
        ],
        "errors": errors,
        "replayed_balances": {k: f"{v:f}" for k, v in balances.items()},
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }
