import io, tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image
from . import credential
from .crypto import seal
from .models import Credential, CyberLink, Identity, Issuer, Researcher, StaffLog, User

ANS = {"uid": 20007, "level": 4, "name": "Ali Aliyev", "code": "SC-2026-4-00012-ABC234", "date": "2026-12-01", "expires": "2099-12-01"}


def photo(w=900, h=640):
    b = io.BytesIO()
    Image.new("RGB", (w, h), "#fff").save(b, "JPEG")
    return SimpleUploadedFile("s.jpg", b.getvalue(), "image/jpeg")


@override_settings(PRIVATE_ROOT=Path(tempfile.mkdtemp()), DEBUG=False, BOT_TOKEN="")
class CertTests(TestCase):
    def setUp(self):
        cache.clear()
        self.ali, self.vali = self.man("ali"), self.man("vali")
        self.boss = Client()
        self.boss.force_login(User.objects.create_superuser("boss@x.uz", "x", totp_enabled=True))
        self.offsec = Issuer.objects.get(name__startswith="OffSec")

    def man(self, n):
        u = User.objects.create(email=f"{n}@x.uz")
        Researcher.objects.create(user=u, handle=n, level="new")
        Identity.objects.create(user=u, data=seal({"surname": "Aliyev", "first_name": "Ali"}), status="pending")
        c = Client()
        c.force_login(u)
        return c

    def cyber(self, c, ans, code="SC-2026-4-00012-ABC234"):
        cache.clear()
        with mock.patch.object(credential, "cyber", side_effect=lambda timeout=8, **d: ans if d["action"] == "cert" else {"ok": True}):
            return c.post("/api/auth/certificate/", {"cyber": code}, content_type="application/json")

    def paper(self, c, **x):
        cache.clear()
        d = {"kind": "x", "mode": "imtihon", "issuer": str(self.offsec.pk), "title": "OSCP", "number": "OS-12345", "issued": "2025-03-01", "url": "https://www.credential.net/x", "photo": photo(), **x}
        return c.post("/api/auth/certificate/", {k: v for k, v in d.items() if v is not None})

    def admin(self, url, data=None, code=200, c=None):
        with self.captureOnCommitCallbacks(execute=True):
            r = (c or self.boss).post(f"/api/admin/{url}/", data or {}, content_type="application/json")
        self.assertEqual(r.status_code, code, r.content[:300])
        return r.json()

    def test_cyber(self):
        """Raqam bilan ulaş: ism hujjatga mos, bitta CYBER hisobi bitta odamga."""
        self.assertIn("form", self.cyber(self.ali, None).json()["errors"])
        self.assertIn("topilmadi", self.cyber(self.ali, {"error": "Sertifikat topilmadi"}).json()["errors"]["code"])
        self.assertIn("code", self.cyber(self.ali, ANS, "qisqa").json()["errors"])
        self.assertIn("3-daraja", self.cyber(self.ali, {**ANS, "level": 2}).json()["errors"]["code"])
        u = self.cyber(self.ali, ANS).json()["user"]
        self.assertEqual((u["certs"][0]["status"], u["cy"], u["cert_ok"], u["cert_done"]), ("approved", 4, True, False))
        self.assertIn("kiritilgan", self.cyber(self.ali, ANS).json()["errors"]["code"])
        self.assertIn("boşqa hisobga", self.cyber(self.vali, ANS, "SC-2026-5-00013-ABC234").json()["errors"]["code"])
        # ikkinçi, yuqoriroq daraja: ikkalasi ham turadi. Boşqa SHATS ID niki ötmaydi
        self.assertIn("code", self.cyber(self.ali, {**ANS, "uid": 20099, "code": "SC-2026-5-00077-ABC234"}, "SC-2026-5-00077-ABC234").json()["errors"])
        u = self.cyber(self.ali, {**ANS, "level": 5, "code": "SC-2026-5-00013-ABC234"}, "SC-2026-5-00013-ABC234").json()["user"]
        self.assertEqual((u["cy"], [c["level"] for c in u["certs"]]), (5, [5, 4]))
        self.ali.post("/api/auth/certificate/", {"remove": str(u["certs"][0]["id"])}, content_type="application/json")
        self.assertEqual(CyberLink.objects.get().level, 4)
        self.vali.post("/api/auth/certificate/", {"remove": str(u["certs"][1]["id"])}, content_type="application/json")
        self.assertEqual(Credential.objects.count(), 1)

    def test_cyber_other_name(self):
        """Begona ismli sertifikat admin tekşiruviga tuşadi va haqiqiy egasini töxtatib qöymaydi."""
        u = self.cyber(self.ali, {**ANS, "name": "Olim Karimov"}).json()["user"]
        self.assertEqual((u["certs"][0]["status"], u["certs"][0]["name_ok"], u["cy"]), ("pending", False, 0))
        self.assertEqual(self.cyber(self.vali, ANS).json()["user"]["cy"], 4)
        with mock.patch.object(credential, "cyber", return_value=None):
            self.admin(f"cert/{Credential.objects.get(status='pending').pk}/approve", code=400)

    def test_none(self):
        """Ikkala savolga ham javob beriladi: sertifikat yoki «yöq»."""
        say = lambda x: self.ali.post("/api/auth/certificate/", {"none": x}, content_type="application/json")
        self.assertEqual(say("x").status_code, 400)
        self.assertFalse(say("paper").json()["user"]["cert_done"])
        self.assertTrue(say("cyber").json()["user"]["cert_done"])
        u = self.cyber(self.ali, ANS).json()["user"]
        self.assertEqual((u["no_cyber"], u["no_paper"], u["cert_done"]), (False, True, True))
        self.assertIn("form", say("cyber").json()["errors"])

    def test_recheck(self):
        num = "SC-2026-4-00012-ABC234"
        self.cyber(self.ali, {**ANS, "code": num}, num)
        ok = {"ok": True, "profile": {"xp": 7}, "certs": [{"code": num, "level": 4, "date": "2026-12-01", "expires": "2099-12-02"}]}
        for ans, st, link in ((None, "approved", 1), (ok, "approved", 1), ({"ok": False}, "rejected", 0)):
            with mock.patch.object(credential, "cyber", return_value=ans):
                credential.recheck()
            self.assertEqual((Credential.objects.get().status, CyberLink.objects.count()), (st, link))
            if ans is ok:
                self.assertEqual((CyberLink.objects.get().profile, Credential.objects.get().expires.isoformat()), ({"xp": 7}, "2099-12-02"))
        self.assertEqual(self.cyber(self.vali, ANS).status_code, 200)

    def test_pdf(self):
        """PDF rasmga aylantirib saqlanadi, boşqa fayl turlari ötmaydi."""
        b = io.BytesIO()
        Image.new("RGB", (900, 640), "#eef").save(b, "PDF")
        self.assertEqual(self.paper(self.ali, photo=SimpleUploadedFile("s.pdf", b.getvalue(), "application/pdf")).status_code, 200)
        self.assertEqual(credential.image(Credential.objects.get())[:2], b"\xff\xd8")
        for n, raw in (("s.pdf", b"%PDF-1.7 buzuq"), ("s.docx", b"PK\x03\x04"), ("s.jpg", b"MZ\x90"), ("s.pdf", b"<html>")):
            self.assertIn("photo", self.paper(self.ali, number=f"X-{n}-1", photo=SimpleUploadedFile(n, raw)).json()["errors"])

    def test_expiry(self):
        past, soon = (timezone.localdate() + timedelta(days=n) for n in (-1, 5))
        self.assertIn("tugagan", self.paper(self.ali, expires=past.isoformat()).json()["errors"]["expires"])
        self.assertEqual(self.paper(self.ali, expires=soon.isoformat()).status_code, 200)
        self.admin(f"cert/{Credential.objects.get().pk}/approve")
        credential.recheck()
        self.assertEqual(Credential.objects.get().status, "approved")
        Credential.objects.update(expires=past)
        self.assertEqual(credential.recheck(), 1)
        self.assertEqual(Credential.objects.get().status, "rejected")
        self.assertEqual(self.cyber(self.vali, ANS).json()["user"]["certs"][0]["expires"], "2099-12-01")

    def test_paper_rules(self):
        e = lambda **x: self.paper(self.ali, **x).json().get("errors", {})
        self.assertIn("Onlayn", e(mode="onlayn")["mode"])
        self.assertIn("mode", e(mode=None))
        self.assertIn("issuer", e(issuer=""))
        self.assertIn("issuer", e(issuer="999"))
        self.assertIn("issuer", e(kind="m"))  # xalqaro tashkilot mahalliy deb o'tmaydi
        self.assertIn("url", e(url=""))
        self.assertIn("url", e(url="javascript:alert(1)"))
        self.assertIn("url", e(url="http://x.uz"))
        self.assertIn("issued", e(issued=(timezone.localdate() + timedelta(days=2)).isoformat()))
        self.assertIn("photo", e(photo=SimpleUploadedFile("a.jpg", b"<svg onload=1>")))
        self.assertIn("photo", e(photo=None))
        self.assertEqual(set(e(kind="m", issuer="", url="")), {"center", "center_place", "center_phone"})
        self.assertEqual(Credential.objects.count(), 0)
        self.assertEqual(self.paper(self.ali).json()["user"]["certs"][0]["status"], "pending")
        self.assertIn("form", e())
        self.assertIn("avval kiritilgan", self.paper(self.vali, number="os 12345").json()["errors"]["form"])

    def test_admin(self):
        self.paper(self.ali, kind="m", issuer="", url="", center="Yangi markaz", center_place="Toşkent, Çilonzor", center_phone="+998 71 200 00 00")
        pk = Credential.objects.get().pk
        self.assertEqual(self.ali.get("/api/admin/certs/").status_code, 403)
        self.admin(f"cert/{pk}/open", code=403, c=self.ali)
        d = self.admin(f"cert/{pk}/open")
        self.assertEqual((d["person"], d["listed"]), ("Aliyev Ali", False))
        self.assertTrue(d["img"].startswith("data:image/jpeg"))
        self.assertNotIn(b"JFIF", Credential.objects.get().path.read_bytes())
        self.admin(f"cert/{pk}/reject", {"reason": "x"}, 400)
        self.admin(f"cert/{pk}/list")
        self.assertTrue(Issuer.objects.filter(name="Yangi markaz", kind="m").exists())
        self.admin(f"cert/{pk}/approve", code=400)
        self.admin(f"cert/{pk}/reject", {"reason": "Markaz tasdiqlamadi"})
        c = Credential.objects.get()
        self.assertFalse(c.path.exists())
        self.assertIsNone(c.unique)
        self.assertEqual(self.paper(self.ali).status_code, 200)
        self.assertEqual(StaffLog.objects.count(), 3)
        self.admin("issuers", {"name": "OffSec (OSCP, OSWE, OSEP)", "kind": "x", "place": "offsec.com"}, 400)
        self.admin("issuers", {"name": "IT Park markazi", "kind": "m", "place": "Toşkent"})
        self.admin(f"issuer/{self.offsec.pk}/toggle")
        self.assertIn("issuer", self.paper(self.vali).json()["errors"])
