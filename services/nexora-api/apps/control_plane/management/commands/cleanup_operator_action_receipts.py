from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.control_plane.models import ControlPlaneOperatorAction


class Command(BaseCommand):
    help = (
        "Delete completed Control Plane operator-action idempotency receipts "
        "older than the configured retention period. Append-only audit events are never touched."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report eligible receipts without deleting them.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=1000,
            help="Maximum number of receipts to inspect/delete per run (default: 1000).",
        )

    def handle(self, *args, **options):
        retention_days = getattr(settings, "CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS", 90)
        if isinstance(retention_days, bool) or not isinstance(retention_days, int) or retention_days < 1:
            raise CommandError(
                "CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS must be a positive integer."
            )

        limit = options["limit"]
        if limit < 1 or limit > 10000:
            raise CommandError("--limit must be between 1 and 10000.")

        cutoff = timezone.now() - timedelta(days=retention_days)
        eligible = (
            ControlPlaneOperatorAction.objects.filter(
                status=ControlPlaneOperatorAction.Status.COMPLETED,
                created_at__lt=cutoff,
            )
            .order_by("created_at", "id")
        )
        receipt_ids = list(eligible.values_list("id", flat=True)[:limit])
        count = len(receipt_ids)

        if options["dry_run"]:
            self.stdout.write(
                self.style.WARNING(
                    f"DRY RUN: {count} completed operator-action receipt(s) "
                    f"eligible before {cutoff.isoformat()}."
                )
            )
            return

        with transaction.atomic():
            deleted, _ = ControlPlaneOperatorAction.objects.filter(
                id__in=receipt_ids,
                status=ControlPlaneOperatorAction.Status.COMPLETED,
                created_at__lt=cutoff,
            ).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Deleted {deleted} expired operator-action receipt(s); "
                "append-only Control Plane audit events were not modified."
            )
        )
