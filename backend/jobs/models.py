import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


def public_jobs_q():
    """Offres visibles du public : publiées et dont la date limite n'est pas passée."""
    today = timezone.localdate()
    return Q(status=Job.Status.PUBLISHED) & (
        Q(deadline__isnull=True) | Q(deadline__gte=today)
    )


class Category(models.Model):
    name = models.CharField(_("nom"), max_length=120, unique=True)
    name_en = models.CharField(_("nom (anglais)"), max_length=120, blank=True)
    slug = models.SlugField(max_length=140, unique=True)

    class Meta:
        verbose_name = _("catégorie")
        verbose_name_plural = _("catégories")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Job(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Brouillon")
        PUBLISHED = "published", _("Publiée")
        CLOSED = "closed", _("Clôturée")
        SUSPENDED = "suspended", _("Suspendue")

    class ContractType(models.TextChoices):
        CDI = "cdi", _("CDI")
        CDD = "cdd", _("CDD")
        INTERNSHIP = "internship", _("Stage")
        FREELANCE = "freelance", _("Freelance")
        PART_TIME = "part_time", _("Temps partiel")
        FULL_TIME = "full_time", _("Temps plein")
        TEMPORARY = "temporary", _("Contrat temporaire")

    class ExperienceLevel(models.TextChoices):
        ENTRY = "entry", _("Débutant")
        JUNIOR = "junior", _("Junior (1 à 3 ans)")
        MID = "mid", _("Confirmé (3 à 5 ans)")
        SENIOR = "senior", _("Senior (5 ans et plus)")
        EXECUTIVE = "executive", _("Direction")

    class WorkMode(models.TextChoices):
        ONSITE = "onsite", _("Présentiel")
        HYBRID = "hybrid", _("Hybride")
        REMOTE = "remote", _("Télétravail")

    company = models.ForeignKey(
        "companies.Company", on_delete=models.CASCADE, related_name="jobs"
    )
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="posted_jobs"
    )
    title = models.CharField(_("titre"), max_length=200)
    # Unique grâce au suffixe aléatoire ; ne peut donc jamais valoir "categories", "mine"...
    slug = models.SlugField(max_length=80, unique=True, editable=False)
    description = models.TextField(_("description"))
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="jobs"
    )

    country = models.CharField(_("pays (code ISO)"), max_length=2)
    city = models.CharField(_("ville"), max_length=120, blank=True)
    address = models.CharField(_("adresse"), max_length=255, blank=True)

    experience_level = models.CharField(max_length=20, choices=ExperienceLevel.choices)
    contract_type = models.CharField(max_length=20, choices=ContractType.choices)
    work_mode = models.CharField(
        max_length=20, choices=WorkMode.choices, default=WorkMode.ONSITE
    )
    required_skills = models.JSONField(_("compétences demandées"), default=list, blank=True)

    salary_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(_("devise (code ISO)"), max_length=3, blank=True)

    deadline = models.DateField(_("date limite"), null=True, blank=True)
    positions_count = models.PositiveSmallIntegerField(_("nombre de postes"), default=1)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("offre d'emploi")
        verbose_name_plural = _("offres d'emploi")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-published_at"]),
            models.Index(fields=["country"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(salary_min__isnull=True)
                | Q(salary_max__isnull=True)
                | Q(salary_max__gte=F("salary_min")),
                name="job_salary_max_gte_min",
            )
        ]

    def __str__(self):
        return f"{self.title} ({self.company})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:60] or "offre"
            self.slug = f"{base}-{uuid.uuid4().hex[:8]}"
        # La date de publication est posée une seule fois, à la première publication
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


class Favorite(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorite_jobs"
    )
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="favorites")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "job"], name="unique_favorite_per_user")
        ]

    def __str__(self):
        return f"{self.user} ♥ {self.job}"