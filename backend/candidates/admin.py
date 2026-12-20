from django.contrib import admin

from .models import CandidateProfile


@admin.register(CandidateProfile)
class CandidateProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "headline", "country", "city", "updated_at")
    search_fields = ("user__email", "user__first_name", "user__last_name", "headline")
    # Le CV n'est pas affiché : il ne se télécharge que par l'API protégée
    exclude = ("cv",)
    readonly_fields = ("cv_original_name", "cv_uploaded_at", "created_at", "updated_at")