"""
Smart contract services (Ethereum side of TrustChain).

Relationship to the Python ledger: the simulation ledger (blockchain app) is
where MyCoin simulation coins live and are mined. The TransactionRegistry
contract on Ganache *anchors* selected simulation transactions (hash,
sender, receiver, amount, time, status), giving an independent,
tamper-evident record on an Ethereum-compatible chain. The MyCoin ERC-20
token is a separate test token used with MetaMask.
"""
import logging
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from web3 import Web3
from web3.exceptions import ContractLogicError, TransactionNotFound
from web3.logs import DISCARD

from transactions.models import Transaction
from trustchain.errors import (
    ContractCallFailed,
    ContractNotConfigured,
    DuplicateTransaction,
    NotFound,
    PermissionDenied,
    RateLimited,
    ValidationFailed,
)

from . import web3_client as client
from .models import BlockchainEvent, ContractTransaction, SmartContract

log = logging.getLogger("trustchain.smartcontracts")
TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
REGISTRY_STATUS = {Transaction.Status.PENDING: 0, Transaction.Status.CONFIRMED: 1, Transaction.Status.FAILED: 2}
REGISTRY_STATUS_NAMES = {0: "pending", 1: "confirmed", 2: "failed"}
SIM_UNITS = 10**8  # simulation ledger precision used for registry amounts


# ---------------------------------------------------------------------------
# Contract resolution and deployment
# ---------------------------------------------------------------------------
def _env_address(name: str) -> str:
    return settings.MYCOIN_CONTRACT_ADDRESS if name == SmartContract.Name.MYCOIN else settings.REGISTRY_CONTRACT_ADDRESS


def resolve_contract(name: str, w3=None):
    """Return (SmartContract row, web3 Contract) for the active deployment on the connected chain."""
    w3 = w3 or client.require_connection()
    chain_id = w3.eth.chain_id
    artifact = client.load_artifact(name)
    env_address = _env_address(name)
    if env_address:
        if not Web3.is_address(env_address):
            raise ContractNotConfigured(f"The {name} address in backend/.env is not a valid Ethereum address.")
        address = Web3.to_checksum_address(env_address)
        row, _ = SmartContract.objects.get_or_create(
            name=name,
            chain_id=chain_id,
            address=address,
            defaults={"source": SmartContract.Source.ENV, "abi_sha256": artifact["abi_sha256"]},
        )
    else:
        row = SmartContract.objects.filter(name=name, chain_id=chain_id, is_active=True).first()
        if row is None:
            raise ContractNotConfigured(
                f"{name} is not deployed on chain {chain_id}. Run `python manage.py deploy_contracts` in backend/.",
                details={"chain_id": chain_id},
            )
    if not w3.eth.get_code(row.address):
        raise ContractNotConfigured(
            f"No contract code found at {row.address} on chain {chain_id}. Ganache was probably restarted without "
            "a saved database: run `python manage.py deploy_contracts` again.",
            details={"address": row.address, "chain_id": chain_id},
        )
    return row, w3.eth.contract(address=row.address, abi=artifact["abi"])


def _apply_receipt(ct: ContractTransaction, receipt) -> ContractTransaction:
    if receipt is None:
        return ct
    ct.block_number = receipt["blockNumber"]
    ct.gas_used = receipt["gasUsed"]
    if receipt["status"] == 1:
        ct.status = ContractTransaction.Status.CONFIRMED
        ct.confirmed_at = ct.confirmed_at or timezone.now()
        ct.error = ""
    else:
        ct.status = ContractTransaction.Status.FAILED
        ct.error = ct.error or "Transaction reverted on-chain (receipt status 0)."
    ct.save()
    return ct


def _record(w3, *, tx_hash, contract_row, function, origin, user=None, from_address="", to_address="", amount="", related=None):
    ct, _ = ContractTransaction.objects.update_or_create(
        tx_hash=tx_hash,
        defaults={
            "contract": contract_row,
            "function": function,
            "origin": origin,
            "user": user,
            "from_address": from_address,
            "to_address": to_address or "",
            "amount": str(amount),
            "chain_id": w3.eth.chain_id,
            "status": ContractTransaction.Status.PENDING,
            "related_transaction": related,
            "block_number": None,
            "gas_used": None,
            "error": "",
            "confirmed_at": None,
        },
    )
    return ct


def deploy_contracts(initial_supply: int | None = None, user=None) -> dict:
    """Deploy MyCoin and TransactionRegistry from the compiled artifacts using Web3.py."""
    w3 = client.require_connection()
    operator = client.operator_address(w3)
    chain_id = w3.eth.chain_id
    supply = initial_supply if initial_supply is not None else settings.MYCOIN_INITIAL_SUPPLY
    deployed = {}
    for name, args in ((SmartContract.Name.MYCOIN, (supply, operator)), (SmartContract.Name.REGISTRY, (operator,))):
        artifact = client.load_artifact(name)
        factory = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
        tx_hash = client.send(w3, factory.constructor(*args), sender=operator)
        receipt = client.wait_receipt(w3, tx_hash, timeout=60)
        if receipt is None or receipt["status"] != 1:
            raise ContractCallFailed(f"Deployment of {name} failed (tx {tx_hash}).")
        address = receipt["contractAddress"]
        SmartContract.objects.filter(name=name, chain_id=chain_id).update(is_active=False)
        row, _ = SmartContract.objects.update_or_create(
            name=name,
            chain_id=chain_id,
            address=address,
            defaults={
                "deployer_address": operator,
                "deploy_tx_hash": tx_hash,
                "deploy_block": receipt["blockNumber"],
                "abi_sha256": artifact["abi_sha256"],
                "source": SmartContract.Source.DJANGO,
                "is_active": True,
                "last_synced_block": receipt["blockNumber"] - 1,
                "deployed_at": timezone.now(),
            },
        )
        row.events.all().delete()  # events from a previous (wiped) chain are no longer valid
        ct = _record(w3, tx_hash=tx_hash, contract_row=row, function="deploy", origin="backend", user=user, from_address=operator, to_address=address)
        _apply_receipt(ct, receipt)
        deployed[name] = {"address": address, "tx_hash": tx_hash, "block_number": receipt["blockNumber"]}
    return {"chain_id": chain_id, "operator": operator, "initial_supply": supply, "contracts": deployed}


# ---------------------------------------------------------------------------
# Dashboard / read operations
# ---------------------------------------------------------------------------
def _fmt_token(amount: int, decimals: int = 18) -> str:
    value = Decimal(amount) / (Decimal(10) ** decimals)
    return f"{value.normalize():f}" if value else "0"


def contracts_status(user=None) -> dict:
    info = client.connection_info()
    data = {"network": info, "contracts": [], "token": None, "registry": None, "operator_address": None, "linked_address": None}
    if user is not None and hasattr(user, "profile"):
        data["linked_address"] = user.profile.ethereum_address or None
    if not info["connected"]:
        return data
    w3 = client.get_web3()
    try:
        data["operator_address"] = client.operator_address(w3)
    except Exception as exc:
        data["operator_error"] = str(exc)
    for name in (SmartContract.Name.MYCOIN, SmartContract.Name.REGISTRY):
        try:
            row, contract = resolve_contract(name, w3)
        except ContractNotConfigured as exc:
            data["contracts"].append({"name": name, "deployed": False, "address": None, "message": exc.message})
            continue
        data["contracts"].append(
            {
                "name": name,
                "deployed": True,
                "address": row.address,
                "source": row.source,
                "deploy_block": row.deploy_block,
                "deploy_tx_hash": row.deploy_tx_hash,
                "deployed_at": row.deployed_at,
            }
        )
        if name == SmartContract.Name.MYCOIN:
            decimals = contract.functions.decimals().call()
            supply = contract.functions.totalSupply().call()
            token = {
                "name": contract.functions.name().call(),
                "symbol": contract.functions.symbol().call(),
                "decimals": decimals,
                "total_supply": str(supply),
                "total_supply_formatted": _fmt_token(supply, decimals),
                "owner": contract.functions.owner().call(),
                "address": row.address,
            }
            if data["linked_address"] and Web3.is_address(data["linked_address"]):
                bal = contract.functions.balanceOf(Web3.to_checksum_address(data["linked_address"])).call()
                token["linked_balance"] = str(bal)
                token["linked_balance_formatted"] = _fmt_token(bal, decimals)
            data["token"] = token
        else:
            data["registry"] = {"address": row.address, "total_records": contract.functions.totalRecords().call()}
    return data


def token_balance(address: str) -> dict:
    if not Web3.is_address(address):
        raise ValidationFailed("Enter a valid Ethereum address.")
    _, token = resolve_contract(SmartContract.Name.MYCOIN)
    raw = token.functions.balanceOf(Web3.to_checksum_address(address)).call()
    decimals = token.functions.decimals().call()
    return {"address": Web3.to_checksum_address(address), "balance": str(raw), "formatted": _fmt_token(raw, decimals), "symbol": "MYC"}


# ---------------------------------------------------------------------------
# Token operations
# ---------------------------------------------------------------------------
def _parse_token_amount(raw, *, maximum: Decimal = Decimal("1000000")) -> int:
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, TypeError):
        raise ValidationFailed("Amount must be a number.")
    if amount <= 0 or amount > maximum:
        raise ValidationFailed(f"Amount must be between 0 and {maximum:,}.")
    if amount.as_tuple().exponent < -18:
        raise ValidationFailed("MYC token supports up to 18 decimals.")
    return int(amount * (10**18))


def faucet(user, address: str) -> ContractTransaction:
    """Send test MYC tokens from the operator account to a MetaMask address."""
    if not Web3.is_address(address):
        raise ValidationFailed("Enter a valid Ethereum address.", details={"address": ["Must be 0x followed by 40 hex characters."]})
    address = Web3.to_checksum_address(address)
    window = timezone.now() - timedelta(seconds=settings.TOKEN_FAUCET_COOLDOWN_SECONDS)
    recent = ContractTransaction.objects.filter(
        function="faucetTransfer", created_at__gte=window
    ).filter(Q(to_address__iexact=address) | Q(user=user)).exclude(status=ContractTransaction.Status.FAILED)
    if recent.exists():
        raise RateLimited(
            f"Test tokens were sent recently. Try again in {settings.TOKEN_FAUCET_COOLDOWN_SECONDS // 60} minutes.",
            details={"cooldown_seconds": settings.TOKEN_FAUCET_COOLDOWN_SECONDS},
        )
    w3 = client.require_connection()
    row, token = resolve_contract(SmartContract.Name.MYCOIN, w3)
    operator = client.operator_address(w3)
    amount = settings.TOKEN_FAUCET_AMOUNT * 10 ** token.functions.decimals().call()
    if token.functions.balanceOf(operator).call() < amount:
        raise ContractCallFailed("The operator account has run out of test tokens. An admin can mint more.")
    tx_hash = client.send(w3, token.functions.transfer(address, amount), sender=operator)
    ct = _record(w3, tx_hash=tx_hash, contract_row=row, function="faucetTransfer", origin="backend", user=user, from_address=operator, to_address=address, amount=amount)
    return _apply_receipt(ct, client.wait_receipt(w3, tx_hash))


def mint_tokens(user, to_address: str, amount) -> ContractTransaction:
    """Owner-only mint, exposed to staff accounts only (the contract enforces onlyOwner as well)."""
    if not user.is_staff:
        raise PermissionDenied("Only administrators can mint MyCoin tokens.")
    if not Web3.is_address(to_address):
        raise ValidationFailed("Enter a valid Ethereum address.")
    base_units = _parse_token_amount(amount)
    w3 = client.require_connection()
    row, token = resolve_contract(SmartContract.Name.MYCOIN, w3)
    operator = client.operator_address(w3)
    to_address = Web3.to_checksum_address(to_address)
    tx_hash = client.send(w3, token.functions.mint(to_address, base_units), sender=operator)
    ct = _record(w3, tx_hash=tx_hash, contract_row=row, function="mint", origin="backend", user=user, from_address=operator, to_address=to_address, amount=base_units)
    return _apply_receipt(ct, client.wait_receipt(w3, tx_hash))


def simulate_unauthorized_mint(from_address: str | None = None) -> dict:
    """Dry-run mint() from a non-owner account with eth_call to show the access-control revert (no gas spent)."""
    w3 = client.require_connection()
    _, token = resolve_contract(SmartContract.Name.MYCOIN, w3)
    owner = token.functions.owner().call()
    caller = from_address if from_address and Web3.is_address(from_address) else None
    if caller is None:
        caller = next((a for a in w3.eth.accounts if a.lower() != owner.lower()), "0x000000000000000000000000000000000000dEaD")
    caller = Web3.to_checksum_address(caller)
    if caller.lower() == owner.lower():
        raise ValidationFailed("That address is the token owner. Choose a different address to test.")
    try:
        token.functions.mint(caller, 10**18).call({"from": caller})
    except ContractLogicError as exc:
        return {"caller": caller, "owner": owner, "rejected": True, "reason": client.revert_reason(exc)}
    except Exception as exc:  # eth-tester raises TransactionFailed instead of ContractLogicError
        return {"caller": caller, "owner": owner, "rejected": True, "reason": client.revert_reason(exc)}
    return {"caller": caller, "owner": owner, "rejected": False, "reason": "Mint was NOT rejected. Check the contract owner."}


def track_user_transaction(user, tx_hash: str) -> ContractTransaction:
    """Record a MetaMask transaction and confirm it only from the node's receipt."""
    if not TX_HASH_RE.match(tx_hash or ""):
        raise ValidationFailed("Invalid transaction hash.", details={"tx_hash": ["Expected 0x followed by 64 hex characters."]})
    existing = ContractTransaction.objects.filter(tx_hash__iexact=tx_hash).first()
    if existing:
        return refresh_transaction(existing)
    w3 = client.require_connection()
    try:
        eth_tx = w3.eth.get_transaction(tx_hash)
    except TransactionNotFound:
        raise NotFound("The connected Ethereum node does not know this transaction hash.")
    row, token = resolve_contract(SmartContract.Name.MYCOIN, w3)
    if not eth_tx["to"] or eth_tx["to"].lower() != row.address.lower():
        raise ValidationFailed("This transaction is not a call to the MyCoin contract.")
    try:
        fn, params = token.decode_function_input(eth_tx["input"])
        function, to_address, amount = fn.fn_name, params.get("to", ""), params.get("value", params.get("amount", ""))
    except ValueError:
        function, to_address, amount = "unknown", "", ""
    ct = _record(
        w3,
        tx_hash=Web3.to_hex(eth_tx["hash"]),
        contract_row=row,
        function=function,
        origin="metamask",
        user=user,
        from_address=eth_tx["from"],
        to_address=to_address,
        amount=amount,
    )
    return refresh_transaction(ct, wait=2)


def refresh_transaction(ct: ContractTransaction, wait: float = 0) -> ContractTransaction:
    if ct.status != ContractTransaction.Status.PENDING:
        return ct
    w3 = client.require_connection()
    receipt = client.wait_receipt(w3, ct.tx_hash, timeout=wait) if wait else client.get_receipt(w3, ct.tx_hash)
    if receipt is not None and receipt["status"] == 1 and ct.contract and ct.contract.name == SmartContract.Name.MYCOIN:
        _, token = resolve_contract(SmartContract.Name.MYCOIN, w3)
        events = token.events.Transfer().process_receipt(receipt, errors=DISCARD)
        if events:
            ct.to_address = events[-1]["args"]["to"]
            ct.amount = str(events[-1]["args"]["value"])
    return _apply_receipt(ct, receipt)


# ---------------------------------------------------------------------------
# TransactionRegistry: anchoring simulation-ledger transactions
# ---------------------------------------------------------------------------
def _registry_args(tx: Transaction) -> tuple:
    return (
        bytes.fromhex(tx.tx_hash),
        tx.sender_address,
        tx.receiver_address,
        int(tx.amount * SIM_UNITS),
        int(tx.timestamp.timestamp()),
        REGISTRY_STATUS[tx.status],
    )


def _check_participant(user, tx: Transaction):
    wallet = getattr(user, "wallet", None)
    if not user.is_staff and not (wallet and wallet.pk in (tx.sender_id, tx.receiver_id)):
        raise PermissionDenied("Only the sender, the receiver or an administrator can anchor this transaction.")


def register_on_chain(user, tx: Transaction) -> ContractTransaction:
    _check_participant(user, tx)
    w3 = client.require_connection()
    row, registry = resolve_contract(SmartContract.Name.REGISTRY, w3)
    tx_bytes = bytes.fromhex(tx.tx_hash)
    if registry.functions.exists(tx_bytes).call():
        raise DuplicateTransaction("This transaction is already registered in the TransactionRegistry contract.")
    operator = client.operator_address(w3)
    try:
        eth_hash = client.send(w3, registry.functions.registerTransaction(*_registry_args(tx)), sender=operator)
    except ContractCallFailed as exc:
        if "DuplicateTransaction" in exc.message:  # another request registered it first
            raise DuplicateTransaction("This transaction is already registered in the TransactionRegistry contract.") from exc
        raise
    ct = _record(
        w3,
        tx_hash=eth_hash,
        contract_row=row,
        function="registerTransaction",
        origin="backend",
        user=user,
        from_address=operator,
        to_address=row.address,
        amount=int(tx.amount * SIM_UNITS),
        related=tx,
    )
    return _apply_receipt(ct, client.wait_receipt(w3, eth_hash))


def update_status_on_chain(user, tx: Transaction) -> ContractTransaction:
    _check_participant(user, tx)
    if tx.status == Transaction.Status.PENDING:
        raise ValidationFailed("The transaction is still pending on the simulation ledger. Mine a block first.")
    w3 = client.require_connection()
    row, registry = resolve_contract(SmartContract.Name.REGISTRY, w3)
    tx_bytes = bytes.fromhex(tx.tx_hash)
    if not registry.functions.exists(tx_bytes).call():
        raise NotFound("This transaction is not registered on-chain yet.")
    operator = client.operator_address(w3)
    eth_hash = client.send(w3, registry.functions.updateStatus(tx_bytes, REGISTRY_STATUS[tx.status]), sender=operator)
    ct = _record(w3, tx_hash=eth_hash, contract_row=row, function="updateStatus", origin="backend", user=user, from_address=operator, to_address=row.address, related=tx)
    return _apply_receipt(ct, client.wait_receipt(w3, eth_hash))


def verify_on_chain(tx: Transaction) -> dict:
    """Compare the registry record (if any) with the simulation ledger."""
    w3 = client.require_connection()
    row, registry = resolve_contract(SmartContract.Name.REGISTRY, w3)
    tx_bytes = bytes.fromhex(tx.tx_hash)
    result = {"tx_hash": tx.tx_hash, "registry_address": row.address, "chain_id": w3.eth.chain_id, "exists": False}
    if not registry.functions.exists(tx_bytes).call():
        return result
    record = registry.functions.getTransaction(tx_bytes).call()
    _, sender, receiver, amount, timestamp, status_code, registered_by, registered_at = record
    expected = _registry_args(tx)
    status_name = REGISTRY_STATUS_NAMES.get(status_code, "unknown")
    checks = {
        "sender": sender == expected[1],
        "receiver": receiver == expected[2],
        "amount": amount == expected[3],
        "timestamp": timestamp == expected[4],
        "status": status_name == tx.status,
    }
    result.update(
        exists=True,
        record={
            "sender": sender,
            "receiver": receiver,
            "amount_units": str(amount),
            "amount": f"{Decimal(amount) / SIM_UNITS:.8f}",
            "timestamp": timestamp,
            "status": status_name,
            "registered_by": registered_by,
            "registered_at": registered_at,
        },
        checks=checks,
        matches_ledger=all(v for k, v in checks.items() if k != "status"),
        status_up_to_date=checks["status"],
        can_update_status=status_name == "pending" and tx.status != Transaction.Status.PENDING,
    )
    return result


# ---------------------------------------------------------------------------
# Event listening
# ---------------------------------------------------------------------------
def _jsonable(value):
    if isinstance(value, (bytes, bytearray)):
        return "0x" + bytes(value).hex()
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value) if abs(value) > 2**53 else value
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def sync_events(max_range: int = 5000) -> dict:
    """Fetch new event logs for every active contract and store them (idempotent)."""
    w3 = client.require_connection()
    latest = w3.eth.block_number
    stored = 0
    for name in (SmartContract.Name.MYCOIN, SmartContract.Name.REGISTRY):
        try:
            row, contract = resolve_contract(name, w3)
        except ContractNotConfigured:
            continue
        start = max(row.last_synced_block + 1, row.deploy_block or 0)
        while start <= latest:
            end = min(start + max_range - 1, latest)
            batch = []
            for event_abi in [e for e in contract.abi if e.get("type") == "event"]:
                for entry in contract.events[event_abi["name"]]().get_logs(from_block=start, to_block=end):
                    batch.append(
                        BlockchainEvent(
                            contract=row,
                            event_name=entry["event"],
                            tx_hash=Web3.to_hex(entry["transactionHash"]),
                            log_index=entry["logIndex"],
                            block_number=entry["blockNumber"],
                            args=_jsonable(dict(entry["args"])),
                        )
                    )
            BlockchainEvent.objects.bulk_create(batch, ignore_conflicts=True)
            stored += len(batch)
            row.last_synced_block = end
            row.save(update_fields=["last_synced_block"])
            start = end + 1
    return {"latest_block": latest, "events_stored": stored}
