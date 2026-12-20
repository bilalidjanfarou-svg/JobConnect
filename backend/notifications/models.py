from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    class Type(models.TextChoices):
        APPLICATION_RECEIVED = "application_received", _("Nouvelle candidature reçue")
        APPLICATION_STATUS_CHANGED = "application_status_changed", _(
            "Statut de candidature modifié"
        )
        APPLICATION_WITHDRAWN = "application_withdrawn", _("Candidature retirée")
        JOB_SUSPENDED = "job_suspended", _("Offre suspendue")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=40, choices=Type.choices)
    # Données utiles au frontend pour écrire le message et construire le lien
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]

    def __str__(self):
        return f"{self.type} → {self.user}"