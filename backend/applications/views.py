from django.db import IntegrityError, transaction
from django.http import FileResponse
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from accounts.permissions import IsCandidate, IsRecruiter

from .models import Application
from .serializers import (
    ApplicationCreateSerializer,
    ApplicationDetailSerializer,
    ApplicationListSerializer,
    ApplicationStatusSerializer,
)


class ApplicationViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Candidatures : chaque rôle ne voit que ce qui le concerne."""

    parser_classes = [JSONParser, MultiPartParser, FormParser]

    # --- Sécurité -----------------------------------------------------------

    def get_permissions(self):
        if self.action in ("create", "withdraw"):
            classes = [IsCandidate]
        elif self.action == "set_status":
            classes = [IsRecruiter]
        else:  # list, retrieve, cv
            classes = [IsAuthenticated]
        return [permission() for permission in classes]

    def get_throttles(self):
        if self.action == "create":
            self.throttle_scope = "apply"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    # --- Données ------------------------------------------------------------

    def get_serializer_class(self):
        if self.action == "create":
            return ApplicationCreateSerializer
        if self.action == "retrieve":
            return ApplicationDetailSerializer
        return ApplicationListSerializer

    def get_queryset(self):
        queryset = Application.objects.select_related(
            "job", "job__company", "candidate"
        )
        user = self.request.user
        if not user.is_authenticated:
            return queryset.none()

        # Le filtrage par rôle est la protection principale : hors périmètre = 404
        if user.is_platform_admin:
            pass
        elif user.is_recruiter:
            queryset = queryset.filter(job__company__owner=user)
        else:
            queryset = queryset.filter(candidate=user)

        if self.action == "list":
            params = self.request.query_params
            if params.get("status"):
                queryset = queryset.filter(status=params["status"])
            if params.get("job"):
                queryset = queryset.filter(job__slug=params["job"])
        return queryset.order_by("-created_at", "-id")

    def detail_response(self, application, status_code=200):
        data = ApplicationDetailSerializer(
            application, context=self.get_serializer_context()
        ).data
        return Response(data, status=status_code)

    # --- Candidat -----------------------------------------------------------

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                application = serializer.save()
        except IntegrityError:
            # Deux envois simultanés : la contrainte en base arrête le second
            raise ValidationError({"job": "Vous avez déjà postulé à cette offre."})
        return self.detail_response(application, 201)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        application = self.get_object()
        if application.status in Application.FINAL_STATUSES:
            raise ValidationError({"detail": "Cette candidature ne peut plus être retirée."})
        application.status = Application.Status.WITHDRAWN
        application.save(update_fields=["status", "updated_at"])
        return self.detail_response(application)

    # --- Recruteur ----------------------------------------------------------

    @action(detail=True, methods=["patch"], url_path="status")
    def set_status(self, request, pk=None):
        application = self.get_object()
        if application.status == Application.Status.WITHDRAWN:
            raise ValidationError({"detail": "Le candidat a retiré sa candidature."})
        serializer = ApplicationStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application.status = serializer.validated_data["status"]
        application.save(update_fields=["status", "updated_at"])
        return self.detail_response(application)

    # --- CV de la candidature -----------------------------------------------

    @action(detail=True, methods=["get"])
    def cv(self, request, pk=None):
        """Le candidat, le recruteur concerné et l'admin : get_object() filtre déjà."""
        application = self.get_object()
        if not application.cv:
            raise NotFound("Aucun CV disponible.")
        response = FileResponse(
            application.cv.open("rb"),
            as_attachment=True,
            filename=application.cv_original_name or "cv.pdf",
            content_type="application/pdf",
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response