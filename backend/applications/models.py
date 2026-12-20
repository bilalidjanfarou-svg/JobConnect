import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from candidates.storage import PrivateStorage


def application_cv_path(instance, filename):
    # Nom aléatoire : on ne fait jamais confiance au nom envoyé par l'utilisateur
    return f"applications/{instance.job_id}/{uuid.uuid4().hex}.pdf"


class Application(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("En attente")
        IN_REVIEW = "in_review", _("En cours d'examen")
        SHORTLISTED = "shortlisted", _("Présélectionné")
        INTERVIEW = "interview", _("Entretien")
        ACCEPTED = "accepted", _("Accepté")
        REJECTED = "rejected", _("Refusé")
        WITHDRAWN = "withdrawn", _("Retirée")

    # Statuts définitifs : plus de retrait possible
    FINAL_STATUSES = (Status.ACCEPTED, Status.REJECTED, Status.WITHDRAWN)

    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications"
    )
    # PROTECT : on ne supprime pas une offre qui a des candidatures (on la clôture)
    job = models.ForeignKey(
        "jobs.Job", on_delete=models.PROTECT, related_name="applications"
    )
    cover_letter = models.TextField(_("lettre de motivation"), blank=True)
    cv = models.FileField(_("CV"), upload_to=application_cv_path, storage=PrivateStorage())
    cv_original_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("candidature")
        verbose_name_plural = _("candidatures")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["job", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "job"], name="unique_application_per_job"
            )
        ]

    def __str__(self):
        return f"{self.candidate} → {self.job}"