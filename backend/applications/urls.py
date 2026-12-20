from rest_framework.routers import SimpleRouter

from .views import ApplicationViewSet

app_name = "applications"

router = SimpleRouter()
router.register("", ApplicationViewSet, basename="application")

urlpatterns = router.urls