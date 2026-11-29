"""
Live integration tests against a running Ganache node (not run by default).

PowerShell:
    $env:TRUSTCHAIN_LIVE_RPC = "http://127.0.0.1:8545"
    # optional extra paths:
    $env:TRUSTCHAIN_LIVE_OPERATOR_KEY = "<private key of a Ganache account>"
    $env:TRUSTCHAIN_LIVE_HARDHAT_DEPLOYMENT = "..\\contracts\\deployments\\ganache.json"
    python manage.py test smartcontracts.test_live_ganache
"""
import json
import os
from unittest import skipUnless

from django.test import TestCase, override_settings
from web3 import Web3

from api.testing import PASSWORD, client_for, fund, make_user
from smartcontracts import services, web3_client
from transactions.services import create_signed_transfer
from trustchain.errors import BlockchainUnavailable, ContractCallFailed, DuplicateTransaction

LIVE_RPC = os.environ.get("TRUSTCHAIN_LIVE_RPC", "")


@skipUnless(LIVE_RPC, "Set TRUSTCHAIN_LIVE_RPC to run tests against a live Ganache node")
@override_settings(ETH_RPC_URL=LIVE_RPC, MYCOIN_CONTRACT_ADDRESS="", REGISTRY_CONTRACT_ADDRESS="", ETH_OPERATOR_PRIVATE_KEY="", ETH_EXPECTED_CHAIN_ID=1337)
class LiveGanacheTests(TestCase):
    def setUp(self):
        self.w3 = web3_client.get_web3()
        self.accounts = self.w3.eth.accounts
        self.deployment = services.deploy_contracts(initial_supply=1000)
        self.user = make_user("live")
        self.client = client_for(self.user)
        _, self.token = services.resolve_contract("MyCoin")

    def rpc(self, method, params=None):
        return self.w3.provider.make_request(method, params or [])

    def test_connection_chain_id_and_supply(self):
        info = web3_client.connection_info()
        self.assertTrue(info["connected"])
        self.assertEqual(info["chain_id"], 1337)
        self.assertTrue(info["is_ganache"], info["client_version"])
        self.assertEqual(self.token.functions.totalSupply().call(), 1000 * 10**18)
        self.assertEqual(self.token.functions.decimals().call(), 18)

    def test_wallet_style_transfer_is_confirmed_by_receipt(self):
        services.faucet(self.user, self.accounts[1])
        tx_hash = self.token.functions.transfer(self.accounts[2], 3 * 10**18).transact({"from": self.accounts[1]})
        record = services.track_user_transaction(self.user, Web3.to_hex(tx_hash))
        self.assertEqual(record.status, "confirmed")
        self.assertEqual(record.amount, str(3 * 10**18))
        self.assertGreater(record.gas_used, 0)

    def test_pending_until_mined_then_confirmed(self):
        services.faucet(self.user, self.accounts[1])
        self.rpc("miner_stop")
        try:
            tx_hash = self.token.functions.transfer(self.accounts[2], 10**18).transact({"from": self.accounts[1], "gas": 100000})
            record = services.track_user_transaction(self.user, Web3.to_hex(tx_hash))
            self.assertEqual(record.status, "pending")  # no receipt yet, so no success is claimed
            self.assertIsNone(record.block_number)
        finally:
            self.rpc("miner_start")
        self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=10)
        record = services.refresh_transaction(record)
        self.assertEqual(record.status, "confirmed")

    def test_reverted_transfer_is_marked_failed(self):
        poor = self.accounts[9]
        self.assertEqual(self.token.functions.balanceOf(poor).call(), 0)
        tx = self.token.functions.transfer(self.accounts[2], 10**18).build_transaction({"from": poor, "gas": 100000})
        tx_hash = self.w3.eth.send_transaction(tx)
        record = services.track_user_transaction(self.user, Web3.to_hex(tx_hash))
        self.assertEqual(record.status, "failed")
        self.assertEqual(self.w3.eth.get_transaction_receipt(tx_hash)["status"], 0)

    def test_registry_register_verify_duplicate_and_events(self):
        bob = make_user("livebob")
        fund(self.user)
        tx = create_signed_transfer(self.user, receiver_address=bob.wallet.address, amount="2.5", password=PASSWORD)
        record = services.register_on_chain(self.user, tx)
        self.assertEqual(record.status, "confirmed")
        verify = services.verify_on_chain(tx)
        self.assertTrue(verify["exists"] and verify["matches_ledger"])
        with self.assertRaises(DuplicateTransaction):
            services.register_on_chain(self.user, tx)
        services.sync_events()
        from smartcontracts.models import BlockchainEvent

        self.assertTrue(BlockchainEvent.objects.filter(event_name="TransactionRegistered", args__txHash="0x" + tx.tx_hash).exists())

    def test_unauthorized_minting_rejected(self):
        result = services.simulate_unauthorized_mint()
        self.assertTrue(result["rejected"])
        self.assertTrue(result["reason"].startswith("OwnableUnauthorizedAccount("), result["reason"])
        with self.assertRaises(ContractCallFailed):
            web3_client.send(self.w3, self.token.functions.mint(self.accounts[3], 1), sender=self.accounts[3])

    @skipUnless(os.environ.get("TRUSTCHAIN_LIVE_OPERATOR_KEY"), "Set TRUSTCHAIN_LIVE_OPERATOR_KEY to test local signing")
    def test_operator_private_key_signing(self):
        with override_settings(ETH_OPERATOR_PRIVATE_KEY=os.environ["TRUSTCHAIN_LIVE_OPERATOR_KEY"]):
            result = services.deploy_contracts(initial_supply=1000)
            record = services.faucet(make_user("keyuser"), self.accounts[4])
        self.assertEqual(record.status, "confirmed")
        self.assertEqual(self.w3.eth.get_transaction(record.tx_hash)["from"], result["operator"])

    @skipUnless(os.environ.get("TRUSTCHAIN_LIVE_HARDHAT_DEPLOYMENT"), "Set TRUSTCHAIN_LIVE_HARDHAT_DEPLOYMENT to test Hardhat-deployed contracts")
    def test_hardhat_deployed_contracts_via_env(self):
        deployment = json.load(open(os.environ["TRUSTCHAIN_LIVE_HARDHAT_DEPLOYMENT"]))
        addresses = {name: info["address"] for name, info in deployment["contracts"].items()}
        with override_settings(MYCOIN_CONTRACT_ADDRESS=addresses["MyCoin"], REGISTRY_CONTRACT_ADDRESS=addresses["TransactionRegistry"]):
            row, token = services.resolve_contract("MyCoin")
            self.assertEqual(row.source, "env")
            self.assertEqual(row.address, addresses["MyCoin"])
            self.assertEqual(token.functions.symbol().call(), "MYC")
            self.assertEqual(services.faucet(make_user("hhuser"), self.accounts[5]).status, "confirmed")

    def test_node_down_is_reported_as_unavailable(self):
        with override_settings(ETH_RPC_URL="http://127.0.0.1:9", ETH_RPC_TIMEOUT=0.5):
            with self.assertRaises(BlockchainUnavailable):
                services.faucet(self.user, self.accounts[1])
            self.assertEqual(self.client.get("/api/contracts/status/").data["network"]["connected"], False)
