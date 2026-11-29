from django.core.management.base import BaseCommand, CommandError

from smartcontracts import services
from trustchain.errors import DomainError


class Command(BaseCommand):
    help = "Deploy MyCoin (ERC-20) and TransactionRegistry to the Ethereum node in ETH_RPC_URL using Web3.py."

    def add_arguments(self, parser):
        parser.add_argument("--supply", type=int, default=None, help="Initial MyCoin supply in whole tokens")

    def handle(self, *args, **options):
        try:
            result = services.deploy_contracts(options["supply"])
        except DomainError as exc:
            raise CommandError(exc.message)
        self.stdout.write(self.style.SUCCESS(f"Deployed to chain {result['chain_id']} by {result['operator']}"))
        for name, info in result["contracts"].items():
            self.stdout.write(f"  {name:<20} {info['address']}  (block {info['block_number']}, tx {info['tx_hash']})")
        self.stdout.write("Addresses are stored in the database; no .env change is needed.")
