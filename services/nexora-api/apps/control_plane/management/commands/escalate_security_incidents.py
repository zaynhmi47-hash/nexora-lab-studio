from django.core.management.base import BaseCommand, CommandError

from apps.control_plane.incident_escalation import process_due_security_incident_escalations
from apps.control_plane.worker_monitoring import track_worker_execution


class Command(BaseCommand):
    help = "Escalate overdue Control Plane security incidents and enqueue in-app operator notifications."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("--limit must be between 1 and 1000")
        with track_worker_execution(component_id="control-plane-incident-escalation-task"):
            count = process_due_security_incident_escalations(limit=limit)
        self.stdout.write(self.style.SUCCESS(f"Escalated {count} security incident(s)."))
