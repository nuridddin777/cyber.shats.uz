"""Sof hisob-kitob: CVSS 3.1, scope, mukofot, maxfiy matn. Saytdagi core.js/app.js bilan bir xil natija beradi."""
import hashlib, math, re
from datetime import timedelta
from django.utils import timezone

KEYS = ["AV", "AC", "PR", "UI", "S", "C", "I", "A"]
ALLOWED = ["NALP", "LH", "NLH", "NR", "UC", "NLH", "NLH", "NLH"]
VTYPES = ["Ruxsat nazorati (IDOR)", "SQL injection", "XSS", "SSRF", "Autentifikatsiya", "Biznes mantiq", "Ma'lumot sizişi", "CSRF", "Boşqa"]


def vector_ok(v):
    return isinstance(v, str) and len(v) == 8 and all(c in a for c, a in zip(v, ALLOWED))


def cvss(v):
    d = dict(zip(KEYS, v))
    im, c = {"N": 0, "L": .22, "H": .56}, d["S"] == "C"
    iss = 1 - (1 - im[d["C"]]) * (1 - im[d["I"]]) * (1 - im[d["A"]])
    imp = 7.52 * (iss - .029) - 3.25 * (iss - .02) ** 15 if c else 6.42 * iss
    pr = {"N": .85, "L": .68 if c else .62, "H": .5 if c else .27}[d["PR"]]
    ex = 8.22 * {"N": .85, "A": .62, "L": .55, "P": .2}[d["AV"]] * {"L": .77, "H": .44}[d["AC"]] * pr * {"N": .85, "R": .62}[d["UI"]]
    if imp <= 0:
        return 0.0
    x = round(min((1.08 if c else 1) * (imp + ex), 10) * 100000)
    return x / 100000 if x % 10000 == 0 else (math.floor(x / 10000) + 1) / 10


HOST = re.compile(r"^(?:https?://)?([a-z0-9.-]+\.[a-z]{2,})(?=[:/?#\s]|$)", re.I)


def host_of(s):
    m = HOST.match(s.strip())
    return m[1].lower() if m else ""


def pattern_ok(p):
    return bool(re.fullmatch(r"(?:\*\.)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,61}", p)) and len(p) <= 200


def scope(program, asset):
    h = host_of(asset)
    hit = lambda p: h.endswith(p[1:]) if p.startswith("*.") else h == p
    if not h:
        return ""
    if any(map(hit, program.scope_out)):
        return "out"
    return "in" if any(map(hit, program.scope_in)) else "unk"


def secret(s):
    if re.search(r"\b(?:\d[ -]?){15}\d\b", s):
        return "16 xonali raqam bor: karta bölişi mumkin"
    if re.search(r"\+998[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}", s):
        return "Telefon raqami bor"
    if re.search(r"(password|parol)\s*[:=]\s*(?!\[yashirilgan\])\S+", s, re.I):
        return "Parolga öxşaş matn bor"
    return ""


sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
ms = lambda d: int(d.timestamp()) * 1000


def canon(r, nonce, handle):
    return "\u0001".join([r.code, str(ms(r.created)), nonce, handle, r.title, r.asset, r.steps, r.impact])


def since(days):
    return timezone.now() - timedelta(days=days)
