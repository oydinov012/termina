from django.contrib import admin
from import_export.admin import ImportExportModelAdmin

from apps.task.resource import TaskResource

from .models import EmailChangeRequest, Profile, Task, TaskCategory, TaskTemplate


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "level", "xp", "success_streak", "total_completed_tasks")
    search_fields = ("user__username",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "title", "status", "xp", "attempt_count", "started_at")
    list_filter = ("status", "level")
    search_fields = ("user__username", "title")


@admin.register(TaskCategory)
class TaskCategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ("name",)}


@admin.register(TaskTemplate)
class TaskTemplateAdmin(ImportExportModelAdmin):
    resource_class = TaskResource
    list_display = ("title", "level", "type", "difficulty", "xp", "is_active")
    list_filter = ("level", "type", "difficulty", "is_active")
    search_fields = ("title",)


@admin.register(EmailChangeRequest)
class EmailChangeRequestAdmin(admin.ModelAdmin):
    list_display = ("user", "new_email", "expires_at", "created_at")
