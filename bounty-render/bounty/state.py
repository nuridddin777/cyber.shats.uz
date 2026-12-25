"""Foydalanuvçi körişi mumkin bölgan ma'lumotlarni sayt kutgan şaklda beradi. Ruxsatlar şu yerda hal qilinadi."""
from collections import Counter, defaultdict
from django.db.models import Q
from accounts.models import Company, Credential, CyberLink, Identity, Notice, Researcher, User
from accounts.credential import level_of, standing
from .logic import KEYS, ms, since
from .models import Fav, Invite, Ledger, Program, Report

HIDDEN_FROM_COMPANY = ("yangi", "aniqlik", "rad")


def is_triager(u):
    return u.is_authenticated and u.role == User.Role.TRIAGER


def name_of(u):
    if u.role == User.Role.RESEARCHER:
        return u.researcher.handle
    return u.company.name if u.role == User.Role.COMPANY else "Triager"


def visible_reports(u):
    qs = Report.objects.all()
    if not u.is_authenticated:
        return qs.none()
    if is_triager(u):
        return qs
    if u.role == User.Role.COMPANY:
        return qs.filter(program__owner=u).exclude(status__in=HIDDEN_FROM_COMPANY)
    return qs.filter(Q(author=u) | Q(co_author=u))


def meets(p, u):
    """Kompaniya qöygan sertifikat talabiga mosligi."""
    if not p.need:
        return True
    if not u.is_authenticated or u.role != User.Role.RESEARCHER:
        return False
    has, level = standing(u)
    return has if p.need == 1 else level >= p.need


def can_open(p, u, ok=None):
    """Dastur scope'ini köriş va hisobot yuboriş huquqi. ok: tanlangan dasturlar, berilmasa bazadan söraladi."""
    if u.is_authenticated and (p.owner_id == u.pk or is_triager(u)):
        return True
    if not p.live:
        return False
    chosen = u.is_authenticated and (p.pk in ok if ok is not None else Invite.objects.filter(program=p, user=u, status="ok").exists())
    if p.private or p.pick:
        return bool(chosen) and meets(p, u)
    return meets(p, u)


def program_dict(p, u, reports, opened):
    out = {"id": str(p.pk), "n": p.name, "k": p.kind, "ty": p.ptype, "w": p.about, "r": p.rewards, "priv": int(p.private), "off": int(p.paused), "need": p.need, "pick": int(p.pick or p.private), "fit": int(meets(p, u)), "see": int(opened),
           "in": p.scope_in if opened else [], "out": p.scope_out if opened else [], "f": "Scope içidagi barça tasdiqlangan zaifliklar",
           "cnt": len(reports), "act": [{"type": r.vtype, "s": r.score, "st": r.status, "t": ms(r.created)} for r in reports[:6]]}
    if u.is_authenticated and p.owner_id == u.pk:
        out |= {"cid": u.pk, "mine2": 1, "budget": p.budget, "tok": p.dns_token, "wait": 0 if p.verified_at else 1,
                "team": [{"id": i.pk, "u": i.user.researcher.handle, "st": i.status} for i in Invite.objects.filter(program=p).exclude(status="req").select_related("user__researcher")]}
    return out


def report_dict(r, u, nonce):
    own = r.author_id == u.pk
    return {"id": r.code, "p": str(r.program_id), "by": r.author.researcher.handle, "type": r.vtype, "title": r.title, "asset": r.asset,
            "t": ms(r.queued), "t0": ms(r.created), "st": r.status, "v": dict(zip(KEYS, r.vector)), "steps": r.steps, "impact": r.impact,
            "rec": r.rec, "reward": r.reward, "paid": r.paid, "arb": int(r.dispute), "nb": int(r.newbie), "ow": r.dev,
            "od": r.due.isoformat() if r.due else "", "dupOf": r.dup_of.code if r.dup_of_id else None, "nn": nonce if own else None,
            "co": {"n": r.co_author.researcher.handle, "p": r.co_percent} if r.co_author_id else None,
            "img": [f"/api/shot/{s.pk}/" for s in r.shots.all()] or None,
            "log": [{"t": ms(e.at), "w": e.who, "x": e.text, "e": int(e.system)} for e in r.events.all()]}


def share(r, uid):
    if not r.co_author_id:
        return r.paid if r.author_id == uid else 0
    co = round(r.paid * r.co_percent / 100)
    return co if r.co_author_id == uid else r.paid - co if r.author_id == uid else 0


BONUS = {3: 100, 4: 200, 5: 300}  # CYBER darajasi umumiy reytingga qöşadigan ball


def people(reports, extra=()):
    """Reyting va oçiq sahifalar uçun faqat umumlaşgan raqamlar. CYBER sertifikati borlar hisobotsiz ham körinadi."""
    by = defaultdict(list)
    for r in reports:
        by[r.author_id].append(r)
        if r.co_author_id:
            by.setdefault(r.co_author_id, [])
    for uid in [*CyberLink.objects.filter(user__is_active=True, user__identity__status="approved").values_list("user_id", flat=True), *extra]:
        by.setdefault(uid, [])
    us = {u.pk: u for u in User.objects.filter(pk__in=by).select_related("researcher", "cyber").prefetch_related("credentials")}
    names = {k: u.researcher.handle for k, u in us.items()}
    cut, out = [None, since(30), since(7)], {}
    for uid, rs in by.items():
        ok = [r for r in rs if r.status in Report.OK]
        seen = [r for r in rs if r.status not in ("yangi", "aniqlik")]
        lv, papers = level_of(us[uid]), sum(c.status == "approved" and c.kind != "c" for c in us[uid].credentials.all())
        bonus = BONUS.get(lv, 0)
        out[names[uid]] = {
            "cert": lv or min(papers, 1), "papers": papers, "bonus": bonus, "skills": us[uid].researcher.skills,  # cert 1: markaz sertifikati, 3-5: CYBER darajasi
            "pts": [sum(round(r.score * 10) for r in ok if not c or r.created >= c) + (0 if c else bonus) for c in cut],
            "paid": [sum(share(r, uid) for r in reports if uid in (r.author_id, r.co_author_id) and (not c or r.created >= c)) for c in cut],
            "ok": len(ok), "n": len(seen), "types": Counter(r.vtype for r in ok), "high": any(r.score >= 7 for r in ok),
            "progs": len({r.program_id for r in rs}), "closed": any(r.status == "yopildi" for r in rs),
            "clean": not any(r.status in ("rad", "dublikat") for r in rs)}
    return out


def notes(u):
    if not u.is_authenticated:
        return []
    return [{"id": n.pk, "x": n.text, "l": n.link, "t": ms(n.at), "new": int(not n.seen)} for n in Notice.objects.filter(user=u).order_by("-pk")[:50]]


def todo():
    """Admin qarorini kutayotgan işlar soni."""
    return (Identity.objects.filter(status="pending").count() + Company.objects.filter(status="pending", owner__identity__status="approved").count()
            + Credential.objects.filter(status="pending").count() + Report.objects.filter(status="yangi", dispute=True).count())


def state(u):
    reports = list(Report.objects.select_related("author__researcher", "co_author__researcher", "dup_of").order_by("-created"))
    per = defaultdict(list)
    for r in reports:
        per[r.program_id].append(r)
    auth = u.is_authenticated
    ok = set(Invite.objects.filter(user=u, status="ok").values_list("program_id", flat=True)) if auth else set()
    own = set(visible_reports(u).values_list("program_id", flat=True)) if auth else set()
    progs = []
    for p in Program.objects.order_by("-created"):
        mine = auth and p.owner_id == u.pk
        if p.live or mine or p.pk in own:
            progs.append(program_dict(p, u, per[p.pk], can_open(p, u, ok)))
    asked = list(Invite.objects.filter(program__owner=u, status="req").select_related("user__researcher")) if auth else []
    led = list(Ledger.objects.select_related("report").order_by("pk"))
    nonce = {x.report_id: x.nonce for x in led}
    vis = visible_reports(u).select_related("author__researcher", "co_author__researcher", "dup_of").prefetch_related("events", "shots")
    return {
        "progs": progs, "reports": [report_dict(r, u, nonce.get(r.pk)) for r in vis] if auth else [],
        "fav": {str(x): True for x in Fav.objects.filter(user=u).values_list("program_id", flat=True)} if auth else {},
        "inv": {str(i.program_id): i.status for i in Invite.objects.filter(user=u)} if auth else {},
        "reqs": [{"id": i.pk, "p": str(i.program_id), "u": i.user.researcher.handle}
                 for i in asked],
        "led": [{"id": x.report.code, "t": ms(x.report.created), "fp": x.fp, "h": x.chain} for x in led],
        "users": people(reports, [i.user_id for i in asked]), "offers": [{"id": i.pk, "p": str(i.program_id), "n": i.program.name} for i in Invite.objects.filter(user=u, status="inv", program__paused=False).select_related("program")] if auth else [], "notes": notes(u), "adm": todo() if auth and u.is_superuser else 0,
        "stats": {"paid": sum(r.paid for r in reports), "ok": sum(r.status in Report.OK for r in reports),
                  "progs": sum(p.live for p in Program.objects.all()), "people": len({r.author_id for r in reports})},
    }
