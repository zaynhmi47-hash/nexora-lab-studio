from apps.control_plane.worker_monitoring import track_worker_execution
from django.core.management.base import BaseCommand, CommandError

from apps.nexverse.processing_worker import process_pending_nexverse_asset_jobs


class Command(BaseCommand):
    help = "Process queued Nexverse asset validation jobs."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=20)
        parser.add_argument("--max-attempts", type=int, default=5)
        parser.add_argument("--lease-minutes", type=int, default=15)

    def handle(self, *args, **options):
        with track_worker_execution(component_id="nexverse-asset-worker"):
            if options["limit"] < 1 or options["max_attempts"] < 1 or options["lease_minutes"] < 1:
                raise CommandError("--limit, --max-attempts and --lease-minutes must be positive.")
            completed = process_pending_nexverse_asset_jobs(
                limit=options["limit"],
                max_attempts=options["max_attempts"],
                lease_minutes=options["lease_minutes"],
            )
            self.stdout.write(self.style.SUCCESS(f"Completed {completed} Nexverse asset job(s)."))
