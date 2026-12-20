from pathlib import Path

from django.core.files.base import ContentFile
from rest_framework import serializers

from accounts.models import User
from candidates.models import CandidateProfile
from candidates.serializers import CVUploadSerializer
from jobs.models import Job, public_jobs_q

from .models import Application


class ApplicationJobSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_slug = serializers.CharField(source="company.slug", read_only=True)

    class Meta:
        model = Job
        fields = ("id", "slug", "title", "country", "city", "company_name", "company_slug")


class ApplicantSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "full_name", "email")


class ApplicationListSerializer(serializers.ModelSerializer):
    job = ApplicationJobSerializer(read_only=True)
    candidate = ApplicantSummarySerializer(read_only=True)

    class Meta:
        model = Application
        fields = ("id", "job", "candidate", "status", "created_at", "updated_at")


class ApplicationDetailSerializer(ApplicationListSerializer):
    candidate = serializers.SerializerMethodField()
    has_cv = serializers.SerializerMethodField()

    class Meta(ApplicationListSerializer.Meta):
        fields = ApplicationListSerializer.Meta.fields + (
            "cover_letter",
            "cv_original_name",
            "has_cv",
        )

    def get_has_cv(self, obj) -> bool:
        return bool(obj.cv)

    def get_candidate(self, obj) -> dict:
        user = obj.candidate
        data = {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number,
        }
        profile = getattr(user, "candidate_profile", None)
        if profile:
            data.update(
                {
                    "headline": profile.headline,
                    "country": profile.country,
                    "city": profile.city,
                    "skills": [skill.name for skill in profile.skills.all()],
                }
            )
        return data


class ApplicationCreateSerializer(serializers.Serializer):
    job = serializers.SlugRelatedField(slug_field="slug", queryset=Job.objects.all())
    cover_letter = serializers.CharField(
        max_length=5000, required=False, allow_blank=True, default=""
    )
    cv = serializers.FileField(required=False)

    def validate_job(self, job):
        # Seules les offres publiées et non expirées acceptent des candidatures
        if not Job.objects.filter(public_jobs_q(), pk=job.pk).exists():
            raise serializers.ValidationError("Cette offre n'est plus disponible.")
        return job

    def validate_cv(self, value):
        # Même contrôle que pour le CV du profil : extension, taille, contenu réel
        return CVUploadSerializer().validate_cv(value)

    def validate(self, attrs):
        user = self.context["request"].user
        if Application.objects.filter(candidate=user, job=attrs["job"]).exists():
            raise serializers.ValidationError({"job": "Vous avez déjà postulé à cette offre."})

        self._profile = None
        if not attrs.get("cv"):
            profile = CandidateProfile.objects.filter(user=user).first()
            if profile is None or not profile.cv:
                raise serializers.ValidationError(
                    {"cv": "Ajoutez un CV à votre profil ou joignez-en un à votre candidature."}
                )
            self._profile = profile
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        uploaded = validated_data.pop("cv", None)
        application = Application(candidate=user, **validated_data)

        if uploaded:
            application.cv = uploaded
            application.cv_original_name = Path(uploaded.name).name[:255]
        else:
            # Copie du CV du profil : la candidature garde sa propre version
            with self._profile.cv.open("rb") as source:
                content = source.read()
            application.cv = ContentFile(content, name="cv.pdf")
            application.cv_original_name = self._profile.cv_original_name or "cv.pdf"

        application.save()
        return application


class ApplicationStatusSerializer(serializers.Serializer):
    # Le recruteur ne peut ni remettre "en attente" ni "retirer" une candidature
    status = serializers.ChoiceField(
        choices=[
            Application.Status.IN_REVIEW,
            Application.Status.SHORTLISTED,
            Application.Status.INTERVIEW,
            Application.Status.ACCEPTED,
            Application.Status.REJECTED,
        ]
    )