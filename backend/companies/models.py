from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

# Slugs interdits : ils entreraient en conflit avec des routes comme /companies/me/
RESERVED_SLUGS = {"me"}


class Company(models.Model):
    class Size(models.TextChoices):
        MICRO = "1-10", _("1 à 10 employés")
        SMALL = "11-50", _("11 à 50 employés")
        MEDIUM = "51-200", _("51 à 200 employés")
        LARGE = "201-1000", _("201 à 1000 employés")
        ENTERPRISE = "1000+", _("Plus de 1000 employés")

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company",
    )
    name = models.CharField(_("nom"), max_length=255)
    slug = models.SlugField(max_length=255, unique=True, editable=False)
    description = models.TextField(_("description"), blank=True)
    website = models.URLField(_("site web"), blank=True)
    logo = models.ImageField(_("logo"), upload_to="companies/logos/", blank=True)
    country = models.CharField(_("pays (code ISO)"), max_length=2)
    city = models.CharField(_("ville"), max_length=120, blank=True)
    industry = models.CharField(_("secteur d'activité"), max_length=120, blank=True)
    size = models.CharField(_("taille"), max_length=20, choices=Size.choices, blank=True)

    is_verified = models.BooleanField(_("vérifiée"), default=False)
    verified_at = models.DateTimeField(_("date de vérification"), null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("entreprise")
        verbose_name_plural = _("entreprises")
        ordering = ["name"]

    def __str__(self):
        return self.name

    def _generate_unique_slug(self):
        base = slugify(self.name) or "entreprise"
        if base in RESERVED_SLUGS:
            base = f"{base}-company"
        slug = base
        counter = 2
        while Company.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug = f"{base}-{counter}"
            counter += 1
        return slug

    def save(self, *args, **kwargs):
        # Le slug est créé une seule fois : l'URL ne change pas si on renomme l'entreprise
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)