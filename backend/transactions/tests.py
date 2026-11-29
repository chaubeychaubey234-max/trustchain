import uuid
from decimal import Decimal

from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from api.testing import PASSWORD, client_for, fund, make_user
from transactions import signing
from transactions.models import Transaction
from wallet.services import unlock_private_key


class TransferTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)  # 50 MYC from a real block reward
        self.client = client_for(self.alice)

    def send(self, amount="10", **extra):
        data = {"receiver_address": self.bob.wallet.address, "amount": amount, "note": "rent", "password": PASSWORD}
        data.update(extra)
        return self.client.post("/api/transactions/", data, format="json")

    def test_create_signed_transaction(self):
        response = self.send("12.5")
        self.assertEqual(response.status_code, 201, response.data)
        tx = Transaction.objects.get(tx_hash=response.data["tx_hash"])
        self.assertEqual(tx.status, Transaction.Status.PENDING)
        self.assertEqual(tx.amount, Decimal("12.5"))
        self.assertEqual(tx.nonce, 0)
        self.assertEqual(response.data["sender_address"], self.alice.wallet.address)
        self.assertTrue(response.data["signature"])
        # Pending amounts reduce the available balance but not the confirmed one.
        wallet = self.client.get("/api/wallet/").data
        self.assertEqual(Decimal(wallet["confirmed_balance"]), Decimal("50"))
        self.assertEqual(Decimal(wallet["available_balance"]), Decimal("37.5"))

    def test_preview_does_not_create_transaction(self):
        response = self.client.post(
            "/api/transactions/preview/", {"receiver_address": self.bob.wallet.address, "amount": "5"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["sufficient_balance"])
        self.assertEqual(response.data["balance_after"], "45.00000000")
        self.assertFalse(Transaction.objects.filter(kind="transfer").exists())

    def test_digital_signature_verifies(self):
        tx_hash = self.send().data["tx_hash"]
        result = self.client.get(f"/api/transactions/{tx_hash}/verify/").data
        self.assertTrue(result["hash_valid"])
        self.assertTrue(result["signature_valid"])
        tx = Transaction.objects.get(tx_hash=tx_hash)
        payload = signing.payload_from_model(tx)
        self.assertTrue(signing.verify_payload_signature(self.alice.wallet.public_key, payload, tx.signature))

    def test_tampered_stored_transaction_fails_verification(self):
        tx_hash = self.send().data["tx_hash"]
        Transaction.objects.filter(tx_hash=tx_hash).update(amount=Decimal("49"))
        result = self.client.get(f"/api/transactions/{tx_hash}/verify/").data
        self.assertFalse(result["hash_valid"])
        self.assertFalse(result["signature_valid"])

    def test_wrong_password_cannot_sign(self):
        response = self.send(password="wrong-password")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "wallet_unlock_failed")
        self.assertFalse(Transaction.objects.filter(kind="transfer").exists())

    def test_insufficient_balance_rejected(self):
        response = self.send("50.00000001")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.data["code"], "insufficient_balance")

    def test_double_spending_prevented_with_pending_transactions(self):
        self.assertEqual(self.send("30").status_code, 201)
        response = self.send("30")  # 30 + 30 > 50 confirmed
        self.assertEqual(response.status_code, 422)
        self.assertEqual(Transaction.objects.filter(kind="transfer").count(), 1)

    def test_duplicate_client_reference_rejected(self):
        ref = str(uuid.uuid4())
        self.assertEqual(self.send(client_reference=ref).status_code, 201)
        response = self.send(client_reference=ref)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Transaction.objects.filter(kind="transfer").count(), 1)

    def test_invalid_inputs_rejected(self):
        self.assertEqual(self.send("0").status_code, 400)
        self.assertEqual(self.send("-5").status_code, 400)
        self.assertEqual(self.send("1.123456789").status_code, 400)
        self.assertEqual(self.send(receiver_address="MYC" + "1" * 40).status_code, 400)
        self.assertEqual(self.send(receiver_address=self.alice.wallet.address).status_code, 400)
        self.assertEqual(self.send(note="x" * 141).status_code, 400)

    def test_nonces_increase_per_sender(self):
        self.send("1")
        self.send("1")
        self.assertEqual(sorted(Transaction.objects.filter(kind="transfer").values_list("nonce", flat=True)), [0, 1])

    def test_list_and_filter_transactions(self):
        self.send("1")
        data = self.client.get("/api/transactions/?direction=sent").data
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["direction"], "sent")
        mined = self.client.get("/api/transactions/?direction=mined").data
        self.assertEqual(mined["count"], 1)
        self.assertEqual(client_for(self.bob).get("/api/transactions/?direction=received").data["count"], 1)

    def test_detail_by_id_and_hash(self):
        data = self.send("2").data
        by_id = self.client.get(f"/api/transactions/{data['tx_id']}/")
        by_hash = self.client.get(f"/api/transactions/{data['tx_hash']}/")
        self.assertEqual(by_id.status_code, 200)
        self.assertEqual(by_id.data["tx_hash"], by_hash.data["tx_hash"])
        self.assertTrue(by_id.data["verification"]["signature_valid"])
        self.assertEqual(self.client.get(f"/api/transactions/{uuid.uuid4()}/").status_code, 404)


class PresignedBroadcastTests(TestCase):
    """Transactions signed outside the server must carry a valid signature."""

    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)
        self.client = client_for(self.alice)
        self.key = unlock_private_key(self.alice.wallet, PASSWORD)

    def build(self, amount="3", nonce=0):
        payload = signing.build_payload(
            kind="transfer",
            sender=self.alice.wallet.address,
            receiver=self.bob.wallet.address,
            amount=amount,
            note="signed offline",
            nonce=nonce,
            timestamp=timezone.now(),
        )
        return payload, signing.sign_payload(self.key, payload)

    def body(self, payload, signature):
        return {
            "sender_address": payload["sender"],
            "receiver_address": payload["receiver"],
            "amount": payload["amount"],
            "note": payload["note"],
            "nonce": payload["nonce"],
            "timestamp": payload["timestamp"],
            "signature": signature,
        }

    def test_valid_presigned_transaction_accepted(self):
        payload, signature = self.build()
        response = self.client.post("/api/transactions/broadcast/", self.body(payload, signature), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["tx_hash"], signing.hash_payload(payload))

    def test_invalid_signature_rejected(self):
        payload, signature = self.build()
        body = self.body(payload, signature)
        body["amount"] = "30.00000000"  # signature was made for 3 MYC
        response = self.client.post("/api/transactions/broadcast/", body, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "invalid_signature")
        flipped = "0" if signature[40] != "0" else "1"
        forged = self.body(payload, signature[:40] + flipped + signature[41:])
        self.assertEqual(self.client.post("/api/transactions/broadcast/", forged, format="json").status_code, 400)
        self.assertFalse(Transaction.objects.filter(kind="transfer").exists())

    def test_signature_from_another_key_rejected(self):
        payload, _ = self.build()
        bob_key = unlock_private_key(self.bob.wallet, PASSWORD)
        response = self.client.post(
            "/api/transactions/broadcast/", self.body(payload, signing.sign_payload(bob_key, payload)), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_replayed_transaction_rejected(self):
        payload, signature = self.build()
        self.assertEqual(self.client.post("/api/transactions/broadcast/", self.body(payload, signature), format="json").status_code, 201)
        response = self.client.post("/api/transactions/broadcast/", self.body(payload, signature), format="json")
        self.assertEqual(response.status_code, 409)


class PresignedValidationTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)
        self.key = unlock_private_key(self.alice.wallet, PASSWORD)

    def body(self, nonce=0, timestamp=None, sender=None):
        payload = signing.build_payload(
            kind="transfer",
            sender=sender or self.alice.wallet.address,
            receiver=self.bob.wallet.address,
            amount="2",
            note="",
            nonce=nonce,
            timestamp=timestamp or timezone.now(),
        )
        return {
            "sender_address": payload["sender"],
            "receiver_address": payload["receiver"],
            "amount": payload["amount"],
            "note": "",
            "nonce": payload["nonce"],
            "timestamp": payload["timestamp"],
            "signature": signing.sign_payload(self.key, payload),
        }

    def test_nonce_must_be_next_in_sequence(self):
        response = client_for(self.alice).post("/api/transactions/broadcast/", self.body(nonce=5), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["errors"]["expected_nonce"], 0)
        self.alice.wallet.refresh_from_db()
        self.assertEqual(self.alice.wallet.next_nonce, 0)  # a rejected attempt does not consume the nonce

    def test_stale_timestamp_rejected(self):
        from datetime import timedelta

        response = client_for(self.alice).post(
            "/api/transactions/broadcast/", self.body(timestamp=timezone.now() - timedelta(hours=1)), format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_broadcast_from_someone_elses_wallet(self):
        response = client_for(self.bob).post("/api/transactions/broadcast/", self.body(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Transaction.objects.filter(kind="transfer").exists())


class ConcurrencyTests(TransactionTestCase):
    """Real threads hitting the API at the same time. Balances must never go negative."""

    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)  # 50 MYC

    def test_concurrent_sends_cannot_overspend(self):
        import threading

        codes, lock = [], threading.Lock()

        def send():
            response = client_for(self.alice).post(
                "/api/transactions/",
                {"receiver_address": self.bob.wallet.address, "amount": "10", "password": PASSWORD},
                format="json",
            )
            with lock:
                codes.append(response.status_code)

        threads = [threading.Thread(target=send) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(codes), [201] * 5 + [422] * 5)
        pending = Transaction.objects.filter(sender=self.alice.wallet, status="pending")
        self.assertEqual(sum(t.amount for t in pending), Decimal("50"))
        self.assertEqual(sorted(pending.values_list("nonce", flat=True)), [0, 1, 2, 3, 4])

    def test_mining_while_users_send_keeps_ledger_consistent(self):
        import threading

        from blockchain.models import MiningReward
        from blockchain.services import mine_block, validate_ledger
        from wallet.models import Wallet

        fund(self.bob)
        errors, stop = [], threading.Event()

        def sender(user, to):
            client = client_for(user)
            while not stop.is_set():
                r = client.post("/api/transactions/", {"receiver_address": to, "amount": "0.5", "password": PASSWORD}, format="json")
                if r.status_code not in (201, 422):
                    errors.append((r.status_code, r.data))

        threads = [
            threading.Thread(target=sender, args=(self.alice, self.bob.wallet.address)),
            threading.Thread(target=sender, args=(self.bob, self.alice.wallet.address)),
        ]
        for t in threads:
            t.start()
        try:
            for _ in range(6):
                mine_block(Wallet.objects.get(pk=self.alice.wallet.pk))
        finally:
            stop.set()
            for t in threads:
                t.join()
        self.assertEqual(errors, [])
        report = validate_ledger()
        self.assertTrue(report["valid"], report["errors"][:3])
        total_balances = sum(Wallet.objects.values_list("balance", flat=True))
        total_rewards = sum(MiningReward.objects.values_list("amount", flat=True))
        self.assertEqual(total_balances, total_rewards)  # coins are only created by mining
        self.assertFalse(Wallet.objects.filter(balance__lt=0).exists())
