"""Saytdagi admin panel. Faqat 2FA yoqilgan superuser uçun; har bir qaror jurnalga yoziladi."""
import base64
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from accounts import bot, credential, identity, mail
from accounts.crypto import unseal
from accounts.models import Company, Credential, Identity, IdentityView, Issuer, StaffLog, Telegram, User
from .logic import ms
from .models import Program, Report
from .views import Fail

PAGE = 30


class IsAdmin(BasePermission):
    message = "Admin panel uçun ikki bosqiçli himoya yoqilgan administrator hisobi kerak"

    def has_permission(self, request, view):
        u = request.user
        return bool(u.is_authenticated and u.is_active and u.is_superuser and (u.totp_enabled or settings.DEBUG))


class Throttle(UserRateThrottle):
    scope = "staff"


class Staff(APIView):
    permission_classes = [IsAdmin]
    throttle_classes = [Throttle]

    def handle_exception(self, exc):
        if isinstance(exc, Fail):
            return Response({"errors": {"form": str(exc)}}, status=400)
        return super().handle_exception(exc)

    def finalize_response(self, request, response, *a, **kw):
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response

    def reason(self, need=True):
        v = self.request.data.get("reason") if isinstance(self.request.data, dict) else None
        v = " ".join(v.replace("\x00", "").split()) if isinstance(v, str) else ""
        if len(v) > 200 or need and len(v) < 5:
            raise Fail("Sababni yozing, 5-200 belgi: foydalanuvçi şuni köradi")
        return v

    def log(self, target, action, note=""):
        StaffLog.objects.create(staff_email=self.request.user.email, target=str(target)[:254], action=action, note=note)


class Act(Staff):
    """POST /<pk>/<act>/ -> `do_<act>` röyxatdagi metod."""
    acts, model = (), None

    def post(self, request, pk, act):
        if act not in self.acts:
            raise Fail("Noma'lum amal")
        with transaction.atomic():
            obj = get_object_or_404(self.model.objects.select_for_update(of=("self",)), pk=pk)
            return Response(getattr(self, "do_" + act)(obj) or {"ok": True})


def page_of(request):
    p = request.GET.get("page", "1")
    return min(int(p), 10000) if p.isascii() and p.isdigit() and len(p) < 6 and int(p) else 1


def paged(request, qs, row):
    n = page_of(request)
    rows = list(qs[(n - 1) * PAGE:n * PAGE + 1])
    return Response({"rows": [row(x) for x in rows[:PAGE]], "page": n, "more": len(rows) > PAGE})


def label(u):
    """Röyxatlar uçun nom. Pasportdagi ism bu yerda çiqmaydi: u faqat hujjat oçilganda körinadi."""
    if u.is_superuser:
        return "Admin"
    if hasattr(u, "researcher"):
        return u.researcher.handle
    return u.company.name if hasattr(u, "company") else "Triager"


REL = ("researcher", "company", "identity")


class Overview(Staff):
    def get(self, request):
        week = timezone.now() - timedelta(days=7)
        return Response({
            "identities": Identity.objects.filter(status="pending").count(),
            "companies": Company.objects.filter(status="pending", owner__identity__status="approved").count(),
            "certs": Credential.objects.filter(status="pending").count(),
            "waiting": Identity.objects.filter(status__in=["new", "rejected"]).count(),
            "users": User.objects.count(), "week": User.objects.filter(date_joined__gte=week).count(),
            "blocked": User.objects.filter(is_active=False).count(),
            "triagers": User.objects.filter(role="g", is_active=True, is_superuser=False).count(),
            "programs": sum(p.live for p in Program.objects.all()), "unverified": Program.objects.filter(verified_at=None).count(),
            "mail": bool(settings.EMAIL_HOST_USER), "bot": bool(settings.BOT_TOKEN),
        })


class Identities(Staff):
    def get(self, request):
        st = request.GET.get("status", "pending")
        qs = Identity.objects.filter(status=st if st in Identity.Status.values else "pending").select_related(*("user__" + x for x in REL))
        qs = qs.order_by("submitted_at" if st == "pending" else "-decided_at", "pk")
        return paged(request, qs, lambda i: {"id": i.pk, "email": i.user.email, "name": label(i.user), "role": i.user.role, "minor": i.minor,
                                             "at": ms(i.submitted_at) if i.submitted_at else 0, "reason": i.reason, "status": i.status})


class IdentityAct(Act):
    acts, model = ("open", "approve", "reject"), Identity

    def do_open(self, i):
        IdentityView.objects.create(identity_email=i.user.email, staff_email=self.request.user.email, action="ochdi")
        d = unseal(i.data) if i.data else {}
        img = {}
        for k in ("face", "passport"):
            raw = identity.read(i, k)
            img[k] = "data:image/jpeg;base64," + base64.b64encode(raw).decode() if raw else ""
        c = getattr(i.user, "company", None)
        return {"id": i.pk, "email": i.user.email, "name": label(i.user), "role": i.user.role, "status": i.status, "reason": i.reason, "minor": i.minor,
                "gesture": i.gesture, "at": ms(i.submitted_at) if i.submitted_at else 0, "tg": Telegram.objects.filter(user=i.user).exists(),
                "data": {k: d.get(k, "") for k in ("surname", "first_name", "dob", "passport", "phone", "telegram")}, "img": img,
                "company": {"name": c.name, "position": c.position} if c else None}

    def seen(self, i):
        # Hujjatni ochmasdan qaror qilib bo'lmaydi
        if not IdentityView.objects.filter(identity_email=i.user.email, staff_email=self.request.user.email, action="ochdi",
                                           at__gte=i.submitted_at or timezone.now()).exists():
            raise Fail("Avval hujjatni oçib köring")

    def decide(self, i, status, reason=""):
        if i.user_id == self.request.user.pk:
            raise Fail("Öz hujjatingiz böyiça qaror çiqara olmaysiz")
        self.seen(i)
        i.status, i.reason, i.decided_at = status, reason, timezone.now()
        i.save()
        IdentityView.objects.create(identity_email=i.user.email, staff_email=self.request.user.email, action=status)
        self.log(i.user.email, "Şaxs tasdiqlandi" if status == "approved" else "Şaxs rad etildi", reason)
        transaction.on_commit(lambda: identity.decided(i))
        return {"next": Identity.objects.filter(status="pending").order_by("submitted_at", "pk").values_list("pk", flat=True).first()}

    def do_approve(self, i):
        if i.status != "pending" or not all(i.path(k).exists() for k in ("face", "passport")):
            raise Fail("Hujjat tekşiruvda emas yoki rasmlari yöq")
        return self.decide(i, "approved")

    def do_reject(self, i):
        if i.status not in ("pending", "approved"):
            raise Fail("Hujjat tekşiruvda emas")
        return self.decide(i, "rejected", self.reason())


def cert_dict(c):
    return {"id": c.pk, "name": label(c.user), "email": c.user.email, "kind": c.kind, "title": c.title, "number": c.number, "issued": c.issued.isoformat(), "expires": c.expires.isoformat() if c.expires else "",
            "issuer": c.issuer.name if c.issuer_id else c.center, "place": c.issuer.place if c.issuer_id else c.center_place, "phone": c.center_phone,
            "listed": bool(c.issuer_id) or c.kind == "c", "url": c.url, "level": c.level, "name_ok": c.name_ok, "status": c.status, "reason": c.reason, "at": ms(c.submitted_at)}


class Certs(Staff):
    def get(self, request):
        st = request.GET.get("status", "pending")
        qs = Credential.objects.filter(status=st if st in Credential.Status.values else "pending").select_related("issuer", *("user__" + x for x in REL))
        return paged(request, qs.order_by("submitted_at" if st == "pending" else "-decided_at", "pk"), cert_dict)


class CertAct(Act):
    acts, model = ("open", "approve", "list", "reject"), Credential

    def do_open(self, c):
        """Ismni soliştiriş uçun hisobdagi familiya va ism ham körinadi, şuning uçun jurnalga yoziladi."""
        self.log(c.user.email, "Sertifikatni oçdi")
        i = getattr(c.user, "identity", None)
        d = unseal(i.data) if i and i.data else {}
        raw = credential.image(c)
        return {**cert_dict(c), "person": f"{d.get('surname', '')} {d.get('first_name', '')}".strip(), "identity": i.status if i else "new",
                "img": "data:image/jpeg;base64," + base64.b64encode(raw).decode() if raw else ""}

    def pending(self, c):
        if c.status != "pending":
            raise Fail("Bu sertifikat böyiça qaror çiqarilgan")

    def done(self, c, action, note=""):
        self.log(c.user.email, action, note)
        return {"ok": True}

    def do_approve(self, c):
        self.pending(c)
        try:
            credential.decide(c, "approved")
        except credential.Bad as e:
            raise Fail(e.errors["form"])
        return self.done(c, "Sertifikat tasdiqlandi", c.title)

    def do_list(self, c):
        """Tasdiqlaydi va markazni qabul qilinadiganlar röyxatiga qöşadi."""
        self.pending(c)
        if c.issuer_id or c.kind != "m":
            raise Fail("Markaz allaqaçon röyxatda")
        c.issuer, _ = Issuer.objects.get_or_create(name=c.center, defaults={"kind": "m", "place": c.center_place})
        credential.decide(c, "approved")
        return self.done(c, "Sertifikat tasdiqlandi, markaz röyxatga olindi", c.center)

    def do_reject(self, c):
        if c.status == "rejected":
            raise Fail("Sertifikat allaqaçon rad etilgan")
        why = self.reason()
        credential.decide(c, "rejected", why)
        return self.done(c, "Sertifikat rad etildi", why)


class Issuers(Staff):
    def get(self, request):
        return paged(request, Issuer.objects.annotate(n=Count("credential")).order_by("-active", "kind", "name"),
                     lambda i: {"id": i.pk, "name": i.name, "kind": i.kind, "place": i.place, "active": i.active, "n": i.n})

    def post(self, request):
        d = request.data if isinstance(request.data, dict) else {}
        v = {k: " ".join(d[k].split()) if isinstance(d.get(k), str) else "" for k in ("name", "kind", "place")}
        if v["kind"] not in Issuer.Kind.values or not 2 <= len(v["name"]) <= 100 or not 3 <= len(v["place"]) <= 160:
            raise Fail("Nomi, turi va manzilini töldiring")
        if Issuer.objects.filter(name__iexact=v["name"]).exists():
            raise Fail("Bu markaz röyxatda bor")
        Issuer.objects.create(**v)
        self.log(v["name"], "Markaz qöşildi")
        return Response({"ok": True})


class IssuerAct(Act):
    acts, model = ("toggle",), Issuer

    def do_toggle(self, i):
        i.active = not i.active
        i.save(update_fields=["active"])
        self.log(i.name, "Markaz yoqildi" if i.active else "Markaz öçirildi")


def pause_all(owner):
    return Program.objects.filter(owner=owner, paused=False).update(paused=True)


class Companies(Staff):
    def get(self, request):
        st = request.GET.get("status", "pending")
        qs = Company.objects.filter(status=st if st in Company.Status.values else "pending").select_related("owner__identity").order_by("pk")
        return paged(request, qs, lambda c: {
            "id": c.pk, "name": c.name, "domain": c.domain, "tin": c.tin, "position": c.position, "email": c.owner.email, "match": c.email_matches,
            "status": c.status, "reason": c.reason, "identity": c.owner.identity.status if hasattr(c.owner, "identity") else "new", "iid": getattr(getattr(c.owner, "identity", None), "pk", None)})


class CompanyAct(Act):
    acts, model = ("approve", "reject"), Company

    def tell(self, c, subject, text):
        transaction.on_commit(lambda: (mail.send(c.owner.email, subject, text), bot.notify(c.owner, text, "panel")))

    def do_approve(self, c):
        if c.status == "approved":
            raise Fail("Kompaniya allaqaçon tasdiqlangan")
        if not hasattr(c.owner, "identity") or c.owner.identity.status != "approved":
            raise Fail("Avval mas'ul şaxsning hujjatini tasdiqlang")
        c.status, c.reason = "approved", ""
        c.save()
        self.log(c.name, "Kompaniya tasdiqlandi")
        self.tell(c, "kompaniyangiz tasdiqlandi", f"{c.name} tasdiqlandi. Endi dastur oçişingiz mumkin.")

    def do_reject(self, c):
        if c.status == "rejected":
            raise Fail("Kompaniya allaqaçon rad etilgan")
        c.status, c.reason = "rejected", self.reason()
        c.save()
        n = pause_all(c.owner)
        self.log(c.name, "Kompaniya rad etildi", c.reason)
        self.tell(c, "kompaniya tasdiqlanmadi", f"{c.name} tasdiqlanmadi. Sabab: {c.reason}" + (" Dasturlaringiz töxtatildi." if n else ""))


class Users(Staff):
    def get(self, request):
        q, f = request.GET.get("q", "").strip()[:100], request.GET.get("f", "")
        qs = User.objects.select_related(*REL).order_by("-date_joined", "-pk")
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(researcher__handle__icontains=q) | Q(company__name__icontains=q) | Q(company__domain__icontains=q))
        if f in ("t", "k", "g"):
            qs = qs.filter(role=f)
        elif f == "off":
            qs = qs.filter(is_active=False)
        return paged(request, qs, lambda u: {
            "id": u.pk, "email": u.email, "name": label(u), "role": u.role, "active": u.is_active, "twofa": u.totp_enabled, "admin": u.is_superuser,
            "joined": ms(u.date_joined), "identity": u.identity.status if hasattr(u, "identity") else "", "r": hasattr(u, "researcher")})


class UserAct(Act):
    acts, model = ("block", "unblock", "triager", "untriager", "reset2fa"), User

    def post(self, request, pk, act):
        if User.objects.filter(pk=pk, is_superuser=True).exists():
            raise Fail("Administrator hisobini bu yerdan özgartirib bölmaydi")
        return super().post(request, pk, act)

    def do_block(self, u):
        if not u.is_active:
            raise Fail("Hisob allaqaçon bloklangan")
        why = self.reason()
        u.is_active = False  # ochiq sessiyalari ham shu zahoti ishlamay qoladi
        u.save(update_fields=["is_active"])
        pause_all(u)
        self.log(u.email, "Hisob bloklandi", why)
        transaction.on_commit(lambda: mail.send(u.email, "hisobingiz bloklandi", f"Sabab: {why}"))

    def do_unblock(self, u):
        if u.is_active:
            raise Fail("Hisob bloklanmagan")
        u.is_active = True
        u.save(update_fields=["is_active"])
        self.log(u.email, "Hisob blokdan çiqarildi")
        transaction.on_commit(lambda: mail.send(u.email, "hisobingiz oçildi", "Hisobingiz blokdan çiqarildi. Saytga kirişingiz mumkin."))

    def do_triager(self, u):
        if u.role != "t" or not u.is_active or not hasattr(u, "identity") or u.identity.status != "approved":
            raise Fail("Triager faqat şaxsi tasdiqlangan tadqiqotçidan tayinlanadi")
        if not u.totp_enabled:
            raise Fail("Avval u öz hisobida ikki bosqiçli himoyani yoqsin: triager barça hisobotlarni köradi")
        if Report.objects.filter(Q(author=u) | Q(co_author=u)).exclude(status__in=["yopildi", "dublikat", "rad"]).exists():
            raise Fail("Uning oçiq hisobotlari bor. Avval ular yakunlansin")
        u.role = "g"
        u.save(update_fields=["role"])
        self.log(u.email, "Triager qilib tayinlandi")
        bot.notify(u, "Sizga triager roli berildi", "panel")
        transaction.on_commit(lambda: mail.send(u.email, "siz triagersiz", "Sizga triager roli berildi. Saytga kirsangiz, triage navbati oçiladi."))

    def do_untriager(self, u):
        if u.role != "g" or not hasattr(u, "researcher"):
            raise Fail("Bu hisobni tadqiqotçiga qaytarib bölmaydi")
        u.role = "t"
        u.save(update_fields=["role"])
        self.log(u.email, "Triagerlikdan olindi")

    def do_reset2fa(self, u):
        if not u.totp_enabled:
            raise Fail("Bu hisobda ikki bosqiçli himoya yoqilmagan")
        if u.role == "g":
            raise Fail("Avval triagerlikdan oling")
        why = self.reason()
        u.totp_enabled, u.totp_secret, u.recovery = False, "", []
        u.save(update_fields=["totp_enabled", "totp_secret", "recovery"])
        self.log(u.email, "2FA öçirildi", why)
        transaction.on_commit(lambda: mail.send(u.email, "ikki bosqiçli himoya öçirildi",
                              "Administrator hisobingizdagi 2FA ni öçirdi. Buni siz söramagan bölsangiz, darhol parolingizni almaştiring va bizga yozing."))


class Programs(Staff):
    def get(self, request):
        qs = Program.objects.select_related("owner__company").annotate(n=Count("reports")).order_by("-created", "-pk")
        return paged(request, qs, lambda p: {"id": p.pk, "name": p.name, "company": label(p.owner), "email": p.owner.email, "type": p.ptype, "priv": p.private,
                                             "scope": p.scope_in, "verified": bool(p.verified_at), "paused": p.paused, "n": p.n, "at": ms(p.created)})


class ProgramAct(Act):
    acts, model = ("pause", "resume"), Program

    def do_pause(self, p):
        if p.paused:
            raise Fail("Dastur allaqaçon töxtatilgan")
        why = self.reason()
        p.paused = True
        p.save(update_fields=["paused"])
        self.log(p.name, "Dastur töxtatildi", why)
        bot.notify(p.owner, f"{p.name}: dastur töxtatildi. Sabab: {why}", f"dastur-{p.pk}")
        transaction.on_commit(lambda: mail.send(p.owner.email, "dasturingiz töxtatildi", f"{p.name}. Sabab: {why}"))

    def do_resume(self, p):
        if not p.paused:
            raise Fail("Dastur töxtatilmagan")
        if not p.owner.is_active or p.owner.company.status != "approved":
            raise Fail("Avval kompaniya tasdiqlangan va hisobi oçiq bölişi kerak")
        p.paused = False
        p.save(update_fields=["paused"])
        self.log(p.name, "Dastur davom ettirildi")
        bot.notify(p.owner, f"{p.name}: dastur yana oçiq", f"dastur-{p.pk}")
        transaction.on_commit(lambda: mail.send(p.owner.email, "dasturingiz davom ettirildi", f"{p.name} yana tadqiqotçilarga oçiq."))


class Journal(Staff):
    def get(self, request):
        a = [{"at": ms(x.at), "who": x.staff_email, "act": x.action, "to": x.target, "note": x.note} for x in StaffLog.objects.order_by("-pk")[:100]]
        b = [{"at": ms(x.at), "who": x.staff_email, "act": "Hujjatni oçdi", "to": x.identity_email, "note": ""}
             for x in IdentityView.objects.filter(action="ochdi").order_by("-pk")[:100]]
        return Response({"rows": sorted(a + b, key=lambda x: -x["at"])[:100]})
