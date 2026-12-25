import base64, io, tempfile
from pathlib import Path
from unittest import mock
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image
from accounts.models import Credential, Company, CyberLink, Identity, Researcher, User
from . import logic
from .models import Ledger, Program, Report

b = io.BytesIO()
Image.new("RGB", (300, 200), "#abc").save(b, "JPEG")
PIC = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
REP = {"type": "XSS", "title": "Izohlardagi saqlangan XSS admin panelida", "asset": "https://app.bozor.uz/izoh/1", "steps": "1. a\n2. b\n3. c yuboring",
       "impact": "Admin sessiyasida kod işlaydi", "rec": "Ekranlaş", "v": "NLLRCLLN", "img": [PIC]}
PRG = {"n": "Bozor", "k": "Savdo", "w": "Dökon ilovasi", "ty": "bb", "priv": 0, "in": ["*.bozor.uz"], "out": ["blog.bozor.uz"], "r": [1, 2, 3, 5], "budget": 100}


def who(kind, name, level="pro", ok=True):
    u = User.objects.create(email=f"{name}@x.uz", role=kind)
    Identity.objects.create(user=u, data="", status="approved" if ok else "pending")
    if kind == "t":
        Researcher.objects.create(user=u, handle=name, level=level, rules_passed_at=timezone.now())
        Credential.objects.create(user=u, kind="c", title="CYBER", number=name, issued="2026-01-01", level=4, status="approved")
        CyberLink.objects.create(user=u, uid=u.pk, level=4)
    if kind == "k":
        Company.objects.create(owner=u, name=name, domain="bozor.uz", tin="1" * 9, position="x", status="approved")
    c = Client()
    c.force_login(u)
    return c


@override_settings(PRIVATE_ROOT=Path(tempfile.mkdtemp()))
class Flow(TestCase):
    def setUp(self):
        cache.clear()
        self.co, self.co2 = who("k", "Bozor"), who("k", "Raqib")
        self.ali, self.vali, self.new = who("t", "ali"), who("t", "vali"), who("t", "yangi_bola", "new")
        self.g, self.g2 = who("g", "tri1"), who("g", "tri2")

    def do(self, c, url, data=None, code=200):
        r = c.post(f"/api/{url}/", data or {}, content_type="application/json")
        self.assertEqual(r.status_code, code, r.content[:300])
        return r.json()

    def st(self, c):
        return c.get("/api/state/").json()

    def program(self, **kw):
        pid = self.do(self.co, "program", {**PRG, **kw})["id"]
        with mock.patch("bounty.views.txt", return_value={"shats-verify=" + Program.objects.get(pk=pid).dns_token}):
            self.do(self.co, f"program/{pid}/verify")
        return pid

    def test_dns_gate(self):
        pid = self.do(self.co, "program", PRG)["id"]
        self.assertEqual(self.st(self.ali)["progs"], [])
        with mock.patch("bounty.views.txt", return_value={"boshqa"}) as t:
            self.do(self.co, f"program/{pid}/verify", code=400)
            t.assert_called_with("_shats.bozor.uz")
        self.do(self.ali, "report", {**REP, "p": pid}, 400)
        self.do(self.co2, f"program/{pid}/verify", code=400)
        for bad in ({"in": ["*"]}, {"in": ["a b.uz"]}, {"r": [5, 1, 1, 1]}, {"budget": 1}, {"ty": "x"}, {"in": []}, {"in": "x"}, {"r": [True, 2, 3, 4]}):
            self.do(self.co, "program", {**PRG, **bad}, 400)
        self.do(self.ali, "program", PRG, 400)

    def test_full_flow(self):
        pid = self.program()
        rid = self.do(self.ali, "report", {**REP, "p": pid, "co": {"n": "vali", "p": 30}})["id"]
        self.assertEqual(self.st(self.co)["reports"], [])  # triagedan oldin kompaniya ko'rmaydi
        self.do(self.co, f"report/{rid}/msg", {"text": "x"}, 400)
        self.do(self.ali, f"report/{rid}/decide", {"to": "ok", "text": "salom", "reward": 9}, 400)
        self.do(self.g, f"report/{rid}/decide", {"to": "ok", "text": "Tasdiqlandi", "reward": -5}, 400)
        self.do(self.g, f"report/{rid}/decide", {"to": "ok", "text": "Tasdiqlandi", "reward": 1000})
        self.assertEqual(len(self.st(self.co)["reports"]), 1)
        self.assertEqual(self.st(self.co2)["reports"], [])
        for c in (self.co2, self.ali, self.g):
            self.do(c, f"report/{rid}/pay", code=400)
        self.do(self.co, f"report/{rid}/pay")
        self.do(self.co, f"report/{rid}/pay", code=400)
        self.do(self.co, f"report/{rid}/own", {"dev": "Aziz", "due": "2027-01-05"})
        self.do(self.co, f"report/{rid}/fix")
        self.do(self.vali, f"report/{rid}/good", code=400)
        s = self.do(self.ali, f"report/{rid}/good")["state"]
        self.assertEqual((s["users"]["ali"]["paid"][0], s["users"]["vali"]["paid"][0]), (700, 300))
        self.assertEqual(s["reports"][0]["st"], "yopildi")

    def test_visibility(self):
        rid = self.do(self.ali, "report", {**REP, "p": self.program()})["id"]
        shot = self.st(self.ali)["reports"][0]["img"][0]
        self.assertEqual(self.ali.get(shot).content[:2], b"\xff\xd8")
        for c in (self.new, self.co, self.co2):
            self.assertEqual(c.get(shot).status_code, 404)
            self.assertNotIn("saqlangan XSS", c.get("/api/state/").content.decode())
        anon = Client().get("/api/state/")
        self.assertNotIn("saqlangan XSS", anon.content.decode())
        self.assertEqual(Client().get(shot).status_code, 401)
        self.do(self.vali, f"report/{rid}/msg", {"text": "x"}, 400)

    def test_report_rules(self):
        pid = self.program()
        bads = [{"asset": "blog.bozor.uz/x"}, {"asset": "salom"}, {"v": "XXXXXXXX"}, {"type": "x"}, {"steps": "karta 8600 1234 1234 1234 bor"},
                {"img": ["data:text/html;base64,AAAA"]}, {"img": [PIC] * 4}, {"p": "999"}, {"p": "1 or 1"}, {"co": {"n": "yoq", "p": 5}}, {"title": 5}]
        for x in bads:
            self.do(self.ali, "report", {**REP, "p": pid, **x}, 400)
        self.do(who("t", "tekshirilmagan", ok=False), "report", {**REP, "p": pid}, 400)
        self.assertEqual(Report.objects.count(), 0)

    def test_private(self):
        pid = self.program(priv=1)
        self.assertEqual(self.st(self.ali)["progs"][0]["in"], [])
        self.do(self.ali, "report", {**REP, "p": pid}, 400)
        self.do(self.new, f"program/{pid}/ask")  # CYBER sertifikati bor: birinçi hisobot şarti yöq
        self.do(self.co, f"invite/{self.st(self.co)['reqs'][0]['id']}/no")
        CyberLink.objects.filter(user__researcher__handle="yangi_bola").delete()
        self.do(self.new, f"program/{pid}/ask", code=400)
        self.do(self.ali, f"program/{pid}/ask")
        q = self.st(self.co)["reqs"][0]
        self.do(self.co2, f"invite/{q['id']}/ok", code=400)
        self.do(self.co, f"invite/{q['id']}/ok")
        self.assertEqual(self.st(self.ali)["progs"][0]["in"], ["*.bozor.uz"])
        self.do(self.ali, "report", {**REP, "p": pid})

    def test_duplicate_dispute_ledger(self):
        pid = self.program()
        a, c = self.do(self.ali, "report", {**REP, "p": pid})["id"], self.do(self.vali, "report", {**REP, "p": pid})["id"]
        self.do(self.g, f"report/{a}/decide", {"to": "dup", "text": "dublikat", "dup": c}, 400)  # keyingisi asl bo'lolmaydi
        self.do(self.g, f"report/{c}/decide", {"to": "dup", "text": "dublikat", "dup": a})
        self.do(self.vali, f"report/{c}/arb")
        self.do(self.g, f"report/{c}/decide", {"to": "rad", "text": "yana rad"}, 400)
        self.do(self.g2, f"report/{c}/decide", {"to": "rad", "text": "yana rad"})
        self.do(self.vali, f"report/{c}/arb", code=400)
        prev = "0"
        for x in Ledger.objects.order_by("pk"):
            r = x.report
            self.assertEqual(x.fp, logic.sha(logic.canon(r, x.nonce, r.author.researcher.handle)))
            prev = logic.sha(prev + x.fp)
            self.assertEqual(x.chain, prev)

    def test_cvss(self):
        for v, s in {"NLNNUHHH": 9.8, "NLLNUHNN": 6.5, "NLNRCLLN": 6.1, "NLLNCHNN": 7.7, "PHHRUNNN": 0, "NLNNCHHH": 10}.items():
            self.assertEqual(logic.cvss(v), s)

    def test_need_and_pick(self):
        """Talab va tanlaş: past daraja scope'ni körmaydi, ariza ham yubora olmaydi."""
        self.do(self.co, "program", {**PRG, "need": 2}, 400)
        self.do(self.co, "program", {**PRG, "need": True}, 400)
        pid = self.program(need=5)
        see = lambda c: self.st(c)["progs"][0]
        self.assertEqual((see(self.ali)["fit"], see(self.ali)["in"]), (0, []))
        self.assertEqual(Client().get("/api/state/").json()["progs"][0]["in"], [])
        self.assertIn("5-daraja", self.do(self.ali, "report", {**REP, "p": pid}, 400)["errors"]["form"])
        CyberLink.objects.filter(user__researcher__handle="ali").update(level=5)
        self.assertEqual(see(self.ali)["in"], ["*.bozor.uz"])
        # oçiq dastur, lekin iştirokçini kompaniya tanlaydi
        self.do(self.co2, f"program/{pid}/rule", {"need": 0, "pick": True}, 400)
        self.do(self.co, f"program/{pid}/rule", {"need": 4, "pick": True})
        self.assertEqual(see(self.ali)["in"], [])
        self.do(self.ali, "report", {**REP, "p": pid}, 400)
        CyberLink.objects.filter(user__researcher__handle="yangi_bola").update(level=3)
        self.assertIn("4-daraja", self.do(self.new, f"program/{pid}/ask", code=400)["errors"]["form"])
        self.do(self.ali, f"program/{pid}/ask")
        self.assertEqual(self.st(self.co)["reqs"][0]["u"], "ali")
        self.do(self.co, f"program/{pid}/offer", {"u": "ali"})  # soragan odamni taklif qiliş = ruxsat
        self.assertEqual(see(self.ali)["in"], ["*.bozor.uz"])
        # taklif: tadqiqotçi rozi bölgunça yopiq
        self.do(self.co2, f"program/{pid}/offer", {"u": "vali"}, 400)
        self.do(self.co, f"program/{pid}/offer", {"u": "yangi_bola"}, 400)
        self.do(self.co, f"program/{pid}/offer", {"u": "vali"})
        o = self.st(self.vali)["offers"][0]["id"]
        self.assertEqual(see(self.vali)["in"], [])
        for c in (self.co, self.ali, self.co2):
            self.do(c, f"invite/{o}/ok", code=400)
        self.do(self.vali, f"invite/{o}/ok")
        self.do(self.vali, "report", {**REP, "p": pid})
        self.do(self.co, f"invite/{o}/no")
        self.do(self.vali, "report", {**REP, "p": pid}, 400)

    def test_no_certificate(self):
        """Hammaga oçiq dastur sertifikatsiz ham işlaydi, qolganlari yöq."""
        Credential.objects.filter(user__researcher__handle="vali").delete()
        CyberLink.objects.filter(user__researcher__handle="vali").delete()
        a, b = self.program(need=0), self.program(need=1)
        self.do(self.vali, "report", {**REP, "p": a})
        self.assertIn("sertifikat", self.do(self.vali, "report", {**REP, "p": b}, 400)["errors"]["form"])

    def test_talent(self):
        """Tanlaş röyxati: faqat tasdiqlangan kompaniyaga, yuqori daraja oldinda, şaxsiy ma'lumotsiz."""
        CyberLink.objects.filter(user__researcher__handle="vali").update(level=5, profile={"xp": 900, "labs": ["Devor"]})
        Credential.objects.filter(user__researcher__handle="yangi_bola").delete()
        CyberLink.objects.filter(user__researcher__handle="yangi_bola").delete()
        names = lambda q="", c=self.co: [x["u"] for x in c.get("/api/people/?" + q).json()["rows"]]
        self.assertEqual(names(), ["vali", "ali", "yangi_bola"])
        self.assertEqual((names("need=5"), names("need=0"), names("need=1"), names("q=AL")), (["vali"], ["yangi_bola"], ["vali", "ali"], ["vali", "ali"]))
        self.assertEqual(self.ali.get("/api/people/").status_code, 403)
        Company.objects.filter(name="Raqib").update(status="pending")
        self.assertEqual(self.co2.get("/api/people/").status_code, 403)
        with mock.patch("accounts.credential.cyber", return_value=None):
            d = self.co.get("/api/person/vali/").json()
        self.assertEqual((d["level"], d["cyber"]["labs"]), (5, ["Devor"]))
        self.assertNotIn("x.uz", str(d))
        self.assertEqual(self.ali.get("/api/person/vali/").json(), {"closed": True})
        self.assertEqual(Client().get("/api/person/vali/").status_code, 401)
        u = self.st(self.ali)["users"]
        self.assertEqual((u["vali"]["pts"], u["ali"]["bonus"]), ([300, 0, 0], 200))
