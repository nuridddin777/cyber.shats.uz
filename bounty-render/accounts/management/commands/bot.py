import time
from urllib.parse import urlparse
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from accounts import bot


class Command(BaseCommand):
    help = "Botni işga tuşiradi. Kompyuterda: bot. Serverda bir marta: bot --webhook https://domen"

    def add_arguments(self, p):
        p.add_argument("--webhook", help="Sayt manzili, masalan https://bounty.example.uz")

    def handle(self, *args, webhook=None, **kw):
        me = bot.api("getMe") if settings.BOT_TOKEN else None
        if not me:
            raise CommandError("BOT_TOKEN notöğri yoki Telegramga ulanib bölmadi")
        if me["username"].lower() != settings.BOT_USERNAME.lower():
            raise CommandError(f"BOT_USERNAME {me['username']} bölişi kerak")
        if webhook:
            u = urlparse(webhook)
            if u.scheme != "https" or not u.netloc or len(settings.BOT_SECRET) < 24:
                raise CommandError("https manzil va kamida 24 belgili BOT_SECRET kerak")
            if not bot.api("setWebhook", url=f"https://{u.netloc}/api/telegram/", secret_token=settings.BOT_SECRET, allowed_updates=["message"]):
                raise CommandError("Webhook örnatilmadi")
            self.stdout.write("Webhook örnatildi")
            return
        bot.api("deleteWebhook")
        self.stdout.write(f"@{me['username']} işlayapti. Töxtatiş: Ctrl+C")
        offset = 0
        try:
            while True:
                for x in self.poll(offset):
                    offset = x["update_id"] + 1
                    close_old_connections()
                    try:
                        bot.process(x)
                    except Exception as e:
                        self.stderr.write(f"Xabar ötkazib yuborildi: {type(e).__name__}")
        except KeyboardInterrupt:
            pass

    def poll(self, offset):
        r = bot.api("getUpdates", offset=offset, allowed_updates=["message"])
        if not r:
            time.sleep(1)
        return r or []
