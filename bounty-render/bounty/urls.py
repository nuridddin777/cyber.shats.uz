from django.urls import path, re_path
from . import views as v

urlpatterns = [
    path("state/", v.State.as_view()), path("notices/seen/", v.NoticesSeen.as_view()), path("report/", v.NewReport.as_view()), path("report/<str:code>/<str:act>/", v.ReportAction.as_view()),
    path("program/", v.NewProgram.as_view()), path("program/<int:pk>/<str:act>/", v.ProgramAction.as_view()),
    re_path(r"^invite/(?P<pk>\d+)/(?P<act>ok|no)/$", v.InviteAction.as_view()), path("people/", v.Talent.as_view()), re_path(r"^person/(?P<handle>[A-Za-z0-9_.-]{2,20})/$", v.Person.as_view()), path("shot/<int:pk>/", v.ShotView.as_view()),
]
