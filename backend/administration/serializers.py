from rest_framework import serializers

from accounts.models import User
from jobs.models import Job
from reports.models import Report


class AdminUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "phone_number",
            "role",
            "is_active",
            "date_joined",
            "last_login",
        )
        read_only_fields = fields


class UserSuspendSerializer(serializers.Serializer):
    suspend = serializers.BooleanField()


class ReportUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "full_name")


class ReportJobSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    # Permet à l'admin de retrouver le compte à suspendre en cas de fraude
    company_owner_id = serializers.IntegerField(source="company.owner_id", read_only=True)

    class Meta:
        model = Job
        fields = ("id", "slug", "title", "status", "company_name", "company_owner_id")


class AdminReportSerializer(serializers.ModelSerializer):
    reporter = ReportUserSerializer(read_only=True)
    job = ReportJobSerializer(read_only=True)
    handled_by = ReportUserSerializer(read_only=True)

    class Meta:
        model = Report
        fields = (
            "id",
            "reason",
            "details",
            "status",
            "admin_note",
            "reporter",
            "job",
            "handled_by",
            "handled_at",
            "created_at",
        )
        read_only_fields = fields


class ReportResolveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[Report.Status.RESOLVED, Report.Status.DISMISSED]
    )
    admin_note = serializers.CharField(
        max_length=2000, required=False, allow_blank=True, default=""
    )
    suspend_job = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if attrs["suspend_job"] and attrs["status"] == Report.Status.DISMISSED:
            raise serializers.ValidationError(
                {"suspend_job": "Impossible de suspendre l'offre d'un signalement rejeté."}
            )
        return attrs