from apps.control_plane.worker_monitoring import track_worker_execution
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.dating_social_professional.models import (
    DatingMomentMediaCleanupJob,
    DatingMomentMediaJob,
)
from apps.dating_social_professional.worker import (
    process_pending_media_cleanup_jobs,
    process_pending_media_jobs,
    retry_failed_media_cleanup_jobs,
    retry_failed_media_jobs,
)


class Command(BaseCommand):
    help = "Process, inspect, or recover queued Moment media jobs."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--cleanup",
            action="store_true",
            help="Process pending object-storage cleanup jobs.",
        )
        mode.add_argument(
            "--retry-failed-thumbnails",
            action="store_true",
            help="Requeue failed thumbnail jobs for another bounded attempt cycle.",
        )
        mode.add_argument(
            "--retry-failed-cleanup",
            action="store_true",
            help="Requeue failed cleanup jobs for another bounded attempt cycle.",
        )
        mode.add_argument(
            "--status",
            action="store_true",
            help="Report counts and overdue work for both Moment media queues.",
        )
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1:
            raise CommandError("--limit must be at least 1.")

        if options["status"]:
            self._report_status()
        elif options["retry_failed_thumbnails"]:
            count = retry_failed_media_jobs(limit=limit)
            self.stdout.write(
                self.style.SUCCESS(f"Requeued {count} failed thumbnail job(s).")
            )
        elif options["retry_failed_cleanup"]:
            count = retry_failed_media_cleanup_jobs(limit=limit)
            self.stdout.write(
                self.style.SUCCESS(f"Requeued {count} failed media cleanup job(s).")
            )
        elif options["cleanup"]:
            with track_worker_execution(component_id="day-date-moment-media-worker"):
                count = process_pending_media_cleanup_jobs(limit=limit)
            self.stdout.write(
                self.style.SUCCESS(f"Completed {count} media cleanup job(s).")
            )
        else:
            with track_worker_execution(component_id="day-date-moment-media-worker"):
                count = process_pending_media_jobs(limit=limit)
            self.stdout.write(self.style.SUCCESS(f"Completed {count} media job(s)."))

    def _report_status(self):
        now = timezone.now()
        stale_before = now - timedelta(minutes=15)
        queues = (
            ("thumbnail", DatingMomentMediaJob, DatingMomentMediaJob.Status),
            ("cleanup", DatingMomentMediaCleanupJob, DatingMomentMediaCleanupJob.Status),
        )
        for label, model, statuses in queues:
            manager = model.objects.filter(deleted_at__isnull=True)
            if label == "thumbnail":
                manager = manager.filter(moment__deleted_at__isnull=True)
            counts = {
                status.value: manager.filter(status=status).count()
                for status in statuses
            }
            if label == "thumbnail":
                overdue = manager.filter(
                    status=statuses.QUEUED,
                    available_at__lte=now,
                ).count()
            else:
                overdue = manager.filter(
                    status=statuses.PENDING,
                    available_at__lte=now,
                ).count()
            stale = manager.filter(
                status=statuses.PROCESSING,
                locked_at__lt=stale_before,
            ).count()
            self.stdout.write(
                f"{label}: " + ", ".join(
                    f"{key}={value}" for key, value in counts.items()
                ) + f", ready={overdue}, stale_processing={stale}"
            )
