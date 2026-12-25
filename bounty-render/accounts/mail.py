import logging, threading
from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger(__name__)


def _send(to, subject, body):
    try:
        send_mail(f"{settings.SITE_NAME}: {subject}", body, None, [to])
    except Exception:
        log.exception("Email yuborilmadi")


def send(to, subject, body):
    # Alohida oqimda: javob vaqti email mavjud yoki yo'qligini oshkor qilmaydi
    if "locmem" in settings.EMAIL_BACKEND:
        return _send(to, subject, body)
    threading.Thread(target=_send, args=(to, subject, body)).start()
