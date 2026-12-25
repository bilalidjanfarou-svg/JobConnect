import pytest

from companies.models import Company
from jobs.models import Category, Job
from reports.models import Report

URL = "/api/reports/"


@pytest.fixture
def company(db, recruiter_user):
    return Company.objects.create(owner=recruiter_user, name="Togo Tech", country="TG")


@pytest.fixture
def job(company):
    category = Category.objects.create(name="Informatique", name_en="IT", slug="informatique")
    return Job.objects.create(
        company=company,
        posted_by=company.owner,
        title="Développeur Python",
        description="Description du poste",
        category=category,
        country="TG",
        experience_level="junior",
        contract_type="cdi",
        status=Job.Status.PUBLISHED,
    )


def payload(job, **overrides):
    data = {
        "job": job.slug,
        "reason": "fraud",
        "details": "Demande de paiement avant l'entretien.",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
class TestCreateReport:
    def test_candidate_can_report_a_job(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, payload(job), format="json")
        assert response.status_code == 201
        assert response.data["status"] == "open"
        report = Report.objects.get()
        assert report.reporter == candidate_user
        assert report.job == job

    def test_other_recruiter_can_report_a_job(self, api_client, other_recruiter_user, job):
        api_client.force_authenticate(other_recruiter_user)
        assert api_client.post(URL, payload(job), format="json").status_code == 201

    def test_owner_cannot_report_own_job(self, api_client, recruiter_user, job):
        api_client.force_authenticate(recruiter_user)
        assert api_client.post(URL, payload(job), format="json").status_code == 400
        assert Report.objects.count() == 0

    def test_cannot_report_twice(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        first = api_client.post(URL, payload(job), format="json")
        second = api_client.post(URL, payload(job, reason="spam"), format="json")
        assert first.status_code == 201
        assert second.status_code == 400
        assert Report.objects.count() == 1

    @pytest.mark.parametrize("status", ["draft", "closed", "suspended"])
    def test_cannot_report_unavailable_job(self, api_client, candidate_user, job, status):
        job.status = status
        job.save()
        api_client.force_authenticate(candidate_user)
        assert api_client.post(URL, payload(job), format="json").status_code == 400

    def test_invalid_reason_and_unknown_job(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        assert api_client.post(URL, payload(job, reason="nope"), format="json").status_code == 400
        assert api_client.post(URL, payload(job, job="inconnue"), format="json").status_code == 400

    def test_anonymous_cannot_report(self, api_client, job):
        assert api_client.post(URL, payload(job), format="json").status_code == 401

    def test_reported_job_cannot_be_deleted(
        self, api_client, candidate_user, recruiter_user, job
    ):
        api_client.force_authenticate(candidate_user)
        api_client.post(URL, payload(job), format="json")

        api_client.force_authenticate(recruiter_user)
        response = api_client.delete(f"/api/jobs/{job.slug}/")
        assert response.status_code == 400
        assert Job.objects.filter(pk=job.pk).exists()