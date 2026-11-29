"""
Thin Web3.py layer: provider, artifacts, operator account and transaction
sending. ETH_RPC_URL="tester://" selects an in-process EVM (eth-tester),
which the automated tests use instead of a running Ganache.
"""
import ast
import hashlib
import json
import re
import threading
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from web3 import Web3
from web3.exceptions import ContractLogicError, TimeExhausted, TransactionNotFound

from trustchain.errors import BlockchainUnavailable, ContractCallFailed, ContractNotConfigured

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
_send_lock = threading.Lock()
_tester_w3 = None


def get_web3() -> Web3:
    global _tester_w3
    url = settings.ETH_RPC_URL
    if url == "tester://":
        if _tester_w3 is None:
            from web3.providers.eth_tester import EthereumTesterProvider

            _tester_w3 = Web3(EthereumTesterProvider())
        return _tester_w3
    return _http_web3(url, settings.ETH_RPC_TIMEOUT)


@lru_cache(maxsize=4)
def _http_web3(url: str, timeout: float) -> Web3:
    return Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": timeout}))


def reset_tester():
    """Start a fresh in-process chain (tests only)."""
    global _tester_w3
    _tester_w3 = None


def connection_info() -> dict:
    w3 = get_web3()
    try:
        chain_id = w3.eth.chain_id
        latest = w3.eth.block_number
        client = w3.client_version
    except Exception as exc:  # connection refused, timeout, bad URL...
        return {"connected": False, "rpc_url": settings.ETH_RPC_URL, "error": str(exc)[:300]}
    return {
        "connected": True,
        "rpc_url": settings.ETH_RPC_URL,
        "chain_id": chain_id,
        "expected_chain_id": settings.ETH_EXPECTED_CHAIN_ID,
        "chain_id_matches": chain_id == settings.ETH_EXPECTED_CHAIN_ID or settings.ETH_RPC_URL == "tester://",
        "latest_block": latest,
        "client_version": client,
        "is_ganache": "ganache" in client.lower(),
        "gas_price": w3.eth.gas_price,
    }


def require_connection() -> Web3:
    w3 = get_web3()
    try:
        w3.eth.chain_id
    except Exception as exc:
        raise BlockchainUnavailable(
            f"Cannot reach the Ethereum node at {settings.ETH_RPC_URL}. Start Ganache (npm run ganache) and try again.",
            details={"error": str(exc)[:300]},
        ) from exc
    return w3


@lru_cache(maxsize=8)
def load_artifact(name: str) -> dict:
    path = ARTIFACT_DIR / f"{name}.json"
    if not path.exists():
        raise ContractCallFailed(f"Contract artifact {path.name} is missing. Run `npm run compile` in contracts/.")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["abi_sha256"] = hashlib.sha256(json.dumps(data["abi"], sort_keys=True).encode()).hexdigest()
    return data


def operator_address(w3: Web3) -> str:
    if settings.ETH_OPERATOR_PRIVATE_KEY:
        try:
            return w3.eth.account.from_key(settings.ETH_OPERATOR_PRIVATE_KEY).address
        except Exception as exc:  # malformed hex, wrong length, out-of-range key
            raise ContractNotConfigured(
                "ETH_OPERATOR_PRIVATE_KEY in backend/.env is not a valid private key. Paste a 0x-prefixed "
                "64-hex-character key from the Ganache output, or leave it empty to use Ganache's first account."
            ) from exc
    accounts = w3.eth.accounts
    if not accounts:
        raise BlockchainUnavailable(
            "No operator account available. Set ETH_OPERATOR_PRIVATE_KEY in backend/.env (copy a private key from Ganache)."
        )
    return accounts[0]


@lru_cache(maxsize=1)
def _custom_errors() -> dict:
    """Map 4-byte selectors of the contracts' custom errors to (name, input types, input names)."""
    from eth_utils import keccak

    errors = {}
    for name in ("MyCoin", "TransactionRegistry"):
        for item in load_artifact(name)["abi"]:
            if item.get("type") == "error":
                types = [i["type"] for i in item["inputs"]]
                selector = "0x" + keccak(text=f"{item['name']}({','.join(types)})")[:4].hex()
                errors[selector] = (item["name"], types, [i["name"] for i in item["inputs"]])
    return errors


def decode_custom_error(data) -> str | None:
    if not isinstance(data, str) or not data.startswith("0x") or len(data) < 10:
        return None
    match = _custom_errors().get(data[:10].lower())
    if not match:
        return None
    from eth_abi import decode as abi_decode

    name, types, names = match
    try:
        values = abi_decode(types, bytes.fromhex(data[10:]))
    except Exception:
        return name
    rendered = ", ".join(f"{n}={'0x' + v.hex() if isinstance(v, bytes) else v}" for n, v in zip(names, values))
    return f"{name}({rendered})"


def _revert_data_candidates(exc: Exception):
    """Revert data arrives as hex in .data (Ganache/geth) or as a bytes literal in the message (eth-tester)."""
    yield getattr(exc, "data", None)
    text = str(exc)
    for match in re.finditer(r"0x[0-9a-fA-F]{8,}", text):
        yield match.group(0)
    literal = re.search(r"b(['\"])(.*?)\1", text, re.S)
    if literal:
        try:
            yield "0x" + ast.literal_eval(literal.group(0)).hex()
        except (ValueError, SyntaxError):
            pass


def revert_reason(exc: Exception) -> str:
    for candidate in _revert_data_candidates(exc):
        decoded = decode_custom_error(candidate)
        if decoded:
            return decoded
    if isinstance(exc, ContractLogicError):
        return (exc.message or str(exc))[:300]
    return str(exc)[:300]


def send(w3: Web3, call, *, sender: str | None = None) -> str:
    """Sign (or have Ganache sign) and broadcast a contract call/deployment. Returns the tx hash hex."""
    sender = sender or operator_address(w3)
    with _send_lock:  # keep operator nonces sequential across concurrent requests
        try:
            if settings.ETH_OPERATOR_PRIVATE_KEY and sender == operator_address(w3):
                tx = call.build_transaction(
                    {"from": sender, "nonce": w3.eth.get_transaction_count(sender, "pending"), "chainId": w3.eth.chain_id}
                )
                signed = w3.eth.account.sign_transaction(tx, settings.ETH_OPERATOR_PRIVATE_KEY)
                tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
            else:
                tx_hash = call.transact({"from": sender})
        except ContractLogicError as exc:
            raise ContractCallFailed(f"Contract rejected the transaction: {revert_reason(exc)}") from exc
        except (BlockchainUnavailable, ContractNotConfigured):
            raise
        except Exception as exc:
            raise ContractCallFailed(f"Failed to submit the Ethereum transaction: {revert_reason(exc)}") from exc
    return Web3.to_hex(tx_hash)


def wait_receipt(w3: Web3, tx_hash: str, timeout: float | None = None):
    """Return the receipt, or None if it is not mined within the timeout."""
    try:
        return w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout or settings.ETH_RECEIPT_TIMEOUT, poll_latency=0.25)
    except (TimeExhausted, TransactionNotFound):
        return None


def get_receipt(w3: Web3, tx_hash: str):
    try:
        return w3.eth.get_transaction_receipt(tx_hash)
    except TransactionNotFound:
        return None
