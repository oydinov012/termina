from django.contrib.auth.models import User
from django.db import models


class Workspace(models.Model):
    """Foydalanuvchining virtual fayl tizimi (/home/<user> va /tmp)."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="workspace")
    tree = models.JSONField(default=dict)
    cwd = models.CharField(max_length=1024, blank=True)
    oldpwd = models.CharField(max_length=1024, blank=True)
    used_bytes = models.PositiveIntegerField(default=0)
    node_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} — {self.cwd}"


class CommandHistory(models.Model):
    LIMIT = 1000  # har bir foydalanuvchiga saqlanadigan yozuvlar soni
    OUTPUT_LIMIT = 500  # stdout/stderr qisqartiriladi

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="command_history")
    task = models.ForeignKey(
        "task.Task", on_delete=models.SET_NULL, null=True, blank=True, related_name="commands"
    )
    line = models.TextField()
    cwd = models.CharField(max_length=1024, blank=True)
    exit_code = models.SmallIntegerField(default=0)
    stdout = models.TextField(blank=True)
    stderr = models.TextField(blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["user", "-id"], name="history_user_recent")]
        verbose_name_plural = "Command history"

    def __str__(self):
        return f"{self.user.username} | {self.line}"
