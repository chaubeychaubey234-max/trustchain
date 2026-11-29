import json
from decimal import Decimal

from django.test import TestCase

from api.testing import PASSWORD, client_for, fund, make_user
from trustchain.errors import WalletLocked
from wallet import crypto
from wallet.services import unlock_private_key


class CryptoTests(TestCase):
    def test_key_pair_and_address_format(self):
        key = crypto.generate_private_key()
        public_hex = crypto.public_key_hex(key)
        self.assertEqual(len(public_hex), 66)  # compressed secp256k1 point
        address = crypto.address_from_public_key(public_hex)
        self.assertTrue(crypto.is_valid_address(address))
        self.assertFalse(crypto.is_valid_address("0x" + "a" * 40))
        self.assertFalse(crypto.is_valid_address(address.upper()))

    def test_sign_and_verify(self):
        key = crypto.generate_private_key()
        public_hex = crypto.public_key_hex(key)
        signature = crypto.sign_message(key, b"hello")
        self.assertTrue(crypto.verify_signature(public_hex, b"hello", signature))
        self.assertFalse(crypto.verify_signature(public_hex, b"hellO", signature))
        other = crypto.public_key_hex(crypto.generate_private_key())
        self.assertFalse(crypto.verify_signature(other, b"hello", signature))

    def test_encrypt_decrypt_round_trip_and_wrong_password(self):
        key = crypto.generate_private_key()
        blob = crypto.encrypt_private_key(key, "pw-1", associated_data=b"addr", n=2**10)
        restored = crypto.decrypt_private_key(blob, "pw-1", associated_data=b"addr")
        self.assertEqual(restored.private_numbers().private_value, key.private_numbers().private_value)
        with self.assertRaises(crypto.KeyDecryptionError):
            crypto.decrypt_private_key(blob, "pw-2", associated_data=b"addr")
        with self.assertRaises(crypto.KeyDecryptionError):
            crypto.decrypt_private_key(blob, "pw-1", associated_data=b"other-address")


class WalletCreationTests(TestCase):
    def test_each_user_gets_a_unique_wallet(self):
        a, b = make_user("alice"), make_user("bob")
        self.assertNotEqual(a.wallet.address, b.wallet.address)
        self.assertNotEqual(a.wallet.public_key, b.wallet.public_key)
        self.assertEqual(crypto.address_from_public_key(a.wallet.public_key), a.wallet.address)

    def test_private_key_is_not_stored_in_plaintext(self):
        user = make_user("alice")
        key = unlock_private_key(user.wallet, PASSWORD)
        raw_hex = key.private_numbers().private_value.to_bytes(32, "big").hex()
        stored = json.dumps({f.name: str(getattr(user.wallet, f.name)) for f in user.wallet._meta.fields})
        self.assertNotIn(raw_hex, stored)
        self.assertNotIn(raw_hex.upper(), stored)

    def test_wrong_password_cannot_unlock(self):
        user = make_user("alice")
        with self.assertRaises(WalletLocked):
            unlock_private_key(user.wallet, "not-my-password")


class WalletApiTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = client_for(self.user)

    def test_wallet_details_never_expose_key_material(self):
        response = self.client.get("/api/wallet/")
        self.assertEqual(response.status_code, 200)
        body = json.dumps(response.data, default=str).lower()
        for secret_field in ("encrypted_private_key", "key_salt", "key_nonce", "private_key"):
            self.assertNotIn(secret_field, body)
        self.assertNotIn(self.user.wallet.encrypted_private_key.lower(), body)
        self.assertEqual(response.data["address"], self.user.wallet.address)

    def test_new_wallet_balance_is_zero(self):
        data = self.client.get("/api/wallet/").data
        self.assertEqual(data["confirmed_balance"], "0.00000000")
        self.assertEqual(data["available_balance"], "0.00000000")

    def test_balance_reflects_mining_reward(self):
        fund(self.user)
        data = self.client.get("/api/wallet/").data
        self.assertEqual(Decimal(data["confirmed_balance"]), Decimal("50"))
        self.assertEqual(data["blocks_mined"], 1)

    def test_lookup_receiver(self):
        bob = make_user("bob")
        response = self.client.get(f"/api/wallet/lookup/{bob.wallet.address}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "bob")
        self.assertEqual(self.client.get("/api/wallet/lookup/MYC" + "0" * 40 + "/").status_code, 404)
        self.assertEqual(self.client.get("/api/wallet/lookup/nonsense/").status_code, 400)

    def test_activity_series(self):
        fund(self.user)
        data = self.client.get("/api/wallet/activity/?days=7").data
        self.assertEqual(len(data["series"]), 7)
        self.assertEqual(Decimal(data["series"][-1]["mined"]), Decimal("50"))
