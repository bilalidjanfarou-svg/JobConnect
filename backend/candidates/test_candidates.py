import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from candidates.models import CandidateProfile

ME_URL = "/api/candidates/me/"
CV_URL = "/api/candidates/me/cv/"
SKILLS_URL = "/api/candidates/me/skills/"
EXPERIENCES_URL = "/api/candidates/me/experiences/"
EDUCATIONS_URL = "/api/candidates/me/educations/"

PDF_BYTES = b"%PDF-1.4\n%contenu de test\n"


@pytest.fixture(autouse=True)
def isolated_storage(settings, tmp_path):
    """Les fichiers de test vont dans un dossier temporaire, jamais dans le vrai projet."""
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.MEDIA_ROOT = tmp_path / "media"


def pdf_file(name="cv.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


@pytest.mark.django_db
class TestProfile:
    def test_profile_is_created_on_first_access(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.get(ME_URL)
        assert response.status_code == 200
        assert response.data["email"] == "candidat1@example.com"
        assert response.data["has_cv"] is False
        assert CandidateProfile.objects.filter(user=candidate_user).count() == 1

    def test_update_profile(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.patch(
            ME_URL, {"headline": "Développeur", "country": "tg"}, format="json"
        )
        assert response.status_code == 200
        assert response.data["headline"] == "Développeur"
        assert response.data["country"] == "TG"

    def test_invalid_country(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.patch(ME_URL, {"country": "Togo"}, format="json")
        assert response.status_code == 400

    def test_recruiter_cannot_access_candidate_profile(self, api_client, recruiter_user):
        api_client.force_authenticate(recruiter_user)
        assert api_client.get(ME_URL).status_code == 403

    def test_anonymous_cannot_access_profile(self, api_client):
        assert api_client.get(ME_URL).status_code == 401


@pytest.mark.django_db
class TestSkills:
    def test_create_list_update_delete(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        created = api_client.post(
            SKILLS_URL, {"name": "Python", "level": "advanced"}, format="json"
        )
        assert created.status_code == 201

        listing = api_client.get(SKILLS_URL)
        assert len(listing.data) == 1

        detail_url = f"{SKILLS_URL}{created.data['id']}/"
        updated = api_client.patch(detail_url, {"level": "expert"}, format="json")
        assert updated.data["level"] == "expert"

        assert api_client.delete(detail_url).status_code == 204
        assert len(api_client.get(SKILLS_URL).data) == 0

    def test_duplicate_skill_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        api_client.post(SKILLS_URL, {"name": "Python"}, format="json")
        response = api_client.post(SKILLS_URL, {"name": "python"}, format="json")
        assert response.status_code == 400

    def test_candidate_cannot_touch_another_candidates_skill(
        self, api_client, candidate_user, other_candidate_user
    ):
        api_client.force_authenticate(candidate_user)
        created = api_client.post(SKILLS_URL, {"name": "Python"}, format="json")
        detail_url = f"{SKILLS_URL}{created.data['id']}/"

        api_client.force_authenticate(other_candidate_user)
        assert len(api_client.get(SKILLS_URL).data) == 0
        assert api_client.get(detail_url).status_code == 404
        assert api_client.delete(detail_url).status_code == 404

    def test_recruiter_cannot_manage_skills(self, api_client, recruiter_user):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(SKILLS_URL, {"name": "Python"}, format="json")
        assert response.status_code == 403


@pytest.mark.django_db
class TestExperiencesAndEducations:
    def test_create_experience(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            EXPERIENCES_URL,
            {
                "job_title": "Développeur",
                "company_name": "Togo Tech",
                "start_date": "2024-01-01",
                "end_date": "2025-01-01",
            },
            format="json",
        )
        assert response.status_code == 201
        assert api_client.get(ME_URL).data["experiences"][0]["job_title"] == "Développeur"

    def test_experience_end_before_start_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            EXPERIENCES_URL,
            {
                "job_title": "Dev",
                "company_name": "X",
                "start_date": "2025-01-01",
                "end_date": "2024-01-01",
            },
            format="json",
        )
        assert response.status_code == 400

    def test_current_job_has_no_end_date(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            EXPERIENCES_URL,
            {
                "job_title": "Dev",
                "company_name": "X",
                "start_date": "2024-01-01",
                "end_date": "2025-01-01",
                "is_current": True,
            },
            format="json",
        )
        assert response.status_code == 201
        assert response.data["end_date"] is None

    def test_create_education(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.post(
            EDUCATIONS_URL,
            {"school": "Université de Lomé", "degree": "Licence", "start_date": "2021-10-01"},
            format="json",
        )
        assert response.status_code == 201

    def test_education_isolated_between_candidates(
        self, api_client, candidate_user, other_candidate_user
    ):
        api_client.force_authenticate(candidate_user)
        created = api_client.post(
            EDUCATIONS_URL,
            {"school": "A", "degree": "B", "start_date": "2021-10-01"},
            format="json",
        )
        api_client.force_authenticate(other_candidate_user)
        assert api_client.get(f"{EDUCATIONS_URL}{created.data['id']}/").status_code == 404


@pytest.mark.django_db
class TestCV:
    def test_upload_and_download_own_cv(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.put(CV_URL, {"cv": pdf_file()}, format="multipart")
        assert response.status_code == 200
        assert response.data["has_cv"] is True
        assert response.data["cv_original_name"] == "cv.pdf"
        assert "cv_path" not in response.data

        download = api_client.get(CV_URL)
        assert download.status_code == 200
        assert download["Content-Type"] == "application/pdf"
        assert b"".join(download.streaming_content) == PDF_BYTES

    def test_non_pdf_extension_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.put(
            CV_URL, {"cv": pdf_file(name="cv.exe")}, format="multipart"
        )
        assert response.status_code == 400

    def test_fake_pdf_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        response = api_client.put(
            CV_URL,
            {"cv": pdf_file(content=b"ceci n'est pas un pdf")},
            format="multipart",
        )
        assert response.status_code == 400

    def test_too_large_cv_refused(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        big = b"%PDF-" + b"0" * (5 * 1024 * 1024 + 1)
        response = api_client.put(CV_URL, {"cv": pdf_file(content=big)}, format="multipart")
        assert response.status_code == 400

    def test_download_without_cv_returns_404(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        assert api_client.get(CV_URL).status_code == 404

    def test_delete_cv(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        api_client.put(CV_URL, {"cv": pdf_file()}, format="multipart")
        assert api_client.delete(CV_URL).status_code == 204
        assert api_client.get(CV_URL).status_code == 404

    def test_other_candidate_cannot_download_cv(
        self, api_client, candidate_user, other_candidate_user
    ):
        api_client.force_authenticate(candidate_user)
        api_client.put(CV_URL, {"cv": pdf_file()}, format="multipart")
        profile_id = CandidateProfile.objects.get(user=candidate_user).pk

        api_client.force_authenticate(other_candidate_user)
        assert api_client.get(f"/api/candidates/{profile_id}/cv/").status_code == 403

    def test_recruiter_cannot_download_cv_without_application(
        self, api_client, candidate_user, recruiter_user
    ):
        api_client.force_authenticate(candidate_user)
        api_client.put(CV_URL, {"cv": pdf_file()}, format="multipart")
        profile_id = CandidateProfile.objects.get(user=candidate_user).pk

        api_client.force_authenticate(recruiter_user)
        assert api_client.get(f"/api/candidates/{profile_id}/cv/").status_code == 403

    def test_admin_can_download_cv(self, api_client, candidate_user, admin_account):
        api_client.force_authenticate(candidate_user)
        api_client.put(CV_URL, {"cv": pdf_file()}, format="multipart")
        profile_id = CandidateProfile.objects.get(user=candidate_user).pk

        api_client.force_authenticate(admin_account)
        assert api_client.get(f"/api/candidates/{profile_id}/cv/").status_code == 200

    def test_anonymous_cannot_download_cv(self, api_client, candidate_user):
        profile = CandidateProfile.objects.create(user=candidate_user)
        assert api_client.get(f"/api/candidates/{profile.pk}/cv/").status_code == 401