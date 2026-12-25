import io, re, tempfile, time
from datetime import date
from pathlib import Path
from unittest import mock
import pyotp
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image
from . import identity
from .models import Company, Identity, IdentityView, Pending, Telegram, User
from .rules import QUESTIONS

PW = "töq-sariq-Çoynak-77"
PII = {"surname": "Aliyev", "first_name": "Ali", "dob": "2000-05-17", "phone": "+998 90 123 45 67", "telegram": "@ali_test"}
NEW = {**PII, "kind": "boshlovchi", "email": "ali@mail.example", "password": PW, "terms": True, "handle": "ali_01", "skills": ["Veb"]}
CO = {**PII, "kind": "kompaniya", "email": "it@bozor.uz", "password": PW, "terms": True, "name": "Bozor", "domain": "https://www.bozor.uz/x", "tin": "123456789", "position": "CTO"}


TMP = tempfile.mkdtemp()


def jpg(w=640, h=480, name="a.jpg"):
    b = io.BytesIO()
    ex = Image.Exif()
    ex[0x010E] = "maxfiy-izoh"
    Image.new("RGB", (w, h), "#89a").save(b, "JPEG", exif=ex)
    return SimpleUploadedFile(name, b.getvalue(), "image/jpeg")


@override_settings(BOT_TOKEN="", PRIVATE_ROOT=Path(TMP))
class AuthTests(TestCase):
    def setUp(self):
        cache.clear()

    def post(self, url, data=None, c=None):
        return (c or self.client).post(f"/api/auth/{url}/", data or {}, content_type="application/json")

    def code(self):
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].body)[1]

    def join(self, data, c=None):
        self.assertEqual(self.post("register", data, c).status_code, 201)
        return self.post("verify", {"code": self.code()}, c)

    def test_newcomer_flow(self):
        r = self.join(NEW).json()["user"]
        self.assertEqual((r["role"], r["level"], r["rules"]), ("t", "new", False))
        self.assertEqual(self.post("rules", {"answers": [0] * 5}).json()["wrong"], [0, 2, 3])
        self.assertNotIn("a", self.client.get("/api/auth/rules/").json()["questions"][0])
        self.assertEqual(self.post("rules", {"answers": [q[2] for q in QUESTIONS]}).json()["wrong"], [])
        self.assertTrue(self.client.get("/api/auth/me/").json()["user"]["rules"])

    def test_fix_email(self):
        self.assertEqual(self.client.get("/api/auth/pending/").json()["email"], "")
        self.assertEqual(self.post("pending", {"email": "a@b.uz"}).status_code, 400)
        self.post("register", {**NEW, "email": "xato@mail.example"})
        old = self.code()
        self.assertEqual(self.client.get("/api/auth/pending/").json()["email"], "xato@mail.example")
        self.assertIn("email", self.post("pending", {"email": "yoq"}).json()["errors"])
        self.assertIn("email", self.post("pending", {"email": ["a"]}).json()["errors"])
        self.assertEqual(self.post("pending", {"email": " Ali@Mail.example "}).json()["email"], "ali@mail.example")
        self.assertEqual(mail.outbox[-1].to, ["ali@mail.example"])
        new = self.code()
        if old != new:
            self.assertEqual(self.post("verify", {"code": old}).status_code, 400)
        self.assertEqual(self.post("verify", {"code": new}).json()["user"]["email"], "ali@mail.example")
        # Band email: javob bir xil, kod esa yuborilmaydi
        c = Client()
        self.post("register", {**NEW, "email": "b@mail.example", "handle": "bek_01", "phone": "+998 90 123 45 68"}, c)
        r = self.post("pending", {"email": "ali@mail.example"}, c)
        self.assertEqual((r.status_code, r.json()), (200, {"email": "ali@mail.example"}))
        self.assertNotIn("Kodingiz", mail.outbox[-1].body)

    def test_fix_email_company(self):
        self.post("register", CO)
        self.assertIn("email", self.post("pending", {"email": "a@gmail.com"}).json()["errors"])
        self.assertEqual(self.post("pending", {"email": "a@boshqa.uz"}).status_code, 200)
        self.post("verify", {"code": self.code()})
        self.assertFalse(Company.objects.get().email_matches)

    def test_company(self):
        u = self.join(CO).json()["user"]
        self.assertEqual((u["role"], u["domain"], u["status"]), ("k", "bozor.uz", "pending"))
        self.assertTrue(Company.objects.get().email_matches)
        for k, v in {"email": "a@gmail.com", "tin": "12", "domain": "yöq"}.items():
            self.assertIn(k, self.post("register", {**CO, k: v}).json()["errors"])

    def test_role_cannot_be_chosen(self):
        self.join({**NEW, "role": "g", "is_staff": True, "is_superuser": True})
        u = User.objects.get()
        self.assertEqual((u.role, u.is_staff, u.is_superuser), ("t", False, False))
        self.assertEqual(self.post("register", {**NEW, "kind": "triager"}, Client()).status_code, 400)

    def test_no_user_before_verify_and_try_limit(self):
        self.post("register", NEW)
        good = self.code()
        self.assertEqual(User.objects.count(), 0)
        wrong = "000000" if good != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.post("verify", {"code": wrong}).status_code, 400)
        self.assertEqual(self.post("verify", {"code": good}).status_code, 400)

    def test_code_bound_to_session(self):
        a, b = Client(), Client()
        self.post("register", {**NEW, "handle": "hacker", "password": "Begona-parol-9911"}, a)
        self.post("register", NEW, b)
        code = self.code()
        self.assertEqual(self.post("verify", {"code": code}, a).status_code, 400)
        self.assertEqual(self.post("verify", {"code": code}, b).status_code, 200)
        self.assertTrue(User.objects.get().check_password(PW))
        self.assertEqual(Pending.objects.count(), 0)

    def test_no_enumeration(self):
        self.join(NEW)
        c = Client()
        x, y = self.post("register", {**NEW, "handle": "boshqa"}, c), self.post("register", {**NEW, "handle": "uchinchi", "email": "z@mail.example"}, Client())
        self.assertEqual((x.status_code, x.json()), (y.status_code, y.json()))
        self.assertIn("röyxatda bor", mail.outbox[-2].subject)
        self.assertEqual(self.post("reset", {"email": "yoq@mail.example"}, c).json(), self.post("reset", {"email": NEW["email"]}, c).json())

    def test_handle_and_password_rules(self):
        self.join(NEW)
        c = Client()
        for k, v in {"handle": "ALI_01", "password": "qisqa", "terms": False, "surname": "", "first_name": "1", "phone": "+7 900", "telegram": "a", "dob": "2020-01-01"}.items():
            cache.clear()
            self.assertIn(k, self.post("register", {**NEW, "email": "b@mail.example", "handle": "bek", k: v}, c).json()["errors"])

    def test_csrf_required(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post("login", {"email": "a@b.uz", "password": "x"}, c).status_code, 403)

    def test_login_throttle(self):
        codes = [self.post("login", {"email": NEW["email"], "password": "x"}).status_code for _ in range(11)]
        self.assertEqual((codes[0], codes[-1]), (400, 429))

    def test_reset_kills_sessions(self):
        self.join(NEW)
        c = Client()
        self.post("reset", {"email": NEW["email"]}, c)
        r = self.post("reset/confirm", {"email": NEW["email"], "code": self.code(), "password": "Yangi-uzun-parol-5"}, c)
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self.client.get("/api/auth/me/").json()["user"])
        self.assertEqual(self.post("login", {"email": NEW["email"], "password": "Yangi-uzun-parol-5"}, c).status_code, 200)

    def test_2fa(self):
        self.join(NEW)
        secret = self.post("2fa/setup").json()["secret"]
        self.assertNotIn(secret, User.objects.get().totp_secret)
        t, now = pyotp.TOTP(secret), time.time()
        rec = self.post("2fa/enable", {"code": t.at(now)}).json()["recovery"]
        c = Client()
        self.assertEqual(self.post("login", {"email": NEW["email"], "password": PW}, c).json(), {"next": "2fa"})
        self.assertIsNone(c.get("/api/auth/me/").json()["user"])
        self.assertEqual(self.post("login/2fa", {"code": t.at(now)}, c).status_code, 400)  # ishlatilgan kod
        with mock.patch("accounts.views.time.time", return_value=now + 60):
            self.assertEqual(self.post("login/2fa", {"code": t.at(now + 60)}, c).status_code, 200)
        for ok in (200, 400):  # zaxira kod faqat bir marta
            d = Client()
            self.post("login", {"email": NEW["email"], "password": PW}, d)
            self.assertEqual(self.post("login/2fa", {"code": rec[0]}, d).status_code, ok)

    def test_page(self):
        r = self.client.get("/")
        self.assertContains(r, 'name="shats-api"')
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])

    def test_admin_needs_2fa(self):
        u = User.objects.create_superuser("boss@shats.example", PW)
        self.client.force_login(u)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        User.objects.update(totp_enabled=True)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_age_limit(self):
        t = timezone.localdate()
        born = lambda y, d=0: date(t.year - y, t.month, min(t.day, 28)).isoformat() if not d else date.fromordinal(date(t.year - y, t.month, min(t.day, 28)).toordinal() + 30).isoformat()
        self.assertIn("dob", self.post("register", {**NEW, "dob": born(16, 1), "guardian": True}).json()["errors"])
        self.assertIn("guardian", self.post("register", {**NEW, "dob": born(16)}).json()["errors"])
        self.join({**NEW, "dob": born(16), "guardian": True})
        self.assertTrue(Identity.objects.get().minor)

    def ident(self, c=None, **kw):
        c = c or self.client
        c.get("/api/auth/identity/")
        return c.post("/api/auth/identity/", {"passport": "aa 1234567", "consent": "1", "face": jpg(), "passport_photo": jpg(), **kw})

    def test_identity(self):
        self.assertEqual(self.join(NEW).json()["user"]["identity"], "new")
        self.assertNotIn("Aliyev", Identity.objects.get().data)
        self.assertEqual(self.client.post("/api/auth/identity/", {}).status_code, 400)  # harakat so'ralmagan
        bads = {"passport": "123", "consent": "0", "face": jpg(100, 100), "passport_photo": SimpleUploadedFile("x.jpg", b"<svg>")}
        for k, v in bads.items():
            self.assertIn(k, self.ident(**{k: v}).json()["errors"])
        r = self.ident()
        self.assertEqual(r.json()["user"]["identity"], "pending")
        self.assertNotIn("1234567", r.content.decode())
        i = Identity.objects.get()
        raw = i.path("face").read_bytes()
        self.assertFalse(raw.startswith(b"\xff\xd8"))
        self.assertNotIn(b"maxfiy-izoh", identity.read(i, "face"))
        self.assertEqual(self.ident().status_code, 400)  # ikkinchi marta yuborib bo'lmaydi
        cache.clear()
        c = Client()
        self.join({**NEW, "email": "b@mail.example", "handle": "bek"}, c)
        self.assertIn("passport", self.ident(c).json()["errors"])  # bitta pasport, bitta hisob

    def test_admin_review(self):
        self.join(NEW)
        self.ident()
        i, a = Identity.objects.get(), Client()
        boss = User.objects.create_superuser("boss@shats.example", PW)
        User.objects.filter(pk=boss.pk).update(totp_enabled=True)
        a.force_login(User.objects.get(pk=boss.pk))
        url = f"/admin/accounts/identity/{i.pk}/change/"
        self.assertContains(a.get(url), "AA1234567")
        self.assertEqual(IdentityView.objects.get().staff_email, "boss@shats.example")
        self.assertNotContains(a.get("/admin/accounts/identity/"), "Aliyev")
        self.assertContains(a.post(url, {"status": "rejected", "reason": ""}), "Rad etiş sababini")
        a.post(url, {"status": "rejected", "reason": "Pasport xira"})
        self.assertFalse(i.path("face").exists())
        self.assertIn("xira", mail.outbox[-1].body)
        self.assertEqual(self.client.get("/api/auth/me/").json()["user"]["reason"], "Pasport xira")
        self.assertEqual(self.ident().status_code, 200)
        a.post(url, {"status": "approved", "reason": ""})
        self.assertTrue(i.path("face").exists())
        Identity.objects.update(decided_at=timezone.now() - timezone.timedelta(days=31))
        self.assertEqual(identity.purge(), 1)
        self.assertFalse(i.path("passport").exists())


SECRET = "s" * 32


@override_settings(BOT_TOKEN="1:test", BOT_USERNAME="shats_test_bot", BOT_SECRET=SECRET, PRIVATE_ROOT=Path(TMP))
class BotTests(AuthTests):
    """Bot yoqilganda ham barça oldingi testlar ötişi kerak (ident oldidan Telegram ulanadi)."""

    def setUp(self):
        super().setUp()
        p = mock.patch("accounts.bot.api")
        self.api = p.start()
        self.addCleanup(p.stop)

    def send(self, uid=555, secret=SECRET, username="ali_haqiqiy", chat="private", **msg):
        frm = {"id": uid, "is_bot": False, **({"username": username} if username else {})}
        r = self.client.post("/api/telegram/", {"update_id": 1, "message": {"chat": {"id": uid, "type": chat}, "from": frm, **msg}},
                             content_type="application/json", headers={"X-Telegram-Bot-Api-Secret-Token": secret})
        return r.status_code, (self.api.call_args.kwargs["text"] if self.api.called else "")

    def link(self, c=None, uid=555, **kw):
        r = self.post("telegram", kw, c)
        return r.json()["url"].split("start=")[1]

    def share(self, uid=555, phone="998901234567", owner=None, **kw):
        return self.send(uid, contact={"phone_number": phone, "user_id": owner or uid}, **kw)[1]

    def status(self, c=None):
        return (c or self.client).get("/api/auth/telegram/").json()

    def ident(self, c=None, **kw):
        if not self.status(c)["linked"]:
            uid = 900 + Telegram.objects.count()
            self.send(uid, text="/start " + self.link(c))
            self.share(uid)
        return super().ident(c, **kw)

    def test_link(self):
        self.assertFalse(self.join(NEW).json()["user"]["tg"])
        self.assertIn("Telegramni", AuthTests.ident(self).json()["errors"]["form"])
        text = self.send(text="/start " + self.link())[1]
        self.assertIn("al***@mail.example", text)
        self.assertIn("emas", self.share(owner=777))          # birovning kontakti
        self.assertFalse(self.status()["linked"])
        self.assertIn("mos emas", self.share(phone="998991112233"))
        self.assertEqual(self.status(), {"linked": False, "note": "phone"})
        self.assertIn("phone", self.post("telegram", {"phone": "+7 900"}).json()["errors"])
        self.send(text="/start " + self.link(phone="+998 99 111 22 33"))
        self.assertIn("username", self.share(phone="+998991112233", username=None))
        self.assertIn("Tayyor", self.share(phone="+998991112233"))
        self.assertEqual(self.status()["linked"], True)
        self.assertEqual(identity.unseal(Identity.objects.get().data)["telegram"], "@ali_haqiqiy")
        self.assertEqual(self.post("telegram").status_code, 400)

    def test_token_is_single_use(self):
        self.join(NEW)
        raw = self.link()
        self.send(555, text="/start " + raw)
        self.assertIn("eskirgan", self.send(666, text="/start " + raw)[1])
        self.assertIn("eskirgan", self.share(666))
        new = self.link()
        self.assertIn("eskirgan", self.send(555, text="/start " + raw)[1])
        with mock.patch("accounts.bot.timezone.now", return_value=timezone.now() + timezone.timedelta(minutes=11)):
            self.assertIn("eskirgan", self.send(555, text="/start " + new)[1])

    def test_one_telegram_one_account(self):
        self.join(NEW)
        self.send(text="/start " + self.link())
        self.share()
        c = Client()
        self.join({**NEW, "email": "b@mail.example", "handle": "bek"}, c)
        self.send(text="/start " + self.link(c))
        self.assertIn("boşqa", self.share())
        self.assertFalse(self.status(c)["linked"])

    def test_webhook_guard(self):
        self.assertEqual(self.send(secret="x", text="/start")[0], 403)
        self.assertFalse(self.api.called)
        self.send(chat="group", text="/start")
        self.assertFalse(self.api.called)
        self.assertEqual(self.send(text="salom")[0], 200)
        r = self.client.post("/api/telegram/", "{", content_type="application/json", headers={"X-Telegram-Bot-Api-Secret-Token": SECRET})
        self.assertEqual(r.status_code, 200)
