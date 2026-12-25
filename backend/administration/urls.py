from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AdminReportViewSet, AdminUserViewSet, StatsView

app_name = "administration"

router = SimpleRouter()
router.register("users", AdminUserViewSet, basename="admin-user")
router.register("reports", AdminReportViewSet, basename="admin-report")

urlpatterns = [
    path("stats/", StatsView.as_view(), name="stats"),
    *router.urls,
]
