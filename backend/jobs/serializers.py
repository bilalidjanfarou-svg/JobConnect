from django.utils import timezone
from rest_framework import serializers

from companies.models import Company

from .models import Category, Job


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "name_en", "slug")


class JobCompanySerializer(serializers.ModelSerializer):
    """Résumé public de l'entreprise affiché dans les offres."""

    class Meta:
        model = Company
        fields = ("id", "name", "slug", "logo", "country", "city", "is_verified")


class JobListSerializer(serializers.ModelSerializer):
    company = JobCompanySerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    is_favorite = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = (
            "id",
            "slug",
            "title",
            "company",
            "category",
            "country",
            "city",
            "experience_level",
            "contract_type",
            "work_mode",
            "salary_min",
            "salary_max",
            "currency",
            "deadline",
            "status",
            "published_at",
            "is_favorite",
        )

    def get_is_favorite(self, obj) -> bool:
        return obj.id in self.context.get("favorite_job_ids", ())


class JobDetailSerializer(JobListSerializer):
    class Meta(JobListSerializer.Meta):
        fields = JobListSerializer.Meta.fields + (
            "description",
            "address",
            "required_skills",
            "positions_count",
            "created_at",
            "updated_at",
        )


class JobWriteSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all())
    required_skills = serializers.ListField(
        child=serializers.CharField(max_length=50), required=False, max_length=30
    )
    # Le recruteur ne peut pas choisir "suspended" : réservé à la modération
    status = serializers.ChoiceField(
        choices=[Job.Status.DRAFT, Job.Status.PUBLISHED, Job.Status.CLOSED],
        default=Job.Status.DRAFT,
    )

    class Meta:
        model = Job
        fields = (
            "title",
            "description",
            "category",
            "country",
            "city",
            "address",
            "experience_level",
            "contract_type",
            "work_mode",
            "required_skills",
            "salary_min",
            "salary_max",
            "currency",
            "deadline",
            "positions_count",
            "status",
        )
        extra_kwargs = {
            "salary_min": {"min_value": 0},
            "salary_max": {"min_value": 0},
            "positions_count": {"min_value": 1},
        }

    def validate_title(self, value):
        return value.strip()

    def validate_country(self, value):
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise serializers.ValidationError(
                "Utilisez le code pays à 2 lettres (ex. TG, FR, CA)."
            )
        return value

    def validate_currency(self, value):
        value = value.strip().upper()
        if value and (len(value) != 3 or not value.isalpha()):
            raise serializers.ValidationError(
                "Utilisez le code devise à 3 lettres (ex. XOF, EUR, USD)."
            )
        return value

    def validate_required_skills(self, value):
        cleaned, seen = [], set()
        for skill in value:
            skill = skill.strip()
            if skill and skill.lower() not in seen:
                seen.add(skill.lower())
                cleaned.append(skill)
        return cleaned

    def validate_deadline(self, value):
        # On ne bloque pas la modification d'une offre dont la date n'a pas changé
        if self.instance and self.instance.deadline == value:
            return value
        if value and value < timezone.localdate():
            raise serializers.ValidationError("La date limite ne peut pas être dans le passé.")
        return value

    def validate(self, attrs):
        def current(field):
            if field in attrs:
                return attrs[field]
            return getattr(self.instance, field, None)

        salary_min, salary_max = current("salary_min"), current("salary_max")
        if salary_min is not None and salary_max is not None and salary_max < salary_min:
            raise serializers.ValidationError(
                {"salary_max": "Le salaire maximum doit être supérieur au minimum."}
            )
        if (salary_min is not None or salary_max is not None) and not current("currency"):
            raise serializers.ValidationError(
                {"currency": "La devise est obligatoire quand un salaire est indiqué."}
            )
        return attrs


class JobModerationSerializer(serializers.Serializer):
    suspend = serializers.BooleanField()
    