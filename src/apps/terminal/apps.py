from django.apps import AppConfig


class TerminalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.terminal"

    def ready(self):
        import apps.terminal.signals  # noqa: F401
