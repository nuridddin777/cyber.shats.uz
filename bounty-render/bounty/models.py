from django.conf import settings
from django.db import models
from django.utils import timezone

U = settings.AUTH_USER_MODEL


class Program(models.Model):
    TYPES = [("bb", "Bug bounty"), ("vdp", "VDP"), ("pt", "Pentest"), ("sp", "Sprint")]
    owner = models.ForeignKey(U, on_delete=models.PROTECT, related_name="programs")
    name = models.CharField(max_length=60)
    kind = models.CharField("Soha", max_length=30)
    ptype = models.CharField(max_length=3, choices=TYPES)
    private = models.BooleanField(default=False)
    about = models.CharField(max_length=120)
    scope_in = models.JSONField()
    scope_out = models.JSONField(default=list, blank=True)
    rewards = models.JSONField()
    budget = models.PositiveBigIntegerField(default=0)
    dns_token = models.CharField(max_length=32)
    verified_at = models.DateTimeField(null=True, blank=True)
    paused = models.BooleanField("Admin töxtatgan", default=False)
    NEED = [(0, "Hammaga"), (1, "Tasdiqlangan sertifikat"), (3, "SHATS CYBER 3-daraja"), (4, "SHATS CYBER 4-daraja"), (5, "SHATS CYBER 5-daraja")]
    need = models.PositiveSmallIntegerField("Talab", choices=NEED, default=1)
    pick = models.BooleanField("Iştirokçini kompaniya tanlaydi", default=False)
    created = models.DateTimeField(default=timezone.now)

    @property
    def live(self):
        return bool(self.verified_at) and not self.paused

    def __str__(self):
        return self.name


class Invite(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE)
    user = models.ForeignKey(U, on_delete=models.CASCADE)
    status = models.CharField(max_length=3, default="req")  # req: tadqiqotçi söragan, inv: kompaniya taklif qilgan, ok

    class Meta:
        constraints = [models.UniqueConstraint(fields=["program", "user"], name="one_invite")]


class Fav(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE)
    user = models.ForeignKey(U, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["program", "user"], name="one_fav")]


class Report(models.Model):
    ST = [("yangi", "Yangi"), ("aniqlik", "Aniqlik kerak"), ("tasdiq", "Tasdiqlandi"), ("tuzatildi", "Qayta tekşiruvda"),
          ("yopildi", "Yopildi"), ("dublikat", "Dublikat"), ("rad", "Rad etildi")]
    OK = ("tasdiq", "tuzatildi", "yopildi")
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="reports")
    author = models.ForeignKey(U, on_delete=models.PROTECT, related_name="reports")
    co_author = models.ForeignKey(U, null=True, blank=True, on_delete=models.SET_NULL, related_name="shared_reports")
    co_percent = models.PositiveSmallIntegerField(default=0)
    vtype = models.CharField(max_length=40)
    title = models.CharField(max_length=160)
    asset = models.CharField(max_length=300)
    steps = models.TextField()
    impact = models.TextField()
    rec = models.TextField()
    vector = models.CharField(max_length=8)
    score = models.FloatField()
    status = models.CharField(max_length=10, choices=ST, default="yangi", db_index=True)
    created = models.DateTimeField(default=timezone.now, db_index=True)
    queued = models.DateTimeField(default=timezone.now)  # nizo ochilsa navbat vaqti yangilanadi
    reward = models.PositiveBigIntegerField(default=0)
    paid = models.PositiveBigIntegerField(default=0)
    dup_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    triager = models.ForeignKey(U, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    dispute = models.BooleanField(default=False)
    newbie = models.BooleanField(default=False)
    dev = models.CharField(max_length=40, blank=True)
    due = models.DateField(null=True, blank=True)

    @property
    def code(self):
        return f"SH-{1040 + self.pk}"

    def __str__(self):
        return self.code


class Event(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="events")
    who = models.CharField(max_length=80)
    text = models.TextField()
    system = models.BooleanField(default=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]


class Shot(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="shots")

    @property
    def path(self):
        return settings.PRIVATE_ROOT / "shots" / f"{self.pk}.bin"


class Ledger(models.Model):
    """Oçiq zanjir: har yozuv oldingisining kodiga boğlangan."""
    report = models.OneToOneField(Report, on_delete=models.PROTECT)
    nonce = models.CharField(max_length=16)
    fp = models.CharField(max_length=64)
    chain = models.CharField(max_length=64)


class LedgerHead(models.Model):
    chain = models.CharField(max_length=64, default="0")
