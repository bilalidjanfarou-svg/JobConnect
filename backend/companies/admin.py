from django.contrib import admin
from django.utils import timezone

from .models import Company


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "city", "owner", "is_verified", "created_at")
    list_filter = ("is_verified", "country", "size")
    search_fields = ("name", "owner__email", "city")
    readonly_fields = ("slug", "verified_at", "created_at", "updated_at")
    actions = ["verify_companies", "unverify_companies"]

    @admin.action(description="Marquer les entreprises sélectionnées comme vérifiées")
    def verify_companies(self, request, queryset):
        queryset.update(is_verified=True, verified_at=timezone.now())

    @admin.action(description="Retirer la vérification des entreprises sélectionnées")
    def unverify_companies(self, request, queryset):
        queryset.update(is_verified=False, verified_at=None)