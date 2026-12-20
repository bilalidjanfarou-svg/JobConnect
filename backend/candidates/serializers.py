from pathlib import Path

from rest_framework import serializers

from .models import CandidateProfile, Education, Experience, Skill

MAX_CV_SIZE = 5 * 1024 * 1024  # 5 Mo
MAX_PHOTO_SIZE = 2 * 1024 * 1024  # 2 Mo
ALLOWED_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name", "level")

    def validate_name(self, value):
        value = value.strip()
        profile = self.context.get("profile")
        if profile:
            duplicates = Skill.objects.filter(profile=profile, name__iexact=value)
            if self.instance:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError("Vous avez déjà ajouté cette compétence.")
        return value


class ExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Experience
        fields = (
            "id",
            "job_title",
            "company_name",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "description",
        )

    def validate(self, attrs):
        instance = self.instance
        start = attrs.get("start_date", getattr(instance, "start_date", None))
        end = attrs.get("end_date", getattr(instance, "end_date", None))
        is_current = attrs.get("is_current", getattr(instance, "is_current", False))

        # Un poste actuel n'a pas de date de fin
        if is_current:
            attrs["end_date"] = None
            end = None

        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "La date de fin doit être après la date de début."}
            )
        return attrs


class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Education
        fields = (
            "id",
            "school",
            "degree",
            "field_of_study",
            "start_date",
            "end_date",
            "description",
        )

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": "La date de fin doit être après la date de début."}
            )
        return attrs


class CandidateProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    has_cv = serializers.SerializerMethodField()
    skills = SkillSerializer(many=True, read_only=True)
    experiences = ExperienceSerializer(many=True, read_only=True)
    educations = EducationSerializer(many=True, read_only=True)

    class Meta:
        model = CandidateProfile
        fields = (
            "id",
            "full_name",
            "email",
            "headline",
            "bio",
            "country",
            "city",
            "photo",
            "has_cv",
            "cv_original_name",
            "cv_uploaded_at",
            "skills",
            "experiences",
            "educations",
            "updated_at",
        )
        read_only_fields = ("id", "cv_original_name", "cv_uploaded_at", "updated_at")

    def get_has_cv(self, obj) -> bool:
        return bool(obj.cv)

    def validate_country(self, value):
        value = value.strip().upper()
        if value and (len(value) != 2 or not value.isalpha()):
            raise serializers.ValidationError(
                "Utilisez le code pays à 2 lettres (ex. TG, FR, CA)."
            )
        return value

    def validate_photo(self, value):
        if value and value.size > MAX_PHOTO_SIZE:
            raise serializers.ValidationError("La photo ne doit pas dépasser 2 Mo.")
        content_type = getattr(value, "content_type", None)
        if content_type and content_type not in ALLOWED_PHOTO_TYPES:
            raise serializers.ValidationError("Formats acceptés : JPEG, PNG ou WebP.")
        return value


class CVUploadSerializer(serializers.Serializer):
    cv = serializers.FileField()

    def validate_cv(self, value):
        if Path(value.name).suffix.lower() != ".pdf":
            raise serializers.ValidationError("Le CV doit être un fichier PDF.")
        if value.size > MAX_CV_SIZE:
            raise serializers.ValidationError("Le CV ne doit pas dépasser 5 Mo.")
        # On vérifie le contenu réel, pas seulement l'extension
        header = value.read(5)
        value.seek(0)
        if header != b"%PDF-":
            raise serializers.ValidationError("Ce fichier n'est pas un PDF valide.")
        return value