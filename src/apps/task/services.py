"""Topshiriqlar: yaratish va XP/daraja hisobi."""

import random

from django.utils import timezone

from apps.task.models import Profile, Task, TaskTemplate


class TaskEngine:
    @staticmethod
    def generate(user):
        """Foydalanuvchi darajasiga mos yangi topshiriq yaratadi."""
        profile, _ = Profile.objects.get_or_create(user=user)
        active = TaskTemplate.objects.filter(is_active=True)
        templates = active.filter(level=profile.level)
        if not templates.exists():
            lower = active.filter(level__lte=profile.level).order_by("-level").first()
            templates = active.filter(level=lower.level) if lower else active.filter(level=1)
        templates = list(templates)
        if not templates:
            raise ValueError("No TaskTemplate found")

        # Avval bajarilmagan shablonlarni beramiz
        done_ids = set(
            Task.objects.filter(user=user, status="completed").values_list("template_id", flat=True)
        )
        fresh = [t for t in templates if t.id not in done_ids]
        template = random.choice(fresh or templates)
        return Task.objects.create(
            user=user,
            template=template,
            level=template.level,
            title=template.title,
            description=template.description,
            target_structure=template.target_structure or {},
            expected_output=template.expected_output or None,
            xp=template.xp,
            status="pending",
        )


class ProgressManager:
    LEVEL_UP_STREAK = 5

    @staticmethod
    def update(profile, task, success):
        """Natijani saqlaydi va mukofot haqida ma'lumot qaytaradi."""
        task.attempt_count += 1
        xp_gained = 0
        level_up = False
        if success:
            task.status = "completed"
            task.completed_at = timezone.now()
            task.execution_time = max(0, int((task.completed_at - task.started_at).total_seconds()))
            xp_gained = task.xp
            profile.xp += task.xp
            profile.success_streak += 1
            profile.total_completed_tasks += 1
            if profile.success_streak >= ProgressManager.LEVEL_UP_STREAK:
                if profile.level < Profile.MAX_LEVEL:
                    profile.level += 1
                    level_up = True
                profile.success_streak = 0
        else:
            task.status = "failed"
            profile.failed_attempts += 1
            profile.success_streak = 0
        profile.save()
        task.save()
        return {
            "xp_gained": xp_gained,
            "xp": profile.xp,
            "level": profile.level,
            "streak": profile.success_streak,
            "level_up": level_up,
            "status": task.status,
        }
