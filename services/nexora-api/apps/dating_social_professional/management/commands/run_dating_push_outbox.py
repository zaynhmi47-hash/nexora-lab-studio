from apps.control_plane.worker_monitoring import track_worker_execution
from django.core.management.base import BaseCommand

from apps.dating_social_professional.notifications.worker import process_due_push_deliveries


class Command(BaseCommand):
    help = "Retry pending durable Nexora Dating push deliveries."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)
        parser.add_argument("--max-attempts", type=int, default=8)

    def handle(self, *args, **options):
        with track_worker_execution(component_id="day-date-push-delivery-task"):
            processed = process_due_push_deliveries(
                limit=options["limit"],
                max_attempts=options["max_attempts"],
            )
            self.stdout.write(
                self.style.SUCCESS(f"Processed {processed} push delivery job(s).")
            )
