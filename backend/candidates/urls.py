from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    CandidateCVDownloadView,
    EducationViewSet,
    ExperienceViewSet,
    MyCVView,
    MyProfileView,
    SkillViewSet,
)

app_name = "candidates"

router = SimpleRouter()
router.register("me/skills", SkillViewSet, basename="skill")
router.register("me/experiences", ExperienceViewSet, basename="experience")
router.register("me/educations", EducationViewSet, basename="education")

urlpatterns = [
    path("me/", MyProfileView.as_view(), name="me"),
    path("me/cv/", MyCVView.as_view(), name="me-cv"),
    path("<int:pk>/cv/", CandidateCVDownloadView.as_view(), name="cv-download"),
    path("", include(router.urls)),
]