from rest_framework import serializers

from jobs.models import Job, public_jobs_q

from .models import Report


class ReportCreateSerializer(serializers.ModelSerializer):
    job = serializers.SlugRelatedField(slug_field="slug", queryset=Job.objects.all())

    class Meta:
        model = Report
        fields = ("id", "job", "reason", "details", "status", "created_at")
        read_only_fields = ("id", "status", "created_at")

    def validate_job(self, job):
        # On ne signale que ce que le public peut voir
        if not Job.objects.filter(public_jobs_q(), pk=job.pk).exists():
            raise serializers.ValidationError("Cette offre n'est plus disponible.")
        return job

    def validate(self, attrs):
        user = self.context["request"].user
        job = attrs["job"]
        if job.company.owner_id == user.id:
            raise serializers.ValidationError(
                {"job": "Vous ne pouvez pas signaler votre propre offre."}
            )
        if Report.objects.filter(reporter=user, job=job).exists():
            raise serializers.ValidationError({"job": "Vous avez déjà signalé cette offre."})
        return attrs