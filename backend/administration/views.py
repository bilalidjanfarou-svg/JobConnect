from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from accounts.models import User
from accounts.permissions import IsPlatformAdmin
from applications.models import Application
from companies.models import Company
from jobs.models import Job, public_jobs_q
from reports.models import Report

from .serializers import (
    AdminReportSerializer,
    AdminUserSerializer,
    ReportResolveSerializer,
    UserSuspendSerializer,
)


def count_by(queryset, field, choices):
    """Compte par valeur, en incluant les valeurs à zéro."""
    rows = {
        row[field]: row["total"]
        for row in queryset.values(field).annotate(total=Count("id")).order_by()
    }
    return {value: rows.get(value, 0) for value, _label in choices}


class StatsView(APIView):
    permission_classes = [IsPlatformAdmin]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        now = timezone.now()
        since = now - timedelta(days=30)

        users = User.objects.all()
        companies = Company.objects.all()
        jobs = Job.objects.all()
        applications = Application.objects.all()
        reports = Report.objects.all()

        top_categories = (
            Job.objects.filter(public_jobs_q())
            .values("category__slug", "category__name")
            .annotate(total=Count("id"))
            .order_by("-total", "category__name")[:5]
        )

        return Response(
            {
                "generated_at": now,
                "users": {
                    "total": users.count(),
                    "active": users.filter(is_active=True).count(),
                    "suspended": users.filter(is_active=False).count(),
                    "by_role": count_by(users, "role", User.Role.choices),
                    "new_last_30_days": users.filter(date_joined__gte=since).count(),
                },
                "companies": {
                    "total": companies.count(),
                    "verified": companies.filter(is_verified=True).count(),
                    "unverified": companies.filter(is_verified=False).count(),
                },
                "jobs": {
                    "total": jobs.count(),
                    "by_status": count_by(jobs, "status", Job.Status.choices),
                    "new_last_30_days": jobs.filter(created_at__gte=since).count(),
                },
                "applications": {
                    "total": applications.count(),
                    "by_status": count_by(applications, "status", Application.Status.choices),
                    "new_last_30_days": applications.filter(created_at__gte=since).count(),
                },
                "reports": {
                    "total": reports.count(),
                    "open": reports.filter(status=Report.Status.OPEN).count(),
                },
                "top_categories": [
                    {
                        "slug": row["category__slug"],
                        "name": row["category__name"],
                        "jobs": row["total"],
                    }
                    for row in top_categories
                ],
            }
        )


class AdminUserViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminUserSerializer
    permission_classes = [IsPlatformAdmin]

    def get_queryset(self):
        queryset = User.objects.all().order_by("-date_joined", "-id")
        params = self.request.query_params

        if params.get("role"):
            queryset = queryset.filter(role=params["role"])
        is_active = params.get("is_active")
        if is_active in ("true", "false"):
            queryset = queryset.filter(is_active=(is_active == "true"))
        search = params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return queryset

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        """Suspend un compte (ou le réactive). Les administrateurs sont protégés."""
        user = self.get_object()
        serializer = UserSuspendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        suspend = serializer.validated_data["suspend"]

        if user.pk == request.user.pk or user.is_platform_admin:
            raise ValidationError({"detail": "Impossible de suspendre un administrateur."})

        with transaction.atomic():
            user.is_active = not suspend
            user.save(update_fields=["is_active"])

            if suspend:
                # Invalide les sessions existantes (le refresh token ne marche plus)
                for token in OutstandingToken.objects.filter(user=user):
                    BlacklistedToken.objects.get_or_create(token=token)
                # Retire du public les offres d'un recruteur suspendu
                Job.objects.filter(
                    company__owner=user, status=Job.Status.PUBLISHED
                ).update(status=Job.Status.SUSPENDED, updated_at=timezone.now())

        return Response(AdminUserSerializer(user).data)


class AdminReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminReportSerializer
    permission_classes = [IsPlatformAdmin]

    def get_queryset(self):
        queryset = Report.objects.select_related(
            "reporter", "handled_by", "job", "job__company"
        )
        params = self.request.query_params
        if params.get("status"):
            queryset = queryset.filter(status=params["status"])
        if params.get("reason"):
            queryset = queryset.filter(reason=params["reason"])
        if params.get("job"):
            queryset = queryset.filter(job__slug=params["job"])
        return queryset

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        """Traite un signalement : résolu (avec ou sans suspension de l'offre) ou rejeté."""
        report = self.get_object()
        if report.status != Report.Status.OPEN:
            raise ValidationError({"detail": "Ce signalement est déjà traité."})

        serializer = ReportResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            if data["suspend_job"]:
                job = report.job
                if job.status != Job.Status.SUSPENDED:
                    job.status = Job.Status.SUSPENDED
                    # Déclenche aussi la notification au recruteur
                    job.save(update_fields=["status", "updated_at"])

            report.status = data["status"]
            report.admin_note = data["admin_note"]
            report.handled_by = request.user
            report.handled_at = timezone.now()
            report.save()

        return Response(AdminReportSerializer(report).data)