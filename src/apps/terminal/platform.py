"""Shell platforma interfeysining Django'dagi amalga oshirilishi."""

import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from apps.shell import terminarc
from apps.shell.errors import PlatformError
from apps.shell.platform import Platform, TaskInfo
from apps.task.models import EmailChangeRequest, Profile, Task
from apps.task.services import ProgressManager, TaskEngine
from apps.terminal.models import CommandHistory


def task_info(task):
    return TaskInfo(
        id=task.id,
        title=task.title,
        description=task.description,
        target=task.target_structure or {},
        status=task.status,
        xp=task.xp,
        expected_output=task.expected_output or None,
    )


class DjangoPlatform(Platform):
    def __init__(self, user, profile, base_url=""):
        self.user = user
        self.profile_obj = profile
        self.base_url = base_url.rstrip("/")
        self.settings_changed = False

    # --- tarix -----------------------------------------------------------

    def history(self, limit):
        rows = list(
            CommandHistory.objects.filter(user=self.user).order_by("-id").values_list("line", flat=True)[:limit]
        )
        total = CommandHistory.objects.filter(user=self.user).count()
        start = total - len(rows) + 1
        return [(start + i, line) for i, line in enumerate(reversed(rows))]

    def clear_history(self):
        CommandHistory.objects.filter(user=self.user).delete()

    def last_output(self):
        row = CommandHistory.objects.filter(user=self.user).order_by("-id").first()
        return row.stdout if row else None

    # --- topshiriqlar ----------------------------------------------------

    def _task(self, task_id):
        return Task.objects.filter(user=self.user, id=task_id).first()

    def list_tasks(self):
        return [task_info(t) for t in Task.objects.filter(user=self.user).order_by("-id")[:20]]

    def new_task(self):
        try:
            return task_info(TaskEngine.generate(self.user))
        except ValueError:
            raise PlatformError("hozircha topshiriqlar yo'q. Administrator topshiriq qo'shishi kerak.") from None

    def get_task(self, task_id):
        task = self._task(task_id)
        return task_info(task) if task else None

    def start_task(self, task_id):
        Task.objects.filter(user=self.user, id=task_id, status__in=["pending", "failed"]).update(
            status="in_progress"
        )

    def finish_check(self, task_id, ok):
        task = Task.objects.select_for_update().get(user=self.user, id=task_id)
        if task.status == "completed":
            p = self.profile_obj
            return {"xp_gained": 0, "xp": p.xp, "level": p.level, "streak": p.success_streak,
                    "level_up": False, "status": task.status}
        return ProgressManager.update(self.profile_obj, task, ok)

    # --- profil va sozlamalar -------------------------------------------

    def profile(self):
        p = self.profile_obj
        return {
            "username": self.user.username,
            "full_name": self.user.get_full_name(),
            "email": self.user.email,
            "level": p.level,
            "max_level": Profile.MAX_LEVEL,
            "xp": p.xp,
            "streak": p.success_streak,
            "streak_goal": ProgressManager.LEVEL_UP_STREAK,
            "completed": p.total_completed_tasks,
            "failed": p.failed_attempts,
        }

    def get_settings(self):
        return terminarc.merged(self.profile_obj.settings)

    def update_settings(self, values):
        self.profile_obj.settings = terminarc.merged(values)
        self.profile_obj.save(update_fields=["settings", "updated_at"])
        self.settings_changed = True

    def reset_settings(self):
        self.update_settings({})

    def set_full_name(self, first_name, last_name):
        self.user.first_name = first_name[:150]
        self.user.last_name = last_name[:150]
        self.user.save(update_fields=["first_name", "last_name"])

    def request_email_change(self, email):
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise PlatformError("bu email boshqa foydalanuvchiga tegishli")
        recent = EmailChangeRequest.objects.filter(
            user=self.user, created_at__gte=timezone.now() - timedelta(minutes=1)
        ).exists()
        if recent:
            raise PlatformError("tasdiqlash xati yaqinda yuborilgan. Bir daqiqadan keyin qayta urinib ko'ring")
        EmailChangeRequest.objects.filter(user=self.user).delete()
        token = secrets.token_urlsafe(32)
        EmailChangeRequest.objects.create(
            user=self.user,
            new_email=email,
            token=token,
            expires_at=timezone.now() + timedelta(hours=EmailChangeRequest.LIFETIME_HOURS),
        )
        link = self.base_url + reverse("email_confirm", args=[token])
        send_mail(
            subject="Termina: emailni tasdiqlang",
            message=(
                f"Salom, {self.user.username}!\n\n"
                f"Termina hisobingiz emailini {email} ga o'zgartirish so'raldi.\n"
                f"Tasdiqlash uchun havolani oching ({EmailChangeRequest.LIFETIME_HOURS} soat amal qiladi):\n\n"
                f"{link}\n\n"
                "Agar buni siz so'ramagan bo'lsangiz, xatni e'tiborsiz qoldiring."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
        )
        return (
            f"Tasdiqlash xati {email} manziliga yuborildi. "
            f"Xatdagi havolani {EmailChangeRequest.LIFETIME_HOURS} soat ichida oching."
        )
