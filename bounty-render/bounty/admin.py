from django.contrib import admin
from .models import Program, Report


class ReadOnly(admin.ModelAdmin):
    """Qarorlar faqat sayt orqali: şunda jurnal va xabarlar töğri yoziladi."""
    has_add_permission = lambda self, request: False
    has_change_permission = has_delete_permission = lambda self, request, obj=None: False


@admin.register(Program)
class ProgramAdmin(ReadOnly):
    list_display = ("name", "owner", "ptype", "private", "verified_at")


@admin.register(Report)
class ReportAdmin(ReadOnly):
    list_display = ("code", "program", "author", "score", "status", "created")
    list_filter = ("status",)
