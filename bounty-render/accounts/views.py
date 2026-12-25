import base64, io, secrets, time
from datetime import timedelta
import pyotp, segno
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoError
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from django.conf import settings
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from . import mail, rules, throttles as th
from . import credential, identity
from .crypto import decrypt, digest, encrypt, new_code, same, seal, unseal
from .models import Company, Identity, Issuer, Pending, Researcher, ResetCode, Telegram, TelegramToken, User
from .serializers import PII, SKILLS, age, CompanyIn, EmailIn, ResearcherIn, me, phone_of, work_mail

TTL = timedelta(minutes=15)
MAX_TRIES = 5


def qr(data):
    buf = io.BytesIO()
    segno.make(data).save(buf, kind="svg", scale=5, border=3, light="#fff")
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


def bad(status=400, **errors):
    return Response({"errors": errors}, status=status)


def text(request, key, limit=300):
    v = request.data.get(key) if isinstance(request.data, dict) else None
    return v[:limit] if isinstance(v, str) else ""


class Public(APIView):
    permission_classes = [AllowAny]


class Me(Public):
    def get(self, request):
        return Response({"user": me(request.user) if request.user.is_authenticated else None})

    def patch(self, request):
        if not request.user.is_authenticated:
            return bad(403, form="Avval kiring")
        skills = request.data.get("skills") if isinstance(request.data, dict) else None
        if request.user.role != User.Role.RESEARCHER or not isinstance(skills, list) or any(x not in SKILLS for x in skills):
            return bad(form="Yönalişlar notöğri")
        Researcher.objects.filter(user=request.user).update(skills=sorted(set(skills)))
        return Response({"user": me(User.objects.get(pk=request.user.pk))})


class Register(Public):
    throttle_classes = [th.Register, th.Mail]

    def post(self, request):
        kind = request.data.get("kind") if isinstance(request.data, dict) else None
        ser = (CompanyIn if kind == "kompaniya" else ResearcherIn)(data=request.data)
        if not ser.is_valid():
            return Response({"errors": {k: str(v[0]) for k, v in ser.errors.items()}}, status=400)
        d = dict(ser.validated_data)
        email, pw = d.pop("email"), make_password(d.pop("password"))
        minor = age(d["dob"]) < 18
        d["pii"] = seal({k: str(d.pop(k)) for k in PII})
        d["minor"] = minor
        Pending.objects.filter(expires__lt=timezone.now()).delete()
        code = new_code()
        p = Pending(email=email, password=pw, data=d, expires=timezone.now() + TTL)
        p.code = digest(p.id, code)
        p.save()
        request.session["pending"] = str(p.id)
        self.notify(email, code)
        return Response({"next": "verify"}, status=201)

    @staticmethod
    def notify(email, code):
        # Javob har doim bir xil: email ro'yxatda borligi faqat uning egasiga aytiladi
        if User.objects.filter(email=email).exists():
            mail.send(email, "bu email röyxatda bor", "Kimdir şu email bilan röyxatdan ötmoqçi böldi. Bu siz bölsangiz, "
                      "kiriş sahifasidan foydalaning yoki parolni tiklang. Siz bölmasangiz, xatga e'tibor bermang.")
        else:
            mail.send(email, "tasdiqlaş kodi", f"Kodingiz: {code}\nU 15 daqiqa amal qiladi. Kodni heç kimga aytmang.")


def pending_of(request):
    pid = request.session.get("pending")
    return Pending.objects.select_for_update().filter(pk=pid, expires__gt=timezone.now()).first() if pid else None


class Resend(Public):
    throttle_classes = [th.Code]

    @transaction.atomic
    def post(self, request):
        p = pending_of(request)
        if not p or p.sent >= 3:
            return bad(form="Kodni qayta yuborib bölmaydi. Röyxatdan ötişni boşidan boşlang.")
        code = new_code()
        p.code, p.tries, p.sent, p.expires = digest(p.id, code), 0, p.sent + 1, timezone.now() + TTL
        p.save()
        Register.notify(p.email, code)
        return Response({"ok": True})


class PendingEmail(Public):
    """Tasdiqlaş sahifasi: kod qaysi emailga ketganini körsatadi va xato yozilgan emailni tuzatadi."""
    def get_throttles(self):
        return [t() for t in (th.Register, th.Mail)] if self.request.method == "POST" else []

    @transaction.atomic
    def get(self, request):
        p = pending_of(request)
        return Response({"email": p.email if p else ""})

    @transaction.atomic
    def post(self, request):
        p = pending_of(request)
        if not p:
            return bad(form="Vaqt tugadi. Röyxatdan ötişni boşidan boşlang.")
        ser = EmailIn(data=request.data)
        ser.is_valid(raise_exception=False)
        if ser.errors:
            return bad(email="Email notöğri")
        email = ser.validated_data["email"]
        if p.data["kind"] == "kompaniya":
            try:
                p.data["email_matches"] = work_mail(email, p.data["domain"])
            except ValidationError as e:
                return bad(email=str(e.detail["email"][0]))
        # Yangi kod: eski emailga ketgan kod endi o'tmaydi
        code = new_code()
        p.email, p.code, p.tries, p.sent, p.expires = email, digest(p.id, code), 0, 1, timezone.now() + TTL
        p.save()
        Register.notify(email, code)
        return Response({"email": email})


class Verify(Public):
    throttle_classes = [th.Code]

    @transaction.atomic
    def post(self, request):
        p = pending_of(request)
        if not p or p.tries >= MAX_TRIES:
            return bad(code="Kod eskirgan. Yangi kod sörang.")
        exists = User.objects.filter(email=p.email).exists()
        if exists or not same(digest(p.id, text(request, "code", 6)), p.code):
            Pending.objects.filter(pk=p.pk).update(tries=F("tries") + 1)
            return bad(code="Kod notöğri")
        d = p.data
        company = d["kind"] == "kompaniya"
        try:
            with transaction.atomic():
                user = User(email=p.email, password=p.password, role=User.Role.COMPANY if company else User.Role.RESEARCHER)
                user.save()
                Identity.objects.create(user=user, data=d["pii"], minor=d["minor"])
                if company:
                    Company.objects.create(owner=user, **{k: d[k] for k in ("name", "domain", "tin", "position", "goal", "email_matches")})
                else:
                    Researcher.objects.create(user=user, handle=d["handle"], skills=d["skills"], background=d["background"],
                                              level="new" if d["kind"] == "boshlovchi" else "pro")
        except IntegrityError:
            return bad(code="Taxallus yoki email şu orada band böldi. Boşidan boşlang.")
        Pending.objects.filter(email=p.email).delete()
        request.session.pop("pending", None)
        login(request, user)
        return Response({"user": me(user)})


def check_totp(user, code):
    """Kod bir marta işlaydi: işlatilgan vaqt oynasi qayta qabul qilinmaydi."""
    code = code.replace(" ", "").strip()
    totp, now = pyotp.TOTP(decrypt(user.totp_secret)), int(time.time()) // 30
    for step in (now - 1, now, now + 1):
        if same(totp.generate_otp(step), code):
            return bool(User.objects.filter(pk=user.pk, totp_last_step__lt=step).update(totp_last_step=step))
    return False


def use_recovery(user, code):
    h = digest(f"rec{user.pk}", code.strip().lower())
    with transaction.atomic():
        u = User.objects.select_for_update().get(pk=user.pk)
        if h not in u.recovery:
            return False
        u.recovery = [x for x in u.recovery if x != h]
        u.save(update_fields=["recovery"])
    return True


class Login(Public):
    throttle_classes = [th.LoginIP, th.LoginEmail]

    def post(self, request):
        user = authenticate(request, username=text(request, "email", 254).strip().lower(), password=text(request, "password", 128))
        if not user:
            return bad(form="Email yoki parol notöğri")
        if user.totp_enabled:
            request.session.cycle_key()
            request.session["pre2fa"] = {"id": user.pk, "t": time.time(), "n": 0, "h": user.get_session_auth_hash()}
            return Response({"next": "2fa"})
        login(request, user)
        return Response({"user": me(user)})


class LoginCode(Public):
    throttle_classes = [th.Code]

    def post(self, request):
        pre = request.session.get("pre2fa")
        if not pre or time.time() - pre["t"] > 300 or pre["n"] >= MAX_TRIES:
            request.session.pop("pre2fa", None)
            return bad(form="Vaqt tugadi. Qaytadan kiring.")
        user = User.objects.filter(pk=pre["id"], is_active=True, totp_enabled=True).first()
        code = text(request, "code", 20)
        if not user or not same(user.get_session_auth_hash(), pre["h"]) or not (check_totp(user, code) or use_recovery(user, code)):
            request.session["pre2fa"] = {**pre, "n": pre["n"] + 1}
            return bad(code="Kod notöğri")
        request.session.pop("pre2fa", None)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response({"user": me(user)})


class Logout(APIView):
    def post(self, request):
        logout(request)
        return Response({"ok": True})


class ResetAsk(Public):
    throttle_classes = [th.Register, th.Mail]

    def post(self, request):
        user = User.objects.filter(email=text(request, "email", 254).strip().lower(), is_active=True).first()
        if user:
            code = new_code()
            ResetCode.objects.update_or_create(user=user, defaults={"code": digest(f"reset{user.pk}", code), "tries": 0, "expires": timezone.now() + TTL})
            mail.send(user.email, "parolni tiklaş", f"Kodingiz: {code}\nU 15 daqiqa amal qiladi. Söramagan bölsangiz, e'tibor bermang.")
        return Response({"next": "reset"})


class ResetDo(Public):
    throttle_classes = [th.Code, th.LoginEmail]

    @transaction.atomic
    def post(self, request):
        fail = bad(code="Kod notöğri yoki eskirgan")
        r = ResetCode.objects.select_for_update().select_related("user").filter(
            user__email=text(request, "email", 254).strip().lower(), expires__gt=timezone.now(), tries__lt=MAX_TRIES).first()
        if not r:
            return fail
        if not same(digest(f"reset{r.user_id}", text(request, "code", 6)), r.code):
            r.tries += 1
            r.save(update_fields=["tries"])
            return fail
        pw = text(request, "password", 128)
        try:
            validate_password(pw, r.user)
        except DjangoError as e:
            return bad(password=e.messages[0])
        r.user.set_password(pw)  # boshqa barcha sessiyalar ham bekor bo'ladi, 2FA saqlanadi
        r.user.save(update_fields=["password"])
        r.delete()
        return Response({"next": "login"})


class TwoFA(APIView):
    throttle_classes = [th.Code]

    def post(self, request, step):
        u = request.user
        if step == "setup" and not u.totp_enabled:
            secret = pyotp.random_base32()
            u.totp_secret = encrypt(secret)
            u.save(update_fields=["totp_secret"])
            return Response({"secret": secret, "qr": qr(pyotp.TOTP(secret).provisioning_uri(name=u.email, issuer_name="SHATS Bug Bounty"))})
        if step == "enable" and u.totp_secret and not u.totp_enabled:
            if not check_totp(u, text(request, "code", 10)):
                return bad(code="Kod notöğri")
            codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(8)]
            User.objects.filter(pk=u.pk).update(totp_enabled=True, recovery=[digest(f"rec{u.pk}", c) for c in codes])
            return Response({"recovery": codes})
        if step == "disable" and u.totp_enabled:
            if not u.check_password(text(request, "password", 128)):
                return bad(password="Parol notöğri")
            if not check_totp(u, text(request, "code", 10)):
                return bad(code="Kod notöğri yoki işlatilgan")
            User.objects.filter(pk=u.pk).update(totp_enabled=False, totp_secret="", recovery=[])
            return Response({"ok": True})
        return bad(form="Bu amal hozir mumkin emas")


class Rules(APIView):
    throttle_classes = [th.Code]

    def get(self, request):
        return Response({"questions": rules.public()})

    def post(self, request):
        a = request.data.get("answers") if isinstance(request.data, dict) else None
        if request.user.role != User.Role.RESEARCHER or not isinstance(a, list):
            return bad(form="Javoblar notöğri")
        w = rules.wrong(a)
        if not w:
            Researcher.objects.filter(user=request.user, rules_passed_at=None).update(rules_passed_at=timezone.now())
        return Response({"wrong": w})


class IdentityStep(APIView):
    """GET: söralgan harakat. POST: pasport raqami, yuz va pasport rasmi (multipart)."""
    throttle_classes = [th.Ident]
    parser_classes = [MultiPartParser]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        i = getattr(request.user, "identity", None)
        if not i or i.status not in ("new", "rejected"):
            return bad(form="Hujjat qabul qilingan")
        request.session["gesture"] = {"g": secrets.choice(identity.GESTURES), "t": time.time()}
        return Response({"gesture": request.session["gesture"]["g"]})

    def post(self, request):
        if settings.BOT_TOKEN and not Telegram.objects.filter(user=request.user).exists():
            return bad(form="Avval Telegramni tasdiqlang")
        g = request.session.get("gesture")
        if not g or time.time() - g["t"] > 900:
            return bad(form="Vaqt tugadi. Rasmlarni qaytadan oling.")
        if request.data.get("consent") != "1":
            return bad(consent="Rozilik kerak")
        number = identity.passport_number(request.data.get("passport"))
        if not number:
            return bad(passport="Format: AA1234567")
        images, errors = {}, {}
        for kind in ("face", "passport_photo"):
            try:
                images[kind] = identity.clean_image(request.FILES.get(kind))
            except ValueError as e:
                errors[kind] = str(e)
        if errors:
            return bad(**errors)
        try:
            ok = identity.submit(request.user, number, images["face"], images["passport_photo"], g["g"])
        except IntegrityError:
            return bad(passport="Bu hujjat bilan hisob oçilgan. Yordam xizmatiga yozing.")
        if not ok:
            return bad(form="Hujjat allaqaçon yuborilgan")
        request.session.pop("gesture", None)
        return Response({"user": me(User.objects.get(pk=request.user.pk))})


class CertificateStep(APIView):
    """GET: qabul qilinadigan markazlar. POST: CYBER sertifikati raqami, «yöq» belgisi (JSON) yoki rasm/PDF bilan forma (multipart)."""
    parser_classes = [JSONParser, MultiPartParser]

    def get_throttles(self):
        return [th.Cert()] if self.request.method == "POST" else []

    def get(self, request):
        return Response({"issuers": [{"id": i.pk, "name": i.name, "kind": i.kind} for i in Issuer.objects.filter(active=True).order_by("name")]})

    def post(self, request):
        if request.user.role != User.Role.RESEARCHER:
            return bad(form="Sertifikat faqat tadqiqotçilar uçun")
        try:
            if "none" in request.data:
                credential.say_none(request.user, text(request, "none", 10))
            elif "remove" in request.data:
                pk = text(request, "remove", 12)
                credential.remove(request.user, int(pk) if pk.isascii() and pk.isdigit() else 0)
            elif "cyber" in request.data:
                credential.link_number(request.user, text(request, "cyber", 60))
            else:
                credential.send_paper(request.user, request.data, request.FILES.get("photo"))
        except credential.Bad as e:
            return bad(**e.errors)
        return Response({"user": me(User.objects.get(pk=request.user.pk))})


class TelegramStep(APIView):
    """GET: holat (sayt har 3 soniyada söraydi). POST: yangi havola, xohlasa töğrilangan telefon bilan."""

    def get_throttles(self):
        return [th.Code()] if self.request.method == "POST" else []

    def get(self, request):
        t = TelegramToken.objects.filter(user=request.user).first()
        return Response({"linked": Telegram.objects.filter(user=request.user).exists(), "note": t.note if t else ""})

    @transaction.atomic
    def post(self, request):
        i = Identity.objects.select_for_update().filter(user=request.user).first()
        if not settings.BOT_TOKEN or not (i or request.user.is_superuser) or Telegram.objects.filter(user=request.user).exists():
            return bad(form="Bu amal hozir mumkin emas")
        phone = text(request, "phone", 20)
        if phone and i:
            try:
                i.data = seal({**unseal(i.data), "phone": phone_of(phone)})
            except ValidationError as e:
                return bad(phone=str(e.detail[0]))
            i.save(update_fields=["data"])
        raw = secrets.token_urlsafe(24)
        TelegramToken.objects.update_or_create(user=request.user, defaults={
            "token": digest("tg", raw), "tg_id": None, "note": "", "expires": timezone.now() + timedelta(minutes=10)})
        url = f"https://t.me/{settings.BOT_USERNAME}?start={raw}"
        return Response({"url": url, "qr": qr(url)})

    def delete(self, request):
        if not request.user.is_superuser:  # boshqalarda Telegram shaxs tekshiruvining bir qismi
            return bad(form="Bu amal hozir mumkin emas")
        Telegram.objects.filter(user=request.user).delete()
        return Response({"linked": False})
