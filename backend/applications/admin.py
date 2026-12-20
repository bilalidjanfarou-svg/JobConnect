from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "job", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("candidate__email", "job__title", "job__company__name")
    # Le CV n'est pas affiché : il ne se télécharge que par l'API protégée
    exclude = ("cv",)
    readonly_fields = ("candidate", "job", "cv_original_name", "created_at", "updated_at")