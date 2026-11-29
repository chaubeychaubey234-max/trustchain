from django.test import TestCase

from api.testing import PASSWORD, client_for, fund, make_user
from blockchain import services
from blockchain.models import Block
from transactions.services import create_signed_transfer


class ExplorerTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        fund(self.alice)
        self.tx = create_signed_transfer(self.alice, receiver_address=self.bob.wallet.address, amount="7", password=PASSWORD)
        services.mine_block(self.bob.wallet)
        self.client = client_for(self.alice)

    def test_block_list(self):
        data = self.client.get("/api/explorer/blocks/").data
        self.assertEqual(data["count"], 3)
        self.assertEqual(data["results"][0]["index"], 2)
        self.assertEqual(data["results"][0]["reward"], "50.00000000")

    def test_block_detail_includes_transactions(self):
        data = self.client.get("/api/explorer/blocks/2/").data
        self.assertEqual(data["tx_count"], 2)
        self.assertEqual([t["kind"] for t in data["transactions"]], ["reward", "transfer"])
        self.assertEqual(data["previous_hash"], Block.objects.get(index=1).hash)
        self.assertEqual(data["previous_index"], 1)
        self.assertIsNone(data["next_index"])
        self.assertEqual(self.client.get("/api/explorer/blocks/99/").status_code, 404)

    def test_search(self):
        self.assertEqual(self.client.get("/api/explorer/search/?q=1").data, {"type": "block", "block_index": 1})
        block_hash = Block.objects.get(index=2).hash
        self.assertEqual(self.client.get(f"/api/explorer/search/?q={block_hash}").data["block_index"], 2)
        self.tx.refresh_from_db()
        self.assertEqual(self.client.get(f"/api/explorer/search/?q={self.tx.tx_hash}").data["type"], "transaction")
        self.assertEqual(self.client.get(f"/api/explorer/search/?q={self.tx.tx_id}").data["tx_hash"], self.tx.tx_hash)
        wallet = self.client.get(f"/api/explorer/search/?q={self.bob.wallet.address}").data
        self.assertEqual(wallet["type"], "wallet")
        self.assertEqual(wallet["balance"], "57.00000000")
        self.assertEqual(self.client.get("/api/explorer/search/?q=nothing-here").status_code, 404)
        self.assertEqual(self.client.get("/api/explorer/search/?q=").status_code, 400)

    def test_chain_visual_and_stats(self):
        chain = self.client.get("/api/explorer/chain/?limit=5").data
        self.assertEqual([b["index"] for b in chain], [0, 1, 2])
        self.assertEqual(chain[2]["previous_hash"], chain[1]["hash"])
        stats = self.client.get("/api/explorer/stats/").data
        self.assertEqual(stats["block_height"], 2)
        self.assertEqual(stats["circulating_supply"], "100.00000000")
        self.assertEqual(stats["wallets"], 2)
        self.assertEqual(stats["confirmed_transactions"], 3)

    def test_dashboard_endpoint(self):
        data = self.client.get("/api/dashboard/").data
        self.assertEqual(data["wallet"]["confirmed_balance"], "43.00000000")
        self.assertTrue(data["health"]["valid"])
        self.assertEqual(data["network"]["block_height"], 2)
        self.assertEqual(len(data["activity"]), 14)

    def test_out_of_range_block_numbers_are_not_found(self):
        huge = "9" * 25
        self.assertEqual(self.client.get(f"/api/explorer/search/?q={huge}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/explorer/blocks/{huge}/").status_code, 404)
        self.assertEqual(self.client.get("/api/explorer/search/?q=%231").data, {"type": "block", "block_index": 1})
