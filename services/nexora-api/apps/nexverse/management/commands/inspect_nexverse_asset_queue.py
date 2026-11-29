import json
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from apps.nexverse.models import NexverseAssetProcessingJob, NexverseManuscriptExtractionJob\nfrom apps.nexverse.assets import NexverseUploadSession


class Command(BaseCommand):
    help = "Report Nexverse asset processing queue health without exposing worker errors."

    def add_arguments(self, parser):
        parser.add_argument("--stale-after-minutes", type=int, default=15)
        parser.add_argument("--json", action="store_true", dest="as_json")

    def handle(self, *args, **options):
        stale_after = options["stale_after_minutes"]
        if stale_after < 1:
            raise CommandError("--stale-after-minutes must be positive.")

        now = timezone.now()
        stale_before = now - timedelta(minutes=stale_after)
        jobs = NexverseAssetProcessingJob.objects.filter(deleted_at__isnull=True)

        summary = {
            "generatedAt": now.isoformat(),
            "staleAfterMinutes": stale_after,
            "queued": jobs.filter(
                status=NexverseAssetProcessingJob.Status.QUEUED
            ).count(),
            "queuedReady": jobs.filter(
                status=NexverseAssetProcessingJob.Status.QUEUED,
                available_at__lte=now,
            ).count(),
            "queuedDelayed": jobs.filter(
                status=NexverseAssetProcessingJob.Status.QUEUED,
                available_at__gt=now,
            ).count(),
            "processing": jobs.filter(
                status=NexverseAssetProcessingJob.Status.PROCESSING
            ).count(),
            "processingStale": jobs.filter(
                status=NexverseAssetProcessingJob.Status.PROCESSING
            ).filter(Q(locked_at__isnull=True) | Q(locked_at__lt=stale_before)).count(),
            "failed": jobs.filter(
                status=NexverseAssetProcessingJob.Status.FAILED
            ).count(),
            "completed": jobs.filter(
                status=NexverseAssetProcessingJob.Status.COMPLETED
            ).count(),
        }
        upload_sessions = NexverseUploadSession.objects.filter(deleted_at__isnull=True)
        summary["malwareScanPending"] = upload_sessions.filter(malware_scan_status="pending").count()
        summary["malwareScanRunning"] = upload_sessions.filter(malware_scan_status="scanning").count()
        summary["malwareScanClean"] = upload_sessions.filter(malware_scan_status="clean").count()
        summary["malwareScanInfected"] = upload_sessions.filter(malware_scan_status="infected").count()
        summary["malwareScanLegacyUnscanned"] = upload_sessions.filter(
            malware_scan_status="legacy_unscanned"
        ).count()

        extraction_jobs = NexverseManuscriptExtractionJob.objects.filter(deleted_at__isnull=True)
        summary["manuscriptExtractionQueued"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.QUEUED
        ).count()
        summary["manuscriptExtractionProcessing"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.PROCESSING
        ).count()
        summary["manuscriptExtractionStale"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.PROCESSING
        ).filter(Q(locked_at__isnull=True) | Q(locked_at__lt=stale_before)).count()
        summary["manuscriptExtractionFailed"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.FAILED
        ).count()
        summary["manuscriptExtractionCompleted"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.COMPLETED
        ).count()
        summary["manuscriptExtractionResultsExpired"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.COMPLETED,
            result_storage_key__gt="",
            result_expires_at__isnull=False,
            result_expires_at__lte=now,
        ).count()
        summary["manuscriptExtractionResultsExpiringWithin24Hours"] = extraction_jobs.filter(
            status=NexverseManuscriptExtractionJob.Status.COMPLETED,
            result_storage_key__gt="",
            result_expires_at__gt=now,
            result_expires_at__lte=now + timedelta(hours=24),
        ).count()

        oldest_queued = jobs.filter(
            status=NexverseAssetProcessingJob.Status.QUEUED,
            available_at__lte=now,
        ).order_by("available_at").values_list("available_at", flat=True).first()
        oldest_processing = jobs.filter(
            status=NexverseAssetProcessingJob.Status.PROCESSING,
            locked_at__isnull=False,
        ).order_by("locked_at").values_list("locked_at", flat=True).first()
        summary["oldestQueuedAt"] = oldest_queued.isoformat() if oldest_queued else None
        summary["oldestProcessingLeaseAt"] = (
            oldest_processing.isoformat() if oldest_processing else None
        )

        if options["as_json"]:
            self.stdout.write(json.dumps(summary, ensure_ascii=False, sort_keys=True))
            return

        self.stdout.write("Nexverse asset queue")
        for key, value in summary.items():
            self.stdout.write(f"{key}: {value}")
