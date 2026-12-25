"""Sertifikat tekşiruvi. Onlayn kurs, markazi noma'lum yoki boşqa odamniki bölgan sertifikat ötmaydi."""
import io, json, logging, re, urllib.error, urllib.request
from datetime import date, timedelta
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from rest_framework import serializers as s
from . import bot, mail
from .crypto import decrypt_bytes, digest, unseal
from PIL import Image
from .identity import MAX_BYTES, _write, clean_image
from .models import Credential, CyberLink, Issuer, Researcher
from .serializers import phone_of

log = logging.getLogger(__name__)
OFFLINE = "Hozir SHATS CYBER bilan boğlanib bölmadi. Birozdan keyin qayta urinib köring."


class Bad(Exception):
    def __init__(self, **errors):
        self.errors = errors


def cyber(timeout=8, **data):
    """SHATS CYBER serveridan söraydi. None: javob yöq. {'error'}: rad etdi."""
    if not settings.CYBER_API or len(settings.CYBER_KEY) < 32:
        return None
    req = urllib.request.Request(settings.CYBER_API, json.dumps(data).encode(), {"Content-Type": "application/json", "X-Key": settings.CYBER_KEY})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (404, 409):
            return {"error": json.load(e).get("error", "Kod qabul qilinmadi")}
        log.warning("CYBER: HTTP %s", e.code)
    except Exception as e:
        log.warning("CYBER: %s", type(e).__name__)


def until(r):
    return date.fromisoformat(r["expires"]) if r.get("expires") else None


def words(v):
    """Ism solishtirish: eski va yangi alifbo bir xil (Shahzod = Şahzod, O'ktam = Öktam)."""
    v = v.lower()
    for a, b in (("ş", "sh"), ("ç", "ch"), ("ö", "o"), ("ğ", "g")):
        v = v.replace(a, b)
    return set(re.sub(r"['’‘`ʻʼ]", "", v).split())


def same_person(user, holder):
    i = getattr(user, "identity", None)
    if not i or not i.data:
        return False
    d = unseal(i.data)
    mine = words(d.get("surname", "") + " " + d.get("first_name", ""))
    return bool(mine) and mine <= words(holder)


LIMIT = 10  # bitta odamda köpi bilan şunça sertifikat


def save(user, **values):
    if user.credentials.exclude(status="rejected").count() >= LIMIT:
        raise Bad(form=f"Köpi bilan {LIMIT} ta sertifikat")
    try:
        with transaction.atomic():
            return Credential.objects.create(user=user, **values)
    except IntegrityError:
        raise Bad(form="Bu sertifikat avval kiritilgan. Boşqa hisobda bölsa va sizniki bölsa, yordam xizmatiga yozing.")


def level_of(user):
    """Amaldagi eng yuqori CYBER darajasi. 0: ulanmagan."""
    link = getattr(user, "cyber", None)
    return link.level if link else 0


def standing(user):
    """(tasdiqlangan sertifikati bormi, CYBER darajasi)"""
    if not hasattr(user, "_standing"):
        user._standing = (any(c.status == "approved" for c in user.credentials.all()), level_of(user))
    return user._standing


def attach(user, uid, level, profile):
    """CYBER hisobini ulaydi. Boşqa odamga ulangan bölsa IntegrityError beradi."""
    with transaction.atomic():
        CyberLink.objects.update_or_create(user=user, defaults={"uid": uid, "level": max(level, level_of(user)), "profile": profile or {}, "at": timezone.now()})
    Researcher.objects.filter(user=user).update(no_cyber=False)
    cyber(action="linked", uid=uid, timeout=4)


def link_number(user, code):
    """Sertifikat raqamini CYBER bazasidan qidiradi. Raqam oçiq körinişi mumkin, şuning uçun ism hujjatdagi ism bilan soliştiriladi."""
    code = re.sub(r"\s", "", code).upper()
    if not re.fullmatch(r"[A-Z0-9-]{8,60}", code):
        raise Bad(code="Raqam sertifikatda yozilgan, masalan SC-2026-3-00012-ABC234")
    if user.credentials.filter(kind="c", number=code).exclude(status="rejected").exists():
        raise Bad(code="Bu sertifikat kiritilgan")
    r = cyber(action="cert", code=code)
    if r is None:
        raise Bad(form=OFFLINE)
    if r.get("error"):
        raise Bad(code=r["error"])
    level, uid = r.get("level"), r.get("uid")
    if level not in (3, 4, 5) or not isinstance(uid, int):
        raise Bad(code="SHATS CYBER 3-daraja yoki undan yuqori bölişi kerak")
    mine = getattr(user, "cyber", None)
    if mine and mine.uid != uid or CyberLink.objects.filter(uid=uid).exclude(user=user).exists():
        raise Bad(code="Bu sertifikat boşqa hisobga ulangan yoki boşqa SHATS ID ga tegişli")
    ok = same_person(user, str(r.get("name", "")))
    with transaction.atomic():
        c = save(user, kind="c", title=f"SHATS CYBER, {level}-daraja", number=str(r["code"])[:60], unique=digest("cert", f"n:{code}") if ok else None, level=level, cyber_uid=uid,
                 issued=date.fromisoformat(r["date"]), expires=until(r), name_ok=ok, status="approved" if ok else "pending", decided_at=timezone.now() if ok else None)
        if ok:
            attach(user, uid, level, r.get("profile"))
    if not ok:
        bot.notify_admins(f"{user.researcher.handle}: CYBER sertifikatidagi ism hisobdagiga mos emas", f"admin-sertifikat-{c.pk}")
    return c


def say_none(user, kind):
    """«Yöq» deb belgilaş. Sertifikati bor odamda bunga hojat yöq."""
    if kind not in ("paper", "cyber"):
        raise Bad(form="Noma'lum tanlov")
    has = user.credentials.exclude(status="rejected")
    if (has.filter(kind="c") if kind == "cyber" else has.exclude(kind="c")).exists():
        raise Bad(form="Sizda bu turdagi sertifikat kiritilgan")
    Researcher.objects.filter(user=user).update(**{"no_" + kind: True})


def remove(user, pk):
    c = user.credentials.filter(pk=pk).first()
    if not c:
        raise Bad(form="Sertifikat topilmadi")
    c.delete()
    relevel(user)


def relevel(user):
    """Sertifikat öçgan yoki bekor bölgandan keyin darajani qayta hisoblaydi."""
    top = max(user.credentials.filter(kind="c", status="approved").values_list("level", flat=True), default=0)
    if top:
        CyberLink.objects.filter(user=user).update(level=top)
    else:
        CyberLink.objects.filter(user=user).delete()


def refresh(link):
    """Profildagi natijalarni yangilaydi, 10 daqiqada bir martadan köp emas."""
    if timezone.now() - link.at > timedelta(minutes=10):
        r = cyber(action="check", uid=link.uid, timeout=4)
        if r and r.get("ok"):
            link.profile, link.at = r.get("profile") or {}, timezone.now()
            link.save(update_fields=["profile", "at"])
    return link.profile


class PaperIn(s.Serializer):
    kind = s.ChoiceField(choices=["x", "m"])
    mode = s.ChoiceField(choices=["markaz", "imtihon", "onlayn"], error_messages={"required": "Tanlang", "invalid_choice": "Tanlang"})
    issuer = s.CharField(max_length=12, allow_blank=True, default="")
    center = s.CharField(max_length=100, allow_blank=True, default="")
    center_place = s.CharField(max_length=160, allow_blank=True, default="")
    center_phone = s.CharField(max_length=20, allow_blank=True, default="")
    title = s.CharField(max_length=120, min_length=3)
    number = s.RegexField(r"\A[A-Za-z0-9][A-Za-z0-9 ./_№-]{2,59}\Z", error_messages={"invalid": "Sertifikatdagi raqamni yozing"})
    issued = s.DateField(error_messages={"invalid": "Sana notöğri"})
    expires = s.DateField(required=False, allow_null=True, default=None, error_messages={"invalid": "Sana notöğri"})
    url = s.URLField(max_length=300, allow_blank=True, default="", error_messages={"invalid": "Havola https:// bilan boşlansin"})

    def validate_url(self, v):
        if v and not v.lower().startswith("https://"):
            raise s.ValidationError("Havola https:// bilan boşlansin")
        return v

    def validate_mode(self, v):
        if v == "onlayn":
            raise s.ValidationError("Onlayn kurs sertifikati qabul qilinmaydi. Markazda öqilgan yoki rasmiy imtihon bilan olingan sertifikat kerak.")
        return v

    def validate_issued(self, v):
        if v > timezone.localdate() or v < timezone.localdate() - timedelta(days=365 * 15):
            raise s.ValidationError("Sana notöğri")
        return v

    def validate_expires(self, v):
        if v and v < timezone.localdate():
            raise s.ValidationError("Sertifikat muddati tugagan")
        return v

    def validate(self, d):
        pick = d.pop("issuer")
        d["issuer"] = None
        if pick:
            d["issuer"] = Issuer.objects.filter(pk=int(pick), kind=d["kind"], active=True).first() if pick.isascii() and pick.isdigit() else None
            if not d["issuer"]:
                raise s.ValidationError({"issuer": ["Markazni röyxatdan tanlang"]})
            d["center"] = d["center_place"] = d["center_phone"] = ""
        elif d["kind"] == "x":
            raise s.ValidationError({"issuer": ["Xalqaro sertifikat faqat röyxatdagi taşkilotlardan qabul qilinadi"]})
        else:
            e = {k: ["Markazni tekşiriş uçun kerak"] for k in ("center", "center_place", "center_phone") if len(d[k].strip()) < 3}
            if e:
                raise s.ValidationError(e)
            d["center_phone"] = phone_of(d["center_phone"])
        if d["kind"] == "x" and not d["url"]:
            raise s.ValidationError({"url": ["Xalqaro sertifikatni tekşiriş havolasi kerak"]})
        d.pop("mode")
        return d


def pdf_page(f):
    """PDF ning özi saqlanmaydi: içida zararli kod bölişi mumkin. Birinçi 2 sahifasi rasmga aylantiriladi."""
    import pypdfium2 as pdfium
    if f.size > MAX_BYTES:
        raise ValueError("Fayl 4 MB dan oşmasin")
    try:
        doc = pdfium.PdfDocument(f.read())
        pages = []
        for i in range(min(2, len(doc))):
            w, h = doc[i].get_size()
            if not (50 <= w <= 5000 and 50 <= h <= 5000):
                raise ValueError("PDF sahifasi ölçami notöğri")
            pages.append(doc[i].render(scale=min(2.5, 1600 / max(w, h))).to_pil().convert("RGB"))
    except pdfium.PdfiumError:
        raise ValueError("PDF ni öqib bölmadi. Parol qöyilgan bölsa, uni olib taşlang")
    if not pages:
        raise ValueError("PDF böş")
    out = Image.new("RGB", (max(p.width for p in pages), sum(p.height for p in pages)), "white")
    y = 0
    for p in pages:
        out.paste(p, (0, y))
        y += p.height
    b = io.BytesIO()
    out.save(b, "JPEG", quality=85)
    return b.getvalue()


def clean_file(f):
    """Faqat rasm (JPG) yoki PDF. Turi nomidan emas, içidan aniqlanadi."""
    if not f:
        raise ValueError("Sertifikat rasmi yoki PDF faylini yuklang")
    head = f.read(5)
    f.seek(0)
    if head == b"%PDF-":
        return pdf_page(f)
    if not head.startswith(b"\xff\xd8"):
        raise ValueError("Faqat rasm yoki PDF qabul qilinadi")
    return clean_image(f, 500)


def send_paper(user, data, image):
    ser = PaperIn(data=data)
    if not ser.is_valid():
        raise Bad(**{("form" if k == "non_field_errors" else k): str(v[0]) for k, v in ser.errors.items()})
    d = ser.validated_data
    try:
        raw = clean_file(image)
    except ValueError as e:
        raise Bad(photo=str(e))
    who = f"i{d['issuer'].pk}" if d["issuer"] else "c" + " ".join(d["center"].lower().split())
    c = save(user, **d, status="pending", unique=digest("cert", f"{d['kind']}:{who}:" + re.sub(r"[^A-Z0-9]", "", d["number"].upper())))
    _write(c.path, raw)
    Researcher.objects.filter(user=user).update(no_paper=False)
    bot.notify_admins(f"{user.researcher.handle} sertifikat yubordi", f"admin-sertifikat-{c.pk}")
    return c


def image(c):
    return decrypt_bytes(c.path.read_bytes()) if c.path.exists() else None


def decide(c, status, reason=""):
    c.status, c.reason, c.decided_at = status, reason, timezone.now()
    if status == "rejected":
        c.unique = None  # haqiqiy egasi shu raqam bilan kira olsin
        c.path.unlink(missing_ok=True)
    elif c.kind == "c":  # ismi farq qilgani uçun admin körgan sertifikat: endi egasiga biriktiriladi
        if CyberLink.objects.filter(uid=c.cyber_uid).exclude(user=c.user).exists():
            raise Bad(form="Bu SHATS CYBER hisobi boşqa tadqiqotçiga ulangan")
        c.unique = digest("cert", f"n:{c.number.upper()}")
    c.save()
    if c.kind == "c":
        if status == "approved":
            attach(c.user, c.cyber_uid, c.level, (cyber(action="check", uid=c.cyber_uid, timeout=4) or {}).get("profile"))
        else:
            relevel(c.user)
    text = "Sertifikatingiz tasdiqlandi. Endi hisobot yuborişingiz mumkin." if status == "approved" else f"Sertifikatingiz qabul qilinmadi. Sabab: {reason}"
    bot.notify(c.user, text, "sertifikat")
    transaction.on_commit(lambda: mail.send(c.user.email, "sertifikat tekşirildi", text))


def recheck():
    """Har kuni: CYBER da bekor qilingan sertifikat bu yerda ham bekor böladi, natijalari yangilanadi."""
    n = 0
    for c in Credential.objects.filter(status="approved", expires__lt=timezone.localdate()).exclude(kind="c").select_related("user"):
        with transaction.atomic():
            decide(c, "rejected", "Sertifikat muddati tugadi. Yangisini yuboring")
        n += 1
    people = {}
    for c in Credential.objects.filter(kind="c", status="approved").select_related("user"):
        people.setdefault(c.cyber_uid, []).append(c)
    for uid, certs in people.items():
        r = cyber(action="check", uid=uid)
        if not r or "ok" not in r:
            continue  # aloqa yo'q: hech kim bekorga huquqidan mahrum bo'lmaydi
        live = {x["code"]: x for x in r.get("certs", [])} if r["ok"] else {}
        user = certs[0].user
        with transaction.atomic():
            for c in certs:
                x = live.get(c.number)
                if not x:
                    decide(c, "rejected", "SHATS CYBER sertifikati bekor qilingan, uzilgan yoki muddati tugagan")
                    n += 1
                elif until(x) != c.expires:
                    c.expires = until(x)
                    c.save(update_fields=["expires"])
            if live:
                CyberLink.objects.update_or_create(user=user, defaults={"uid": uid, "level": max(c.level for c in certs if c.number in live) if any(c.number in live for c in certs) else 0,
                                                                         "profile": r.get("profile") or {}, "at": timezone.now()})
            relevel(user)
    return n


@receiver(post_delete, sender=Credential)
def _gone(sender, instance, **kw):
    instance.path.unlink(missing_ok=True)
