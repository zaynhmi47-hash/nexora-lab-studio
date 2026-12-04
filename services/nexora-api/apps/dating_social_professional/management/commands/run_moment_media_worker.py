from django.core.management.base import BaseCommand
from apps.dating_social_professional.worker import process_pending_media_jobs, process_pending_media_cleanup_jobs


class Command(BaseCommand):
    help = "Process queued Moment media jobs."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--cleanup", action="store_true", help="Process queued object-storage cleanup jobs.")

    def handle(self, *args, **options):
        if options["cleanup"]:
            count = process_pending_media_cleanup_jobs(limit=options["limit"])
            self.stdout.write(self.style.SUCCESS(f"Completed {count} media cleanup job(s)."))
        else:
            count = process_pending_media_jobs(limit=options["limit"])
            self.stdout.write(self.style.SUCCESS(f"Completed {count} media job(s)."))
