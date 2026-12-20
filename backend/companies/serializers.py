from rest_framework import serializers

from .models import Company

MAX_LOGO_SIZE = 2 * 1024 * 1024  # 2 Mo
ALLOWED_LOGO_TYPES = {"image/jpeg", "image/png", "image/webp"}


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "website",
            "logo",
            "country",
            "city",
            "industry",
            "size",
            "is_verified",
            "created_at",
            "updated_at",
        )
        # is_verified n'est jamais modifiable par le recruteur
        read_only_fields = ("id", "slug", "is_verified", "created_at", "updated_at")

    def validate_country(self, value):
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise serializers.ValidationError(
                "Utilisez le code pays à 2 lettres (ex. TG, FR, CA)."
            )
        return value

    def validate_logo(self, value):
        if value.size > MAX_LOGO_SIZE:
            raise serializers.ValidationError("Le logo ne doit pas dépasser 2 Mo.")
        content_type = getattr(value, "content_type", None)
        if content_type and content_type not in ALLOWED_LOGO_TYPES:
            raise serializers.ValidationError("Formats acceptés : JPEG, PNG ou WebP.")
        return value


class CompanyVerifySerializer(serializers.Serializer):
    verified = serializers.BooleanField(default=True)