from django.core.management.base import BaseCommand
from django.utils.text import slugify

from jobs.models import Category

CATEGORIES = [
    ("Informatique et technologies", "Information technology"),
    ("Santé et médical", "Healthcare and medical"),
    ("Éducation et formation", "Education and training"),
    ("Finance et comptabilité", "Finance and accounting"),
    ("Commerce et vente", "Sales and retail"),
    ("Marketing et communication", "Marketing and communication"),
    ("Ressources humaines", "Human resources"),
    ("Ingénierie et BTP", "Engineering and construction"),
    ("Agriculture et agroalimentaire", "Agriculture and food"),
    ("Transport et logistique", "Transport and logistics"),
    ("Hôtellerie et restauration", "Hospitality and catering"),
    ("Droit et administration", "Legal and administration"),
    ("Service client", "Customer service"),
    ("Art, design et médias", "Arts, design and media"),
    ("ONG et secteur social", "NGO and social sector"),
    ("Énergie et environnement", "Energy and environment"),
    ("Autre", "Other"),
]


class Command(BaseCommand):
    help = "Crée les catégories professionnelles de référence (sans doublons)."

    def handle(self, *args, **options):
        created_count = 0
        for name, name_en in CATEGORIES:
            _category, created = Category.objects.get_or_create(
                slug=slugify(name_en),
                defaults={"name": name, "name_en": name_en},
            )
            created_count += int(created)
        self.stdout.write(
            self.style.SUCCESS(f"{created_count} catégorie(s) créée(s).")
        )