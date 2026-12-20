import pytest
from django.core.cache import cache
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    """Évite que les limites de requêtes d'un test influencent le suivant."""
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()