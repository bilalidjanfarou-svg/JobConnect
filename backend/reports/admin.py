from django.contrib import admin

from .models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("job", "reason", "status", "reporter", "created_at")
    list_filter = ("status", "reason")
    search_fields = ("job__title", "reporter__email")
    readonly_fields = ("reporter", "job", "reason", "details", "created_at", "handled_at")