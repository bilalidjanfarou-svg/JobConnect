import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from datetime import timedelta

from applications.models import Application
from candidates.models import CandidateProfile, Skill
from companies.models import Company
from jobs.models import Category, Job

URL = "/api/applications/"
PDF_BYTES = b"%PDF-1.4\n%contenu de test\n"


@pytest.fixture(autouse=True)
def isolated_storage(settings, tmp_path):
    """Les fichiers de test vont dans un dossier temporaire, jamais dans le vrai projet."""
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def category(db):
    return Category.objects.create(name="Informatique", name_en="IT", slug="informatique")


@pytest.fixture
def company(db, recruiter_user):
    return Company.objects.create(owner=recruiter_user, name="Togo Tech", country="TG")


@pytest.fixture
def other_company(db, other_recruiter_user):
    return Company.objects.create(owner=other_recruiter_user, name="Beta Corp", country="FR")


def make_job(company, category, **overrides):
    data = {
        "company": company,
        "posted_by": company.owner,
        "title": "Développeur Python",
        "description": "Description du poste",
        "category": category,
        "country": "TG",
        "experience_level": "junior",
        "contract_type": "cdi",
        "status": Job.Status.PUBLISHED,
    }
    data.update(overrides)
    return Job.objects.create(**data)


@pytest.fixture
def job(company, category):
    return make_job(company, category)


@pytest.fixture
def other_job(other_company, category):
    return make_job(other_company, category, title="Autre offre")


def pdf_file(name="cv.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def make_application(candidate, job, status="pending"):
    application = Application(
        candidate=candidate,
        job=job,
        status=status,
        cover_letter="Bonjour",
        cv_original_name="cv.pdf",
    )
    application.cv.save("cv.pdf", ContentFile(PDF_BYTES), save=False)
    application.save()
    return application


@pytest.mark.django_db
class TestApply:
    def test_apply_with_uploaded_cv(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            URL,
            {"job": job.slug, "cover_letter": "Bonjour", "cv": pdf_file()},
            format="multipart",
        )
        assert response.status_code == 201
        assert response.data["status"] == "pending"
        assert response.data["has_cv"] is True
        assert response.data["job"]["slug"] == job.slug
        assert Application.objects.get().candidate == candidate_user

    def test_apply_with_profile_cv_keeps_its_own_copy(
        self, api_client, candidate_user, recruiter_user, company, job
    ):
        profile = CandidateProfile.objects.create(user=candidate_user, cv_original_name="mon-cv.pdf")
        profile.cv.save("x.pdf", ContentFile(PDF_BYTES))

        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, {"job": job.slug}, format="multipart")
        assert response.status_code == 201
        assert response.data["cv_original_name"] == "mon-cv.pdf"

        # Le candidat supprime le CV de son profil : la candidature garde le sien
        profile.cv.delete(save=True)
        api_client.force_authenticate(recruiter_user)
        download = api_client.get(f"{URL}{response.data['id']}/cv/")
        assert download.status_code == 200
        assert b"".join(download.streaming_content) == PDF_BYTES

    def test_apply_without_any_cv_is_refused(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, {"job": job.slug}, format="multipart")
        assert response.status_code == 400
        assert Application.objects.count() == 0

    def test_non_pdf_cv_is_refused(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            URL, {"job": job.slug, "cv": pdf_file(name="cv.exe")}, format="multipart"
        )
        assert response.status_code == 400

    def test_fake_pdf_is_refused(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            URL,
            {"job": job.slug, "cv": pdf_file(content=b"pas un pdf")},
            format="multipart",
        )
        assert response.status_code == 400

    def test_cannot_apply_twice(self, api_client, candidate_user, job):
        api_client.force_authenticate(candidate_user)
        first = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        second = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        assert first.status_code == 201
        assert second.status_code == 400
        assert Application.objects.count() == 1

    @pytest.mark.parametrize(
        "overrides",
        [
            {"status": "draft"},
            {"status": "closed"},
            {"status": "suspended"},
            {"deadline": timezone.localdate() - timedelta(days=1)},
        ],
    )
    def test_cannot_apply_to_unavailable_job(
        self, api_client, candidate_user, company, category, overrides
    ):
        job = make_job(company, category, **overrides)
        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        assert response.status_code == 400
        assert Application.objects.count() == 0

    def test_unknown_job_is_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, {"job": "inconnue", "cv": pdf_file()}, format="multipart")
        assert response.status_code == 400

    def test_recruiter_cannot_apply(self, api_client, recruiter_user, job):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        assert response.status_code == 403

    def test_anonymous_cannot_apply(self, api_client, job):
        response = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        assert response.status_code == 401


@pytest.mark.django_db
class TestListAndRetrieve:
    def test_each_role_sees_only_its_scope(
        self, api_client, candidate_user, other_candidate_user,
        recruiter_user, other_recruiter_user, admin_account, job, other_job,
    ):
        make_application(candidate_user, job)
        make_application(other_candidate_user, job)
        make_application(candidate_user, other_job)

        api_client.force_authenticate(candidate_user)
        assert api_client.get(URL).data["count"] == 2

        api_client.force_authenticate(recruiter_user)
        assert api_client.get(URL).data["count"] == 2  # les deux de son offre

        api_client.force_authenticate(other_recruiter_user)
        assert api_client.get(URL).data["count"] == 1

        api_client.force_authenticate(admin_account)
        assert api_client.get(URL).data["count"] == 3

    def test_filters(self, api_client, candidate_user, other_candidate_user, recruiter_user, job, company, category):
        second_job = make_job(company, category, title="Deuxième offre")
        make_application(candidate_user, job, status="pending")
        make_application(other_candidate_user, job, status="shortlisted")
        make_application(candidate_user, second_job, status="pending")

        api_client.force_authenticate(recruiter_user)
        assert api_client.get(URL, {"status": "shortlisted"}).data["count"] == 1
        assert api_client.get(URL, {"job": job.slug}).data["count"] == 2
        assert api_client.get(URL, {"job": job.slug, "status": "pending"}).data["count"] == 1

    def test_anonymous_cannot_list(self, api_client):
        assert api_client.get(URL).status_code == 401

    def test_retrieve_access(
        self, api_client, candidate_user, other_candidate_user,
        recruiter_user, other_recruiter_user, job,
    ):
        application = make_application(candidate_user, job)
        url = f"{URL}{application.pk}/"

        api_client.force_authenticate(candidate_user)
        assert api_client.get(url).status_code == 200
        api_client.force_authenticate(recruiter_user)
        assert api_client.get(url).status_code == 200
        api_client.force_authenticate(other_candidate_user)
        assert api_client.get(url).status_code == 404
        api_client.force_authenticate(other_recruiter_user)
        assert api_client.get(url).status_code == 404

    def test_recruiter_sees_candidate_profile_summary(
        self, api_client, candidate_user, recruiter_user, job
    ):
        profile = CandidateProfile.objects.create(user=candidate_user, headline="Dev Django")
        Skill.objects.create(profile=profile, name="Python")
        application = make_application(candidate_user, job)

        api_client.force_authenticate(recruiter_user)
        response = api_client.get(f"{URL}{application.pk}/")
        assert response.data["candidate"]["headline"] == "Dev Django"
        assert response.data["candidate"]["skills"] == ["Python"]
        assert response.data["candidate"]["email"] == "candidat1@example.com"


@pytest.mark.django_db
class TestCVDownload:
    def test_authorized_users_can_download(
        self, api_client, candidate_user, recruiter_user, admin_account, job
    ):
        application = make_application(candidate_user, job)
        url = f"{URL}{application.pk}/cv/"
        for user in (candidate_user, recruiter_user, admin_account):
            api_client.force_authenticate(user)
            response = api_client.get(url)
            assert response.status_code == 200
            assert response["Content-Type"] == "application/pdf"
            assert b"".join(response.streaming_content) == PDF_BYTES

    def test_unauthorized_users_cannot_download(
        self, api_client, candidate_user, other_candidate_user, other_recruiter_user, job
    ):
        application = make_application(candidate_user, job)
        url = f"{URL}{application.pk}/cv/"

        assert api_client.get(url).status_code == 401
        api_client.force_authenticate(other_candidate_user)
        assert api_client.get(url).status_code == 404
        api_client.force_authenticate(other_recruiter_user)
        assert api_client.get(url).status_code == 404


@pytest.mark.django_db
class TestRecruiterStatus:
    def test_recruiter_updates_status(self, api_client, candidate_user, recruiter_user, job):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(recruiter_user)
        url = f"{URL}{application.pk}/status/"

        for new_status in ("in_review", "shortlisted", "interview", "accepted"):
            response = api_client.patch(url, {"status": new_status}, format="json")
            assert response.status_code == 200
            assert response.data["status"] == new_status

    @pytest.mark.parametrize("forbidden", ["pending", "withdrawn", "inconnu"])
    def test_forbidden_statuses(self, api_client, candidate_user, recruiter_user, job, forbidden):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(recruiter_user)
        response = api_client.patch(
            f"{URL}{application.pk}/status/", {"status": forbidden}, format="json"
        )
        assert response.status_code == 400

    def test_other_recruiter_cannot_change_status(
        self, api_client, candidate_user, other_recruiter_user, job
    ):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(other_recruiter_user)
        response = api_client.patch(
            f"{URL}{application.pk}/status/", {"status": "accepted"}, format="json"
        )
        assert response.status_code == 404
        application.refresh_from_db()
        assert application.status == "pending"

    def test_candidate_cannot_change_status(self, api_client, candidate_user, job):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(candidate_user)
        response = api_client.patch(
            f"{URL}{application.pk}/status/", {"status": "accepted"}, format="json"
        )
        assert response.status_code == 403

    def test_withdrawn_application_cannot_be_changed(
        self, api_client, candidate_user, recruiter_user, job
    ):
        application = make_application(candidate_user, job, status="withdrawn")
        api_client.force_authenticate(recruiter_user)
        response = api_client.patch(
            f"{URL}{application.pk}/status/", {"status": "accepted"}, format="json"
        )
        assert response.status_code == 400


@pytest.mark.django_db
class TestWithdraw:
    @pytest.mark.parametrize("current", ["pending", "in_review", "shortlisted", "interview"])
    def test_candidate_can_withdraw(self, api_client, candidate_user, job, current):
        application = make_application(candidate_user, job, status=current)
        api_client.force_authenticate(candidate_user)
        response = api_client.post(f"{URL}{application.pk}/withdraw/")
        assert response.status_code == 200
        assert response.data["status"] == "withdrawn"

    @pytest.mark.parametrize("final", ["accepted", "rejected", "withdrawn"])
    def test_cannot_withdraw_final_application(self, api_client, candidate_user, job, final):
        application = make_application(candidate_user, job, status=final)
        api_client.force_authenticate(candidate_user)
        assert api_client.post(f"{URL}{application.pk}/withdraw/").status_code == 400

    def test_other_candidate_cannot_withdraw(
        self, api_client, candidate_user, other_candidate_user, job
    ):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(other_candidate_user)
        assert api_client.post(f"{URL}{application.pk}/withdraw/").status_code == 404

    def test_recruiter_cannot_withdraw(self, api_client, candidate_user, recruiter_user, job):
        application = make_application(candidate_user, job)
        api_client.force_authenticate(recruiter_user)
        assert api_client.post(f"{URL}{application.pk}/withdraw/").status_code == 403

    def test_cannot_reapply_after_withdrawing(self, api_client, candidate_user, job):
        make_application(candidate_user, job, status="withdrawn")
        api_client.force_authenticate(candidate_user)
        response = api_client.post(URL, {"job": job.slug, "cv": pdf_file()}, format="multipart")
        assert response.status_code == 400


@pytest.mark.django_db
class TestJobWithApplications:
    def test_job_with_applications_cannot_be_deleted(
        self, api_client, candidate_user, recruiter_user, job
    ):
        make_application(candidate_user, job)
        api_client.force_authenticate(recruiter_user)
        response = api_client.delete(f"/api/jobs/{job.slug}/")
        assert response.status_code == 400
        assert Job.objects.filter(pk=job.pk).exists()