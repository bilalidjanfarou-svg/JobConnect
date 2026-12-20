from rest_framework.permissions import BasePermission


class IsCandidate(BasePermission):
    message = "Réservé aux candidats."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_candidate)


class IsRecruiter(BasePermission):
    message = "Réservé aux recruteurs."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_recruiter)


class IsPlatformAdmin(BasePermission):
    message = "Réservé aux administrateurs."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_platform_admin)