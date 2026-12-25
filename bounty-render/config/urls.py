import hashlib, re
from functools import lru_cache
from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import escape
from django.shortcuts import redirect
from django.urls import include, path
from accounts.bot import webhook
from bounty import seo
from django.views.decorators.csrf import ensure_csrf_cookie


@lru_cache
def page():
    web = settings.BASE_DIR / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    # Fayl o'zgarsa manzili ham o'zgaradi: brauzer va Cloudflare eski nusxani ko'rsatmaydi
    html = re.sub(r'src="(\w+\.js)"', lambda m: f'src="{m[1]}?v={hashlib.sha256((web / m[1]).read_bytes()).hexdigest()[:10]}"', html)
    # Shu belgi bo'lsa, sayt demo o'rniga haqiqiy API bilan ishlaydi
    html = seo.bosh_sahifa(html)
    return html.replace("<title>", f'<meta name="shats-api" content="1"><meta name="shats-cyber" content="{escape(settings.CYBER_URL)}"><title>', 1)


@ensure_csrf_cookie
def home(request):
    return HttpResponse(page())


def admin_login(request, extra_context=None):
    return redirect("/#kirish")  # admin ham umumiy kirish, cheklov va 2FA orqali o'tadi


admin.site.login = admin_login
admin.site.has_permission = lambda r: r.user.is_active and r.user.is_staff and (r.user.totp_enabled or settings.DEBUG)

urlpatterns = [
    path("", home),
    path("dasturlar", seo.dasturlar), path("dastur/<int:pk>", seo.dastur), path("dastur/<int:pk>-<slug:nom>", seo.dastur), path("xizmatlar", seo.xizmatlar),
    path("tadqiqotchilarga", seo.tadqiqotchilarga), path("savollar", seo.savollar), path("qoidalar", seo.qoidalar),
    path("robots.txt", seo.robots), path("sitemap.xml", seo.xarita),
    path("api/auth/", include("accounts.urls")),
    path("api/telegram/", webhook),
    path("api/admin/", include("bounty.staff_urls")),
    path("api/", include("bounty.urls")),
    path("admin/", admin.site.urls),
]

handler404 = "bounty.seo.topilmadi"
