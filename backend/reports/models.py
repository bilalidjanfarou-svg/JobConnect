from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Report(models.Model):
    class Reason(models.TextChoices):
        FRAUD = "fraud", _("Fraude ou arnaque")
        MISLEADING = "misleading", _("Offre trompeuse")
        DISCRIMINATORY = "discriminatory", _("Contenu discriminatoire")
        INAPPROPRIATE = "inappropriate", _("Contenu inapproprié")
        SPAM = "spam", _("Spam")
        OTHER = "other", _("Autre")

    class Status(models.TextChoices):
        OPEN = "open", _("À traiter")
        RESOLVED = "resolved", _("Traité")
        DISMISSED = "dismissed", _("Rejeté")

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made"
    )
    # PROTECT : une offre signalée ne peut pas être supprimée (on garde les preuves)
    job = models.ForeignKey(
        "jobs.Job", on_delete=models.PROTECT, related_name="reports"
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(_("détails"), blank=True, max_length=2000)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    admin_note = models.TextField(_("note de l'administrateur"), blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_handled",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("signalement")
        verbose_name_plural = _("signalements")
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "-created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "job"], name="unique_report_per_user_and_job"
            )
        ]

    def __str__(self):
        return f"{self.get_reason_display()} - {self.job}"