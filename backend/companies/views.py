from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsPlatformAdmin, IsRecruiter

from .models import Company
from .serializers import CompanySerializer, CompanyVerifySerializer


class CompanyListCreateView(generics.ListCreateAPIView):
    """Liste publique des entreprises ; création réservée aux recruteurs."""

    serializer_class = CompanySerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsRecruiter()]
        return [AllowAny()]

    def get_queryset(self):
        queryset = Company.objects.all()
        params = self.request.query_params

        country = params.get("country")
        if country:
            queryset = queryset.filter(country__iexact=country)

        search = params.get("q")
        if search:
            queryset = queryset.filter(name__icontains=search)

        if params.get("verified") == "true":
            queryset = queryset.filter(is_verified=True)

        return queryset

    def perform_create(self, serializer):
        if Company.objects.filter(owner=self.request.user).exists():
            raise ValidationError({"detail": "Vous avez déjà une entreprise."})
        serializer.save(owner=self.request.user)


class CompanyDetailView(generics.RetrieveAPIView):
    """Page publique d'une entreprise, par son slug."""

    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"


class MyCompanyView(generics.RetrieveUpdateAPIView):
    """Entreprise du recruteur connecté : lecture et modification partielle."""

    serializer_class = CompanySerializer
    permission_classes = [IsRecruiter]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        # On ne cherche que l'entreprise de l'utilisateur : impossible de modifier celle d'un autre
        return get_object_or_404(Company, owner=self.request.user)


class CompanyVerifyView(APIView):
    """Vérification ou retrait de la vérification d'une entreprise (administrateur)."""

    permission_classes = [IsPlatformAdmin]

    @extend_schema(request=CompanyVerifySerializer, responses=CompanySerializer)
    def post(self, request, slug):
        company = get_object_or_404(Company, slug=slug)
        serializer = CompanyVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company.is_verified = serializer.validated_data["verified"]
        company.verified_at = timezone.now() if company.is_verified else None
        company.save(update_fields=["is_verified", "verified_at", "updated_at"])

        return Response(CompanySerializer(company, context={"request": request}).data)