import pytest
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company
from jobs.models import Category, Job
from notifications.models import Notification
from reports.models import Report

PASSWORD = "Mot2Passe!Solide"
STATS = "/api/admin/stats/"
USERS = "/api/admin/users/"
REPORTS = "/api/admin/reports/"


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


@pytest.mark.django_db
class TestAccessControl:
    @pytest.mark.parametrize("url", [STATS, USERS, REPORTS])
    def test_only_admins_can_read(self, api_client, candidate_user, recruiter_user, url):
        assert api_client.get(url).status_code == 401
        api_client.force_authenticate(candidate_user)
        assert api_client.get(url).status_code == 403
        api_client.force_authenticate(recruiter_user)
        assert api_client.get(url).status_code == 403

    def test_non_admin_cannot_suspend_or_resolve(
        self, api_client, candidate_user, recruiter_user, job
    ):
        report = Report.objects.create(reporter=candidate_user, job=job, reason="fraud")
        api_client.force_authenticate(candidate_user)
        assert api_client.post(
            f"{USERS}{recruiter_user.pk}/suspend/", {"suspend": True}, format="json"
        ).status_code == 403
        assert api_client.post(
            f"{REPORTS}{report.pk}/resolve/", {"status": "resolved"}, format="json"
        ).status_code == 403
        recruiter_user.refresh_from_db()
        assert recruiter_user.is_active is True


@pytest.mark.django_db
class TestStats:
    def test_stats_for_admin(self, api_client, admin_account, candidate_user, recruiter_user, job):
        api_client.force_authenticate(admin_account)
        response = api_client.get(STATS)
        assert response.status_code == 200
        data = response.data
        assert data["users"]["total"] == 3
        assert data["users"]["by_role"] == {"candidate": 1, "recruiter": 1, "admin": 1}
        assert data["companies"] == {"total": 1, "verified": 0, "unverified": 1}
        assert data["jobs"]["by_status"]["published"] == 1
        assert data["jobs"]["by_status"]["draft"] == 0
        assert data["applications"]["total"] == 0
        assert data["reports"] == {"total": 0, "open": 0}
        assert data["top_categories"][0]["slug"] == "informatique"


@pytest.mark.django_db
class TestUsers:
    def test_list_and_filters(self, api_client, admin_account, candidate_user, recruiter_user):
        api_client.force_authenticate(admin_account)
        response = api_client.get(USERS)
        assert response.data["count"] == 3
        assert "password" not in response.data["results"][0]

        assert api_client.get(USERS, {"role": "recruiter"}).data["count"] == 1
        assert api_client.get(USERS, {"q": "recruteur1"}).data["count"] == 1

        candidate_user.is_active = False
        candidate_user.save()
        assert api_client.get(USERS, {"is_active": "false"}).data["count"] == 1

    def test_suspension_blocks_existing_tokens(self, api_client, admin_account, candidate_user):
        client = APIClient()
        login = client.post(
            "/api/auth/login/",
            {"email": "candidat1@example.com", "password": PASSWORD},
            format="json",
        )
        assert login.status_code == 200
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        assert client.get("/api/auth/me/").status_code == 200

        api_client.force_authenticate(admin_account)
        response = api_client.post(
            f"{USERS}{candidate_user.pk}/suspend/", {"suspend": True}, format="json"
        )
        assert response.status_code == 200
        assert response.data["is_active"] is False

        assert client.get("/api/auth/me/").status_code == 401
        client.credentials()
        refreshed = client.post(
            "/api/auth/token/refresh/", {"refresh": login.data["refresh"]}, format="json"
        )
        assert refreshed.status_code == 401

    def test_suspending_a_recruiter_hides_their_jobs(
        self, api_client, admin_account, recruiter_user, job
    ):
        api_client.force_authenticate(admin_account)
        api_client.post(
            f"{USERS}{recruiter_user.pk}/suspend/", {"suspend": True}, format="json"
        )
        job.refresh_from_db()
        assert job.status == "suspended"

        api_client.force_authenticate(None)
        assert api_client.get("/api/jobs/").data["count"] == 0

    def test_reactivation_keeps_jobs_suspended(
        self, api_client, admin_account, recruiter_user, job
    ):
        api_client.force_authenticate(admin_account)
        url = f"{USERS}{recruiter_user.pk}/suspend/"
        api_client.post(url, {"suspend": True}, format="json")
        api_client.post(url, {"suspend": False}, format="json")
        recruiter_user.refresh_from_db()
        job.refresh_from_db()
        assert recruiter_user.is_active is True
        assert job.status == "suspended"  # l'admin décide de les rétablir un par un

    def test_admins_cannot_be_suspended(self, api_client, admin_account):
        other_admin = User.objects.create_superuser(
            email="admin2@example.com",
            password=PASSWORD,
            first_name="Autre",
            last_name="Admin",
        )
        api_client.force_authenticate(admin_account)
        for target in (other_admin, admin_account):
            response = api_client.post(
                f"{USERS}{target.pk}/suspend/", {"suspend": True}, format="json"
            )
            assert response.status_code == 400
            target.refresh_from_db()
            assert target.is_active is True


@pytest.mark.django_db
class TestReports:
    def test_list_filters_and_detail(
        self, api_client, admin_account, candidate_user, other_candidate_user, recruiter_user, job
    ):
        open_report = Report.objects.create(reporter=candidate_user, job=job, reason="fraud")
        Report.objects.create(
            reporter=other_candidate_user, job=job, reason="spam", status="dismissed"
        )
        api_client.force_authenticate(admin_account)

        assert api_client.get(REPORTS).data["count"] == 2
        assert api_client.get(REPORTS, {"status": "open"}).data["count"] == 1
        assert api_client.get(REPORTS, {"reason": "spam"}).data["count"] == 1
        assert api_client.get(REPORTS, {"job": job.slug}).data["count"] == 2

        detail = api_client.get(f"{REPORTS}{open_report.pk}/")
        assert detail.status_code == 200
        assert detail.data["reporter"]["email"] == "candidat1@example.com"
        assert detail.data["job"]["company_owner_id"] == recruiter_user.pk

    def test_resolve_and_suspend_the_job(
        self, api_client, admin_account, candidate_user, recruiter_user, job
    ):
        report = Report.objects.create(reporter=candidate_user, job=job, reason="fraud")
        api_client.force_authenticate(admin_account)

        response = api_client.post(
            f"{REPORTS}{report.pk}/resolve/",
            {"status": "resolved", "admin_note": "Offre frauduleuse", "suspend_job": True},
            format="json",
        )
        assert response.status_code == 200
        report.refresh_from_db()
        job.refresh_from_db()
        assert report.status == "resolved"
        assert report.handled_by == admin_account
        assert report.handled_at is not None
        assert report.admin_note == "Offre frauduleuse"
        assert job.status == "suspended"
        assert Notification.objects.filter(
            user=recruiter_user, type="job_suspended"
        ).exists()

    def test_dismiss_keeps_the_job_online(self, api_client, admin_account, candidate_user, job):
        report = Report.objects.create(reporter=candidate_user, job=job, reason="spam")
        api_client.force_authenticate(admin_account)
        response = api_client.post(
            f"{REPORTS}{report.pk}/resolve/", {"status": "dismissed"}, format="json"
        )
        assert response.status_code == 200
        job.refresh_from_db()
        assert job.status == "published"

    def test_cannot_dismiss_and_suspend_together(
        self, api_client, admin_account, candidate_user, job
    ):
        report = Report.objects.create(reporter=candidate_user, job=job, reason="spam")
        api_client.force_authenticate(admin_account)
        response = api_client.post(
            f"{REPORTS}{report.pk}/resolve/",
            {"status": "dismissed", "suspend_job": True},
            format="json",
        )
        assert response.status_code == 400

    def test_cannot_resolve_twice(self, api_client, admin_account, candidate_user, job):
        report = Report.objects.create(reporter=candidate_user, job=job, reason="spam")
        api_client.force_authenticate(admin_account)
        url = f"{REPORTS}{report.pk}/resolve/"
        assert api_client.post(url, {"status": "dismissed"}, format="json").status_code == 200
        assert api_client.post(url, {"status": "resolved"}, format="json").status_code == 400