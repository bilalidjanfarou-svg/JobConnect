import pytest

from accounts.models import User
from companies.models import Company

LIST_URL = "/api/companies/"
ME_URL = "/api/companies/me/"
PASSWORD = "Mot2Passe!Solide"


def make_user(email, role):
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        first_name="Test",
        last_name="User",
        role=role,
    )


@pytest.fixture
def recruiter(db):
    return make_user("recruteur@example.com", User.Role.RECRUITER)


@pytest.fixture
def other_recruiter(db):
    return make_user("autre@example.com", User.Role.RECRUITER)


@pytest.fixture
def candidate(db):
    return make_user("candidat@example.com", User.Role.CANDIDATE)


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        password=PASSWORD,
        first_name="Admin",
        last_name="Root",
    )


def company_payload(**overrides):
    payload = {
        "name": "Togo Tech",
        "description": "Entreprise de logiciels.",
        "country": "tg",
        "city": "Lomé",
        "industry": "Technologie",
        "size": "11-50",
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
class TestCreateCompany:
    def test_recruiter_can_create_company(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        response = api_client.post(LIST_URL, company_payload(), format="json")
        assert response.status_code == 201
        assert response.data["slug"] == "togo-tech"
        assert response.data["country"] == "TG"
        assert response.data["is_verified"] is False
        assert Company.objects.get().owner == recruiter

    def test_candidate_cannot_create_company(self, api_client, candidate):
        api_client.force_authenticate(candidate)
        response = api_client.post(LIST_URL, company_payload(), format="json")
        assert response.status_code == 403

    def test_anonymous_cannot_create_company(self, api_client):
        response = api_client.post(LIST_URL, company_payload(), format="json")
        assert response.status_code == 401

    def test_recruiter_cannot_create_two_companies(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        api_client.post(LIST_URL, company_payload(), format="json")
        response = api_client.post(
            LIST_URL, company_payload(name="Autre société"), format="json"
        )
        assert response.status_code == 400
        assert Company.objects.count() == 1

    def test_invalid_country_code(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        response = api_client.post(
            LIST_URL, company_payload(country="Togo"), format="json"
        )
        assert response.status_code == 400

    def test_cannot_set_is_verified_at_creation(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        response = api_client.post(
            LIST_URL, company_payload(is_verified=True), format="json"
        )
        assert response.status_code == 201
        assert response.data["is_verified"] is False

    def test_slug_me_is_reserved(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        response = api_client.post(LIST_URL, company_payload(name="Me"), format="json")
        assert response.status_code == 201
        assert response.data["slug"] != "me"


@pytest.mark.django_db
class TestPublicAccess:
    def test_list_is_public_and_filterable(self, api_client, recruiter, other_recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        Company.objects.create(owner=other_recruiter, name="Beta", country="FR")

        response = api_client.get(LIST_URL)
        assert response.status_code == 200
        assert response.data["count"] == 2

        response = api_client.get(LIST_URL, {"country": "fr"})
        assert response.data["count"] == 1
        assert response.data["results"][0]["name"] == "Beta"

        response = api_client.get(LIST_URL, {"q": "alp"})
        assert response.data["count"] == 1

    def test_detail_is_public(self, api_client, recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        response = api_client.get("/api/companies/alpha/")
        assert response.status_code == 200
        assert response.data["name"] == "Alpha"

    def test_unknown_company_returns_404(self, api_client):
        assert api_client.get("/api/companies/inconnue/").status_code == 404


@pytest.mark.django_db
class TestMyCompany:
    def test_owner_can_update_company(self, api_client, recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        api_client.force_authenticate(recruiter)
        response = api_client.patch(ME_URL, {"city": "Kara"}, format="json")
        assert response.status_code == 200
        assert response.data["city"] == "Kara"

    def test_owner_cannot_verify_own_company(self, api_client, recruiter):
        company = Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        api_client.force_authenticate(recruiter)
        api_client.patch(ME_URL, {"is_verified": True}, format="json")
        company.refresh_from_db()
        assert company.is_verified is False

    def test_recruiter_only_sees_own_company(self, api_client, recruiter, other_recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        Company.objects.create(owner=other_recruiter, name="Beta", country="FR")
        api_client.force_authenticate(other_recruiter)
        response = api_client.get(ME_URL)
        assert response.data["name"] == "Beta"

    def test_recruiter_without_company_gets_404(self, api_client, recruiter):
        api_client.force_authenticate(recruiter)
        assert api_client.get(ME_URL).status_code == 404

    def test_candidate_cannot_access_me(self, api_client, candidate):
        api_client.force_authenticate(candidate)
        assert api_client.get(ME_URL).status_code == 403


@pytest.mark.django_db
class TestVerification:
    def test_admin_can_verify_and_unverify(self, api_client, admin_user, recruiter):
        company = Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        api_client.force_authenticate(admin_user)

        response = api_client.post("/api/companies/alpha/verify/", {}, format="json")
        assert response.status_code == 200
        company.refresh_from_db()
        assert company.is_verified is True
        assert company.verified_at is not None

        api_client.post("/api/companies/alpha/verify/", {"verified": False}, format="json")
        company.refresh_from_db()
        assert company.is_verified is False
        assert company.verified_at is None

    def test_recruiter_cannot_verify(self, api_client, recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        api_client.force_authenticate(recruiter)
        response = api_client.post("/api/companies/alpha/verify/", {}, format="json")
        assert response.status_code == 403

    def test_anonymous_cannot_verify(self, api_client, recruiter):
        Company.objects.create(owner=recruiter, name="Alpha", country="TG")
        response = api_client.post("/api/companies/alpha/verify/", {}, format="json")
        assert response.status_code == 401