"""
Cryptographic primitives for the educational MyCoin wallet.

* Keys: ECDSA on secp256k1 (the curve Bitcoin and Ethereum use).
* Address: "MYC" + first 40 hex chars of SHA-256(compressed public key).
  The prefix keeps simulation addresses visibly different from 0x Ethereum
  addresses, so they can never be confused with MetaMask accounts.
* Private keys are never stored in plaintext. They are encrypted with
  AES-256-GCM using a key derived from the user's password with scrypt.
  The server cannot sign for a user without that user's password.
"""
import base64
import hashlib
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CURVE = ec.SECP256K1()
ADDRESS_PREFIX = "MYC"
ADDRESS_LENGTH = len(ADDRESS_PREFIX) + 40


class KeyDecryptionError(Exception):
    """Raised when a private key cannot be decrypted (wrong password or corrupted data)."""


@dataclass(frozen=True)
class EncryptedKey:
    ciphertext: str  # base64
    salt: str  # base64
    nonce: str  # base64
    n: int
    r: int
    p: int


def generate_private_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(CURVE)


def public_key_hex(private_key: ec.EllipticCurvePrivateKey) -> str:
    return private_key.public_key().public_bytes(Encoding.X962, PublicFormat.CompressedPoint).hex()


def load_public_key(public_hex: str) -> ec.EllipticCurvePublicKey:
    return ec.EllipticCurvePublicKey.from_encoded_point(CURVE, bytes.fromhex(public_hex))


def address_from_public_key(public_hex: str) -> str:
    return ADDRESS_PREFIX + hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:40]


def is_valid_address(address: str) -> bool:
    if not isinstance(address, str) or len(address) != ADDRESS_LENGTH or not address.startswith(ADDRESS_PREFIX):
        return False
    try:
        int(address[len(ADDRESS_PREFIX):], 16)
    except ValueError:
        return False
    return address[len(ADDRESS_PREFIX):] == address[len(ADDRESS_PREFIX):].lower()


def sign_message(private_key: ec.EllipticCurvePrivateKey, message: bytes) -> str:
    """Return a DER-encoded ECDSA(SHA-256) signature as hex."""
    return private_key.sign(message, ec.ECDSA(hashes.SHA256())).hex()


def verify_signature(public_hex: str, message: bytes, signature_hex: str) -> bool:
    try:
        load_public_key(public_hex).verify(bytes.fromhex(signature_hex), message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def _derive_key(password: str, salt: bytes, n: int, r: int, p: int, pepper: str) -> bytes:
    secret = password.encode("utf-8") + b"\x00" + pepper.encode("utf-8")
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(secret)


def encrypt_private_key(
    private_key: ec.EllipticCurvePrivateKey, password: str, *, associated_data: bytes, n: int, pepper: str = ""
) -> EncryptedKey:
    r, p = 8, 1
    salt = os.urandom(16)
    nonce = os.urandom(12)
    raw = private_key.private_numbers().private_value.to_bytes(32, "big")
    key = _derive_key(password, salt, n, r, p, pepper)
    ciphertext = AESGCM(key).encrypt(nonce, raw, associated_data)
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return EncryptedKey(ciphertext=b64(ciphertext), salt=b64(salt), nonce=b64(nonce), n=n, r=r, p=p)


def decrypt_private_key(
    blob: EncryptedKey, password: str, *, associated_data: bytes, pepper: str = ""
) -> ec.EllipticCurvePrivateKey:
    try:
        key = _derive_key(password, base64.b64decode(blob.salt), blob.n, blob.r, blob.p, pepper)
        raw = AESGCM(key).decrypt(base64.b64decode(blob.nonce), base64.b64decode(blob.ciphertext), associated_data)
    except (InvalidTag, ValueError) as exc:
        raise KeyDecryptionError("Unable to decrypt wallet key.") from exc
    return ec.derive_private_key(int.from_bytes(raw, "big"), CURVE)
