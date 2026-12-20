import pytest

from accounts.models import User

REGISTER_URL = "/api/auth/register/"
LOGIN_URL = "/api/auth/login/"
REFRESH_URL = "/api/auth/token/refresh/"
LOGOUT_URL = "/api/auth/logout/"
ME_URL = "/api/auth/me/"

VALID_PASSWORD = "Mot2Passe!Solide"


def register_payload(**overrides):
    payload = {
        "email": "awa@example.com",
        "first_name": "Awa",
        "last_name": "Kodjo",
        "role": "candidate",
        "password": VALID_PASSWORD,
        "password_confirm": VALID_PASSWORD,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def candidate(db):
    return User.objects.create_user(
        email="candidat@example.com",
        password=VALID_PASSWORD,
        first_name="Cand",
        last_name="Idat",
    )


@pytest.mark.django_db
class TestRegister:
    def test_register_candidate(self, api_client):
        response = api_client.post(REGISTER_URL, register_payload(), format="json")
        assert response.status_code == 201
        assert response.data["user"]["role"] == "candidate"
        assert "access" in response.data["tokens"]
        assert "password" not in response.data["user"]

    def test_register_recruiter(self, api_client):
        response = api_client.post(
            REGISTER_URL, register_payload(role="recruiter"), format="json"
        )
        assert response.status_code == 201
        assert response.data["user"]["role"] == "recruiter"

    def test_cannot_register_as_admin(self, api_client):
        response = api_client.post(
            REGISTER_URL, register_payload(role="admin"), format="json"
        )
        assert response.status_code == 400
        assert not User.objects.filter(email="awa@example.com").exists()

    def test_duplicate_email_is_refused_case_insensitive(self, api_client):
        api_client.post(REGISTER_URL, register_payload(), format="json")
        response = api_client.post(
            REGISTER_URL, register_payload(email="AWA@Example.com"), format="json"
        )
        assert response.status_code == 400

    def test_password_mismatch(self, api_client):
        response = api_client.post(
            REGISTER_URL,
            register_payload(password_confirm="Autre!Mot2Passe"),
            format="json",
        )
        assert response.status_code == 400

    def test_weak_password_is_refused(self, api_client):
        response = api_client.post(
            REGISTER_URL,
            register_payload(password="12345678", password_confirm="12345678"),
            format="json",
        )
        assert response.status_code == 400


@pytest.mark.django_db
class TestLogin:
    def test_login_success(self, api_client, candidate):
        response = api_client.post(
            LOGIN_URL,
            {"email": "candidat@example.com", "password": VALID_PASSWORD},
            format="json",
        )
        assert response.status_code == 200
        assert "access" in response.data
        assert "refresh" in response.data
        assert response.data["user"]["role"] == "candidate"

    def test_login_wrong_password(self, api_client, candidate):
        response = api_client.post(
            LOGIN_URL,
            {"email": "candidat@example.com", "password": "mauvais"},
            format="json",
        )
        assert response.status_code == 401

    def test_login_inactive_user_refused(self, api_client, candidate):
        candidate.is_active = False
        candidate.save()
        response = api_client.post(
            LOGIN_URL,
            {"email": "candidat@example.com", "password": VALID_PASSWORD},
            format="json",
        )
        assert response.status_code == 401


@pytest.mark.django_db
class TestMeAndLogout:
    def _login(self, api_client):
        response = api_client.post(
            LOGIN_URL,
            {"email": "candidat@example.com", "password": VALID_PASSWORD},
            format="json",
        )
        return response.data

    def test_me_requires_authentication(self, api_client):
        assert api_client.get(ME_URL).status_code == 401

    def test_me_returns_profile(self, api_client, candidate):
        tokens = self._login(api_client)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        response = api_client.get(ME_URL)
        assert response.status_code == 200
        assert response.data["email"] == "candidat@example.com"

    def test_me_cannot_change_role_or_email(self, api_client, candidate):
        tokens = self._login(api_client)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        api_client.patch(
            ME_URL,
            {"role": "admin", "email": "pirate@example.com", "first_name": "Nouveau"},
            format="json",
        )
        candidate.refresh_from_db()
        assert candidate.role == "candidate"
        assert candidate.email == "candidat@example.com"
        assert candidate.first_name == "Nouveau"

    def test_logout_blacklists_refresh_token(self, api_client, candidate):
        tokens = self._login(api_client)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        response = api_client.post(
            LOGOUT_URL, {"refresh": tokens["refresh"]}, format="json"
        )
        assert response.status_code == 205
        api_client.credentials()
        refresh_response = api_client.post(
            REFRESH_URL, {"refresh": tokens["refresh"]}, format="json"
        )
        assert refresh_response.status_code == 401