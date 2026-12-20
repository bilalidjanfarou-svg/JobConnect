from django.contrib import admin

from .models import Category, Job


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "slug")
    search_fields = ("name", "name_en")
    prepopulated_fields = {"slug": ("name_en",)}


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "country", "contract_type", "status", "published_at")
    list_filter = ("status", "contract_type", "work_mode", "country", "category")
    search_fields = ("title", "company__name")
    readonly_fields = ("slug", "published_at", "created_at", "updated_at")
    actions = ["suspend_jobs", "restore_jobs"]

    @admin.action(description="Suspendre les offres sélectionnées")
    def suspend_jobs(self, request, queryset):
        # On enregistre une par une pour déclencher les notifications
        for job in queryset.exclude(status=Job.Status.SUSPENDED):
            job.status = Job.Status.SUSPENDED
            job.save(update_fields=["status", "updated_at"])

    @admin.action(description="Lever la suspension (retour en brouillon)")
    def restore_jobs(self, request, queryset):
        for job in queryset.filter(status=Job.Status.SUSPENDED):
            job.status = Job.Status.DRAFT
            job.save(update_fields=["status", "updated_at"])