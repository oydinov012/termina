from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.task.models import Profile
from apps.terminal.services import create_workspace


@receiver(post_save, sender=User)
def create_user_workspace(sender, instance, created, **kwargs):
    """Yangi foydalanuvchiga profil va boshlang'ich virtual fayl tizimi."""
    if created:
        Profile.objects.get_or_create(user=instance)
        create_workspace(instance)
