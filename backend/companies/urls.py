from django.urls import path

from .views import (
    CompanyDetailView,
    CompanyListCreateView,
    CompanyVerifyView,
    MyCompanyView,
)

app_name = "companies"

urlpatterns = [
    path("", CompanyListCreateView.as_view(), name="list-create"),
    # "me/" doit etre avant "<slug>/" sinon il serait pris pour un slug
    path("me/", MyCompanyView.as_view(), name="me"),
    path("<slug:slug>/", CompanyDetailView.as_view(), name="detail"),
    path("<slug:slug>/verify/", CompanyVerifyView.as_view(), name="verify"),
]
