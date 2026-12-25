from rest_framework.authentication import SessionAuthentication


class StrictSessionAuthentication(SessionAuthentication):
    """CSRF ni kirmagan foydalanuvçi sörovlarida ham tekşiradi (login CSRF ga qarşi)."""

    def authenticate(self, request):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            self.enforce_csrf(request)
        user = getattr(request._request, "user", None)
        return (user, None) if user and user.is_active else None

    def authenticate_header(self, request):
        return "Session"
