from pathlib import Path

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsCandidate

from .access import can_view_cv
from .models import CandidateProfile, Education, Experience, Skill
from .serializers import (
    CandidateProfileSerializer,
    CVUploadSerializer,
    EducationSerializer,
    ExperienceSerializer,
    SkillSerializer,
)


def get_or_create_profile(user):
    profile, _created = CandidateProfile.objects.get_or_create(user=user)
    return profile


def cv_response(profile):
    if not profile.cv:
        raise NotFound("Aucun CV disponible.")
    response = FileResponse(
        profile.cv.open("rb"),
        as_attachment=True,
        filename=profile.cv_original_name or "cv.pdf",
        content_type="application/pdf",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


class MyProfileView(generics.RetrieveUpdateAPIView):
    """Profil du candidat connecté (créé automatiquement au premier accès)."""

    serializer_class = CandidateProfileSerializer
    permission_classes = [IsCandidate]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return get_or_create_profile(self.request.user)


class ProfileChildViewSet(viewsets.ModelViewSet):
    """Base commune : chaque candidat ne voit et ne modifie que ses propres éléments."""

    model = None
    permission_classes = [IsCandidate]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return self.model.objects.filter(profile__user=self.request.user)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request and self.request.user.is_authenticated:
            context["profile"] = CandidateProfile.objects.filter(
                user=self.request.user
            ).first()
        return context

    def perform_create(self, serializer):
        serializer.save(profile=get_or_create_profile(self.request.user))


class SkillViewSet(ProfileChildViewSet):
    model = Skill
    serializer_class = SkillSerializer


class ExperienceViewSet(ProfileChildViewSet):
    model = Experience
    serializer_class = ExperienceSerializer


class EducationViewSet(ProfileChildViewSet):
    model = Education
    serializer_class = EducationSerializer


class MyCVView(APIView):
    """CV du candidat connecté : télécharger (GET), envoyer ou remplacer (PUT), supprimer (DELETE)."""

    permission_classes = [IsCandidate]
    parser_classes = [MultiPartParser]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request):
        return cv_response(get_or_create_profile(request.user))

    @extend_schema(request=CVUploadSerializer, responses=CandidateProfileSerializer)
    def put(self, request):
        serializer = CVUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = serializer.validated_data["cv"]

        profile = get_or_create_profile(request.user)
        if profile.cv:
            profile.cv.delete(save=False)  # supprime l'ancien fichier du disque

        profile.cv = uploaded
        profile.cv_original_name = Path(uploaded.name).name[:255]
        profile.cv_uploaded_at = timezone.now()
        profile.save()

        return Response(
            CandidateProfileSerializer(profile, context={"request": request}).data
        )

    @extend_schema(responses={204: None})
    def delete(self, request):
        profile = get_or_create_profile(request.user)
        if profile.cv:
            profile.cv.delete(save=False)
        profile.cv = ""
        profile.cv_original_name = ""
        profile.cv_uploaded_at = None
        profile.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CandidateCVDownloadView(APIView):
    """Téléchargement du CV d'un candidat par une personne autorisée."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, pk):
        profile = get_object_or_404(CandidateProfile, pk=pk)
        if not can_view_cv(request.user, profile):
            raise PermissionDenied("Vous n'avez pas accès à ce CV.")
        return cv_response(profile)