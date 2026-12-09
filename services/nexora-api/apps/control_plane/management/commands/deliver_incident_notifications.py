from django.core.management.base import BaseCommand, CommandError

from apps.control_plane.incident_push_delivery import process_incident_push_deliveries
from apps.control_plane.worker_monitoring import track_worker_execution


class Command(BaseCommand):
    help = "Deliver queued security incident notifications to opted-in Android devices."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("--limit must be between 1 and 1000")
        with track_worker_execution(component_id="control-plane-incident-push-delivery-task"):
            counts = process_incident_push_deliveries(limit=limit)
        self.stdout.write(self.style.SUCCESS(
            "Incident push batch: "
            + ", ".join(f"{key}={value}" for key, value in counts.items())
        ))
