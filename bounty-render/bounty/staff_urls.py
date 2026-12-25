from django.urls import path
from . import staff as s

urlpatterns = [
    path("overview/", s.Overview.as_view()), path("identities/", s.Identities.as_view()), path("identity/<int:pk>/<str:act>/", s.IdentityAct.as_view()),
    path("companies/", s.Companies.as_view()), path("company/<int:pk>/<str:act>/", s.CompanyAct.as_view()),
    path("certs/", s.Certs.as_view()), path("cert/<int:pk>/<str:act>/", s.CertAct.as_view()),
    path("issuers/", s.Issuers.as_view()), path("issuer/<int:pk>/<str:act>/", s.IssuerAct.as_view()),
    path("users/", s.Users.as_view()), path("user/<int:pk>/<str:act>/", s.UserAct.as_view()),
    path("programs/", s.Programs.as_view()), path("program/<int:pk>/<str:act>/", s.ProgramAct.as_view()), path("journal/", s.Journal.as_view()),
]
