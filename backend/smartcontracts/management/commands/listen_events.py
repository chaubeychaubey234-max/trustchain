import time

from django.core.management.base import BaseCommand

from smartcontracts import services
from trustchain.errors import DomainError


class Command(BaseCommand):
    help = "Poll the Ethereum node and store new MyCoin / TransactionRegistry events (Ctrl+C to stop)."

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=float, default=3.0)
        parser.add_argument("--once", action="store_true", help="Sync once and exit")

    def handle(self, *args, **options):
        while True:
            try:
                result = services.sync_events()
                if result["events_stored"] or options["once"]:
                    self.stdout.write(f"block {result['latest_block']}: stored {result['events_stored']} new event(s)")
            except DomainError as exc:
                self.stderr.write(exc.message)
            if options["once"]:
                return
            time.sleep(options["interval"])
