from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Subquery, Window
from django.db.models.functions import RowNumber
from django.utils import timezone

from apps.nexverse.models import NexverseChapterRevision


class Command(BaseCommand):
    help = (
        "Soft-delete old Nexverse chapter revisions while preserving the newest "
        "configured number of revisions for every chapter."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Apply soft deletion. Without this flag the command only reports candidates.",
        )
        parser.add_argument(
            "--retention-days",
            type=int,
            default=365,
            help="Only revisions older than this many days are eligible (default: 365).",
        )
        parser.add_argument(
            "--keep-per-chapter",
            type=int,
            default=20,
            help="Always preserve at least this many newest active revisions per chapter (default: 20).",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Maximum revision IDs updated per database statement (default: 500).",
        )

    def handle(self, *args, **options):
        retention_days = options["retention_days"]
        keep_per_chapter = options["keep_per_chapter"]
        batch_size = options["batch_size"]
        if retention_days < 1:
            raise CommandError("--retention-days must be a positive integer.")
        if keep_per_chapter < 1:
            raise CommandError("--keep-per-chapter must be a positive integer.")
        if batch_size < 1:
            raise CommandError("--batch-size must be a positive integer.")

        now = timezone.now()
        cutoff = now - timedelta(days=retention_days)
        ranked_revisions = NexverseChapterRevision.objects.active().annotate(
            chapter_revision_rank=Window(
                expression=RowNumber(),
                partition_by=[F("chapter_id")],
                order_by=[F("created_at").desc(), F("id").desc()],
            )
        )
        eligible_ids = ranked_revisions.filter(
            chapter_revision_rank__gt=keep_per_chapter
        ).values("pk")
        # Apply the age cutoff outside the window query. Applying it before
        # ROW_NUMBER would rank only old rows and could prune the wrong history.
        candidates = NexverseChapterRevision.objects.active().filter(
            pk__in=Subquery(eligible_ids),
            created_at__lt=cutoff,
        ).order_by("created_at", "id").values_list("pk", flat=True)
        candidate_ids = list(candidates)
        if not options["execute"]:
            self.stdout.write(
                self.style.WARNING(
                    f"DRY RUN: {len(candidate_ids)} chapter revisions would be soft-deleted. "
                    f"Cutoff={cutoff.isoformat()}, keep_per_chapter={keep_per_chapter}. "
                    "Pass --execute to apply."
                )
            )
            return

        soft_deleted = 0
        for offset in range(0, len(candidate_ids), batch_size):
            batch = candidate_ids[offset : offset + batch_size]
            soft_deleted += NexverseChapterRevision.objects.filter(
                pk__in=batch,
                deleted_at__isnull=True,
            ).update(deleted_at=now, updated_at=now)

        self.stdout.write(
            self.style.SUCCESS(
                f"Soft-deleted {soft_deleted} of {len(candidate_ids)} eligible chapter revisions; "
                f"retention_days={retention_days}, keep_per_chapter={keep_per_chapter}."
            )
        )
