from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import ProtectedError, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from accounts.permissions import IsCandidate, IsPlatformAdmin, IsRecruiter
from companies.models import Company

from .models import Category, Favorite, Job, public_jobs_q
from .serializers import (
    CategorySerializer,
    JobDetailSerializer,
    JobListSerializer,
    JobModerationSerializer,
    JobWriteSerializer,
)

ALLOWED_ORDERING = {
    "published_at",
    "-published_at",
    "salary_max",
    "-salary_max",
    "deadline",
    "-deadline",
}


def parse_decimal(params, name):
    raw = params.get(name)
    if raw in (None, ""):
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ValidationError({name: "Nombre invalide."})
    if not value.is_finite() or value < 0 or value >= Decimal(10**12):
        raise ValidationError({name: "Nombre invalide."})
    return value


def parse_days(params):
    raw = params.get("posted_within")
    if raw in (None, ""):
        return None
    try:
        days = int(raw)
    except ValueError:
        raise ValidationError({"posted_within": "Nombre de jours invalide."})
    if not 1 <= days <= 365:
        raise ValidationError({"posted_within": "Choisissez entre 1 et 365 jours."})
    return days


def csv_values(params, name):
    return [v.strip() for v in params.get(name, "").split(",") if v.strip()]


def apply_filters(queryset, params):
    """Recherche avancée : tous les filtres sont optionnels et combinables."""
    search = params.get("q", "").strip()
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(company__name__icontains=search)
        )
    if params.get("country"):
        queryset = queryset.filter(country__iexact=params["country"])
    if params.get("city"):
        queryset = queryset.filter(city__icontains=params["city"])
    if params.get("category"):
        queryset = queryset.filter(category__slug=params["category"])
    if params.get("currency"):
        queryset = queryset.filter(currency__iexact=params["currency"])

    # Valeurs multiples séparées par des virgules : ?contract_type=cdi,cdd
    for field in ("contract_type", "experience_level", "work_mode"):
        values = csv_values(params, field)
        if values:
            queryset = queryset.filter(**{f"{field}__in": values})

    if params.get("remote") == "true":
        queryset = queryset.filter(work_mode=Job.WorkMode.REMOTE)
    if params.get("verified") == "true":
        queryset = queryset.filter(company__is_verified=True)

    # Salaire : on garde les offres dont la fourchette rejoint celle demandée
    salary_min = parse_decimal(params, "salary_min")
    if salary_min is not None:
        queryset = queryset.filter(
            Q(salary_max__gte=salary_min)
            | Q(salary_max__isnull=True, salary_min__gte=salary_min)
        )
    salary_max = parse_decimal(params, "salary_max")
    if salary_max is not None:
        queryset = queryset.filter(
            Q(salary_min__lte=salary_max)
            | Q(salary_min__isnull=True, salary_max__lte=salary_max)
        )

    days = parse_days(params)
    if days:
        queryset = queryset.filter(published_at__gte=timezone.now() - timedelta(days=days))

    ordering = params.get("ordering", "-published_at")
    if ordering not in ALLOWED_ORDERING:
        ordering = "-published_at"
    return queryset.order_by(ordering, "-id")


class JobViewSet(viewsets.ModelViewSet):
    lookup_field = "slug"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    # --- Sécurité -----------------------------------------------------------

    def get_permissions(self):
        if self.action in ("list", "retrieve", "categories"):
            classes = [AllowAny]
        elif self.action in ("favorites", "favorite"):
            classes = [IsCandidate]
        elif self.action == "moderate":
            classes = [IsPlatformAdmin]
        else:  # create, partial_update, destroy, mine
            classes = [IsRecruiter]
        return [permission() for permission in classes]

    def get_throttles(self):
        if self.action == "create":
            self.throttle_scope = "job_create"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    # --- Données ------------------------------------------------------------

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return JobWriteSerializer
        if self.action == "retrieve":
            return JobDetailSerializer
        if self.action == "moderate":
            return JobModerationSerializer
        return JobListSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        user = getattr(self.request, "user", None)
        if user is not None and user.is_authenticated and user.is_candidate:
            context["favorite_job_ids"] = set(
                Favorite.objects.filter(user=user).values_list("job_id", flat=True)
            )
        return context

    def get_queryset(self):
        queryset = Job.objects.select_related("company", "category")
        user = self.request.user

        # Le recruteur ne voit et ne modifie que les offres de SON entreprise
        if self.action in ("partial_update", "destroy", "mine"):
            return queryset.filter(company__owner=user)
        if self.action == "moderate":
            return queryset
        if self.action == "favorites":
            return queryset.filter(public_jobs_q(), favorites__user=user)
        if self.action == "retrieve":
            if user.is_authenticated and user.is_platform_admin:
                return queryset
            visible = public_jobs_q()
            if user.is_authenticated:
                visible |= Q(company__owner=user)
            return queryset.filter(visible)

        queryset = queryset.filter(public_jobs_q())
        if self.action == "list":
            queryset = apply_filters(queryset, self.request.query_params)
        return queryset

    def detail_response(self, job, status_code=200):
        data = JobDetailSerializer(job, context=self.get_serializer_context()).data
        return Response(data, status=status_code)

    @staticmethod
    def refuse_if_suspended(job):
        if job.status == Job.Status.SUSPENDED:
            raise PermissionDenied("Cette offre a été suspendue par la modération.")

    # --- Opérations du recruteur --------------------------------------------

    def create(self, request, *args, **kwargs):
        company = Company.objects.filter(owner=request.user).first()
        if company is None:
            raise ValidationError(
                {"detail": "Créez d'abord votre entreprise avant de publier une offre."}
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # L'entreprise vient toujours de l'utilisateur connecté, jamais du client
        job = serializer.save(company=company, posted_by=request.user)
        return self.detail_response(job, 201)

    def partial_update(self, request, *args, **kwargs):
        job = self.get_object()
        self.refuse_if_suspended(job)
        serializer = self.get_serializer(job, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        job = serializer.save()
        return self.detail_response(job)

    def destroy(self, request, *args, **kwargs):
        job = self.get_object()
        self.refuse_if_suspended(job)
        try:
            job.delete()
        except ProtectedError:
            raise ValidationError(
                {
                    "detail": "Cette offre est liée à des candidatures ou à des "
                    "signalements : clôturez-la au lieu de la supprimer."
                }
            )
        return Response(status=204)

    @action(detail=False, methods=["get"])
    def mine(self, request):
        """Toutes les offres du recruteur, tous statuts confondus."""
        queryset = self.get_queryset()
        status_param = request.query_params.get("status")
        if status_param:
            queryset = queryset.filter(status=status_param)
        page = self.paginate_queryset(queryset.order_by("-created_at"))
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    # --- Public -------------------------------------------------------------

    @action(detail=False, methods=["get"])
    def categories(self, request):
        return Response(CategorySerializer(Category.objects.all(), many=True).data)

    # --- Favoris du candidat ------------------------------------------------

    @action(detail=False, methods=["get"])
    def favorites(self, request):
        page = self.paginate_queryset(self.get_queryset().order_by("-published_at", "-id"))
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(detail=True, methods=["post", "delete"])
    def favorite(self, request, slug=None):
        if request.method == "DELETE":
            Favorite.objects.filter(user=request.user, job__slug=slug).delete()
            return Response(status=204)
        job = self.get_object()
        _favorite, created = Favorite.objects.get_or_create(user=request.user, job=job)
        return Response({"is_favorite": True}, status=201 if created else 200)

    # --- Modération (administrateur) ----------------------------------------

    @action(detail=True, methods=["post"])
    def moderate(self, request, slug=None):
        """Suspend une offre, ou la lève de suspension (elle repasse alors en brouillon)."""
        job = self.get_object()
        serializer = JobModerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data["suspend"]:
            job.status = Job.Status.SUSPENDED
        elif job.status == Job.Status.SUSPENDED:
            job.status = Job.Status.DRAFT
        job.save(update_fields=["status", "updated_at"])
        return self.detail_response(job)