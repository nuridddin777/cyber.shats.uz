from django.urls import path
from . import views as v

urlpatterns = [
    path("me/", v.Me.as_view()), path("register/", v.Register.as_view()), path("verify/", v.Verify.as_view()),
    path("resend/", v.Resend.as_view()), path("pending/", v.PendingEmail.as_view()), path("login/", v.Login.as_view()), path("login/2fa/", v.LoginCode.as_view()),
    path("logout/", v.Logout.as_view()), path("reset/", v.ResetAsk.as_view()), path("reset/confirm/", v.ResetDo.as_view()),
    path("2fa/<str:step>/", v.TwoFA.as_view()), path("telegram/", v.TelegramStep.as_view()), path("identity/", v.IdentityStep.as_view()), path("certificate/", v.CertificateStep.as_view()), path("rules/", v.Rules.as_view()),
]
