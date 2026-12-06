from django.core.management.base import BaseCommand

from apps.health.services.attachments import purge_deleted_health_attachments


class Command(BaseCommand):
    help = "Retry private object deletion for soft-deleted Nexora Health attachments."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        result = purge_deleted_health_attachments(limit=options["limit"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Health attachment purge batch: {result['purged']} purged, "
                f"{result['retried']} awaiting retry."
            )
        )
