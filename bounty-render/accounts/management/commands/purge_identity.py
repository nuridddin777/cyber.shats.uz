from datetime import timedelta
from django.core.management.base import BaseCommand
from accounts.identity import purge
from accounts.models import Notice
from django.utils import timezone


class Command(BaseCommand):
    help = "Muddati ötgan pasport va yuz rasmlarini öçiradi (har kuni cron orqali)"

    def handle(self, *args, **options):
        Notice.objects.filter(at__lt=timezone.now() - timedelta(days=90)).delete()  # eski bildirishnomalar
        self.stdout.write(f"{purge()} ta hisobning rasmlari öçirildi")
