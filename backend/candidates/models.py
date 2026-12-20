import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from .storage import PrivateStorage


def cv_upload_path(instance, filename):
    # Nom aléatoire : on ne fait jamais confiance au nom envoyé par l'utilisateur
    return f"cvs/{instance.user_id}/{uuid.uuid4().hex}.pdf"


def photo_upload_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"candidates/photos/{uuid.uuid4().hex}{extension}"


class CandidateProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="candidate_profile",
    )
    headline = models.CharField(_("titre professionnel"), max_length=150, blank=True)
    bio = models.TextField(_("présentation"), blank=True)
    country = models.CharField(_("pays (code ISO)"), max_length=2, blank=True)
    city = models.CharField(_("ville"), max_length=120, blank=True)
    photo = models.ImageField(_("photo"), upload_to=photo_upload_path, blank=True)

    cv = models.FileField(
        _("CV"), upload_to=cv_upload_path, storage=PrivateStorage(), blank=True
    )
    cv_original_name = models.CharField(max_length=255, blank=True)
    cv_uploaded_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("profil candidat")
        verbose_name_plural = _("profils candidats")

    def __str__(self):
        return f"Profil de {self.user.email}"


class Skill(models.Model):
    class Level(models.TextChoices):
        BEGINNER = "beginner", _("Débutant")
        INTERMEDIATE = "intermediate", _("Intermédiaire")
        ADVANCED = "advanced", _("Avancé")
        EXPERT = "expert", _("Expert")

    profile = models.ForeignKey(
        CandidateProfile, on_delete=models.CASCADE, related_name="skills"
    )
    name = models.CharField(_("compétence"), max_length=100)
    level = models.CharField(
        _("niveau"), max_length=20, choices=Level.choices, default=Level.INTERMEDIATE
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "name"], name="unique_skill_per_profile"
            )
        ]

    def __str__(self):
        return self.name


class Experience(models.Model):
    profile = models.ForeignKey(
        CandidateProfile, on_delete=models.CASCADE, related_name="experiences"
    )
    job_title = models.CharField(_("poste"), max_length=150)
    company_name = models.CharField(_("entreprise"), max_length=150)
    location = models.CharField(_("lieu"), max_length=150, blank=True)
    start_date = models.DateField(_("début"))
    end_date = models.DateField(_("fin"), null=True, blank=True)
    is_current = models.BooleanField(_("poste actuel"), default=False)
    description = models.TextField(_("description"), blank=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.job_title} - {self.company_name}"


class Education(models.Model):
    profile = models.ForeignKey(
        CandidateProfile, on_delete=models.CASCADE, related_name="educations"
    )
    school = models.CharField(_("établissement"), max_length=150)
    degree = models.CharField(_("diplôme"), max_length=150)
    field_of_study = models.CharField(_("filière"), max_length=150, blank=True)
    start_date = models.DateField(_("début"))
    end_date = models.DateField(_("fin"), null=True, blank=True)
    description = models.TextField(_("description"), blank=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.degree} - {self.school}"