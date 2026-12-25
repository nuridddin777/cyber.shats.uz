from django.http import HttpResponsePermanentRedirect

CSP = "; ".join([
    "default-src 'self'", "script-src 'self'",
    "style-src 'self' 'unsafe-inline'", "font-src 'self'",
    "img-src 'self' data: blob:", "connect-src 'self'", "object-src 'none'",
    "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'",
])


class CSPMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", CSP)
        response.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        return response


class IndexRedirect:
    """/index.html — demo nusxa. Statik fayl sifatida ochilib, bosh sahifani takrorlamasin."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return HttpResponsePermanentRedirect("/") if request.path == "/index.html" else self.get_response(request)
