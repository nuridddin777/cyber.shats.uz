import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        return self.create_user(email, password, role=User.Role.TRIAGER, is_staff=True, is_superuser=True, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        RESEARCHER = "t", "Tadqiqotçi"
        COMPANY = "k", "Kompaniya"
        TRIAGER = "g", "Triager"  # faqat admin tayinlaydi, ro'yxatdan o'tib bo'lmaydi

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=1, choices=Role.choices, default=Role.RESEARCHER)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    totp_secret = models.TextField(blank=True, editable=False)
    totp_enabled = models.BooleanField(default=False)
    totp_last_step = models.BigIntegerField(default=0, editable=False)
    recovery = models.JSONField(default=list, blank=True, editable=False)

    objects = UserManager()
    USERNAME_FIELD = "email"

    def __str__(self):
        return self.email


class Researcher(models.Model):
    class Level(models.TextChoices):
        NEW = "new", "Yangi boşlovçi"
        PRO = "pro", "Tajribali"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="researcher")
    handle = models.CharField(max_length=20)
    level = models.CharField(max_length=3, choices=Level.choices)
    skills = models.JSONField(default=list, blank=True)
    background = models.CharField(max_length=40, blank=True)
    rules_passed_at = models.DateTimeField(null=True, blank=True)
    no_paper = models.BooleanField("Boşqa sertifikati yöq", default=False)
    no_cyber = models.BooleanField("SHATS CYBER sertifikati yöq", default=False)

    class Meta:
        constraints = [models.UniqueConstraint(Lower("handle"), name="handle_ci_unique")]

    def __str__(self):
        return self.handle


class Company(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Tekşirilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    owner = models.OneToOneField(User, on_delete=models.CASCADE, related_name="company")
    name = models.CharField(max_length=80)
    domain = models.CharField(max_length=253)
    tin = models.CharField("STIR", max_length=9)
    position = models.CharField(max_length=60)
    goal = models.CharField(max_length=3, blank=True)
    email_matches = models.BooleanField("Email domeni sayt bilan mos", default=False)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField("Rad sababi", max_length=200, blank=True)

    class Meta:
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name


class Identity(models.Model):
    """Şaxs tekşiruvi. Barça şaxsiy maydonlar `data` içida şifrlangan, rasmlar alohida şifrlangan faylda."""
    class Status(models.TextChoices):
        NEW = "new", "Hujjat kutilmoqda"
        PENDING = "pending", "Tekşirilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="identity")
    data = models.TextField(editable=False)  # familiya, ism, tug'ilgan sana, telefon, telegram, pasport
    passport_hash = models.CharField(max_length=64, null=True, unique=True, editable=False)
    minor = models.BooleanField("16-17 yoş", default=False)
    gesture = models.CharField("Söralgan harakat", max_length=80, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.NEW)
    reason = models.CharField("Rad sababi", max_length=200, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "identities"

    def __str__(self):
        return self.user.email

    def path(self, kind):
        return settings.PRIVATE_ROOT / f"{self.pk}-{kind}.bin"

    def drop_images(self):
        for kind in ("face", "passport"):
            self.path(kind).unlink(missing_ok=True)


class Telegram(models.Model):
    """Ulangan Telegram hisobi. Bitta Telegram faqat bitta foydalanuvçiga ulanadi."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="telegram")
    tg_id = models.BigIntegerField(unique=True)
    linked_at = models.DateTimeField(auto_now_add=True)


class TelegramToken(models.Model):
    """Saytdagi "Telegramni ulaş" havolasi: 10 daqiqa, bir foydalanuvçi va bitta Telegram uçun."""
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    token = models.CharField(max_length=64, unique=True)
    tg_id = models.BigIntegerField(null=True, db_index=True)
    note = models.CharField(max_length=10, blank=True)
    expires = models.DateTimeField()


class IdentityView(models.Model):
    """Kim kimning hujjatini qaçon oçgani. Öçirib yoki özgartirib bölmaydi (admin panelda)."""
    identity_email = models.EmailField()
    staff_email = models.EmailField()
    action = models.CharField(max_length=20)
    at = models.DateTimeField(auto_now_add=True)


class Notice(models.Model):
    """Qönğiroqçadagi bildirişnoma. Matnda şaxsiy ma'lumot bölmaydi: u Telegramga ham ketadi."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notices")
    text = models.CharField(max_length=300)
    link = models.CharField(max_length=80, blank=True)  # sayt ichidagi sahifa, masalan admin-shaxs-5
    seen = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "-id"])]


class StaffLog(models.Model):
    """Admin paneldagi har bir qaror: kim, kimga, nima uçun. Panel va Django admin uni özgartira olmaydi."""
    staff_email = models.EmailField()
    target = models.CharField(max_length=254)
    action = models.CharField(max_length=60)
    note = models.CharField(max_length=200, blank=True)
    at = models.DateTimeField(auto_now_add=True)


class Pending(models.Model):
    """Email tasdiqlanmagunça foydalanuvçi yaratilmaydi.
    Kod şu qatorga va brauzer sessiyasiga boğlangan: begona odam birovning emailini oldindan band qila olmaydi."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    email = models.EmailField(db_index=True)
    password = models.CharField(max_length=256)
    data = models.JSONField()
    code = models.CharField(max_length=64)
    tries = models.PositiveSmallIntegerField(default=0)
    sent = models.PositiveSmallIntegerField(default=1)
    expires = models.DateTimeField()


class ResetCode(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    code = models.CharField(max_length=64)
    tries = models.PositiveSmallIntegerField(default=0)
    expires = models.DateTimeField()


class Issuer(models.Model):
    """Sertifikati qabul qilinadigan markazlar. Röyxatni admin boşqaradi."""
    class Kind(models.TextChoices):
        WORLD = "x", "Xalqaro"
        LOCAL = "m", "Mahalliy"

    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=1, choices=Kind.choices)
    place = models.CharField("Manzil yoki sayt", max_length=160, blank=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Credential(models.Model):
    """Tadqiqotçining sertifikatlari, bir neçta bölişi mumkin. CYBER 3-5-daraja serverlararo tekşiriladi, qolganini admin tekşiradi."""
    class Status(models.TextChoices):
        PENDING = "pending", "Tekşirilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="credentials")
    kind = models.CharField(max_length=1)  # c: SHATS CYBER, x: xalqaro, m: mahalliy
    issuer = models.ForeignKey(Issuer, null=True, blank=True, on_delete=models.PROTECT)
    center = models.CharField(max_length=100, blank=True)  # ro'yxatda yo'q markaz
    center_place = models.CharField(max_length=160, blank=True)
    center_phone = models.CharField(max_length=20, blank=True)
    title = models.CharField(max_length=120)
    number = models.CharField(max_length=60)
    unique = models.CharField(max_length=64, null=True, unique=True, editable=False)  # bitta sertifikat bitta hisobga
    issued = models.DateField()
    expires = models.DateField(null=True, blank=True)  # bo'sh: muddatsiz
    url = models.URLField(max_length=300, blank=True)
    level = models.PositiveSmallIntegerField(default=0)
    cyber_uid = models.PositiveBigIntegerField(null=True, blank=True)
    name_ok = models.BooleanField("Ism hisobdagi ismga mos", default=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=200, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.user.email

    @property
    def path(self):
        return settings.PRIVATE_ROOT / f"cert-{self.pk}.bin"


class CyberLink(models.Model):
    """Tasdiqlangan SHATS CYBER hisobi. Bitta CYBER hisobi faqat bitta tadqiqotçiga ulanadi."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="cyber")
    uid = models.PositiveBigIntegerField(unique=True)
    level = models.PositiveSmallIntegerField()
    profile = models.JSONField(default=dict)  # ball, örin, nişon, kristall, lab va CTF: ism va aloqa ma'lumoti yöq
    at = models.DateTimeField(default=timezone.now)
