from django.core.management.base import BaseCommand
from accounts.credential import recheck


class Command(BaseCommand):
    help = "CYBER sertifikatlari hali ham amaldaligini tekşiradi"

    def handle(self, *args, **kw):
        self.stdout.write(f"Bekor qilindi: {recheck()}")
