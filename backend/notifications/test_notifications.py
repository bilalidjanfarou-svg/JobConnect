import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile

from applications.models import Application
from companies.models import Company
from jobs.models import Category, Job
from notifications.models import Notification

URL = "/api/notifications/"
PDF_BYTES = b"%PDF-1.4\n%contenu de test\n"


@pytest.fixture(autouse=True)
def isolated_storage(settings, tmp_path):
    """Les fichiers de test vont dans un dossier temporaire, jamais dans le vrai projet."""
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.MEDIA_ROOT = tmp_path / "media"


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


def make_application(candidate, job, status="pending"):
    application = Application(
        candidate=candidate, job=job, status=status, cv_original_name="cv.pdf"
    )
    application.cv.save("cv.pdf", ContentFile(PDF_BYTES), save=False)
    application.save()
    return application


def types_for(user):
    return sorted(Notification.objects.filter(user=user).values_list("type", flat=True))


@pytest.mark.django_db
class TestSignals:
    def test_new_application_notifies_the_recruiter_only(
        self, candidate_user, recruiter_user, job
    ):
        make_application(candidate_user, job)
        notification = Notification.objects.get(user=recruiter_user)
        assert notification.type == "application_received"
        assert notification.data["job_title"] == "Développeur Python"
        assert notification.data["candidate_name"] == "Test User"
        assert not Notification.objects.filter(user=candidate_user).exists()

    def test_status_change_notifies_the_candidate_once(self, candidate_user, job):
        application = make_application(candidate_user, job)

        application.status = "shortlisted"
        application.save(update_fields=["status", "updated_at"])
        notification = Notification.objects.get(user=candidate_user)
        assert notification.type == "application_status_changed"
        assert notification.data["status"] == "shortlisted"
        assert notification.data["company_name"] == "Togo Tech"

        application.save()  # même statut : pas de nouvelle notification
        assert Notification.objects.filter(user=candidate_user).count() == 1

    def test_withdrawal_notifies_the_recruiter_not_the_candidate(
        self, candidate_user, recruiter_user, job
    ):
        application = make_application(candidate_user, job)
        application.status = "withdrawn"
        application.save(update_fields=["status", "updated_at"])

        assert types_for(recruiter_user) == ["application_received", "application_withdrawn"]
        assert not Notification.objects.filter(user=candidate_user).exists()

    def test_job_suspension_notifies_the_owner_once(self, recruiter_user, job):
        job.status = Job.Status.SUSPENDED
        job.save(update_fields=["status", "updated_at"])
        assert types_for(recruiter_user) == ["job_suspended"]

        job.save()  # déjà suspendue : pas de doublon
        assert Notification.objects.filter(user=recruiter_user).count() == 1

    def test_publishing_a_job_does_not_notify(self, recruiter_user, job):
        assert not Notification.objects.filter(user=recruiter_user).exists()


@pytest.mark.django_db
class TestEndToEnd:
    def test_apply_then_review_through_the_api(
        self, api_client, candidate_user, recruiter_user, job
    ):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            "/api/applications/",
            {
                "job": job.slug,
                "cv": SimpleUploadedFile("cv.pdf", PDF_BYTES, content_type="application/pdf"),
            },
            format="multipart",
        )
        assert response.status_code == 201
        application_id = response.data["id"]

        api_client.force_authenticate(recruiter_user)
        received = api_client.get(URL).data["results"][0]
        assert received["type"] == "application_received"
        assert received["data"]["application_id"] == application_id

        api_client.patch(
            f"/api/applications/{application_id}/status/",
            {"status": "interview"},
            format="json",
        )

        api_client.force_authenticate(candidate_user)
        changed = api_client.get(URL).data["results"][0]
        assert changed["type"] == "application_status_changed"
        assert changed["data"]["status"] == "interview"

    def test_admin_suspension_through_the_api_notifies_the_owner(
        self, api_client, admin_account, recruiter_user, job
    ):
        api_client.force_authenticate(admin_account)
        api_client.post(f"/api/jobs/{job.slug}/moderate/", {"suspend": True}, format="json")
        assert types_for(recruiter_user) == ["job_suspended"]


@pytest.mark.django_db
class TestNotificationApi:
    def _create(self, user, is_read=False):
        return Notification.objects.create(
            user=user, type="job_suspended", data={"job_title": "X"}, is_read=is_read
        )

    def test_list_returns_only_own_notifications(
        self, api_client, candidate_user, other_candidate_user
    ):
        self._create(candidate_user)
        self._create(other_candidate_user)
        api_client.force_authenticate(candidate_user)
        response = api_client.get(URL)
        assert response.status_code == 200
        assert response.data["count"] == 1

    def test_unread_filter_and_counter(self, api_client, candidate_user):
        self._create(candidate_user)
        self._create(candidate_user, is_read=True)
        api_client.force_authenticate(candidate_user)
        assert api_client.get(URL).data["count"] == 2
        assert api_client.get(URL, {"unread": "true"}).data["count"] == 1
        assert api_client.get(f"{URL}unread-count/").data["count"] == 1

    def test_mark_one_as_read(self, api_client, candidate_user):
        notification = self._create(candidate_user)
        api_client.force_authenticate(candidate_user)
        response = api_client.post(f"{URL}{notification.pk}/read/")
        assert response.status_code == 200
        assert response.data["is_read"] is True
        assert response.data["read_at"] is not None
        assert api_client.get(f"{URL}unread-count/").data["count"] == 0

    def test_mark_all_as_read(self, api_client, candidate_user, other_candidate_user):
        self._create(candidate_user)
        self._create(candidate_user)
        other = self._create(other_candidate_user)
        api_client.force_authenticate(candidate_user)
        assert api_client.post(f"{URL}read-all/").data["updated"] == 2
        other.refresh_from_db()
        assert other.is_read is False  # les notifications des autres ne bougent pas

    def test_delete_own_notification(self, api_client, candidate_user):
        notification = self._create(candidate_user)
        api_client.force_authenticate(candidate_user)
        assert api_client.delete(f"{URL}{notification.pk}/").status_code == 204
        assert Notification.objects.count() == 0

    def test_cannot_read_or_delete_someone_elses_notification(
        self, api_client, candidate_user, other_candidate_user
    ):
        notification = self._create(candidate_user)
        api_client.force_authenticate(other_candidate_user)
        assert api_client.post(f"{URL}{notification.pk}/read/").status_code == 404
        assert api_client.delete(f"{URL}{notification.pk}/").status_code == 404
        notification.refresh_from_db()
        assert notification.is_read is False

    def test_anonymous_is_refused(self, api_client):
        assert api_client.get(URL).status_code == 401
        assert api_client.get(f"{URL}unread-count/").status_code == 401
        assert api_client.post(f"{URL}read-all/").status_code == 401