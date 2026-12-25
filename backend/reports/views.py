from django.db import IntegrityError, transaction
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle

from .serializers import ReportCreateSerializer


class ReportCreateView(generics.CreateAPIView):
    """Signaler une offre : réservé aux utilisateurs connectés, avec limite quotidienne."""

    serializer_class = ReportCreateSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "report"

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save(reporter=self.request.user)
        except IntegrityError:
            # Deux envois simultanés : la contrainte en base arrête le second
            raise ValidationError({"job": "Vous avez déjà signalé cette offre."})