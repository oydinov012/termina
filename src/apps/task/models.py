from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models



def validate_target_field(value):
    from django.core.exceptions import ValidationError

    from apps.shell.checker import validate_target

    try:
        validate_target(value)
    except ValueError as exc:
        raise ValidationError({"target_structure": str(exc)}) from exc

class Profile(models.Model):
    MAX_LEVEL = 10
    DEFAULT_AI_DAILY_LIMIT = 30

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    level = models.PositiveIntegerField(default=1)
    xp = models.PositiveIntegerField(default=0)
    success_streak = models.PositiveIntegerField(default=0)
    failed_attempts = models.PositiveIntegerField(default=0)
    total_completed_tasks = models.PositiveIntegerField(default=0)
    # ~/.terminarc qiymatlari: theme, font_size, lang, hints, prompt_color
    settings = models.JSONField(default=dict, blank=True)
    ai_daily_limit = models.PositiveIntegerField(default=DEFAULT_AI_DAILY_LIMIT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-xp"]

    def __str__(self):
        return f"{self.user.username} | Level {self.level}"


class TaskCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Task Categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class TaskTemplate(models.Model):
    LEVELS = ((1, "Beginner"), (2, "Intermediate"), (3, "Advanced"))
    TYPES = (
        ("folder", "Folder"),
        ("file", "File"),
        ("mixed", "Mixed"),
        ("nested", "Nested"),
        ("command", "Command"),
    )
    DIFFICULTIES = (("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard"))

    title = models.CharField(max_length=255)
    description = models.TextField()
    target_structure = models.JSONField(
        default=dict, blank=True,
        help_text='Masalan: {"loyiha/": {"readme.txt": "Salom", "src/": {}}}. Batafsil: README.',
    )
    command = models.CharField(max_length=255, blank=True, null=True, help_text="Namuna yechim (ixtiyoriy)")
    expected_output = models.TextField(
        blank=True, null=True,
        help_text="To'ldirilsa, `task check` oxirgi buyruq natijasini shu matn bilan solishtiradi",
    )
    level = models.PositiveIntegerField(choices=LEVELS)
    type = models.CharField(max_length=20, choices=TYPES, default="mixed")
    difficulty = models.CharField(max_length=20, choices=DIFFICULTIES, default="easy")
    xp = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    time_limit = models.PositiveIntegerField(default=300, help_text="Seconds")
    categories = models.ManyToManyField(TaskCategory, related_name="task_templates", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["level", "xp"]

    def __str__(self):
        return f"{self.title} | Level {self.level}"

    def clean(self):
        super().clean()
        validate_target_field(self.target_structure)


class Task(models.Model):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("in_progress", "In progress"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tasks")
    template = models.ForeignKey(
        TaskTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="generated_tasks"
    )
    level = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    description = models.TextField()
    target_structure = models.JSONField(default=dict, blank=True)
    expected_output = models.TextField(blank=True, null=True)
    xp = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    attempt_count = models.PositiveIntegerField(default=0)
    execution_time = models.PositiveIntegerField(blank=True, null=True, help_text="Seconds")

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.user.username} - {self.title}"


class EmailChangeRequest(models.Model):
    LIFETIME_HOURS = 24

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="email_change_requests")
    new_email = models.EmailField()
    token = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} → {self.new_email}"
