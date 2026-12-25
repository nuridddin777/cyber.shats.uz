import base64, binascii, io, os, secrets
from datetime import date
import dns.exception, dns.resolver
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from accounts import bot
from accounts.crypto import decrypt_bytes, encrypt_bytes
from accounts.identity import clean_image
from accounts.models import Credential, Notice, Researcher, User
from . import logic
from .models import Event, Fav, Invite, Ledger, LedgerHead, Program, Report, Shot
from accounts import credential
from .state import can_open, is_triager, level_of, meets, name_of, people, state, visible_reports


class Fail(Exception):
    pass


class Write(UserRateThrottle):
    scope = "write"


class Base(APIView):
    """Har bir yoziş amali yangilangan holatni qaytaradi."""
    throttle_classes = [Write]

    def handle_exception(self, exc):
        if isinstance(exc, Fail):
            return Response({"errors": {"form": str(exc)}}, status=400)
        return super().handle_exception(exc)

    def post(self, request, **kw):
        self.d = request.data if isinstance(request.data, dict) else {}
        with transaction.atomic():
            extra = self.run(request.user, **kw) or {}
        return Response({**extra, "state": state(request.user)})

    def text(self, key, lo, hi, label):
        v = self.d.get(key)
        v = v.replace("\r", "").replace("\x00", "").strip() if isinstance(v, str) else ""
        if not lo <= len(v) <= hi:
            raise Fail(f"{label}: {lo}-{hi} belgi bölişi kerak")
        return v

    def num(self, key, hi=10**12):
        v = self.d.get(key)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= hi:
            raise Fail("Summa notöğri")
        return v


class State(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(state(request.user))


def approved(u):
    i = getattr(u, "identity", None)
    return i and i.status == "approved"


def number(code):
    if not (code.startswith("SH-") and code[3:].isascii() and code[3:].isdigit() and len(code) < 15):
        raise Fail("Hisobot topilmadi")
    return int(code[3:]) - 1040


def tell(users, text, link=""):
    link = link or ("h-" + text.split(":", 1)[0] if text.startswith("SH-") else "")
    for u in users:
        bot.notify(u, text, link)


class NewReport(Base):
    def run(self, u):
        if u.role != User.Role.RESEARCHER or not approved(u) or not u.researcher.rules_passed_at:
            raise Fail("Hisobot yuboriş uçun şaxs tasdiği va qoidalar testi kerak")
        pid = self.d.get("p")
        p = Program.objects.filter(pk=int(pid)).first() if isinstance(pid, str) and pid.isascii() and pid.isdigit() and len(pid) < 12 else None
        if p and p.live and not meets(p, u):
            raise Fail("Bu dasturga talab: " + p.get_need_display())
        if not p or not p.live or not can_open(p, u):
            raise Fail("Dastur topilmadi yoki sizga yopiq")
        r = Report(program=p, author=u, title=self.text("title", 10, 160, "Sarlavha"), asset=self.text("asset", 4, 300, "Manzil"),
                   steps=self.text("steps", 10, 20000, "Qadamlar"), impact=self.text("impact", 10, 5000, "Ta'sir"),
                   rec=self.text("rec", 5, 3000, "Tavsiya"), vtype=self.d.get("type"), vector=self.d.get("v"))
        if r.vtype not in logic.VTYPES or not logic.vector_ok(r.vector):
            raise Fail("Zaiflik turi yoki CVSS notöğri")
        where = logic.scope(p, r.asset)
        if where != "in" and where != "unk":
            raise Fail("Bu manzil taqiqlangan röyxatda" if where == "out" else "Manzil domen bilan boşlansin")
        hidden = logic.secret("\n".join([r.title, r.steps, r.impact]))
        if hidden:
            raise Fail(hidden + ". Uni yaşirib, qayta yuboring")
        co = self.d.get("co")
        if co:
            mate = Researcher.objects.filter(handle__iexact=str(co.get("n", ""))[:20]).exclude(user=u).first() if isinstance(co, dict) else None
            pct = co.get("p") if isinstance(co, dict) else None
            if not mate or not isinstance(pct, int) or not 1 <= pct <= 90:
                raise Fail("Hamkor topilmadi yoki uluşi notöğri. U ham saytda röyxatdan ötgan bölişi kerak")
            r.co_author, r.co_percent = mate.user, pct
        images = self.d.get("img") or []
        if not isinstance(images, list) or len(images) > 3:
            raise Fail("Köpi bilan 3 ta rasm")
        images = [self.image(x) for x in images]
        now = timezone.now()
        r.created = r.queued = now
        r.score = logic.cvss(r.vector)
        r.newbie = u.researcher.level == "new" and u.reports.count() < 3
        r.save()
        me = name_of(u)
        Event.objects.create(report=r, who=me, text="Hisobot yuborildi" + (f", hamkor: {r.co_author.researcher.handle} ({r.co_percent}%)" if co else ""))
        for raw in images:
            s = Shot.objects.create(report=r)
            s.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with os.fdopen(os.open(s.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                f.write(encrypt_bytes(raw))
        LedgerHead.objects.get_or_create(pk=1)
        head = LedgerHead.objects.select_for_update().get(pk=1)
        nonce = secrets.token_hex(8)
        fp = logic.sha(logic.canon(r, nonce, me))
        head.chain = logic.sha(head.chain + fp)
        head.save()
        Ledger.objects.create(report=r, nonce=nonce, fp=fp, chain=head.chain)
        tell(User.objects.filter(role=User.Role.TRIAGER, is_active=True), f"{r.code}: yangi hisobot, CVSS {r.score}")
        return {"id": r.code}

    @staticmethod
    def image(x):
        head = "data:image/jpeg;base64,"
        if not isinstance(x, str) or not x.startswith(head) or len(x) > 3_000_000:
            raise Fail("Rasm notöğri")
        try:
            f = io.BytesIO(base64.b64decode(x[len(head):], validate=True))
            f.size = f.getbuffer().nbytes
            return clean_image(f, 16)
        except (binascii.Error, ValueError) as e:
            raise Fail(f"Rasm: {e}")


class ReportAction(Base):
    def run(self, u, code, act):
        r = visible_reports(u).select_for_update(of=("self",)).filter(pk=number(code)).first()
        if not r:
            raise Fail("Hisobot topilmadi")
        fn = {"msg": self.msg, "own": self.own, "decide": self.decide, "pay": self.pay, "fix": self.fix,
              "good": self.good, "bad": self.bad, "arb": self.arb}.get(act)
        if not fn:
            raise Fail("Noma'lum amal")
        fn(u, r)
        r.save()

    def need(self, cond, text="Bu amal hozir mumkin emas"):
        if not cond:
            raise Fail(text)

    def log(self, u, r, text, system=True):
        Event.objects.create(report=r, who=name_of(u), text=text, system=system)

    def msg(self, u, r):
        self.log(u, r, self.text("text", 1, 5000, "Izoh"), False)
        if u.pk == r.author_id and r.status == "aniqlik":
            r.status, r.queued = "yangi", timezone.now()
        others = {r.author, r.co_author, r.triager} | ({r.program.owner} if r.status in Report.OK else set())
        tell(others - {u, None}, f"{r.code}: yangi izoh")

    def own(self, u, r):
        self.need(r.program.owner_id == u.pk and r.status != "yopildi")
        r.dev = self.text("dev", 0, 40, "Mas'ul")
        due = self.d.get("due")
        try:
            r.due = date.fromisoformat(due) if due else None
        except (TypeError, ValueError):
            raise Fail("Sana notöğri")

    def decide(self, u, r):
        self.need(is_triager(u) and r.status in ("yangi", "aniqlik"))
        self.need(u.pk not in (r.author_id, r.co_author_id), "Öz hisobotingiz böyiça qaror çiqara olmaysiz")
        self.need(not (r.dispute and r.triager_id == u.pk) or u.is_superuser, "Nizoni oldingi qarorni çiqarmagan triager körişi kerak")
        to = {"ok": "tasdiq", "info": "aniqlik", "dup": "dublikat", "rad": "rad"}.get(self.d.get("to"))
        self.need(to, "Qaror notöğri")
        text = self.text("text", 5, 5000, "Javob")
        if to == "dublikat":
            orig = Report.objects.filter(pk=number(str(self.d.get("dup") or ""))).first()
            self.need(orig and orig.program_id == r.program_id and orig.created < r.created, "Asl hisobot şu dasturda va oldinroq kelgan bölişi kerak")
            r.dup_of = orig
        else:
            r.dup_of = None
        r.reward = self.num("reward") if to == "tasdiq" and r.program.ptype != "vdp" else 0
        r.status, r.triager = to, u
        if to != "aniqlik":
            r.dispute = False
        self.log(u, r, text)
        tell({r.author, r.co_author} - {None}, f"{r.code}: {r.get_status_display()}")
        if to == "tasdiq":
            tell([r.program.owner], f"{r.code}: dasturingizda tasdiqlangan zaiflik, CVSS {r.score}")

    def pay(self, u, r):
        self.need(r.program.owner_id == u.pk and r.reward and not r.paid and r.status in Report.OK)
        r.paid = r.reward
        self.log(u, r, f"Tölov qilingani belgilandi: {r.paid:,} söm".replace(",", " "))
        tell({r.author, r.co_author} - {None}, f"{r.code}: kompaniya mukofot tölanganini belgiladi")

    def fix(self, u, r):
        self.need(r.program.owner_id == u.pk and r.status == "tasdiq")
        r.status = "tuzatildi"
        self.log(u, r, "Tuzatildi, qayta tekşiriş söraldi")
        tell([r.author], f"{r.code}: tuzatildi, qayta tekşiring")

    def good(self, u, r):
        self.need(r.author_id == u.pk and r.status == "tuzatildi")
        r.status = "yopildi"
        self.log(u, r, "Tuzatiş tasdiqlandi, hisobot yopildi")
        tell([r.program.owner], f"{r.code}: tuzatiş tasdiqlandi")

    def bad(self, u, r):
        self.need(r.author_id == u.pk and r.status == "tuzatildi")
        r.status = "tasdiq"
        self.log(u, r, "Zaiflik hali takrorlanyapti")
        tell([r.program.owner], f"{r.code}: zaiflik hali bor")

    def arb(self, u, r):
        self.need(r.author_id == u.pk and r.status in ("dublikat", "rad"))
        self.need(not r.events.filter(text__startswith="Nizo oçildi").exists(), "Nizo faqat bir marta oçiladi")
        r.status, r.dispute, r.queued = "yangi", True, timezone.now()
        self.log(u, r, "Nizo oçildi: qaror boşqa triager tomonidan qayta köriladi")
        tell(User.objects.filter(role=User.Role.TRIAGER, is_active=True).exclude(pk=r.triager_id), f"{r.code}: nizo oçildi, yangi qaror kerak")


def rule(d):
    """Kim tekşira oladi: talab va tanlaş tartibi."""
    need = d.get("need", 1)
    if isinstance(need, bool) or need not in dict(Program.NEED):
        raise Fail("Talab notöğri")
    return {"need": need, "pick": bool(d.get("pick"))}


class NewProgram(Base):
    def run(self, u):
        if u.role != User.Role.COMPANY or not approved(u) or u.company.status != "approved":
            raise Fail("Dastur oçiş uçun şaxsingiz va kompaniyangiz tasdiqlangan bölişi kerak")
        if u.programs.count() >= 20:
            raise Fail("Köpi bilan 20 ta dastur")
        ty = self.d.get("ty")
        if ty not in dict(Program.TYPES):
            raise Fail("Dastur turi notöğri")
        lists = []
        for k in ("in", "out"):
            v = self.d.get(k)
            v = list(dict.fromkeys(x.strip().lower() for x in v)) if isinstance(v, list) and len(v) <= 50 and all(isinstance(x, str) for x in v) else None
            if v is None or not all(map(logic.pattern_ok, v)):
                raise Fail("Domenlar röyxati notöğri, masalan api.kompaniya.uz yoki *.kompaniya.uz")
            lists.append(v)
        if not lists[0] or set(lists[0]) & set(lists[1]):
            raise Fail("Kamida bitta scope domeni kerak va u taqiqlanganlar içida bölmasin")
        rw = self.d.get("r")
        if ty == "vdp":
            rw, budget = [0, 0, 0, 0], 0
        else:
            budget = self.num("budget")
            if not isinstance(rw, list) or len(rw) != 4 or any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 10**10 for x in rw) \
                    or rw != sorted(rw) or rw[3] <= 0 or budget < rw[3]:
                raise Fail("Mukofot jadvali oşib borişi va byudjet kritik mukofotga yetişi kerak")
        p = Program.objects.create(owner=u, name=self.text("n", 2, 60, "Nom"), kind=self.text("k", 2, 30, "Soha"), about=self.text("w", 5, 120, "Tavsif"),
                                   ptype=ty, private=bool(self.d.get("priv")), scope_in=lists[0], scope_out=lists[1], rewards=rw, budget=budget,
                                   dns_token=secrets.token_hex(12), **rule(self.d))
        return {"id": str(p.pk)}


def txt(name):
    res = dns.resolver.Resolver()
    res.lifetime = 5
    try:
        return {b"".join(x.strings).decode("utf-8", "replace") for x in res.resolve(name, "TXT")}
    except (dns.exception.DNSException, UnicodeError):
        return set()


class ProgramAction(Base):
    def run(self, u, pk, act):
        p = get_object_or_404(Program.objects.select_for_update(), pk=pk)
        mine = p.owner_id == u.pk
        if act == "verify" and mine and not p.verified_at:
            hosts = sorted({x.removeprefix("*.") for x in p.scope_in})
            if len(hosts) > 10:
                raise Fail("Bir martada 10 tagaça domen tekşiriladi")
            miss = [h for h in hosts if f"shats-verify={p.dns_token}" not in txt("_shats." + h)]
            if miss:
                raise Fail("TXT yozuvi topilmadi: " + ", ".join("_shats." + h for h in miss) + ". DNS yangilanişiga bir neça daqiqa ketişi mumkin")
            p.verified_at = timezone.now()
            p.save(update_fields=["verified_at"])
            bot.notify_admins(f"{p.name}: yangi dastur oçildi", "admin-dastur")
        elif act == "delete" and mine:
            if p.reports.exists():
                raise Fail("Hisoboti bor dasturni öçirib bölmaydi")
            p.delete()
        elif act == "fav" and p.live:
            x, new = Fav.objects.get_or_create(program=p, user=u)
            if not new:
                x.delete()
        elif act == "ask" and p.live and (p.private or p.pick) and u.role == User.Role.RESEARCHER:
            if not approved(u) or not u.researcher.rules_passed_at:
                raise Fail("Avval şaxs tasdiği va qoidalar testi kerak")
            if not meets(p, u):
                raise Fail("Bu dasturga ariza uçun talab: " + p.get_need_display())
            # CYBER sertifikati borlarga birinçi hisobot şarti qöyilmaydi
            if p.private and not level_of(u) and u.researcher.level == "new" and not u.reports.filter(status__in=Report.OK).exists():
                raise Fail("Yopiq dasturlar birinçi tasdiqlangan hisobotdan keyin yoki SHATS CYBER sertifikati bilan oçiladi")
            _, new = Invite.objects.get_or_create(program=p, user=u)
            if new:
                tell([p.owner], f"{p.name}: yangi iştirok arizasi", "panel")
        elif act == "rule" and mine:
            for k, v in rule(self.d).items():
                setattr(p, k, v)
            p.save(update_fields=["need", "pick"])
        elif act == "offer" and mine and p.live:
            r = Researcher.objects.filter(handle__iexact=str(self.d.get("u", ""))[:20], user__is_active=True, user__identity__status="approved").select_related("user").first()
            if not r:
                raise Fail("Tadqiqotçi topilmadi")
            if not meets(p, r.user):
                raise Fail("Bu tadqiqotçi dastur talabiga mos emas: " + p.get_need_display())
            i, new = Invite.objects.get_or_create(program=p, user=r.user, defaults={"status": "inv"})
            if new:
                tell([r.user], f"{p.name}: kompaniya sizni taklif qildi", "panel")
            elif i.status == "req":
                i.status = "ok"
                i.save()
                tell([r.user], f"{p.name}: sizga ruxsat berildi", f"dastur-{p.pk}")
            else:
                raise Fail("Bu tadqiqotçi allaqaçon taklif qilingan")
        else:
            raise Fail("Bu amal hozir mumkin emas")


class InviteAction(Base):
    def run(self, u, pk, act):
        i = Invite.objects.filter(pk=pk).filter(Q(user=u, status="inv") | Q(program__owner=u)).select_related("program__owner", "user").first()
        if not i or act == "ok" and i.status == "ok" or i.program.owner_id == u.pk and act == "ok" and i.status == "inv":
            raise Fail("Sörov topilmadi")
        if i.user_id == u.pk:  # tadqiqotçi kompaniya taklifiga javob beradi
            if act == "ok":
                i.status = "ok"
                i.save()
            else:
                i.delete()
            tell([i.program.owner], f"{i.program.name}: {name_of(u)} taklifni {'qabul qildi' if act == 'ok' else 'rad etdi'}", "panel")
        elif act == "ok":
            i.status = "ok"
            i.save()
            tell([i.user], f"{i.program.name}: sizga ruxsat berildi", f"dastur-{i.program_id}")
        else:
            if i.status == "ok":
                tell([i.user], f"{i.program.name}: iştirokingiz töxtatildi", f"dastur-{i.program_id}")
            i.delete()


def recruiter(u):
    """Tadqiqotçilar röyxatini kim köradi: tasdiqlangan kompaniya, triager va administrator."""
    return u.is_superuser or is_triager(u) or u.role == User.Role.COMPANY and approved(u) and u.company.status == "approved"


class Person(APIView):
    """Bitta tadqiqotçining sertifikatlari va CYBER natijalari. Ism, aloqa va sertifikat raqami körsatilmaydi."""

    def get(self, request, handle):
        r = get_object_or_404(Researcher.objects.select_related("user"), handle__iexact=handle, user__is_active=True)
        u = r.user
        if u.pk != request.user.pk and not recruiter(request.user):
            return Response({"closed": True})
        link = getattr(u, "cyber", None)
        return Response({"handle": r.handle, "skills": r.skills, "level": level_of(u), "cyber": credential.refresh(link) if link else None,
                         "certs": [{"title": c.title, "by": "SHATS CYBER" if c.kind == "c" else c.issuer.name if c.issuer_id else c.center, "kind": c.kind, "level": c.level, "until": c.expires.isoformat() if c.expires else ""}
                                   for c in u.credentials.filter(status="approved").select_related("issuer").order_by("-level", "-issued")]})


class Talent(APIView):
    """Kompaniya tadqiqotçini sertifikati, yönalişi va natijasiga qarab tanlaydi. CYBER darajasi yuqorilar oldinda."""

    def get(self, request):
        if not recruiter(request.user):
            raise PermissionDenied
        g = request.GET
        qs = Researcher.objects.filter(user__is_active=True, user__identity__status="approved", rules_passed_at__isnull=False).annotate(lv=Coalesce("user__cyber__level", 0))
        need = g.get("need", "")
        if need in ("3", "4", "5"):
            qs = qs.filter(lv__gte=int(need))
        elif need == "0":
            qs = qs.exclude(user__credentials__status="approved")
        elif need in ("1", "x"):
            qs = qs.filter(Exists(Credential.objects.filter(user=OuterRef("user"), status="approved", **({"kind": "x"} if need == "x" else {}))))
        if g.get("q"):
            qs = qs.filter(handle__icontains=g["q"][:20])
        rows = list(qs.order_by("-lv", "handle").values_list("user_id", "handle", "skills", "lv")[:400])
        if g.get("skill"):
            rows = [x for x in rows if g["skill"] in x[2]]
        got = people(list(Report.objects.filter(Q(author__in=[x[0] for x in rows]) | Q(co_author__in=[x[0] for x in rows]))), [x[0] for x in rows])
        out = [{"u": h, "skills": s, **{k: got[h][k] for k in ("cert", "papers", "ok", "bonus")}, "pts": got[h]["pts"][0]} for _, h, s, lv in rows]
        out.sort(key=lambda x: (-(x["cert"] if x["cert"] > 1 else 0), -x["pts"], -x["papers"], x["u"].lower()))
        return Response({"rows": out[:100], "n": len(out)})


class NoticesSeen(APIView):
    def post(self, request):
        Notice.objects.filter(user=request.user, seen=False).update(seen=True)
        return Response({"ok": True})


class ShotView(APIView):
    def get(self, request, pk):
        s = get_object_or_404(Shot, pk=pk, report__in=visible_reports(request.user))
        return HttpResponse(decrypt_bytes(s.path.read_bytes()), content_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
