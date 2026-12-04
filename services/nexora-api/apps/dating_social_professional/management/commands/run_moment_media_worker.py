from django.core.management.base import BaseCommand, CommandError

from apps.dating_social_professional.worker import (
    process_pending_media_cleanup_jobs,
    process_pending_media_jobs,
    retry_failed_media_cleanup_jobs,
)


class Command(BaseCommand):
    help = "Process or recover queued Moment media jobs."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--cleanup",
            action="store_true",
            help="Process pending object-storage cleanup jobs.",
        )
        mode.add_argument(
            "--retry-failed-cleanup",
            action="store_true",
            help="Requeue failed cleanup jobs for another bounded attempt cycle.",
        )
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1:
            raise CommandError("--limit must be at least 1.")

        if options["retry_failed_cleanup"]:
            count = retry_failed_media_cleanup_jobs(limit=limit)
            self.stdout.write(
                self.style.SUCCESS(f"Requeued {count} failed media cleanup job(s).")
            )
        elif options["cleanup"]:
            count = process_pending_media_cleanup_jobs(limit=limit)
            self.stdout.write(
                self.style.SUCCESS(f"Completed {count} media cleanup job(s).")
            )
        else:
            count = process_pending_media_jobs(limit=limit)
            self.stdout.write(self.style.SUCCESS(f"Completed {count} media job(s)."))
