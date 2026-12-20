from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from applications.models import Application
from jobs.models import Job

from .models import Notification
from .services import notify


def _stored_status(model, instance):
    """Statut actuellement enregistré en base (None pour un nouvel objet)."""
    if not instance.pk:
        return None
    return model.objects.filter(pk=instance.pk).values_list("status", flat=True).first()


# --- Candidatures -------------------------------------------------------------


@receiver(pre_save, sender=Application)
def remember_application_status(sender, instance, **kwargs):
    instance._previous_status = _stored_status(Application, instance)


@receiver(post_save, sender=Application)
def notify_on_application(sender, instance, created, **kwargs):
    if kwargs.get("raw"):  # chargement de fixtures
        return

    job = instance.job
    recruiter = job.company.owner

    if created:
        notify(
            recruiter,
            Notification.Type.APPLICATION_RECEIVED,
            application_id=instance.pk,
            job_slug=job.slug,
            job_title=job.title,
            candidate_name=instance.candidate.full_name,
        )
        return

    if getattr(instance, "_previous_status", None) == instance.status:
        return  # le statut n'a pas changé : rien à signaler

    if instance.status == Application.Status.WITHDRAWN:
        notify(
            recruiter,
            Notification.Type.APPLICATION_WITHDRAWN,
            application_id=instance.pk,
            job_slug=job.slug,
            job_title=job.title,
            candidate_name=instance.candidate.full_name,
        )
    else:
        notify(
            instance.candidate,
            Notification.Type.APPLICATION_STATUS_CHANGED,
            application_id=instance.pk,
            job_slug=job.slug,
            job_title=job.title,
            company_name=job.company.name,
            status=instance.status,
        )


# --- Offres -------------------------------------------------------------------


@receiver(pre_save, sender=Job)
def remember_job_status(sender, instance, **kwargs):
    instance._previous_status = _stored_status(Job, instance)


@receiver(post_save, sender=Job)
def notify_on_job_suspension(sender, instance, created, **kwargs):
    if kwargs.get("raw") or created:
        return
    previous = getattr(instance, "_previous_status", None)
    if previous != Job.Status.SUSPENDED and instance.status == Job.Status.SUSPENDED:
        notify(
            instance.company.owner,
            Notification.Type.JOB_SUSPENDED,
            job_slug=instance.slug,
            job_title=instance.title,
        )