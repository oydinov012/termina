from django.contrib import admin

from .models import CommandHistory, Workspace


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("user", "cwd", "used_bytes", "node_count", "updated_at")
    search_fields = ("user__username",)
    readonly_fields = ("updated_at",)


@admin.register(CommandHistory)
class CommandHistoryAdmin(admin.ModelAdmin):
    list_display = ("user", "line", "exit_code", "cwd", "created_at")
    list_filter = ("exit_code",)
    search_fields = ("user__username", "line")
    readonly_fields = [f.name for f in CommandHistory._meta.fields]
