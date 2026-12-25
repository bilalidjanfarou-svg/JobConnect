import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User

PASSWORD = "Mot2Passe!Solide"


def make_user(email, role):
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        first_name="Test",
        last_name="User",
        role=role,
    )


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    """Évite que les limites de requêtes d'un test influencent le suivant."""
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def candidate_user(db):
    return make_user("candidat1@example.com", User.Role.CANDIDATE)


@pytest.fixture
def other_candidate_user(db):
    return make_user("candidat2@example.com", User.Role.CANDIDATE)


@pytest.fixture
def recruiter_user(db):
    return make_user("recruteur1@example.com", User.Role.RECRUITER)


@pytest.fixture
def admin_account(db):
    return User.objects.create_superuser(
        email="admin1@example.com",
        password=PASSWORD,
        first_name="Admin",
        last_name="Root",
    )

@pytest.fixture
def other_recruiter_user(db):
    return make_user("recruteur2@example.com", User.Role.RECRUITER)

@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """Hacheur rapide pour les tests : n'affecte jamais le vrai site."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]