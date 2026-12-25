import base64
from django import forms
from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html
from . import identity
from .crypto import unseal
from .models import Company, Identity, IdentityView, Researcher, StaffLog, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "role", "is_active", "totp_enabled", "date_joined")
    list_filter = ("role", "is_active", "totp_enabled")
    search_fields = ("email",)
    readonly_fields = ("email", "last_login", "date_joined", "totp_enabled")
    exclude = ("password",)

    def has_add_permission(self, request):
        return False  # hisoblar ro'yxatdan o'tish yoki createsuperuser orqali ochiladi


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "domain", "tin", "email_matches", "status")
    list_filter = ("status", "email_matches")
    search_fields = ("name", "domain", "tin")
    readonly_fields = ("status", "reason")  # qaror saytdagi admin panelda: jurnal va xabar shu yerda yoziladi


@admin.register(Researcher)
class ResearcherAdmin(admin.ModelAdmin):
    list_display = ("handle", "level", "rules_passed_at")
    list_filter = ("level",)
    search_fields = ("handle",)


class IdentityForm(forms.ModelForm):
    def clean(self):
        d = super().clean()
        if d.get("status") == Identity.Status.REJECTED and not d.get("reason"):
            self.add_error("reason", "Rad etiş sababini yozing: foydalanuvçi şuni köradi")
        return d


@admin.register(Identity)
class IdentityAdmin(admin.ModelAdmin):
    form = IdentityForm
    list_display = ("user", "status", "minor", "submitted_at", "decided_at")
    list_filter = ("status", "minor")
    search_fields = ("user__email",)
    fields = ("user", "person", "gesture", "face", "passport", "minor", "consent_at", "status", "reason")
    readonly_fields = ("user", "person", "gesture", "face", "passport", "minor", "consent_at")

    def has_add_permission(self, request):
        return False

    def change_view(self, request, object_id, *args, **kwargs):
        i = self.get_object(request, object_id)
        if i and self.has_view_or_change_permission(request, i):
            IdentityView.objects.create(identity_email=i.user.email, staff_email=request.user.email, action="ochdi")
        return super().change_view(request, object_id, *args, **kwargs)

    def save_model(self, request, obj, form, change):
        moved = "status" in form.changed_data and obj.status in ("approved", "rejected")
        if moved:
            obj.decided_at = timezone.now()
        super().save_model(request, obj, form, change)
        if moved:
            IdentityView.objects.create(identity_email=obj.user.email, staff_email=request.user.email, action=obj.status)
            identity.decided(obj)

    @admin.display(description="Ma'lumotlar")
    def person(self, i):
        d = unseal(i.data)
        return format_html("{} {}<br>Tuğilgan: {}<br>Pasport: {}<br>Telefon: {}<br>Telegram: {} ({})", d["surname"], d["first_name"],
                           d["dob"], d.get("passport", "-"), d["phone"], d["telegram"],
                           "botda tasdiqlangan" if hasattr(i.user, "telegram") else "tasdiqlanmagan")

    def _img(self, i, kind):
        raw = identity.read(i, kind)
        return format_html('<img src="data:image/jpeg;base64,{}" style="max-width:560px">', base64.b64encode(raw).decode()) if raw else "Rasm yöq yoki öçirilgan"

    @admin.display(description="Yuz")
    def face(self, i):
        return self._img(i, "face")

    @admin.display(description="Pasport rasmi")
    def passport(self, i):
        return self._img(i, "passport")


@admin.register(StaffLog)
class StaffLogAdmin(admin.ModelAdmin):
    list_display = ("at", "staff_email", "action", "target", "note")

    def has_add_permission(self, request):
        return False

    has_change_permission = has_delete_permission = lambda self, request, obj=None: False


@admin.register(IdentityView)
class IdentityViewAdmin(admin.ModelAdmin):
    list_display = ("at", "staff_email", "action", "identity_email")
    list_filter = ("action",)

    def has_add_permission(self, request):
        return False

    has_change_permission = has_delete_permission = lambda self, request, obj=None: False
