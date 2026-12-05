from django.core.management.base import BaseCommand

from apps.dating_social_professional.services import DatingPresenceLifecycleService


class Command(BaseCommand):
    help = "Expire stale Day-Date device presence sessions and reconcile aggregate presence."

    def add_arguments(self, parser):
        parser.add_argument("--ttl-seconds", type=int, default=55)

    def handle(self, *args, **options):
        ttl_seconds = options["ttl_seconds"]
        if ttl_seconds < 1 or ttl_seconds > 3600:
            self.stderr.write(self.style.ERROR("--ttl-seconds must be between 1 and 3600."))
            return
        expired = DatingPresenceLifecycleService.expire_stale_sessions(
            ttl_seconds=ttl_seconds
        )
        self.stdout.write(self.style.SUCCESS(f"Expired {expired} stale Day-Date presence session(s)."))
