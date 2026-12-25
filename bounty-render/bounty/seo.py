"""Qidiruv tizimlari uchun oddiy HTML sahifalar.

Sayt #manzillarda ishlaydi, ularni Google alohida sahifa deb ko'rmaydi. Shu yerdagi sahifalar o'z manziliga ega.
Matn yangi alifboda, title va description odamlar qidiradigan odatdagi yozuvda.
Dastur sahifasida tekshiriladigan manzillar ko'rsatilmaydi: ular faqat saytning o'zida, qoidalari bilan birga ochiladi.
"""
import json
import os
import re
from functools import lru_cache

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponsePermanentRedirect
from django.utils.html import escape as e

from .models import Program

SANA = "2026-12-25"
NOM = "SHATS Bug Bounty"
JUFT = [("ö", "o'"), ("Ö", "O'"), ("ğ", "g'"), ("Ğ", "G'"), ("ş", "sh"), ("Ş", "Sh"), ("ç", "ch"), ("Ç", "Ch"), ("’", "'")]


def eski(s):
    for a, b in JUFT:
        s = s.replace(a, b)
    return s


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", eski(s).lower().replace("'", "")).strip("-")[:50] or "dastur"


def asos():
    host = next((h for h in settings.ALLOWED_HOSTS if "." in h and h[0].isalpha()), "")
    return os.environ.get("SITE_URL", "").rstrip("/") or (f"https://{host}" if host else "http://127.0.0.1:8000")


def ijtimoiy():
    return [x for x in re.split(r"[\s,]+", os.environ.get("SEO_SOCIAL", "")) if re.fullmatch(r"https://[\w.-]+/[\w@./-]+", x)]


XIZMAT = [
    ("bug-bounty", "Bug bounty", "Tadqiqotçilar doimiy qidiradi, siz faqat tasdiqlangan zaiflik uçun tölaysiz. Oçiq yoki yopiq rejim.", "Işlab turgan mahsulotlar uçun."),
    ("vdp", "VDP", "Zaiflik haqida xabar beradigan rasmiy kanal. Mukofot yöq, qoidalar va javob muddati bor.", "Birinçi qadam, eng kiçik byudjet."),
    ("pentest", "Pentest", "Kelişilgan muddat va scope böyiça tekşiruv, yakunida hisobotlar töplami.", "Audit yoki şartnoma talab qilganda."),
    ("sprint", "Sprint", "Yangi funksiya uçun 7–14 kunlik jadal sinov, taklif qilingan jamoa bilan.", "Reliz oldidan."),
]
QADAM = [("Dastur", "Tur, scope va mukofot belgilanadi."), ("Hisobot", "Tadqiqotçi topilmani isbot bilan yuboradi."), ("Triage", "Takrorlanadi, baholanadi, dublikat ajratiladi."), ("Tölov", "Kompaniya taklif qilingan summani tasdiqlaydi."), ("Qayta tekşiruv", "Tuzatiş işlaşini topgan odam tasdiqlaydi.")]
TADQ = ["Faqat scope içidagi manzillarni, faqat öz sinov akkauntlari bilan tekşiradi.", "Isbot uçun yetarli eng kiçik amalni bajaradi. DoS, spam va fişing taqiqlangan.", "Begona ma’lumotni körsa töxtaydi, saqlamaydi va xabar beradi.", "Tuzatilmagunça va kelişilmagunça tafsilotni e’lon qilmaydi."]
KOMP = ["Qoidaga amal qilgan tadqiqotçiga da’vo qilmasligini dasturda yozadi.", "Scope va mukofotni e’lon qilingandan keyin orqaga qarab özgartirmaydi.", "Tasdiqlangan hisobot uçun 48 soat içida tölovni tasdiqlaydi.", "Tuzatişni topgan odamga qayta tekşirtiradi."]
SAVOL = [
    ("Bug bounty nima?", "Kompaniya öz saytida zaiflik qidirişga ruxsat beradi va tasdiqlangan topilma uçun mukofot tölaydi. Ruxsat, çegara va mukofot oldindan yozib qöyiladi."),
    ("Bug bounty pentestdan nimasi bilan farq qiladi?", "Pentest belgilangan muddatda bitta jamoa bajaradigan tekşiruv. Bug bounty doimiy davom etadi, unda köp tadqiqotçi qatnaşadi va kompaniya faqat tasdiqlangan zaiflik uçun tölaydi."),
    ("Kim qatnaşa oladi?", "16 yoşdan katta va şaxsi tasdiqlangan tadqiqotçi. Dasturga qarab sertifikat yoki SHATS CYBER darajasi talab qilinadi. Yangi boşlovçilar avval cyber.shats.uz da örganadi."),
    ("Scope nima?", "Tekşirişga ruxsat berilgan manzillar röyxati. Röyxatda yöq manzilga tegiş mumkin emas: bu qonunga zid."),
    ("Mukofotni kim tölaydi?", "Mukofotni kompaniya tadqiqotçiga özi tölaydi va saytda belgilaydi. SHATS hisobotni tekşiradi va jarayonni kuzatadi."),
    ("Kompaniya nimadan boşlaydi?", "Domen egaligini DNS orqali tasdiqlaydi, dastur turini va scope ni belgilaydi. Boşlaniş uçun yopiq dastur yoki VDP maqul."),
]


@lru_cache
def uslub():
    h = (settings.BASE_DIR / "web" / "index.html").read_text(encoding="utf-8")
    return "<style>" + re.search(r"<style>(.*?)</style>", h, re.S)[1] + (
        ".sn header nav{display:flex;gap:4px 20px;flex-wrap:wrap}.sn header nav{flex:1}@media(max-width:1040px){.sn header .in{flex-wrap:wrap;padding-top:10px}.sn header nav{order:3;flex:0 0 100%;flex-wrap:nowrap;overflow-x:auto;gap:4px;scrollbar-width:none}}.sn .crumb a,.sn .crumb span{padding:0;font-size:14px}.sn{padding-bottom:0}.sn .crumb{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:14px;color:var(--dim);margin-bottom:26px}"
        ".sn h1{max-width:18ch}.sn .lead{font-size:20px;max-width:58ch;color:var(--dim)}.sn section{margin-top:52px}.sn h2{font-size:clamp(25px,3vw,34px)}.sn ul,.sn ol{max-width:72ch;padding-left:22px}.sn li{margin-bottom:9px}.sn .card h3 a{text-decoration:none}"
        "</style>")


def bosh(title, desc, path, ld=(), yopiq=False, tur="website"):
    u = asos()
    veri = "".join(f'<meta name="{n}" content="{e(os.environ[k].strip())}">' for n, k in (("google-site-verification", "GOOGLE_VERIFY"), ("yandex-verification", "YANDEX_VERIFY"), ("msvalidate.01", "BING_VERIFY")) if os.environ.get(k, "").strip())
    js = json.dumps({"@context": "https://schema.org", "@graph": list(ld)}, ensure_ascii=False).replace("<", "\\u003c")
    return (
        f'<title>{e(title)}</title><meta name="description" content="{e(desc)}">'
        + ('<meta name="robots" content="noindex">' if yopiq else f'<link rel="canonical" href="{u}{path}"><meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">')
        + f'<meta name="theme-color" content="#07080a"><meta property="og:type" content="{tur}"><meta property="og:site_name" content="{NOM}"><meta property="og:locale" content="uz_UZ"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{u}{path}"><meta property="og:image" content="{u}/og/asosiy.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
        + veri + (f'<script type="application/ld+json">{js}</script>' if ld else ""))


def org():
    u = asos()
    d = {"@type": "Organization", "@id": f"{u}/#tashkilot", "name": NOM, "alternateName": ["SHATS", "Shats Bug Bounty"], "url": f"{u}/", "logo": f"{u}/icons/logo.svg", "areaServed": "UZ", "description": "O'zbekistondagi bug bounty platformasi: zaiflik qidirish dasturlari, triage va hisobotlar"}
    if ijtimoiy():
        d["sameAs"] = ijtimoiy()
    return d


BELGI = '<svg viewBox="0 0 30 30" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 1H1V9M21 1H29V9M9 29H1V21M21 29H29V21M21 9.5H10V15H20V20.5H9"/></svg>'
MENYU = [("/dasturlar", "Dasturlar"), ("/xizmatlar", "Xizmatlar"), ("/tadqiqotchilarga", "Tadqiqotçilarga"), ("/savollar", "Savollar"), ("/qoidalar", "Qoidalar")]


def sahifa(title, desc, path, ich, nom="", ld=(), yopiq=False, status=200, ota=()):
    u = asos()
    yol = [("Boş sahifa", "/"), *ota, (nom, path)] if nom else []
    ld = list(ld) + ([{"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i, "name": eski(n), "item": u + p} for i, (n, p) in enumerate(yol, 1)]}] if yol else [])
    crumb = '<nav class="crumb" aria-label="Yöl">' + "".join(f'<a href="{p}">{e(n)}</a><span>/</span>' for n, p in yol[:-1]) + f'<span aria-current="page">{e(nom)}</span></nav>' if yol else ""
    html = (
        f'<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{bosh(title, desc, path, ld, yopiq)}<link rel="icon" href="/icons/logo.svg">{uslub()}</head><body class="sn">'
        f'<header><div class="in"><a class="logo" href="/">{BELGI}{NOM}</a><nav aria-label="Asosiy menyu">' + "".join(f'<a href="{p}">{n}</a>' for p, n in MENYU) + '</nav><div class="who"><a class="btn pri" href="/#kirish">Kiriş</a></div></div></header>'
        f'<main id="app"><div class="band"><div class="in">{crumb}{ich}</div></div></main>'
        f'<footer class="band"><div class="in two half"><div><b>{NOM}</b><p style="margin-top:8px"><b>SHATS töliq asosçisi: Mixridinov A. T.</b></p><p class="dim small">SHATS sertifikatlari faqat SHATS loyihalarida ötadi, davlat idoralarida kuçga ega emas.</p></div><div class="row" style="align-content:start;gap:10px 24px">'
        + "".join(f'<a href="{p}">{n}</a>' for p, n in MENYU) + f'<a href="/#maxfiylik">Şaxsiy ma’lumotlar</a><a href="{e(settings.CYBER_URL)}">SHATS CYBER: darslar</a>'
        + "".join(f'<a href="{e(x)}" rel="me noopener">{e(x.split("/")[2].removeprefix("www."))}</a>' for x in ijtimoiy()) + "</div></div></footer></body></html>")
    r = HttpResponse(html, status=status)
    r["Cache-Control"] = "public, max-age=300" if status == 200 else "no-store"
    return r


def ochiq():
    return [p for p in Program.objects.filter(private=False, paused=False, verified_at__isnull=False).order_by("-created")[:500] if p.live]


def eng(p):
    v = [x for x in (p.rewards.values() if isinstance(p.rewards, dict) else p.rewards or []) if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return max(v, default=0)


pul = lambda n: f"{int(n):,}".replace(",", "\u00a0")
yoli = lambda p: f"/dastur/{p.pk}-{slug(p.name)}"


def karta(p):
    m = eng(p)
    return f'<div class="card"><h3><a href="{yoli(p)}">{e(p.name)}</a></h3><p class="dim">{e(p.about)}</p><p class="small">{e(p.get_ptype_display())}{f", {pul(m)} söm gaça" if m else ""}</p></div>'


def dasturlar(request):
    L = ochiq()
    ich = '<h1>Oçiq dasturlar</h1><p class="lead">Bu kompaniyalar öz saytini tekşirişga ruxsat bergan. Çegara va qoidalar har dasturning içida yozilgan.</p>' + (f'<div class="grid" style="margin-top:34px">{"".join(map(karta, L))}</div>' if L else '<p>Hozir oçiq dastur yöq. Röyxatdan ötsangiz, yangi dastur çiqqanda xabar olasiz.</p>') + '<section><h2>Kompaniyangiz uçun dastur oçmoqçimisiz?</h2><p>Avval xizmat turini tanlang, keyin domeningizni tasdiqlaysiz.</p><p class="row"><a class="btn pri" href="/xizmatlar">Xizmatlarni köriş</a><a class="btn" href="/#royxat">Röyxatdan ötiş</a></p></section>'
    return sahifa("Bug bounty dasturlari O'zbekistonda | SHATS Bug Bounty", "O'z saytini tekshirishga ruxsat bergan kompaniyalar ro'yxati. Zaiflik toping, isbot bilan hisobot yuboring va mukofot oling.", "/dasturlar", ich, "Dasturlar", [org(), {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i, "url": asos() + yoli(p), "name": eski(p.name)} for i, p in enumerate(L, 1)]}])


def dastur(request, pk, nom=""):
    p = next((x for x in ochiq() if x.pk == pk), None)
    if not p:
        raise Http404
    if request.path != yoli(p):
        return HttpResponsePermanentRedirect(yoli(p))
    m = eng(p)
    ich = f'<p class="dim">{e(p.get_ptype_display())}, {e(p.kind)}</p><h1>{e(p.name)}</h1><p class="lead">{e(p.about)}</p><section><h2>Şartlar</h2><ul>' + (f"<li>Eng yuqori mukofot: {pul(m)} söm</li>" if m else "<li>Mukofot közda tutilmagan</li>") + f'<li>Talab: {e(p.get_need_display())}</li><li>Tekşiriladigan manzillar va taqiqlar dastur içida körsatilgan</li></ul><p class="row"><a class="btn pri" href="/#dastur-{p.pk}">Dasturni oçiş</a></p></section><section><h2>Boşlaşdan oldin</h2><ul>{"".join(f"<li>{x}</li>" for x in TADQ)}</ul></section>'
    t = f"{eski(p.name)}: {p.get_ptype_display()} dasturi | SHATS"
    return sahifa(t, f"{eski(p.name)} kompaniyasining {p.get_ptype_display()} dasturi: {eski(p.about)}. Shartlar, talab va mukofot SHATS Bug Bounty saytida."[:160], yoli(p), ich, p.name, [org()], ota=[("Dasturlar", "/dasturlar")])


def xizmatlar(request):
    ich = '<h1>Kompaniyalar uçun xizmatlar</h1><p class="lead">Zaiflikni hujumçidan oldin topiş uçun tört xil yöl. Har birida hisobotni avval SHATS tekşiradi.</p><div class="grid" style="margin-top:34px">' + "".join(f'<div class="card" id="{i}"><h2 style="font-size:25px">{n}</h2><p>{a}</p><p class="dim small">{b}</p></div>' for i, n, a, b in XIZMAT) + '</div><section><h2>Dastur oçişdan tölovgaça</h2><ol>' + "".join(f"<li><b>{a}.</b> {b}</li>" for a, b in QADAM) + '</ol></section><section><h2>Kompaniya nimaga rozi böladi</h2><ul>' + "".join(f"<li>{x}</li>" for x in KOMP) + '</ul><p class="row"><a class="btn pri" href="/#ochish">Dastur oçiş</a><a class="btn" href="/savollar">Savollar</a></p></section>'
    ld = [org(), *({"@type": "Service", "name": n, "description": eski(a), "areaServed": "UZ", "provider": {"@id": f"{asos()}/#tashkilot"}, "url": f"{asos()}/xizmatlar#{i}"} for i, n, a, _ in XIZMAT)]
    return sahifa("Bug bounty, pentest va VDP xizmatlari O'zbekistonda | SHATS", "Saytingiz zaifligini hujumchidan oldin toping: bug bounty, VDP, pentest yoki 14 kunlik sprint. Hisobotlarni avval SHATS tekshiradi.", "/xizmatlar", ich, "Xizmatlar", ld)


def tadqiqotchilarga(request):
    ich = f'<h1>Tadqiqotçilarga</h1><p class="lead">Ruxsat berilgan saytlarda zaiflik qidiring, isbot bilan hisobot yuboring, mukofotni kompaniyadan oling.</p><section><h2>Qanday boşlanadi</h2><ol><li><b>Röyxatdan öting.</b> 16 yoşdan, şaxs tasdiği bilan.</li><li><b>Qoidalar testini topşiring.</b> Scope va çegaralar haqida.</li><li><b>Dastur tanlang.</b> Talab va manzillarni öqing.</li><li><b>Hisobot yuboring.</b> Qayerda, qanday takrorlanadi va nimaga ta’sir qiladi.</li><li><b>Tuzatişni qayta tekşiring.</b> Zaiflikni topgan odam tasdiqlaydi.</li></ol></section><section><h2>Yangi boşlovçimisiz?</h2><p>Avval SHATS CYBER da bepul darslar va lablardan öting. U yerdagi 3-daraja sertifikati köp dasturlarga yöl oçadi.</p><p class="row"><a class="btn pri" href="{e(settings.CYBER_URL)}/darslar">Darslardan boşlaş</a><a class="btn" href="/dasturlar">Dasturlar</a></p></section><section><h2>Qoidalar</h2><ul>{"".join(f"<li>{x}</li>" for x in TADQ)}</ul></section>'
    return sahifa("Bug bounty qanday boshlanadi: tadqiqotchilar uchun | SHATS", "Zaiflik topib mukofot olish yo'li: ro'yxatdan o'tish, qoidalar testi, dastur tanlash va hisobot yozish. Yangi boshlovchilar uchun bepul darslar.", "/tadqiqotchilarga", ich, "Tadqiqotçilarga", [org()])


def savollar(request):
    ich = "<h1>Köp beriladigan savollar</h1>" + "".join(f'<section style="margin-top:34px"><h2 style="font-size:25px">{q}</h2><p>{a}</p></section>' for q, a in SAVOL)
    return sahifa("Bug bounty nima? Savollar va javoblar | SHATS Bug Bounty", "Bug bounty nima, pentestdan farqi, scope, mukofotni kim to'laydi va kim qatnasha oladi. O'zbek tilida qisqa javoblar.", "/savollar", ich, "Savollar", [org(), {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": eski(q), "acceptedAnswer": {"@type": "Answer", "text": eski(a)}} for q, a in SAVOL]}])


def qoidalar(request):
    ich = f'<h1>Qoidalar va nizolar</h1><section><h2>Tadqiqotçi</h2><ul>{"".join(f"<li>{x}</li>" for x in TADQ)}</ul></section><section><h2>Kompaniya</h2><ul>{"".join(f"<li>{x}</li>" for x in KOMP)}</ul></section><section><h2>Nizo qanday hal qilinadi</h2><p>Tadqiqotçi rad yoki dublikat qaroriga e’tiroz bildirsa, hisobotni oldingi qarorda qatnaşmagan mutaxassis köradi. Dublikat bölsa, asl hisobot sanasi körsatiladi. Natija izohi bilan ikkala tomonga yoziladi.</p><p class="row"><a class="btn" href="/#qoidalar">Töliq qoidalar</a></p></section>'
    return sahifa("Bug bounty qoidalari: tadqiqotchi va kompaniya | SHATS", "Tadqiqotchi nimaga haqli, kompaniya nimaga majbur, dublikat va rad etilgan hisobot bo'yicha nizo qanday hal qilinadi.", "/qoidalar", ich, "Qoidalar", [org()])


def robots(request):
    return HttpResponse(f"User-agent: *\nDisallow: /api/\nDisallow: /admin/\n\nSitemap: {asos()}/sitemap.xml\n", content_type="text/plain; charset=utf-8")


def xarita(request):
    u = asos()
    L = [(p, SANA) for p in ("/", *(m[0] for m in MENYU))] + [(yoli(p), max(p.created.date().isoformat(), SANA)) for p in ochiq()]
    return HttpResponse('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(f"<url><loc>{u}{e(p)}</loc><lastmod>{d}</lastmod></url>" for p, d in L) + "\n</urlset>\n", content_type="application/xml; charset=utf-8")


def topilmadi(request, exception=None):
    return sahifa("Sahifa topilmadi | SHATS Bug Bounty", "Bunday sahifa yo'q", "/", '<h1>Sahifa topilmadi</h1><p class="lead">Manzil özgargan yoki xato yozilgan bölişi mumkin.</p><p class="row"><a class="btn pri" href="/dasturlar">Dasturlar</a><a class="btn" href="/">Boş sahifa</a></p>', yopiq=True, status=404)


def bosh_sahifa(html):
    """Ilova qobiğiga meta va JavaScriptsiz ham öqiladigan matn qöşadi."""
    u = asos()
    m = bosh("SHATS Bug Bounty: O'zbekistonda bug bounty platformasi", "Kompaniya dastur ochadi, tadqiqotchi zaiflik topadi, SHATS tekshiradi va to'lovgacha olib boradi. Bug bounty, pentest va VDP o'zbek tilida.", "/", [org(), {"@type": "WebSite", "@id": f"{u}/#sayt", "url": f"{u}/", "name": NOM, "inLanguage": "uz", "publisher": {"@id": f"{u}/#tashkilot"}}])
    html = re.sub(r"<title>.*?</title>", lambda _: m, html, count=1)
    ich = '<div class="band"><div class="in"><h1>Zaif joyni hujumçidan oldin toping.</h1><p>Kompaniya dastur oçadi, tadqiqotçi zaiflik topadi, SHATS tekşiradi va tölovgaça olib boradi.</p><p class="row">' + "".join(f'<a href="{p}">{n}</a>' for p, n in MENYU) + "</p>" + "".join(f"<h2>{n}</h2><p>{a}</p>" for _, n, a, _b in XIZMAT) + "</div></div>"
    html = html.replace('<main id="app"></main>', f'<main id="app">{ich}</main>', 1)
    return html.replace('<a href="#dasturlar">Dasturlar</a>', '<a href="#dasturlar">Dasturlar</a><a href="/tadqiqotchilarga">Tadqiqotçilarga</a><a href="/savollar">Savollar</a>', 1)
