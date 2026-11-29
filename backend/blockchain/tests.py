import time
from decimal import Decimal

from django.conf import settings
from django.test import TestCase, TransactionTestCase

from api.testing import PASSWORD, client_for, fund, make_user
from blockchain import core, services
from blockchain.models import Block, MiningReward
from transactions.models import Transaction
from transactions.services import create_signed_transfer
from wallet.models import Wallet


class CoreTests(TestCase):
    def test_target_and_difficulty(self):
        self.assertEqual(core.target_hex(8), "00" + "f" * 62)
        self.assertEqual(core.target_hex(22), "000003" + "f" * 58)
        self.assertTrue(core.meets_difficulty("000003" + "f" * 58, 22))
        self.assertFalse(core.meets_difficulty("000004" + "0" * 58, 22))
        self.assertFalse(core.meets_difficulty("0" * 64, 0))

    def test_merkle_root(self):
        self.assertEqual(core.merkle_root([]), core.sha256_hex(""))
        self.assertEqual(core.merkle_root(["a"]), "a")
        self.assertEqual(core.merkle_root(["a", "b"]), core.sha256_hex("ab"))
        # odd count duplicates the last hash
        self.assertEqual(core.merkle_root(["a", "b", "c"]), core.sha256_hex(core.sha256_hex("ab") + core.sha256_hex("cc")))

    def test_proof_of_work_meets_difficulty(self):
        header = core.block_header(
            index=1, timestamp="2026-01-01T00:00:00.000000Z", previous_hash="0" * 64, merkle="f" * 64, difficulty=12, miner="M", tx_count=0
        )
        nonce, block_hash, attempts, _ = core.proof_of_work(header, 12)
        self.assertTrue(block_hash.startswith("000"))  # 12 zero bits = 3 zero hex digits
        self.assertTrue(core.meets_difficulty(block_hash, 12))
        self.assertEqual(core.compute_block_hash(header, nonce), block_hash)
        self.assertEqual(attempts, nonce + 1)


class GenesisAndMiningTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")

    def test_genesis_block(self):
        genesis = services.ensure_genesis()
        self.assertEqual(genesis.index, 0)
        self.assertEqual(genesis.previous_hash, "0" * 64)
        self.assertIsNone(genesis.miner)
        self.assertTrue(core.meets_difficulty(genesis.hash, genesis.difficulty))
        self.assertEqual(services.ensure_genesis().pk, genesis.pk)  # idempotent

    def test_mining_creates_linked_block_with_valid_pow(self):
        result = services.mine_block(self.alice.wallet)
        block = Block.objects.get(index=result["block_index"])
        genesis = Block.objects.get(index=0)
        self.assertEqual(block.index, 1)
        self.assertEqual(block.previous_hash, genesis.hash)
        self.assertTrue(core.meets_difficulty(block.hash, settings.MINING_DIFFICULTY))
        self.assertEqual(block.miner, self.alice.wallet)
        self.assertEqual(block.hash_attempts, block.nonce + 1)

    def test_block_hash_verification(self):
        services.mine_block(self.alice.wallet)
        block = services.chain_snapshot()[1]
        header = core.block_header(
            index=block["index"],
            timestamp=block["timestamp"],
            previous_hash=block["previous_hash"],
            merkle=core.merkle_root([t["tx_hash"] for t in block["transactions"]]),
            difficulty=block["difficulty"],
            miner=block["miner"],
            tx_count=len(block["transactions"]),
        )
        self.assertEqual(core.compute_block_hash(header, block["nonce"]), block["hash"])
        self.assertNotEqual(core.compute_block_hash(header, block["nonce"] + 1), block["hash"])

    def test_mining_reward_issued(self):
        services.mine_block(self.alice.wallet)
        self.alice.wallet.refresh_from_db()
        self.assertEqual(self.alice.wallet.balance, settings.BLOCK_REWARD)
        reward = MiningReward.objects.get(block__index=1)
        self.assertEqual(reward.amount, settings.BLOCK_REWARD)
        self.assertEqual(reward.transaction.kind, Transaction.Kind.REWARD)
        self.assertEqual(reward.transaction.position, 0)
        self.assertEqual(reward.transaction.status, Transaction.Status.CONFIRMED)

    def test_mining_confirms_pending_transactions_and_updates_balances(self):
        fund(self.alice)
        tx = create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="20", password=PASSWORD)
        result = services.mine_block(self.bob.wallet)
        tx.refresh_from_db()
        self.assertEqual(result["transactions_included"], 1)
        self.assertEqual(tx.status, Transaction.Status.CONFIRMED)
        self.assertEqual(tx.block.index, 2)
        self.assertEqual(Wallet.objects.get(pk=self.alice.wallet.pk).balance, Decimal("30"))
        self.assertEqual(Wallet.objects.get(pk=self.bob.wallet.pk).balance, Decimal("70"))  # 20 + 50 reward

    def test_tampered_pending_transaction_is_rejected_at_mining(self):
        fund(self.alice)
        tx = create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="5", password=PASSWORD)
        Transaction.objects.filter(pk=tx.pk).update(amount=Decimal("45"))  # attacker edits the DB row
        result = services.mine_block(self.bob.wallet)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.FAILED)
        self.assertEqual(result["transactions_included"], 0)
        self.assertEqual(Wallet.objects.get(pk=self.alice.wallet.pk).balance, Decimal("50"))

    def test_double_spend_rejected_at_mining_time(self):
        fund(self.alice)
        a = create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="40", password=PASSWORD)
        # Simulate a second spend that bypassed admission (e.g. injected straight into the DB):
        Wallet.objects.filter(pk=self.alice.wallet.pk).update(balance=Decimal("100"))
        b = create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="40", password=PASSWORD)
        Wallet.objects.filter(pk=self.alice.wallet.pk).update(balance=Decimal("50"))
        services.mine_block(self.bob.wallet)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual(a.status, Transaction.Status.CONFIRMED)
        self.assertEqual(b.status, Transaction.Status.FAILED)
        self.assertIn("Insufficient", b.failure_reason)
        self.assertEqual(Wallet.objects.get(pk=self.alice.wallet.pk).balance, Decimal("10"))


class ValidationTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)
        create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="15", password=PASSWORD)
        services.mine_block(self.bob.wallet)
        services.mine_block(self.alice.wallet)

    def test_clean_chain_is_valid(self):
        report = services.validate_ledger()
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["blocks_checked"], 4)
        self.assertTrue(all(check["passed"] for check in report["checks"]))

    def test_validation_detects_modified_transaction(self):
        Transaction.objects.filter(kind="transfer").update(amount=Decimal("1"))
        report = services.validate_ledger()
        self.assertFalse(report["valid"])
        self.assertEqual(report["first_invalid_block"], 2)
        failed = {c["key"] for c in report["checks"] if not c["passed"]}
        self.assertTrue({"transaction_hash", "signature", "merkle_root", "block_hash", "balance"} <= failed)

    def test_validation_detects_broken_link_and_pow(self):
        Block.objects.filter(index=2).update(hash="f" * 64)
        report = services.validate_ledger()
        failed = {c["key"] for c in report["checks"] if not c["passed"]}
        self.assertIn("previous_hash", failed)  # block 3 now points to a hash that no longer exists
        self.assertIn("proof_of_work", failed)
        self.assertIn("block_hash", failed)

    def test_validation_detects_balance_inconsistency(self):
        Wallet.objects.filter(pk=self.bob.wallet.pk).update(balance=Decimal("1000"))
        report = services.validate_ledger()
        self.assertFalse(report["valid"])
        self.assertTrue(any(e["check"] == "balance" and e["block_index"] is None for e in report["errors"]))

    def test_validation_endpoint(self):
        response = client_for(self.alice).get("/api/blockchain/validate/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["valid"])


class TamperDemoTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)
        create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="10", password=PASSWORD)
        services.mine_block(self.bob.wallet)
        services.mine_block(self.alice.wallet)
        self.client = client_for(self.alice)

    def fingerprint(self):
        return (
            list(Block.objects.order_by("index").values_list("hash", "nonce")),
            list(Transaction.objects.order_by("id").values_list("amount", "tx_hash", "status")),
            list(Wallet.objects.order_by("id").values_list("balance", flat=True)),
        )

    def test_tampering_detected_without_touching_database(self):
        before = self.fingerprint()
        response = self.client.post("/api/blockchain/tamper-demo/", {"block_index": 2, "field": "amount", "value": "9999"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data
        self.assertTrue(data["isolated"])
        self.assertFalse(data["database_modified"])
        self.assertEqual(data["chain_status"], "invalid")
        self.assertEqual(data["invalid_block"], 2)
        self.assertTrue(data["original"]["valid"])
        self.assertEqual(data["modification"]["before"], "10.00000000")
        self.assertIsNotNone(data["expected_hash"])
        self.assertNotEqual(data["expected_hash"], data["actual_hash"])
        self.assertEqual(self.fingerprint(), before)
        self.assertTrue(services.validate_ledger()["valid"])

    def test_remining_moves_the_break_to_the_next_block(self):
        data = services.tamper_demo(block_index=2, field="amount", value="1", remine=True)
        self.assertTrue(data["modification"]["remined"])
        self.assertEqual(data["chain_status"], "invalid")
        prev_errors = [e for e in data["tampered"]["errors"] if e["check"] == "previous_hash"]
        self.assertEqual(prev_errors[0]["block_index"], 3)

    def test_nonce_tampering_breaks_block_hash(self):
        data = services.tamper_demo(block_index=1, field="nonce", value="123")
        self.assertEqual(data["invalid_block"], 1)
        self.assertTrue(any(e["check"] == "block_hash" for e in data["tampered"]["errors"]))

    def test_invalid_requests(self):
        self.assertEqual(self.client.post("/api/blockchain/tamper-demo/", {"block_index": 0, "field": "amount", "value": "1"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/blockchain/tamper-demo/", {"block_index": 99, "field": "amount", "value": "1"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/blockchain/tamper-demo/", {"block_index": 1, "field": "owner", "value": "1"}, format="json").status_code, 400)


class MiningApiTests(TransactionTestCase):
    """The mining endpoint runs Proof-of-Work in a background thread with live progress."""

    def test_mine_endpoint_runs_real_job(self):
        user = make_user("miner")
        client = client_for(user)
        response = client.post("/api/mining/mine/")
        self.assertEqual(response.status_code, 202)
        job_id = response.data["id"]
        deadline = time.time() + 30
        while time.time() < deadline:
            job = client.get(f"/api/mining/jobs/{job_id}/").data
            if job["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["result"]["block_index"], 1)
        self.assertTrue(core.meets_difficulty(job["last_hash"], settings.MINING_DIFFICULTY))
        status = client.get("/api/mining/status/").data
        self.assertEqual(status["block_height"], 1)
        self.assertEqual(status["blocks_mined_by_me"], 1)
        self.assertEqual(client.get("/api/mining/history/?scope=mine").data["count"], 1)
        other = client_for(make_user("other"))
        self.assertEqual(other.get(f"/api/mining/jobs/{job_id}/").status_code, 403)


class TamperMatrixTests(TestCase):
    """Every way of rewriting history must be caught, and the validator must never crash."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = make_user("alice")
        cls.bob = make_user("bob")
        fund(cls.alice)
        create_signed_transfer(cls.alice, receiver_address=cls.bob.wallet.address, amount="15", password=PASSWORD)
        create_signed_transfer(cls.alice, receiver_address=cls.bob.wallet.address, amount="5", password=PASSWORD)
        services.mine_block(cls.bob.wallet)
        services.mine_block(cls.alice.wallet)

    def setUp(self):
        self.chain = services.chain_snapshot()
        self.assertTrue(core.validate_chain(self.chain)["valid"])

    def assert_detected(self, mutate, *expected_checks):
        import copy

        chain = copy.deepcopy(self.chain)
        mutate(chain)
        report = core.validate_chain(chain)  # must not raise
        self.assertFalse(report["valid"], f"{mutate.__name__} was not detected")
        failed = {c["key"] for c in report["checks"] if not c["passed"]}
        for check in expected_checks:
            self.assertIn(check, failed, f"{mutate.__name__}: expected {check}, got {failed}")
        return report

    def test_block_field_changes(self):
        def block_timestamp(c): c[1]["timestamp"] = "2020-01-01T00:00:00.000000Z"
        def block_previous_hash(c): c[2]["previous_hash"] = "1" * 64
        def block_nonce(c): c[2]["nonce"] += 1
        def block_merkle_root(c): c[2]["merkle_root"] = "a" * 64
        def block_miner(c): c[2]["miner"] = self.alice.wallet.address
        def block_difficulty(c): c[2]["difficulty"] = 1
        def block_hash(c): c[2]["hash"] = "0" * 64
        def block_index(c): c[2]["index"] = 7
        for mutate, checks in [
            (block_timestamp, ("block_hash",)),
            (block_previous_hash, ("previous_hash", "block_hash")),
            (block_nonce, ("block_hash",)),
            (block_merkle_root, ("merkle_root",)),
            (block_miner, ("block_hash",)),
            (block_difficulty, ("block_hash",)),
            (block_hash, ("block_hash", "previous_hash")),
            (block_index, ("block_order", "block_hash")),
        ]:
            with self.subTest(mutate.__name__):
                self.assert_detected(mutate, *checks)

    def test_transaction_field_changes(self):
        def tx(c):
            return next(t for t in c[2]["transactions"] if t["kind"] == "transfer")
        def amount(c): tx(c)["amount"] = "49.00000000"
        def receiver(c): tx(c)["receiver"] = self.alice.wallet.address
        def sender(c): tx(c)["sender"] = self.bob.wallet.address
        def note(c): tx(c)["note"] = "edited"
        def nonce(c): tx(c)["nonce"] = 9
        def timestamp(c): tx(c)["timestamp"] = "2020-01-01T00:00:00.000000Z"
        def signature(c): tx(c)["signature"] = "30" + "11" * 70
        def public_key(c): tx(c)["sender_public_key"] = self.bob.wallet.public_key
        def reward_amount(c): c[2]["transactions"][0]["amount"] = "5000.00000000"
        for mutate, checks in [
            (amount, ("transaction_hash", "signature", "merkle_root", "block_hash")),
            (receiver, ("transaction_hash", "signature", "block_hash")),
            (sender, ("transaction_hash", "signature")),
            (note, ("transaction_hash", "signature", "block_hash")),
            (nonce, ("transaction_hash", "signature")),
            (timestamp, ("transaction_hash", "signature")),
            (signature, ("signature",)),
            (public_key, ("signature",)),
            (reward_amount, ("transaction_hash", "block_hash")),
        ]:
            with self.subTest(mutate.__name__):
                self.assert_detected(mutate, *checks)

    def test_structural_changes(self):
        def delete_transaction(c): c[2]["transactions"].pop()
        def duplicate_transaction(c): c[3]["transactions"].append(dict(c[2]["transactions"][1]))
        def swap_blocks(c): c[1], c[2] = c[2], c[1]
        def remove_middle_block(c): del c[2]
        def double_reward(c): c[2]["transactions"].append(dict(c[2]["transactions"][0], tx_hash="f" * 64))
        for mutate, checks in [
            (delete_transaction, ("merkle_root", "block_hash")),
            (duplicate_transaction, ("duplicate", "merkle_root")),
            (swap_blocks, ("block_order", "previous_hash")),
            (remove_middle_block, ("block_order", "previous_hash")),
            (double_reward, ("transaction_hash",)),
        ]:
            with self.subTest(mutate.__name__):
                self.assert_detected(mutate, *checks)

    def test_corrupted_values_are_reported_not_crashing(self):
        def nan_amount(c): c[2]["transactions"][1]["amount"] = "NaN"
        def text_amount(c): c[2]["transactions"][1]["amount"] = "abc"
        def bad_timestamp(c): c[2]["timestamp"] = "yesterday"
        for mutate in (nan_amount, text_amount, bad_timestamp):
            with self.subTest(mutate.__name__):
                self.assert_detected(mutate)

    def test_balance_overspend_in_history(self):
        def inflate(c):
            t = next(t for t in c[2]["transactions"] if t["kind"] == "transfer")
            t["amount"] = "500.00000000"
        report = self.assert_detected(inflate, "balance")
        self.assertTrue(any("double spend" in e["message"] for e in report["errors"]))

    def test_tamper_api_rejects_non_finite_amounts(self):
        client = client_for(self.alice)
        for value in ("NaN", "Infinity", "-Infinity", "1e400", "abc"):
            response = client.post("/api/blockchain/tamper-demo/", {"block_index": 2, "field": "amount", "value": value}, format="json")
            self.assertEqual(response.status_code, 400, value)


class MiningInfrastructureTests(TestCase):
    def test_genesis_exists_right_after_migrate(self):
        self.assertTrue(Block.objects.filter(index=0).exists())

    def test_failed_job_start_releases_the_mining_lock(self):
        from unittest import mock

        from blockchain import jobs

        user = make_user("miner")
        with mock.patch.object(jobs.services, "ensure_genesis", side_effect=RuntimeError("db down")):
            with self.assertRaises(RuntimeError):
                jobs.start_job(user, user.wallet)
        self.assertTrue(jobs._mining_lock.acquire(blocking=False), "lock leaked after a failed start")
        jobs._mining_lock.release()

    def test_database_rejects_inconsistent_ledger_rows(self):
        from django.db import IntegrityError, transaction

        alice = make_user("alice")
        fund(alice)
        tx = Transaction.objects.get(kind="reward")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Transaction.objects.filter(pk=tx.pk).update(block=None, position=None)  # confirmed but in no block
        genesis = Block.objects.get(index=0)
        block1 = Block.objects.get(index=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Block.objects.create(
                index=9, timestamp=block1.timestamp, previous_hash=genesis.hash, hash="e" * 64, merkle_root="0" * 64,
                nonce=1, difficulty=1, miner=alice.wallet,
            )  # a second child of genesis = a fork


class MiningStatusOwnershipTests(TransactionTestCase):
    def test_active_job_reports_owner(self):
        from blockchain import jobs

        alice, bob = make_user("alice"), make_user("bob")
        job = jobs.start_job(alice, alice.wallet)
        try:
            mine = client_for(alice).get("/api/mining/status/").data["active_job"]
            other = client_for(bob).get("/api/mining/status/").data["active_job"]
            if mine is not None:  # the job may already have finished
                self.assertTrue(mine["is_mine"])
            if other is not None:
                self.assertFalse(other["is_mine"])
            self.assertEqual(client_for(bob).post("/api/mining/mine/").status_code in (202, 409), True)
        finally:
            deadline = time.time() + 30
            while jobs.get_job(job.id).finished_at is None and time.time() < deadline:
                time.sleep(0.05)
            while jobs.active_job() is not None and time.time() < deadline:
                time.sleep(0.05)
