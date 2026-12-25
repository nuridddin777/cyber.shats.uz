import re
from django.utils import timezone
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoError
from rest_framework import serializers as s
from .models import Researcher, User

SKILLS = ["Veb", "API", "Mobil", "Tarmoq", "Bulut", "Kod tahlili"]
RESERVED = {"admin", "administrator", "shats", "triager", "support", "root", "siz", "moderator", "system"}
FREE_MAIL = {"gmail.com", "mail.ru", "yandex.ru", "yandex.com", "outlook.com", "hotmail.com", "icloud.com", "inbox.ru",
             "bk.ru", "list.ru", "yahoo.com", "proton.me", "protonmail.com", "umail.uz"}


def domain_of(value):
    d = re.sub(r"^https?://", "", value.strip().lower()).split("/")[0].split(":")[0]
    d = d.removeprefix("www.")
    if len(d) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]", d):
        raise s.ValidationError("Domen notöğri, masalan kompaniya.uz")
    return d


MIN_AGE = 16
NAME = r"\A[A-Za-zÖöĞğŞşÇç\u0400-\u04FF][A-Za-zÖöĞğŞşÇç\u0400-\u04FF'\u2018\u2019\u02BB\u02BC -]{1,39}\Z"
PII = ("surname", "first_name", "dob", "phone", "telegram")


def age(dob, today=None):
    t = today or timezone.localdate()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))


def phone_of(v):
    d = re.sub(r"[\s()-]", "", v)
    if not re.fullmatch(r"\+998[0-9]{9}", d):
        raise s.ValidationError("Format: +998 90 123 45 67")
    return d


class Base(s.Serializer):
    kind = s.ChoiceField(choices=["kompaniya", "tadqiqotchi", "boshlovchi"])
    email = s.EmailField(max_length=254)
    password = s.CharField(max_length=128, trim_whitespace=False, write_only=True)
    terms = s.BooleanField()
    surname = s.RegexField(NAME, error_messages={"invalid": "Familiyani pasportdagidek yozing"})
    first_name = s.RegexField(NAME, error_messages={"invalid": "Ismni pasportdagidek yozing"})
    dob = s.DateField(error_messages={"invalid": "Sana notöğri"})
    phone = s.CharField(max_length=20)
    telegram = s.RegexField(r"\A@?[A-Za-z][A-Za-z0-9_]{4,31}\Z", error_messages={"invalid": "Masalan: @ali_sec"})
    guardian = s.BooleanField(default=False)

    def validate_dob(self, v):
        if age(v) < MIN_AGE:
            raise s.ValidationError(f"Röyxatdan ötiş {MIN_AGE} yoşdan")
        if age(v) > 100:
            raise s.ValidationError("Sana notöğri")
        return v

    def validate_phone(self, v):
        return phone_of(v)

    def validate_telegram(self, v):
        return "@" + v.lstrip("@")

    def validate_email(self, v):
        return v.strip().lower()

    def validate_terms(self, v):
        if not v:
            raise s.ValidationError("Qoidalarga rozilik kerak")
        return v

    def validate(self, d):
        try:
            validate_password(d["password"], User(email=d["email"]))
        except DjangoError as e:
            raise s.ValidationError({"password": e.messages})
        if age(d["dob"]) < 18 and not d["guardian"]:
            raise s.ValidationError({"guardian": ["16-17 yoş uçun ota-ona yoki vasiy roziligi şart"]})
        return d


class ResearcherIn(Base):
    handle = s.RegexField(r"\A[A-Za-z0-9][A-Za-z0-9_.-]{2,19}\Z", error_messages={"invalid": "3-20 belgi: lotin harflari, raqam, nuqta, _ yoki -"})
    skills = s.ListField(child=s.ChoiceField(choices=SKILLS), max_length=6, default=list)
    background = s.CharField(max_length=40, allow_blank=True, default="")

    def validate_handle(self, v):
        if v.lower() in RESERVED or Researcher.objects.filter(handle__iexact=v).exists():
            raise s.ValidationError("Bu taxallus band")
        return v


def work_mail(email, domain):
    mail = email.rsplit("@", 1)[1]
    if mail in FREE_MAIL:
        raise s.ValidationError({"email": ["Iş emailini kiriting, masalan ism@kompaniya.uz"]})
    return mail == domain or mail.endswith("." + domain)


class EmailIn(s.Serializer):
    email = s.EmailField(max_length=254)

    def validate_email(self, v):
        return v.strip().lower()


class CompanyIn(Base):
    name = s.CharField(max_length=80)
    domain = s.CharField(max_length=300)
    tin = s.RegexField(r"\A\d{9}\Z", error_messages={"invalid": "STIR 9 ta raqamdan iborat"})
    position = s.CharField(max_length=60)
    goal = s.ChoiceField(choices=["bb", "vdp", "pt", "sp"], default="bb")

    def validate_domain(self, v):
        return domain_of(v)

    def validate(self, d):
        d = super().validate(d)
        d["email_matches"] = work_mail(d["email"], d["domain"])
        return d


def me(user):
    out = {"id": user.pk, "email": user.email, "role": user.role, "twofa": user.totp_enabled}
    if user.role == User.Role.RESEARCHER and hasattr(user, "researcher"):
        r = user.researcher
        out |= {"handle": r.handle, "level": r.level, "skills": r.skills, "rules": bool(r.rules_passed_at)}
        certs = sorted(user.credentials.all(), key=lambda c: (c.kind != "c", -c.level, -c.pk))
        out["certs"] = [{"id": c.pk, "status": c.status, "kind": c.kind, "level": c.level, "title": c.title, "number": c.number, "expires": c.expires.isoformat() if c.expires else "", "reason": c.reason, "name_ok": c.name_ok} for c in certs]
        live = [c for c in certs if c.status != "rejected"]
        paper, cyber = any(c.kind != "c" for c in live), any(c.kind == "c" for c in live)
        out |= {"cert_ok": any(c.status == "approved" for c in certs), "cy": user.cyber.level if hasattr(user, "cyber") else 0,
                "no_paper": r.no_paper and not paper, "no_cyber": r.no_cyber and not cyber, "cert_done": (paper or r.no_paper) and (cyber or r.no_cyber)}
    elif user.role == User.Role.COMPANY and hasattr(user, "company"):
        c = user.company
        out |= {"handle": c.name, "domain": c.domain, "goal": c.goal, "status": c.status, "creason": c.reason}
    else:
        out["handle"] = "Triager"
    if user.is_superuser:
        out |= {"handle": "Admin", "admin": True, "tgl": hasattr(user, "telegram"), "bot": bool(settings.BOT_TOKEN)}
    i = getattr(user, "identity", None)
    out["tg"] = hasattr(user, "telegram") or not settings.BOT_TOKEN
    out |= {"identity": i.status if i else "approved" if user.is_staff else "new", "reason": i.reason if i else ""}
    return out
