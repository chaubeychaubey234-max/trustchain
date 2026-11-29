"""
Ledger services: genesis, mining (fetch → validate → PoW → atomic commit),
full-chain validation, and the isolated tamper-detection demonstration.
"""
import copy
import logging
import time
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError
from django.db import transaction as db_transaction
from django.db.models import F, Sum
from django.utils import timezone

from transactions import signing
from transactions.models import Transaction
from trustchain.errors import ChainConflict, NotFound, ValidationFailed
from wallet.models import Wallet

from . import core
from .models import Block, MiningReward

log = logging.getLogger("trustchain.blockchain")


# ---------------------------------------------------------------------------
# Genesis and chain access
# ---------------------------------------------------------------------------
def ensure_genesis() -> Block:
    genesis = Block.objects.filter(index=0).first()
    if genesis:
        return genesis
    timestamp = timezone.now()
    difficulty = settings.MINING_DIFFICULTY
    header = core.block_header(
        index=0,
        timestamp=timestamp,
        previous_hash=core.GENESIS_PREVIOUS_HASH,
        merkle=core.merkle_root([]),
        difficulty=difficulty,
        miner="GENESIS",
        tx_count=0,
    )
    nonce, block_hash, attempts, seconds = core.proof_of_work(header, difficulty)
    try:
        with db_transaction.atomic():
            return Block.objects.create(
                index=0,
                timestamp=signing.parse_timestamp(header["timestamp"]),
                previous_hash=core.GENESIS_PREVIOUS_HASH,
                hash=block_hash,
                merkle_root=header["merkle_root"],
                nonce=nonce,
                difficulty=difficulty,
                miner=None,
                tx_count=0,
                size_bytes=core.block_size_bytes(header, []),
                mining_time_ms=int(seconds * 1000),
                hash_attempts=attempts,
            )
    except IntegrityError:
        return Block.objects.get(index=0)


def latest_block() -> Block:
    ensure_genesis()
    return Block.objects.select_related("miner").order_by("-index").first()


def tx_record(tx: Transaction) -> dict:
    return {
        "tx_id": str(tx.tx_id),
        "tx_hash": tx.tx_hash,
        "kind": tx.kind,
        "sender": tx.sender_address,
        "receiver": tx.receiver_address,
        "amount": signing.format_amount(tx.amount),
        "note": tx.note,
        "nonce": tx.nonce,
        "timestamp": signing.format_timestamp(tx.timestamp),
        "signature": tx.signature,
        "sender_public_key": tx.sender.public_key if tx.sender_id else None,
        "status": tx.status,
    }


def chain_snapshot() -> list[dict]:
    """Read the whole ledger into plain dicts (the input format of core.validate_chain)."""
    ensure_genesis()
    blocks = list(Block.objects.select_related("miner", "reward").order_by("index"))
    txs = (
        Transaction.objects.filter(block__isnull=False)
        .select_related("sender", "receiver")
        .order_by("block__index", "position")
    )
    by_block: dict[int, list] = {}
    for tx in txs:
        by_block.setdefault(tx.block_id, []).append(tx_record(tx))
    snapshot = []
    for block in blocks:
        reward = getattr(block, "reward", None) if block.index > 0 else None
        snapshot.append(
            {
                "index": block.index,
                "timestamp": signing.format_timestamp(block.timestamp),
                "previous_hash": block.previous_hash,
                "hash": block.hash,
                "merkle_root": block.merkle_root,
                "nonce": block.nonce,
                "difficulty": block.difficulty,
                "miner": block.miner_address,
                "reward_amount": signing.format_amount(reward.amount) if reward else None,
                "transactions": by_block.get(block.pk, []),
            }
        )
    return snapshot


def recorded_balances() -> dict:
    return {w.address: w.balance for w in Wallet.objects.only("address", "balance")}


def validate_ledger() -> dict:
    snapshot = chain_snapshot()
    report = core.validate_chain(snapshot, recorded_balances=recorded_balances())
    orphaned = Transaction.objects.filter(status=Transaction.Status.CONFIRMED, block__isnull=True).count()
    if orphaned:
        report["valid"] = False
        report["status"] = "invalid"
        report["errors"].append(
            {
                "check": "transaction_hash",
                "check_label": core.CHECKS["transaction_hash"],
                "block_index": None,
                "tx_hash": None,
                "message": f"{orphaned} confirmed transaction(s) are not included in any block.",
                "expected": None,
                "actual": None,
            }
        )
    report["validated_at"] = timezone.now().isoformat()
    report.pop("replayed_balances", None)
    return report


# ---------------------------------------------------------------------------
# Mining
# ---------------------------------------------------------------------------
def _select_candidates(limit: int):
    """Fetch pending transactions and validate them against a running balance sheet."""
    pending = list(
        Transaction.objects.filter(status=Transaction.Status.PENDING, kind=Transaction.Kind.TRANSFER)
        .select_related("sender", "receiver")
        .order_by("timestamp", "id")[: limit * 3]
    )
    running = {}
    included, rejected = [], []
    for tx in pending:
        if len(included) >= limit:
            break
        payload = signing.payload_from_model(tx)
        reason = None
        if signing.hash_payload(payload) != tx.tx_hash:
            reason = "Transaction hash mismatch (data was altered after signing)."
        elif not signing.verify_payload_signature(tx.sender.public_key, payload, tx.signature):
            reason = "Invalid digital signature."
        else:
            balance = running.setdefault(tx.sender_id, tx.sender.balance)
            if balance < tx.amount:
                reason = "Insufficient confirmed balance at mining time (double-spend attempt)."
            else:
                running[tx.sender_id] = balance - tx.amount
                if tx.receiver_id in running:
                    running[tx.receiver_id] += tx.amount
        if reason:
            rejected.append((tx, reason))
        else:
            included.append(tx)
    return included, rejected


def mine_block(miner_wallet: Wallet, *, progress=None, should_stop=None) -> dict:
    """Mine one block and return a summary. Safe to call from a background thread."""
    difficulty = settings.MINING_DIFFICULTY
    reward_amount = settings.BLOCK_REWARD
    tip = latest_block()
    index = tip.index + 1

    # 1-2. fetch and validate pending transactions
    included, rejected = _select_candidates(settings.MAX_TRANSACTIONS_PER_BLOCK)
    if progress:
        progress(stage="validated", included=len(included), rejected=len(rejected))

    # Coinbase reward transaction (position 0, created by the protocol).
    block_time = timezone.now()
    reward_payload = signing.build_payload(
        kind=Transaction.Kind.REWARD,
        sender=signing.COINBASE,
        receiver=miner_wallet.address,
        amount=reward_amount,
        note=f"Block reward #{index}",
        nonce=index,
        timestamp=block_time,
    )
    reward_hash = signing.hash_payload(reward_payload)
    tx_hashes = [reward_hash] + [tx.tx_hash for tx in included]

    # 3. block header
    header = core.block_header(
        index=index,
        timestamp=block_time,
        previous_hash=tip.hash,
        merkle=core.merkle_root(tx_hashes),
        difficulty=difficulty,
        miner=miner_wallet.address,
        tx_count=len(tx_hashes),
    )

    # 4-5. Proof-of-Work
    def report(nonce, last_hash, elapsed):
        if progress:
            progress(stage="mining", nonce=nonce, last_hash=last_hash, elapsed=elapsed)

    nonce, block_hash, attempts, seconds = core.proof_of_work(header, difficulty, progress=report, should_stop=should_stop)
    if progress:
        progress(stage="committing", nonce=nonce, last_hash=block_hash, elapsed=seconds)

    # 6-9. atomic commit: add block, confirm transactions, move balances, pay reward
    records = [reward_payload] + [tx_record(tx) for tx in included]
    with db_transaction.atomic():
        current_tip = Block.objects.select_for_update().order_by("-index").first()
        if current_tip.hash != tip.hash:
            raise ChainConflict("The chain tip changed while mining. Please mine again.")
        block = Block.objects.create(
            index=index,
            timestamp=signing.parse_timestamp(header["timestamp"]),
            previous_hash=tip.hash,
            hash=block_hash,
            merkle_root=header["merkle_root"],
            nonce=nonce,
            difficulty=difficulty,
            miner=miner_wallet,
            tx_count=len(tx_hashes),
            size_bytes=core.block_size_bytes(header, records),
            mining_time_ms=int(seconds * 1000),
            hash_attempts=attempts,
        )
        now = timezone.now()
        for position, tx in enumerate(included, start=1):
            updated = Wallet.objects.filter(pk=tx.sender_id, balance__gte=tx.amount).update(balance=F("balance") - tx.amount)
            if not updated:
                raise ChainConflict("A sender balance changed during mining. Block discarded; please mine again.")
            Wallet.objects.filter(pk=tx.receiver_id).update(balance=F("balance") + tx.amount)
            claimed = Transaction.objects.filter(pk=tx.pk, status=Transaction.Status.PENDING).update(
                status=Transaction.Status.CONFIRMED, block=block, position=position, confirmed_at=now
            )
            if not claimed:
                raise ChainConflict("A pending transaction was modified during mining. Please mine again.")
        reward_tx = Transaction.objects.create(
            kind=Transaction.Kind.REWARD,
            sender=None,
            receiver=miner_wallet,
            amount=reward_amount,
            note=reward_payload["note"],
            nonce=index,
            timestamp=block_time,
            tx_hash=reward_hash,
            signature="",
            status=Transaction.Status.CONFIRMED,
            block=block,
            position=0,
            confirmed_at=now,
        )
        Wallet.objects.filter(pk=miner_wallet.pk).update(balance=F("balance") + reward_amount)
        MiningReward.objects.create(block=block, wallet=miner_wallet, transaction=reward_tx, amount=reward_amount)
        for tx, reason in rejected:
            Transaction.objects.filter(pk=tx.pk, status=Transaction.Status.PENDING).update(
                status=Transaction.Status.FAILED, failure_reason=reason[:255]
            )

    log.info("Mined block #%s (%s) nonce=%s attempts=%s in %.2fs", index, block_hash[:16], nonce, attempts, seconds)
    return {
        "block_index": index,
        "block_hash": block_hash,
        "nonce": nonce,
        "attempts": attempts,
        "seconds": round(seconds, 3),
        "hash_rate": int(attempts / seconds) if seconds > 0 else attempts,
        "difficulty": difficulty,
        "reward": signing.format_amount(reward_amount),
        "transactions_included": len(included),
        "transactions_failed": [{"tx_hash": tx.tx_hash, "reason": reason} for tx, reason in rejected],
    }


def mining_status(wallet: Wallet | None) -> dict:
    tip = latest_block()
    pending = Transaction.objects.filter(status=Transaction.Status.PENDING)
    mined_by_me = Block.objects.filter(miner=wallet) if wallet else Block.objects.none()
    my_rewards = MiningReward.objects.filter(wallet=wallet).aggregate(s=Sum("amount"))["s"] if wallet else None
    return {
        "difficulty": settings.MINING_DIFFICULTY,
        "difficulty_unit": "leading zero bits",
        "target": core.target_hex(settings.MINING_DIFFICULTY),
        "expected_attempts": 2**settings.MINING_DIFFICULTY,
        "block_reward": signing.format_amount(settings.BLOCK_REWARD),
        "max_transactions_per_block": settings.MAX_TRANSACTIONS_PER_BLOCK,
        "block_height": tip.index,
        "total_blocks": tip.index + 1,
        "pending_transactions": pending.count(),
        "pending_volume": signing.format_amount(pending.aggregate(s=Sum("amount"))["s"] or Decimal("0")),
        "blocks_mined_by_me": mined_by_me.count(),
        "my_total_rewards": signing.format_amount(my_rewards or Decimal("0")),
        "total_rewards_issued": signing.format_amount(MiningReward.objects.aggregate(s=Sum("amount"))["s"] or Decimal("0")),
        "latest_block": {
            "index": tip.index,
            "hash": tip.hash,
            "timestamp": tip.timestamp.isoformat(),
            "miner_address": tip.miner_address,
            "nonce": tip.nonce,
            "tx_count": tip.tx_count,
            "mining_time_ms": tip.mining_time_ms,
            "hash_attempts": tip.hash_attempts,
        },
    }


# ---------------------------------------------------------------------------
# Tamper detection demonstration (operates on an isolated in-memory copy)
# ---------------------------------------------------------------------------
TAMPER_FIELDS = {
    "amount": "Change a transaction amount",
    "receiver": "Redirect a transaction to another address",
    "note": "Edit a transaction note",
    "nonce": "Change the block nonce",
}


def tamper_demo(*, block_index: int, field: str, value, tx_position: int | None = None, remine: bool = False) -> dict:
    """Modify a deep copy of the chain and validate it. The real database is never written."""
    if field not in TAMPER_FIELDS:
        raise ValidationFailed(f"Unknown tamper field '{field}'.", details={"field": list(TAMPER_FIELDS)})
    original = chain_snapshot()
    if block_index < 1 or block_index >= len(original):
        raise ValidationFailed(
            "Choose a mined block (index 1 or higher) that exists.",
            details={"block_index": [f"Valid range: 1–{len(original) - 1}" if len(original) > 1 else "Mine a block first."]},
        )
    isolated = copy.deepcopy(original)
    block = isolated[block_index]
    change = {"block_index": block_index, "field": field, "remined": False}

    if field == "nonce":
        try:
            new_nonce = int(value)
        except (TypeError, ValueError):
            raise ValidationFailed("Nonce must be an integer.")
        change.update(before=str(block["nonce"]), after=str(new_nonce), target="block")
        block["nonce"] = new_nonce
    else:
        txs = block["transactions"]
        if tx_position is None:
            transfers = [i for i, t in enumerate(txs) if t["kind"] == "transfer"]
            tx_position = transfers[0] if transfers else 0
        if tx_position < 0 or tx_position >= len(txs):
            raise ValidationFailed("That transaction position does not exist in the block.")
        tx = txs[tx_position]
        if field == "amount":
            try:
                parsed = Decimal(str(value).strip())
            except (InvalidOperation, ValueError):
                parsed = None
            if parsed is None or not parsed.is_finite() or abs(parsed) >= Decimal("1e12"):
                raise ValidationFailed("Amount must be a finite number.", details={"value": ["Enter a number such as 9999 or 0.5."]})
            new_value = signing.format_amount(parsed)
        else:
            new_value = str(value)[:140]
        change.update(before=str(tx[field]), after=new_value, target="transaction", tx_hash=tx["tx_hash"], tx_position=tx_position)
        tx[field] = new_value

    if remine:
        # An attacker could redo the Proof-of-Work for the edited block. This
        # repairs that block's own hash, but the NEXT block still points to the
        # old hash, so the break simply moves forward.
        recomputed = [signing.hash_payload(signing.payload_from_record(t)) for t in block["transactions"]]
        block["merkle_root"] = core.merkle_root(recomputed)
        for t, h in zip(block["transactions"], recomputed):
            t["tx_hash"] = h
        header = core.block_header(
            index=block["index"],
            timestamp=block["timestamp"],
            previous_hash=block["previous_hash"],
            merkle=block["merkle_root"],
            difficulty=block["difficulty"],
            miner=block["miner"],
            tx_count=len(block["transactions"]),
        )
        started = time.perf_counter()
        nonce, new_hash, attempts, _ = core.proof_of_work(header, block["difficulty"])
        block.update(nonce=nonce, hash=new_hash)
        change.update(remined=True, remine_attempts=attempts, remine_ms=round((time.perf_counter() - started) * 1000, 1))

    original_report = core.validate_chain(original)
    tampered_report = core.validate_chain(isolated)
    first_error = next((e for e in tampered_report["errors"] if e["check"] in ("block_hash", "previous_hash")), None)
    for report in (original_report, tampered_report):
        report.pop("replayed_balances", None)
    return {
        "isolated": True,
        "database_modified": False,
        "modification": change,
        "original": {"valid": original_report["valid"], "status": original_report["status"]},
        "tampered": tampered_report,
        "chain_status": tampered_report["status"],
        "invalid_block": tampered_report["first_invalid_block"],
        "validation_error": first_error["message"] if first_error else (tampered_report["errors"][0]["message"] if tampered_report["errors"] else None),
        "expected_hash": first_error["expected"] if first_error else None,
        "actual_hash": first_error["actual"] if first_error else None,
        "chain": [
            {
                "index": b["index"],
                "hash": b["hash"],
                "previous_hash": b["previous_hash"],
                "valid": b["index"] not in tampered_report["invalid_blocks"],
                "tampered": b["index"] == block_index,
            }
            for b in isolated
        ],
    }


def get_block(index: int) -> Block:
    if index < 0 or index > 2**31 - 1:
        raise NotFound(f"Block #{index} does not exist.")
    block = Block.objects.select_related("miner", "miner__user", "reward").filter(index=index).first()
    if not block:
        raise NotFound(f"Block #{index} does not exist.")
    return block
