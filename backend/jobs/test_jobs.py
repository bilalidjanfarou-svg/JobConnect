from datetime import timedelta

import pytest
from django.utils import timezone

from companies.models import Company
from jobs.models import Category, Favorite, Job

LIST_URL = "/api/jobs/"


@pytest.fixture
def category(db):
    return Category.objects.create(
        name="Informatique", name_en="Information technology", slug="informatique"
    )


@pytest.fixture
def other_category(db):
    return Category.objects.create(name="Santé", name_en="Healthcare", slug="sante")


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
        "city": "Lomé",
        "experience_level": "junior",
        "contract_type": "cdi",
        "work_mode": "onsite",
        "status": Job.Status.PUBLISHED,
    }
    data.update(overrides)
    return Job.objects.create(**data)


def job_payload(base_category, **overrides):
    payload = {
        "title": "Développeur Django",
        "description": "Nous recherchons un développeur Django.",
        "category": base_category.pk,
        "country": "tg",
        "city": "Kara",
        "experience_level": "junior",
        "contract_type": "cdi",
        "work_mode": "hybrid",
        "required_skills": ["Python", "Django", "python"],
        "salary_min": "300000",
        "salary_max": "500000",
        "currency": "xof",
        "deadline": (timezone.localdate() + timedelta(days=30)).isoformat(),
        "positions_count": 2,
        "status": "published",
    }
    payload.update(overrides)
    return payload


def titles(api_client, **params):
    response = api_client.get(LIST_URL, params)
    assert response.status_code == 200
    return sorted(item["title"] for item in response.data["results"])


@pytest.mark.django_db
class TestPublicListing:
    def test_only_published_jobs_are_visible(self, api_client, company, category):
        make_job(company, category, title="Publiée")
        make_job(company, category, title="Brouillon", status="draft")
        make_job(company, category, title="Clôturée", status="closed")
        make_job(company, category, title="Suspendue", status="suspended")
        assert titles(api_client) == ["Publiée"]

    def test_expired_jobs_are_hidden(self, api_client, company, category):
        today = timezone.localdate()
        make_job(company, category, title="Expirée", deadline=today - timedelta(days=1))
        make_job(company, category, title="Dernier jour", deadline=today)
        make_job(company, category, title="Sans limite")
        assert titles(api_client) == ["Dernier jour", "Sans limite"]

    def test_filters(self, api_client, company, other_company, category, other_category):
        make_job(
            company, category, title="A", country="TG", contract_type="cdi",
            work_mode="remote", experience_level="senior",
        )
        make_job(
            other_company, other_category, title="B", country="FR", city="Paris",
            contract_type="internship", work_mode="onsite", experience_level="entry",
        )
        make_job(company, category, title="C", country="TG", contract_type="cdd", work_mode="hybrid")

        assert titles(api_client, country="fr") == ["B"]
        assert titles(api_client, city="par") == ["B"]
        assert titles(api_client, contract_type="cdi,cdd") == ["A", "C"]
        assert titles(api_client, work_mode="remote") == ["A"]
        assert titles(api_client, remote="true") == ["A"]
        assert titles(api_client, category="sante") == ["B"]
        assert titles(api_client, experience_level="entry") == ["B"]
        assert titles(api_client, q="beta") == ["B"]

        company.is_verified = True
        company.save()
        assert titles(api_client, verified="true") == ["A", "C"]

    def test_salary_filters(self, api_client, company, category):
        make_job(company, category, title="Low", salary_min=100000, salary_max=200000, currency="XOF")
        make_job(company, category, title="High", salary_min=500000, salary_max=800000, currency="XOF")
        make_job(company, category, title="NoSalary")

        assert titles(api_client, salary_min=400000) == ["High"]
        assert titles(api_client, salary_max=250000) == ["Low"]
        assert titles(api_client, salary_min=150000, salary_max=300000, currency="xof") == ["Low"]

    def test_invalid_numeric_params_return_400(self, api_client):
        assert api_client.get(LIST_URL, {"salary_min": "abc"}).status_code == 400
        assert api_client.get(LIST_URL, {"posted_within": "0"}).status_code == 400

    def test_posted_within_filter(self, api_client, company, category):
        make_job(company, category, title="Récente")
        old = make_job(company, category, title="Ancienne")
        Job.objects.filter(pk=old.pk).update(published_at=timezone.now() - timedelta(days=40))
        assert titles(api_client, posted_within=7) == ["Récente"]

    def test_unknown_ordering_falls_back_to_default(self, api_client, company, category):
        make_job(company, category)
        assert api_client.get(LIST_URL, {"ordering": "password"}).status_code == 200

    def test_categories_are_public(self, api_client, category, other_category):
        response = api_client.get("/api/jobs/categories/")
        assert response.status_code == 200
        assert len(response.data) == 2


@pytest.mark.django_db
class TestDetailVisibility:
    def test_published_job_is_public(self, api_client, company, category):
        job = make_job(company, category)
        response = api_client.get(f"/api/jobs/{job.slug}/")
        assert response.status_code == 200
        assert response.data["company"]["slug"] == company.slug

    def test_draft_visible_only_to_owner_and_admin(
        self, api_client, company, category, recruiter_user,
        other_recruiter_user, candidate_user, admin_account,
    ):
        draft = make_job(company, category, status="draft")
        url = f"/api/jobs/{draft.slug}/"

        assert api_client.get(url).status_code == 404
        api_client.force_authenticate(candidate_user)
        assert api_client.get(url).status_code == 404
        api_client.force_authenticate(other_recruiter_user)
        assert api_client.get(url).status_code == 404
        api_client.force_authenticate(recruiter_user)
        assert api_client.get(url).status_code == 200
        api_client.force_authenticate(admin_account)
        assert api_client.get(url).status_code == 200


@pytest.mark.django_db
class TestCreateJob:
    def test_recruiter_can_create_job(self, api_client, recruiter_user, company, category):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(LIST_URL, job_payload(category), format="json")
        assert response.status_code == 201
        assert response.data["slug"].startswith("developpeur-django-")
        assert response.data["country"] == "TG"
        assert response.data["currency"] == "XOF"
        assert response.data["required_skills"] == ["Python", "Django"]
        assert response.data["published_at"] is not None
        assert response.data["company"]["slug"] == company.slug

    def test_same_title_gives_different_slugs(self, api_client, recruiter_user, company, category):
        api_client.force_authenticate(recruiter_user)
        first = api_client.post(LIST_URL, job_payload(category), format="json")
        second = api_client.post(LIST_URL, job_payload(category), format="json")
        assert first.data["slug"] != second.data["slug"]

    def test_recruiter_without_company_is_refused(self, api_client, recruiter_user, category):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(LIST_URL, job_payload(category), format="json")
        assert response.status_code == 400

    def test_candidate_cannot_create(self, api_client, candidate_user, category):
        api_client.force_authenticate(candidate_user)
        assert api_client.post(LIST_URL, job_payload(category), format="json").status_code == 403

    def test_anonymous_cannot_create(self, api_client, category):
        assert api_client.post(LIST_URL, job_payload(category), format="json").status_code == 401

    def test_cannot_post_for_another_company(
        self, api_client, recruiter_user, company, other_company, category
    ):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(
            LIST_URL, job_payload(category, company=other_company.pk), format="json"
        )
        assert response.status_code == 201
        assert Job.objects.get().company == company

    @pytest.mark.parametrize(
        "overrides",
        [
            {"salary_min": "600000", "salary_max": "500000"},
            {"currency": ""},
            {"deadline": "2020-01-01"},
            {"status": "suspended"},
            {"category": 99999},
            {"country": "Togo"},
            {"positions_count": 0},
        ],
    )
    def test_invalid_payloads_are_refused(
        self, api_client, recruiter_user, company, category, overrides
    ):
        api_client.force_authenticate(recruiter_user)
        response = api_client.post(LIST_URL, job_payload(category, **overrides), format="json")
        assert response.status_code == 400
        assert Job.objects.count() == 0


@pytest.mark.django_db
class TestUpdateAndDelete:
    def test_owner_can_update_and_close(self, api_client, recruiter_user, company, category):
        job = make_job(company, category)
        api_client.force_authenticate(recruiter_user)
        url = f"/api/jobs/{job.slug}/"

        response = api_client.patch(url, {"title": "Nouveau titre"}, format="json")
        assert response.status_code == 200
        assert response.data["title"] == "Nouveau titre"

        response = api_client.patch(url, {"status": "closed"}, format="json")
        assert response.data["status"] == "closed"
        assert api_client.get(LIST_URL).data["count"] == 0

    def test_other_recruiter_cannot_update_or_delete(
        self, api_client, other_recruiter_user, other_company, company, category
    ):
        job = make_job(company, category)
        api_client.force_authenticate(other_recruiter_user)
        url = f"/api/jobs/{job.slug}/"
        assert api_client.patch(url, {"title": "Piraté"}, format="json").status_code == 404
        assert api_client.delete(url).status_code == 404
        job.refresh_from_db()
        assert job.title == "Développeur Python"

    def test_candidate_cannot_update(self, api_client, candidate_user, company, category):
        job = make_job(company, category)
        api_client.force_authenticate(candidate_user)
        response = api_client.patch(f"/api/jobs/{job.slug}/", {"title": "X"}, format="json")
        assert response.status_code == 403

    def test_owner_can_delete(self, api_client, recruiter_user, company, category):
        job = make_job(company, category)
        api_client.force_authenticate(recruiter_user)
        assert api_client.delete(f"/api/jobs/{job.slug}/").status_code == 204
        assert Job.objects.count() == 0

    def test_mine_lists_only_own_jobs_of_any_status(
        self, api_client, recruiter_user, company, other_company, category
    ):
        make_job(company, category, title="Publiée")
        make_job(company, category, title="Brouillon", status="draft")
        make_job(other_company, category, title="Autre entreprise")
        api_client.force_authenticate(recruiter_user)

        response = api_client.get("/api/jobs/mine/")
        assert sorted(j["title"] for j in response.data["results"]) == ["Brouillon", "Publiée"]

        response = api_client.get("/api/jobs/mine/", {"status": "draft"})
        assert [j["title"] for j in response.data["results"]] == ["Brouillon"]

    def test_mine_is_forbidden_to_candidates(self, api_client, candidate_user):
        api_client.force_authenticate(candidate_user)
        assert api_client.get("/api/jobs/mine/").status_code == 403


@pytest.mark.django_db
class TestModeration:
    def test_admin_suspends_and_restores(
        self, api_client, admin_account, recruiter_user, company, category
    ):
        job = make_job(company, category)
        url = f"/api/jobs/{job.slug}/moderate/"

        api_client.force_authenticate(admin_account)
        assert api_client.post(url, {"suspend": True}, format="json").status_code == 200
        job.refresh_from_db()
        assert job.status == "suspended"
        assert api_client.get(LIST_URL).data["count"] == 0

        api_client.force_authenticate(recruiter_user)
        job_url = f"/api/jobs/{job.slug}/"
        assert api_client.patch(job_url, {"status": "published"}, format="json").status_code == 403
        assert api_client.delete(job_url).status_code == 403

        api_client.force_authenticate(admin_account)
        api_client.post(url, {"suspend": False}, format="json")
        job.refresh_from_db()
        assert job.status == "draft"

    def test_non_admin_cannot_moderate(
        self, api_client, recruiter_user, candidate_user, company, category
    ):
        job = make_job(company, category)
        url = f"/api/jobs/{job.slug}/moderate/"
        api_client.force_authenticate(recruiter_user)
        assert api_client.post(url, {"suspend": True}, format="json").status_code == 403
        api_client.force_authenticate(candidate_user)
        assert api_client.post(url, {"suspend": True}, format="json").status_code == 403
        job.refresh_from_db()
        assert job.status == "published"


@pytest.mark.django_db
class TestFavorites:
    def test_favorite_flow(self, api_client, candidate_user, company, category):
        job = make_job(company, category)
        api_client.force_authenticate(candidate_user)
        url = f"/api/jobs/{job.slug}/favorite/"

        assert api_client.post(url).status_code == 201
        assert api_client.post(url).status_code == 200
        assert Favorite.objects.count() == 1

        listing = api_client.get(LIST_URL)
        assert listing.data["results"][0]["is_favorite"] is True

        favorites = api_client.get("/api/jobs/favorites/")
        assert favorites.data["count"] == 1

        assert api_client.delete(url).status_code == 204
        assert api_client.get("/api/jobs/favorites/").data["count"] == 0

    def test_cannot_favorite_unpublished_job(self, api_client, candidate_user, company, category):
        job = make_job(company, category, status="draft")
        api_client.force_authenticate(candidate_user)
        assert api_client.post(f"/api/jobs/{job.slug}/favorite/").status_code == 404

    def test_recruiter_cannot_use_favorites(self, api_client, recruiter_user, company, category):
        job = make_job(company, category)
        api_client.force_authenticate(recruiter_user)
        assert api_client.post(f"/api/jobs/{job.slug}/favorite/").status_code == 403
        assert api_client.get("/api/jobs/favorites/").status_code == 403

    def test_anonymous_cannot_favorite(self, api_client, company, category):
        job = make_job(company, category)
        assert api_client.post(f"/api/jobs/{job.slug}/favorite/").status_code == 401