import tempfile, time
from pathlib import Path
from unittest import mock
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from accounts.crypto import seal
from accounts import bot
from accounts.models import Company, Identity, IdentityView, StaffLog, Telegram, User
from accounts.identity import _write, submit
from .models import Program, Report
from .tests import PRG, who

DATA = {"surname": "Aliyev", "first_name": "Ali", "dob": "2000-01-02", "phone": "+998 90 123 45 67", "telegram": "@ali_t", "passport": "AA1234567"}


@override_settings(PRIVATE_ROOT=Path(tempfile.mkdtemp()), DEBUG=False)
class StaffTests(TestCase):
    def setUp(self):
        cache.clear()
        self.boss = User.objects.create_superuser("boss@x.uz", "x", totp_enabled=True)
        self.a = Client()
        self.a.force_login(self.boss)

    def do(self, url, data=None, code=200, c=None):
        with self.captureOnCommitCallbacks(execute=True):
            r = (c or self.a).post(f"/api/admin/{url}/", data or {}, content_type="application/json")
        self.assertEqual(r.status_code, code, r.content[:300])
        return r.json()

    def get(self, url, c=None):
        return (c or self.a).get(f"/api/admin/{url}")

    def pending(self, name, kind="t"):
        who(kind, name, ok=False)
        i = Identity.objects.get(user__email=f"{name}@x.uz")
        i.data, i.submitted_at = seal(DATA), timezone.now()
        i.save()
        _write(i.path("face"), b"yuz")
        _write(i.path("passport"), b"hujjat")
        return i

    def test_only_admin_with_2fa(self):
        i = self.pending("ali")
        weak = User.objects.create_superuser("weak@x.uz", "x")
        w = Client()
        w.force_login(weak)
        half = who("g", "yarim")
        User.objects.filter(email="yarim@x.uz").update(is_staff=True, totp_enabled=True)
        for c in (Client(), who("t", "t1"), who("k", "k1"), half, w):
            for u in ("overview/", "identities/", "companies/", "users/", "programs/", "journal/"):
                self.assertIn(self.get(u, c).status_code, (401, 403))
            for u in (f"identity/{i.pk}/open", f"identity/{i.pk}/approve", f"user/{i.user_id}/block"):
                self.assertIn(c.post(f"/api/admin/{u}/", {"reason": "sabab bor"}, content_type="application/json").status_code, (401, 403))
        self.assertEqual(IdentityView.objects.count(), 0)

    def test_identity(self):
        i, j = self.pending("ali"), self.pending("vali")
        r = self.get("identities/")
        self.assertEqual([x["id"] for x in r.json()["rows"]], [i.pk, j.pk])
        self.assertNotIn("Aliyev", r.content.decode())
        self.assertIn("no-store", r["Cache-Control"])
        self.do(f"identity/{i.pk}/approve", code=400)  # hali ochilmagan
        d = self.do(f"identity/{i.pk}/open")
        self.assertEqual((d["data"]["passport"], d["img"]["face"][:23]), ("AA1234567", "data:image/jpeg;base64,"))
        self.assertEqual(self.do(f"identity/{i.pk}/approve")["next"], j.pk)
        self.assertEqual(mail.outbox[-1].to, ["ali@x.uz"])
        self.do(f"identity/{i.pk}/approve", code=400)
        self.do(f"identity/{j.pk}/open")
        self.do(f"identity/{j.pk}/reject", code=400)  # sababsiz
        self.do(f"identity/{j.pk}/reject", {"reason": "Rasm xira"})
        j.refresh_from_db()
        self.assertEqual((j.status, j.reason, j.path("face").exists()), ("rejected", "Rasm xira", False))
        self.assertEqual(StaffLog.objects.count(), 2)
        self.assertEqual(len(self.get("journal/").json()["rows"]), 4)

    def test_company_and_programs(self):
        co = who("k", "Bozor")
        c = Company.objects.get()
        Company.objects.update(status="pending")
        self.assertEqual(self.get("overview/").json()["companies"], 1)
        Identity.objects.update(status="pending")
        self.do(f"company/{c.pk}/approve", code=400)
        Identity.objects.update(status="approved")
        self.do(f"company/{c.pk}/approve")
        pid = co.post("/api/program/", PRG, content_type="application/json").json()["id"]
        Program.objects.update(verified_at=timezone.now())
        ali = who("t", "ali")
        seen = lambda: len(ali.get("/api/state/").json()["progs"])
        self.assertEqual(seen(), 1)
        self.do(f"program/{pid}/pause", {"reason": "tölov yöq"})
        self.assertEqual(seen(), 0)
        rep = {"p": pid, "type": "XSS", "title": "x" * 20, "asset": "a.bozor.uz/x", "steps": "s" * 20, "impact": "i" * 20, "rec": "r" * 9, "v": "NLLRCLLN"}
        self.assertEqual(ali.post("/api/report/", rep, content_type="application/json").status_code, 400)
        self.do(f"program/{pid}/resume")
        self.assertEqual(ali.post("/api/report/", rep, content_type="application/json").status_code, 200)
        self.do(f"company/{c.pk}/reject", {"reason": "STIR topilmadi"})
        p = ali.get("/api/state/").json()["progs"]
        self.assertEqual([(x["off"], x["in"]) for x in p], [(1, [])])  # o'z hisoboti bor dastur ko'rinadi, scope yopiq
        self.do(f"program/{pid}/resume", code=400)
        self.assertEqual(co.get("/api/auth/me/").json()["user"]["creason"], "STIR topilmadi")

    def test_users(self):
        ali = who("t", "ali")
        u = User.objects.get(email="ali@x.uz")
        self.assertEqual([x["name"] for x in self.get("users/?q=AL&f=t").json()["rows"]], ["ali"])
        self.do(f"user/{u.pk}/triager", code=400)  # 2FA yo'q
        User.objects.filter(pk=u.pk).update(totp_enabled=True)
        self.do(f"user/{u.pk}/triager")
        self.assertEqual(ali.get("/api/auth/me/").json()["user"]["role"], "g")
        self.do(f"user/{u.pk}/reset2fa", {"reason": "telefon yöqolgan"}, 400)
        self.do(f"user/{u.pk}/untriager")
        self.do(f"user/{u.pk}/reset2fa", {"reason": "telefon yöqolgan"})
        self.do(f"user/{u.pk}/block", {"reason": "spam hisobot"})
        self.assertIsNone(ali.get("/api/auth/me/").json()["user"])
        self.do(f"user/{u.pk}/unblock")
        self.do(f"user/{self.boss.pk}/block", {"reason": "özini bloklaş"}, 400)
        self.do(f"user/{u.pk}/delete", code=400)

    def test_triager_cannot_judge_own(self):
        who("k", "Bozor")
        ali = who("t", "ali")
        u = User.objects.get(email="ali@x.uz")
        p = Program.objects.create(owner=User.objects.get(email="Bozor@x.uz"), name="B", kind="x", ptype="bb", about="x", scope_in=["b.uz"], rewards=[1, 2, 3, 4], verified_at=timezone.now())
        r = Report.objects.create(program=p, author=u, vtype="XSS", title="t", asset="b.uz", steps="s", impact="i", rec="r", vector="NLLRCLLN", score=5)
        User.objects.filter(pk=u.pk).update(role="g")
        x = ali.post(f"/api/report/{r.code}/decide/", {"to": "ok", "text": "tasdiq", "reward": 5}, content_type="application/json")
        self.assertEqual(x.status_code, 400)

    def notes(self, c):
        return [(n["x"], n["l"], n["new"]) for n in c.get("/api/state/").json()["notes"]]

    def test_notices(self):
        co = who("k", "Bozor", ok=False)
        Company.objects.update(status="pending")
        u = User.objects.get(email="Bozor@x.uz")
        Identity.objects.update(status="new", data=seal(DATA))
        submit(u, "AA1234567", b"a", b"b", "x")
        i = u.identity
        self.assertEqual(self.notes(self.a), [("Bozor şaxs hujjatini yubordi", f"admin-shaxs-{i.pk}", 1)])
        self.assertEqual(self.a.get("/api/state/").json()["adm"], 1)
        self.assertNotIn("Aliyev", str(self.notes(self.a)))
        self.do(f"identity/{i.pk}/open")
        self.do(f"identity/{i.pk}/approve")
        self.assertEqual(self.notes(self.a)[0][1], "admin-kompaniya")
        self.do(f"company/{u.company.pk}/reject", {"reason": "STIR topilmadi"})
        got = self.notes(co)
        self.assertEqual(len(got), 2)
        self.assertIn("STIR topilmadi", got[0][0])
        self.assertEqual(co.get("/api/state/").json()["adm"], 0)
        self.assertEqual(co.post("/api/notices/seen/").status_code, 200)
        self.assertEqual({n[2] for n in self.notes(co)}, {0})
        self.assertEqual({n[2] for n in self.notes(self.a)}, {1})  # birovniki o'zgarmaydi
        self.assertEqual(Client().get("/api/state/").json()["notes"], [])
        self.assertIn(Client().post("/api/notices/seen/").status_code, (401, 403))

    @override_settings(BOT_TOKEN="t", BOT_USERNAME="b_bot", CSRF_TRUSTED_ORIGINS=["https://bug.example"])
    def test_admin_telegram(self):
        url = self.a.post("/api/auth/telegram/", {}, content_type="application/json").json()["url"]
        msg = lambda uid: {"message": {"chat": {"type": "private", "id": uid}, "from": {"id": uid}, "text": "/start " + url.split("start=")[1]}}
        self.assertIn("Tayyor", bot.handle(msg(77))[0])
        self.assertIn("eskirgan", bot.handle(msg(78))[0])  # havola bir martalik
        self.assertTrue(self.a.get("/api/auth/telegram/").json()["linked"])
        with mock.patch("accounts.bot.say") as say, self.captureOnCommitCallbacks(execute=True):
            bot.notify_admins("Yangi ariza", "admin-shaxs-1")
        for _ in range(50):
            if say.called:
                break
            time.sleep(0.02)
        say.assert_called_once_with(77, "Yangi ariza\n\nhttps://bug.example/#admin-shaxs-1")
        ali = who("t", "ali")
        Telegram.objects.create(user=User.objects.get(email="ali@x.uz"), tg_id=5)
        self.assertEqual(ali.delete("/api/auth/telegram/").status_code, 400)
        self.assertEqual(self.a.delete("/api/auth/telegram/").status_code, 200)
        self.assertEqual(Telegram.objects.count(), 1)
