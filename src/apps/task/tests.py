from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from apps.task.models import Profile, Task, TaskTemplate
from apps.task.services import ProgressManager, TaskEngine


class SeedTests(TestCase):
    def test_seed_is_idempotent(self):
        call_command("seed_tasks", verbosity=0)
        count = TaskTemplate.objects.count()
        call_command("seed_tasks", verbosity=0)
        self.assertEqual(TaskTemplate.objects.count(), count)
        self.assertGreaterEqual(count, 10)


class TaskEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ali", password="x")
        call_command("seed_tasks", verbosity=0)

    def test_level_matches_profile(self):
        self.assertEqual(TaskEngine.generate(self.user).level, 1)
        Profile.objects.filter(user=self.user).update(level=3)
        self.assertEqual(TaskEngine.generate(self.user).level, 3)

    def test_high_level_falls_back_to_highest_available(self):
        Profile.objects.filter(user=self.user).update(level=9)
        self.assertEqual(TaskEngine.generate(self.user).level, 3)

    def test_prefers_not_completed_templates(self):
        templates = list(TaskTemplate.objects.filter(level=1))
        for template in templates[1:]:
            Task.objects.create(user=self.user, template=template, level=1, title=template.title,
                                description="", target_structure={}, status="completed")
        self.assertEqual(TaskEngine.generate(self.user).template, templates[0])

    def test_copies_expected_output(self):
        template = TaskTemplate.objects.get(title="Hostname")
        TaskTemplate.objects.exclude(pk=template.pk).update(is_active=False)
        self.assertEqual(TaskEngine.generate(self.user).expected_output, "termina")


class ProgressManagerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ali", password="x")
        self.profile = self.user.profile

    def task(self):
        return Task.objects.create(user=self.user, level=1, title="T", description="", target_structure={}, xp=7)

    def test_failure_resets_streak(self):
        ProgressManager.update(self.profile, self.task(), True)
        result = ProgressManager.update(self.profile, self.task(), False)
        self.assertEqual((result["streak"], result["xp"], self.profile.failed_attempts), (0, 7, 1))

    def test_max_level(self):
        self.profile.level = Profile.MAX_LEVEL
        for _ in range(5):
            result = ProgressManager.update(self.profile, self.task(), True)
        self.assertEqual(result["level"], Profile.MAX_LEVEL)
        self.assertFalse(result["level_up"])
