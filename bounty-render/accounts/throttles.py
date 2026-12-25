import hashlib
from rest_framework.throttling import SimpleRateThrottle


class IP(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return f"thr:{self.scope}:{self.get_ident(request)}"


class Email(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        e = request.data.get("email") if isinstance(request.data, dict) else None
        return f"thr:{self.scope}:{hashlib.sha256(e.strip().lower().encode()).hexdigest()}" if isinstance(e, str) and e else None


def rate(base, scope):
    return type(f"{scope}Throttle", (base,), {"scope": scope})


Register, Code, LoginIP = rate(IP, "register"), rate(IP, "code"), rate(IP, "login_ip")
Ident = rate(IP, "identity")
LoginEmail, Mail = rate(Email, "login_email"), rate(Email, "mail")
Cert = rate(IP, "cert")
