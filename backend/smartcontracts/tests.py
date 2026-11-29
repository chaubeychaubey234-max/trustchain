"""
Smart-contract integration tests. They deploy the real compiled Solidity
bytecode to an in-process EVM (eth-tester / py-evm) through Web3.py, so no
Ganache is required to run them.
"""
from unittest import skipUnless

from django.test import TestCase, override_settings
from web3 import Web3

from api.testing import PASSWORD, client_for, fund, make_user
from blockchain import services as chain
from smartcontracts import services, web3_client
from smartcontracts.models import BlockchainEvent, ContractTransaction, SmartContract
from transactions.services import create_signed_transfer
from trustchain.errors import ContractCallFailed, ContractNotConfigured, DuplicateTransaction


try:
    import eth_tester  # noqa: F401

    HAS_ETH_TESTER = True
except ImportError:  # pragma: no cover
    HAS_ETH_TESTER = False


@skipUnless(HAS_ETH_TESTER, "Install requirements-dev.txt (eth-tester) to run smart contract integration tests")
@override_settings(ETH_RPC_URL="tester://", MYCOIN_CONTRACT_ADDRESS="", REGISTRY_CONTRACT_ADDRESS="", TOKEN_FAUCET_AMOUNT=100)
class ContractTestBase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        web3_client.reset_tester()

    def setUp(self):
        self.w3 = web3_client.get_web3()
        self.deployment = services.deploy_contracts(initial_supply=1000)
        self.user = make_user("alice")
        self.client = client_for(self.user)
        self.accounts = self.w3.eth.accounts


class DeploymentTests(ContractTestBase):
    def test_contracts_deployed_and_recorded(self):
        self.assertEqual(set(self.deployment["contracts"]), {"MyCoin", "TransactionRegistry"})
        for name, info in self.deployment["contracts"].items():
            self.assertTrue(self.w3.eth.get_code(info["address"]))
            row = SmartContract.objects.get(name=name, address=info["address"], is_active=True)
            self.assertEqual(row.chain_id, self.w3.eth.chain_id)
        deploys = ContractTransaction.objects.filter(function="deploy", status="confirmed")
        self.assertEqual(deploys.count(), 2)

    def test_token_metadata_and_supply(self):
        _, token = services.resolve_contract("MyCoin")
        self.assertEqual(token.functions.name().call(), "MyCoin")
        self.assertEqual(token.functions.symbol().call(), "MYC")
        self.assertEqual(token.functions.totalSupply().call(), 1000 * 10**18)
        self.assertEqual(token.functions.owner().call(), self.accounts[0])

    def test_status_endpoint(self):
        data = self.client.get("/api/contracts/status/").data
        self.assertTrue(data["network"]["connected"])
        self.assertEqual(data["token"]["symbol"], "MYC")
        self.assertEqual(data["token"]["total_supply_formatted"], "1000")
        self.assertEqual(data["registry"]["total_records"], 0)
        self.assertTrue(all(c["deployed"] for c in data["contracts"]))

    def test_missing_contract_reports_clear_error(self):
        SmartContract.objects.all().delete()
        with self.assertRaises(ContractNotConfigured):
            services.resolve_contract("MyCoin")

    @override_settings(ETH_RPC_URL="http://127.0.0.1:9", ETH_RPC_TIMEOUT=0.5)
    def test_disconnected_node_handled(self):
        data = self.client.get("/api/contracts/status/").data
        self.assertFalse(data["network"]["connected"])
        response = self.client.post("/api/contracts/token/faucet/", {"address": self.accounts[1]}, format="json")
        self.assertEqual(response.status_code, 503)


class TokenTests(ContractTestBase):
    def test_erc20_transfer_via_faucet_confirmed_by_receipt(self):
        recipient = self.accounts[2]
        response = self.client.post("/api/contracts/token/faucet/", {"address": recipient}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "confirmed")
        self.assertIsNotNone(response.data["block_number"])
        receipt = self.w3.eth.get_transaction_receipt(response.data["tx_hash"])
        self.assertEqual(receipt["status"], 1)
        balance = self.client.get(f"/api/contracts/token/balance/{recipient}/").data
        self.assertEqual(balance["formatted"], "100")
        # cooldown prevents draining the faucet
        self.assertEqual(self.client.post("/api/contracts/token/faucet/", {"address": recipient}, format="json").status_code, 429)

    def test_track_user_transfer_reads_receipt(self):
        _, token = services.resolve_contract("MyCoin")
        sender, receiver = self.accounts[0], self.accounts[3]
        tx_hash = token.functions.transfer(receiver, 5 * 10**18).transact({"from": sender})
        response = self.client.post("/api/contracts/transactions/track/", {"tx_hash": Web3.to_hex(tx_hash)}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "confirmed")
        self.assertEqual(response.data["origin"], "metamask")
        self.assertEqual(response.data["to_address"], receiver)
        self.assertEqual(response.data["amount"], str(5 * 10**18))

    def test_failed_transfer_marked_failed(self):
        _, token = services.resolve_contract("MyCoin")
        poor = self.accounts[5]
        tx_hash = token.functions.transfer(self.accounts[6], 1).build_transaction({"from": poor, "gas": 100000})
        tx_hash = self.w3.eth.send_transaction(tx_hash)
        response = self.client.post("/api/contracts/transactions/track/", {"tx_hash": Web3.to_hex(tx_hash)}, format="json")
        self.assertEqual(response.data["status"], "failed")

    def test_track_rejects_non_mycoin_transactions(self):
        tx_hash = self.w3.eth.send_transaction({"from": self.accounts[0], "to": self.accounts[1], "value": 1})
        response = self.client.post("/api/contracts/transactions/track/", {"tx_hash": Web3.to_hex(tx_hash)}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post("/api/contracts/transactions/track/", {"tx_hash": "0x12"}, format="json").status_code, 400)


class MintingTests(ContractTestBase):
    def test_unauthorized_minting_rejected_by_contract(self):
        _, token = services.resolve_contract("MyCoin")
        supply = token.functions.totalSupply().call()
        with self.assertRaises(ContractCallFailed) as ctx:
            web3_client.send(self.w3, token.functions.mint(self.accounts[1], 10**18), sender=self.accounts[1])
        self.assertIn("OwnableUnauthorizedAccount", ctx.exception.message)
        self.assertEqual(token.functions.totalSupply().call(), supply)

    def test_unauthorized_mint_check_endpoint(self):
        data = self.client.post("/api/contracts/token/unauthorized-mint-check/", {}, format="json").data
        self.assertTrue(data["rejected"])
        self.assertTrue(data["reason"].startswith("OwnableUnauthorizedAccount("), data["reason"])
        self.assertNotEqual(data["caller"], data["owner"])

    def test_mint_api_restricted_to_staff(self):
        response = self.client.post("/api/contracts/token/mint/", {"to": self.accounts[1], "amount": "5"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.user.is_staff = True
        self.user.save()
        response = self.client.post("/api/contracts/token/mint/", {"to": self.accounts[1], "amount": "5"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "confirmed")
        _, token = services.resolve_contract("MyCoin")
        self.assertEqual(token.functions.totalSupply().call(), 1005 * 10**18)


class RegistryTests(ContractTestBase):
    def setUp(self):
        super().setUp()
        self.bob = make_user("bob")
        fund(self.user)
        self.tx = create_signed_transfer(self.user, receiver_address=self.bob.wallet.address, amount="12.5", password=PASSWORD)

    def test_register_verify_and_update_status(self):
        response = self.client.post("/api/contracts/registry/register/", {"tx_id": str(self.tx.tx_id)}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "confirmed")
        verify = self.client.get(f"/api/contracts/registry/verify/{self.tx.tx_hash}/").data
        self.assertTrue(verify["exists"])
        self.assertTrue(verify["matches_ledger"])
        self.assertEqual(verify["record"]["status"], "pending")
        self.assertEqual(verify["record"]["amount"], "12.50000000")

        chain.mine_block(self.bob.wallet)  # confirm on the simulation ledger
        verify = self.client.get(f"/api/contracts/registry/verify/{self.tx.tx_hash}/").data
        self.assertFalse(verify["status_up_to_date"])
        self.assertTrue(verify["can_update_status"])
        response = self.client.post("/api/contracts/registry/update-status/", {"tx_id": str(self.tx.tx_id)}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        verify = self.client.get(f"/api/contracts/registry/verify/{self.tx.tx_hash}/").data
        self.assertEqual(verify["record"]["status"], "confirmed")
        self.assertTrue(verify["status_up_to_date"])

    def test_duplicate_registration_rejected(self):
        services.register_on_chain(self.user, self.tx)
        with self.assertRaises(DuplicateTransaction):
            services.register_on_chain(self.user, self.tx)
        response = self.client.post("/api/contracts/registry/register/", {"tx_id": str(self.tx.tx_id)}, format="json")
        self.assertEqual(response.status_code, 409)

    def test_unregistered_transaction_reports_not_existing(self):
        self.assertFalse(self.client.get(f"/api/contracts/registry/verify/{self.tx.tx_hash}/").data["exists"])

    def test_non_participant_cannot_register(self):
        outsider = client_for(make_user("mallory"))
        response = outsider.post("/api/contracts/registry/register/", {"tx_id": str(self.tx.tx_id)}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_event_sync_stores_contract_events(self):
        services.register_on_chain(self.user, self.tx)
        services.faucet(self.user, self.accounts[4])
        result = self.client.post("/api/contracts/events/sync/").data
        self.assertGreater(result["events_stored"], 0)
        names = set(BlockchainEvent.objects.values_list("event_name", flat=True))
        self.assertTrue({"Transfer", "TransactionRegistered", "OwnershipTransferred", "RoleGranted"} <= names, names)
        again = self.client.post("/api/contracts/events/sync/").data
        self.assertEqual(again["events_stored"], 0)  # idempotent
        events = self.client.get("/api/contracts/events/?contract=TransactionRegistry").data
        self.assertTrue(any(e["event_name"] == "TransactionRegistered" for e in events["results"]))
        registered = BlockchainEvent.objects.get(event_name="TransactionRegistered")
        self.assertEqual(registered.args["txHash"], "0x" + self.tx.tx_hash)

    def test_detail_shows_registry_anchor(self):
        services.register_on_chain(self.user, self.tx)
        data = self.client.get(f"/api/transactions/{self.tx.tx_id}/").data
        self.assertEqual(data["registry_anchor"]["status"], "confirmed")
        listing = self.client.get("/api/contracts/transactions/?scope=mine").data
        self.assertTrue(any(r["function"] == "registerTransaction" for r in listing["results"]))


class OperatorKeyAndConfigTests(ContractTestBase):
    def operator_key(self):
        keys = self.w3.provider.ethereum_tester.backend.account_keys
        return "0x" + bytes(keys[0]).hex() if not hasattr(keys[0], "to_hex") else keys[0].to_hex()

    def test_backend_signs_locally_with_operator_private_key(self):
        """ETH_OPERATOR_PRIVATE_KEY path: build, sign and send raw transactions (gas and nonce from the node)."""
        key = self.operator_key()
        with override_settings(ETH_OPERATOR_PRIVATE_KEY=key):
            operator = web3_client.operator_address(self.w3)
            nonce_before = self.w3.eth.get_transaction_count(operator)
            result = services.deploy_contracts(initial_supply=500)
            ct = services.faucet(self.user, self.accounts[7])
        self.assertEqual(result["operator"], operator)
        self.assertEqual(ct.status, "confirmed")
        self.assertEqual(self.w3.eth.get_transaction(ct.tx_hash)["from"], operator)
        self.assertEqual(self.w3.eth.get_transaction_count(operator), nonce_before + 3)  # 2 deploys + 1 transfer

    def test_invalid_operator_key_is_a_clear_configuration_error(self):
        with override_settings(ETH_OPERATOR_PRIVATE_KEY="0x1234"):
            with self.assertRaises(ContractNotConfigured) as ctx:
                services.deploy_contracts()
            self.assertIn("ETH_OPERATOR_PRIVATE_KEY", ctx.exception.message)
            response = self.client.post("/api/contracts/token/faucet/", {"address": self.accounts[2]}, format="json")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.data["code"], "contract_not_configured")
            status = self.client.get("/api/contracts/status/").data
            self.assertIn("ETH_OPERATOR_PRIVATE_KEY", status["operator_error"])

    def test_contracts_configured_by_environment_addresses(self):
        """The Hardhat path: contracts deployed outside Django, addresses supplied through .env."""
        addresses = {}
        for name, args in (("MyCoin", (4200, self.accounts[0])), ("TransactionRegistry", (self.accounts[0],))):
            art = web3_client.load_artifact(name)
            factory = self.w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
            receipt = self.w3.eth.wait_for_transaction_receipt(factory.constructor(*args).transact({"from": self.accounts[0]}))
            addresses[name] = receipt["contractAddress"]
        with override_settings(MYCOIN_CONTRACT_ADDRESS=addresses["MyCoin"], REGISTRY_CONTRACT_ADDRESS=addresses["TransactionRegistry"]):
            row, token = services.resolve_contract("MyCoin")
            self.assertEqual(row.source, "env")
            self.assertEqual(token.functions.totalSupply().call(), 4200 * 10**18)
            status = self.client.get("/api/contracts/status/").data
            self.assertEqual({c["address"] for c in status["contracts"]}, set(addresses.values()))
            self.assertEqual(self.client.post("/api/contracts/token/faucet/", {"address": self.accounts[8]}, format="json").data["status"], "confirmed")
        with override_settings(MYCOIN_CONTRACT_ADDRESS="0xnot-an-address"):
            with self.assertRaises(ContractNotConfigured):
                services.resolve_contract("MyCoin")

    def test_artifacts_expose_the_expected_interface(self):
        token = {i.get("name") for i in web3_client.load_artifact("MyCoin")["abi"]}
        registry = {i.get("name") for i in web3_client.load_artifact("TransactionRegistry")["abi"]}
        self.assertTrue({"transfer", "balanceOf", "totalSupply", "decimals", "mint", "owner", "Transfer", "TokensMinted"} <= token)
        self.assertTrue({"registerTransaction", "updateStatus", "exists", "getTransaction", "TransactionRegistered", "DuplicateTransaction"} <= registry)


class RegistryRaceTests(ContractTestBase):
    def test_registration_race_reports_duplicate_not_gateway_error(self):
        """If two requests pass the exists() pre-check together, the on-chain revert must map to 409."""
        from types import SimpleNamespace
        from unittest import mock

        bob = make_user("bob")
        fund(self.user)
        tx = create_signed_transfer(self.user, receiver_address=bob.wallet.address, amount="1", password=PASSWORD)
        services.register_on_chain(self.user, tx)
        row, registry = services.resolve_contract("TransactionRegistry")

        class StalePrecheck:
            def __getattr__(self, name):
                return getattr(registry.functions, name)

            def exists(self, _hash):  # the other request has not been mined yet when this one checks
                return SimpleNamespace(call=lambda: False)

        stale = SimpleNamespace(functions=StalePrecheck(), address=registry.address)
        with mock.patch.object(services, "resolve_contract", return_value=(row, stale)):
            with self.assertRaises(DuplicateTransaction):
                services.register_on_chain(self.user, tx)
