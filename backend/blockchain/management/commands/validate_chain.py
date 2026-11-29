from django.core.management.base import BaseCommand

from blockchain import services


class Command(BaseCommand):
    help = "Validate the full simulation ledger (hashes, links, PoW, signatures, duplicates, balances)."

    def handle(self, *args, **options):
        report = services.validate_ledger()
        for check in report["checks"]:
            mark = self.style.SUCCESS("PASS") if check["passed"] else self.style.ERROR("FAIL")
            self.stdout.write(f"  [{mark}] {check['label']}")
        for error in report["errors"]:
            self.stdout.write(self.style.ERROR(f"  block {error['block_index']}: {error['message']}"))
        summary = f"{report['blocks_checked']} blocks, {report['transactions_checked']} transactions"
        if report["valid"]:
            self.stdout.write(self.style.SUCCESS(f"Chain is VALID ({summary})"))
        else:
            self.stdout.write(self.style.ERROR(f"Chain is INVALID ({summary})"))
