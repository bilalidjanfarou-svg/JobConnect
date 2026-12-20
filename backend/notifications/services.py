from .models import Notification


def notify(user, notification_type, **data):
    """Crée une notification pour un utilisateur."""
    return Notification.objects.create(user=user, type=notification_type, data=data)