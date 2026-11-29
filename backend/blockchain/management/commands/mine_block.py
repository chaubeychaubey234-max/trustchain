from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from blockchain import services


class Command(BaseCommand):
    help = "Mine one block on the simulation ledger, paying the reward to the given user's wallet."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["username"]).select_related("wallet").first()
        if not user or not hasattr(user, "wallet"):
            raise CommandError("User not found or has no wallet (log in once through the app to create it).")
        result = services.mine_block(user.wallet)
        self.stdout.write(
            self.style.SUCCESS(
                f"Block #{result['block_index']} {result['block_hash']} nonce={result['nonce']} "
                f"txs={result['transactions_included']} in {result['seconds']}s"
            )
        )
