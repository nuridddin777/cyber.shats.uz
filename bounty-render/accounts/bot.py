"""Telegram bot: telefon va username egaligini "Kontaktni ulaşiş" orqali tasdiqlaydi."""
import json, logging, re, threading, urllib.request
from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseNotAllowed
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from .crypto import digest, same, seal, unseal
from .models import Identity, Notice, Telegram, TelegramToken, User

log = logging.getLogger(__name__)
ASK = {"keyboard": [[{"text": "📱 Kontaktni ulaşiş", "request_contact": True}]], "resize_keyboard": True, "one_time_keyboard": True}
HIDE = {"remove_keyboard": True}
STALE = "Havola eskirgan yoki işlatilgan. Saytda \"Telegramni ulaş\"ni qaytadan bosing."


def api(method, timeout=10, **data):
    req = urllib.request.Request(f"{settings.BOT_API}/bot{settings.BOT_TOKEN}/{method}", json.dumps(data).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r).get("result")
    except Exception as e:  # xato matnida token bo'lishi mumkin, shuning uchun faqat turi yoziladi
        log.warning("Telegram %s: %s", method, type(e).__name__)


def say(chat, text, markup=HIDE):
    api("sendMessage", chat_id=chat, text=text, reply_markup=markup)


def notify(user, text, link=""):
    """Saytdagi qönğiroqçaga yozadi, Telegram ulangan bölsa u yerga ham yuboradi."""
    Notice.objects.create(user=user, text=text[:300], link=link)
    tg = Telegram.objects.filter(user=user).first()
    if tg and settings.BOT_TOKEN:
        site = settings.CSRF_TRUSTED_ORIGINS[0] if settings.CSRF_TRUSTED_ORIGINS else ""
        body = f"{text}\n\n{site}/#{link}" if site and link else text
        transaction.on_commit(lambda: threading.Thread(target=say, args=(tg.tg_id, body)).start())


def notify_admins(text, link=""):
    for u in User.objects.filter(is_superuser=True, is_active=True):
        notify(u, text, link)


def mask(email):
    name, dom = email.split("@", 1)
    return f"{name[:2]}***@{dom}"


def handle(update):
    """Javob matnini va tugmalarni qaytaradi."""
    m = update.get("message") if isinstance(update, dict) else None
    if not m or m.get("chat", {}).get("type") != "private" or not m.get("from") or m["from"].get("is_bot"):
        return None
    if "contact" in m:
        return contact(m)
    start = re.fullmatch(r"/start ([A-Za-z0-9_-]{20,64})", m.get("text") or "")
    if start:
        return begin(m, start[1])
    return "Assalomu alaykum! Bu SHATS Bug Bounty boti. Telefonni tasdiqlaş uçun saytda \"Telegramni ulaş\" tugmasini bosing.", HIDE


@transaction.atomic
def begin(m, raw):
    t = TelegramToken.objects.select_for_update().select_related("user").filter(token=digest("tg", raw), expires__gt=timezone.now()).first()
    if not t or t.tg_id not in (None, m["from"]["id"]):
        return STALE, HIDE
    TelegramToken.objects.filter(tg_id=m["from"]["id"]).exclude(pk=t.pk).update(tg_id=None, expires=timezone.now())
    if t.user.is_superuser and not hasattr(t.user, "identity"):  # admin: telefon solishtirilmaydi, faqat xabar olish uchun
        try:
            with transaction.atomic():
                Telegram.objects.create(user=t.user, tg_id=m["from"]["id"])
        except IntegrityError:
            t.note = "used"
            t.save(update_fields=["note"])
            return "Bu Telegram boşqa SHATS hisobiga ulangan.", HIDE
        t.delete()
        return "Tayyor! Arizalar, nizolar va yangi hisobotlar haqida şu yerga yozaman.", HIDE
    t.tg_id = m["from"]["id"]
    t.save(update_fields=["tg_id"])
    return (f"Hisob: {mask(t.user.email)}\n\nTelefon raqamingizni tasdiqlaş uçun pastdagi tugmani bosing.\n\n"
            "Diqqat: bu havolani sizga boşqa odam yuborgan bölsa, kontaktni ulaşmang va çatni yoping."), ASK


@transaction.atomic
def contact(m):
    me, c = m["from"], m["contact"]
    t = TelegramToken.objects.select_for_update().filter(tg_id=me["id"], expires__gt=timezone.now()).first()
    if not t:
        return STALE, HIDE
    if c.get("user_id") != me["id"]:  # birovning kontaktini yuborish mumkin emas
        return "Bu sizning kontaktingiz emas. Pastdagi tugma orqali özingiznikini ulaşing.", ASK
    i = Identity.objects.select_for_update().get(user=t.user_id)
    d = unseal(i.data)

    def fail(note, text, markup=HIDE):
        t.note = note
        t.save(update_fields=["note"])
        return text, markup

    if "+" + re.sub(r"\D", "", str(c.get("phone_number", ""))) != d["phone"]:
        return fail("phone", "Bu raqam saytda yozilgan raqamga mos emas. Saytda raqamni töğrilab, qaytadan urinib köring.")
    if not me.get("username"):
        return fail("username", "Telegramda username örnatilmagan. Sozlamalarda username qöying va kontaktni yana ulaşing.", ASK)
    try:
        with transaction.atomic():
            Telegram.objects.create(user=t.user, tg_id=me["id"])
    except IntegrityError:
        return fail("used", "Bu Telegram boşqa SHATS hisobiga ulangan.")
    i.data = seal({**d, "telegram": "@" + me["username"]})
    i.save(update_fields=["data"])
    t.delete()
    return "Tayyor! Telefon va Telegram tasdiqlandi. Endi saytga qayting.", HIDE


def process(update):
    out = handle(update)
    if out:
        say(update["message"]["chat"]["id"], *out)


@csrf_exempt
def webhook(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    if not settings.BOT_SECRET or not same(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), settings.BOT_SECRET):
        return HttpResponse(status=403)
    try:
        process(json.loads(request.body))
    except Exception:  # xato bo'lsa ham 200: aks holda Telegram shu xabarni qayta-qayta yuboradi
        log.exception("Telegram xabarini qayta işlab bölmadi")
    return HttpResponse("ok")
