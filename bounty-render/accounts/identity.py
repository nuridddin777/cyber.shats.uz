import io, os, re
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError
from . import bot, mail
from .crypto import decrypt_bytes, digest, encrypt_bytes, seal, unseal
from .models import Identity, User

GESTURES = ["Öng qölingizni yelkangizga qöying", "Çap qölingiz bilan ikki barmoq körsating",
            "Öng qölingiz bilan uç barmoq körsating", "Kaftingizni yuzingiz yoniga tuting",
            "Çap qölingiz bilan quloğingizni uşlang", "Boş barmoğingizni yuqoriga kötaring"]
MAX_BYTES = 4 * 1024 * 1024


def passport_number(v):
    v = re.sub(r"\s", "", v).upper() if isinstance(v, str) else ""
    return v if re.fullmatch(r"[A-Z]{2}[0-9]{7}", v) else None


def clean_image(f, smallest=360):
    """Haqiqiy rasm ekanini tekşiradi va qayta kodlaydi: metama'lumot (joylaşuv va h.k.) öçadi."""
    if not f:
        raise ValueError("Rasm olinmagan")
    if f.size > MAX_BYTES:
        raise ValueError("Rasm 4 MB dan oşmasin")
    try:
        img = Image.open(f, formats=["JPEG"])
        if img.width * img.height > 25_000_000:
            raise ValueError("Rasm juda katta")
        if min(img.size) < smallest:
            raise ValueError("Rasm sifati past, kamerani yaqinroq tuting")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("Rasmni öqib bölmadi")
    img.thumbnail((1600, 1600))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


def _write(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(encrypt_bytes(content))


@transaction.atomic
def submit(user, number, face, passport, gesture):
    i = Identity.objects.select_for_update().filter(user=user, status__in=["new", "rejected"]).first()
    if not i:
        return False
    i.data = seal({**unseal(i.data), "passport": number})
    i.passport_hash = digest("passport", number)
    i.gesture, i.status, i.reason = gesture, Identity.Status.PENDING, ""
    i.consent_at = i.submitted_at = timezone.now()
    i.save()
    _write(i.path("face"), face)
    _write(i.path("passport"), passport)
    name = user.researcher.handle if hasattr(user, "researcher") else user.company.name if hasattr(user, "company") else "Foydalanuvçi"
    bot.notify_admins(f"{name} şaxs hujjatini yubordi", f"admin-shaxs-{i.pk}")
    for email in User.objects.filter(is_superuser=True, is_active=True).values_list("email", flat=True):
        mail.send(email, "yangi hujjat", "Yangi foydalanuvçi hujjat yubordi. Uni admin panelning \"Şaxslar\" bölimida köring.")
    return True


def read(i, kind):
    p = i.path(kind)
    return decrypt_bytes(p.read_bytes()) if p.exists() else None


def decided(i):
    """Admin qaroridan keyin: xabar yuboradi, rad etilsa rasmlarni darhol öçiradi."""
    if i.status == Identity.Status.APPROVED:
        mail.send(i.user.email, "şaxsingiz tasdiqlandi", "Hisobingiz töliq oçildi. Saytga kirib davom eting.")
        bot.notify(i.user, "Şaxsingiz tasdiqlandi. Hisobingiz töliq oçildi.", "panel")
        c = getattr(i.user, "company", None)
        if c and c.status == "pending":
            bot.notify_admins(f"{c.name}: kompaniya tasdiq kutmoqda", "admin-kompaniya")
    elif i.status == Identity.Status.REJECTED:
        i.drop_images()
        mail.send(i.user.email, "hujjat qabul qilinmadi", f"Sabab: {i.reason}\nSaytga kirib, rasmlarni qaytadan oling.")
        bot.notify(i.user, "Hujjatingiz qabul qilinmadi. Sababi saytda va emailingizda.", "shaxs")


def purge():
    limit = timezone.now() - timedelta(days=settings.IDENTITY_KEEP_DAYS)
    n = 0
    for i in Identity.objects.filter(status=Identity.Status.APPROVED, decided_at__lt=limit):
        n += any(i.path(k).exists() for k in ("face", "passport"))
        i.drop_images()
    return n


@receiver(post_delete, sender=Identity)
def _gone(sender, instance, **kw):
    instance.drop_images()
