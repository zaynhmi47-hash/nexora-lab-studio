from django.core.management.base import BaseCommand

from apps.health.services.attachment_scanner import process_pending_health_attachment_scans


class Command(BaseCommand):
    help = "Scan pending private Nexora Health medical attachments using the shared ClamAV service."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--stale-after-minutes", type=int, default=15)

    def handle(self, *args, **options):
        result = process_pending_health_attachment_scans(
            limit=options["limit"],
            stale_after_minutes=options["stale_after_minutes"],
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Health attachment scan batch: "
                f"{result['clean']} clean, {result['quarantined']} quarantined, "
                f"{result['retried']} retried."
            )
        )
