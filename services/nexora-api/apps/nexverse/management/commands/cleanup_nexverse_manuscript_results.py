from __future__ import annotations

import logging
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.nexverse.models import NexverseManuscriptExtractionJob
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry

logger = logging.getLogger(__name__)
RESULT_NAMESPACE = "nexverse/manuscript-extractions"


class Command(BaseCommand):
    help = "Delete expired private Nexverse manuscript extraction results while preserving job audit records."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--limit", type=int, default=100)
        parser.add_argument("--grace-hours", type=int, default=1)

    def handle(self, *args, **options):
        limit = options["limit"]
        grace_hours = options["grace_hours"]
        if limit < 1:
            raise CommandError("--limit must be positive.")
        if grace_hours < 0:
            raise CommandError("--grace-hours cannot be negative.")

        cutoff = timezone.now() - timedelta(hours=grace_hours)
        candidates = list(
            NexverseManuscriptExtractionJob.objects.filter(
                status=NexverseManuscriptExtractionJob.Status.COMPLETED,
                result_storage_key__gt="",
                result_expires_at__isnull=False,
                result_expires_at__lte=cutoff,
                deleted_at__isnull=True,
            ).order_by("result_expires_at", "created_at")[:limit]
        )

        deleted = 0
        failed = 0
        for job in candidates:
            reference = ObjectReference(
                namespace=RESULT_NAMESPACE,
                key=job.result_storage_key,
            )
            if options["dry_run"]:
                self.stdout.write(
                    f"Would delete expired extraction result for job {job.pk} "
                    f"(expired {job.result_expires_at.isoformat()})."
                )
                continue

            try:
                storage = FirebaseProviderRegistry().storage()
                if storage.exists(reference):
                    storage.delete(reference)
                # Keep the completed job and expiry timestamp as audit metadata.
                # Clear the object pointer only if it still references this exact object.
                NexverseManuscriptExtractionJob.objects.filter(
                    pk=job.pk,
                    status=NexverseManuscriptExtractionJob.Status.COMPLETED,
                    result_storage_key=job.result_storage_key,
                    result_expires_at__lte=cutoff,
                ).update(
                    result_storage_key="",
                    result_bytes=0,
                    result_sha256="",
                    updated_at=timezone.now(),
                )
                deleted += 1
            except Exception:
                failed += 1
                logger.exception(
                    "Nexverse manuscript result cleanup failed for job %s",
                    job.pk,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Candidates {len(candidates)}; deleted {deleted}; failures {failed}; "
                f"dry_run={options['dry_run']}."
            )
        )
