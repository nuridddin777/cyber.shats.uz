import json
import re

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Program


@override_settings(ALLOWED_HOSTS=["bug.shats.uz", "testserver"])
class SeoTest(TestCase):
    def setUp(self):
        from config.urls import page
        page.cache_clear()
        self.addCleanup(page.cache_clear)
        u = get_user_model().objects.create(email="k@x.uz", role="k")
        a = dict(owner=u, kind="Dökon", ptype="bb", about="Tölov oqimi", scope_in=["maxfiy-manzil.uz"], rewards={"critical": 3000000}, dns_token="t")
        self.ochiq = Program.objects.create(name="Oçiq dökon", verified_at=timezone.now(), **a)
        self.yopiq = Program.objects.create(name="Yopiq bank", verified_at=timezone.now(), private=True, **a)
        self.kutmoqda = Program.objects.create(name="Tasdiqsiz", **a)

    def test_sahifalar(self):
        x = self.client.get("/sitemap.xml").content.decode()
        L = re.findall("<loc>https://bug.shats.uz(.*?)</loc>", x)
        self.assertIn(f"/dastur/{self.ochiq.pk}-ochiq-dokon", L)
        self.assertEqual(len(L), 7)
        nom = set()
        for p in L:
            r = self.client.get(p)
            h = r.content.decode()
            self.assertEqual(r.status_code, 200, p)
            self.assertIn(f'<link rel="canonical" href="https://bug.shats.uz{p}">', h)
            self.assertEqual(h.count("<h1"), 1, p)
            nom.add(re.search("<title>(.*?)</title>", h)[1])
            for j in re.findall(r'ld\+json">(.*?)</script>', h):
                json.loads(j)
            for s in ("maxfiy-manzil", "Yopiq bank", "Tasdiqsiz"):
                self.assertNotIn(s, h)
        self.assertEqual(len(nom), len(L))

    def test_yopiq_va_eski_manzil(self):
        self.assertEqual(self.client.get(f"/dastur/{self.yopiq.pk}").status_code, 404)
        self.assertEqual(self.client.get(f"/dastur/{self.kutmoqda.pk}-x").status_code, 404)
        self.assertEqual(self.client.get(f"/dastur/{self.ochiq.pk}-eski").status_code, 301)
        r = self.client.get("/yoq-sahifa")
        self.assertEqual(r.status_code, 404)
        self.assertIn("noindex", r.content.decode())
        self.assertEqual(self.client.get("/index.html").status_code, 301)
        self.assertIn("Sitemap: https://bug.shats.uz/sitemap.xml", self.client.get("/robots.txt").content.decode())
