from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from api.views.assistant_view import AssistantMessageView, AssistantSessionListView, AssistantSessionMessagesView
from api.views.task_view import TaskListView, TaskView
from api.views.terminal_view import CommandsView, CompleteView, HistoryView, NanoSaveView, TerminalView
from api.views.user_app import (
    EmailConfirmView,
    PasswordChangeView,
    ProfileListView,
    ProfileUpdateDeleteView,
    RegisterView,
    SettingsView,
)

urlpatterns = [
    # Terminal
    path("terminal/", TerminalView.as_view(), name="terminal"),
    path("terminal/nano/", NanoSaveView.as_view(), name="terminal_nano"),
    path("terminal/history/", HistoryView.as_view(), name="terminal_history"),
    path("terminal/commands/", CommandsView.as_view(), name="terminal_commands"),
    path("terminal/complete/", CompleteView.as_view(), name="terminal_complete"),

    # Topshiriqlar
    path("task/", TaskView.as_view(), name="task"),
    path("task/list/", TaskListView.as_view(), name="task_list"),

    # Autentifikatsiya
    path("api/auth/register/", RegisterView.as_view(), name="auth_register"),
    path("api/auth/login/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/password/", PasswordChangeView.as_view(), name="password_change"),
    path("api/auth/email/confirm/<str:token>/", EmailConfirmView.as_view(), name="email_confirm"),

    # Profil
    path("api/profile/", ProfileListView.as_view(), name="profile"),
    path("api/profile1/", ProfileUpdateDeleteView.as_view(), name="profile_account"),
    path("api/settings/", SettingsView.as_view(), name="settings"),

    # AI yordamchi
    path("api/assistant/messages/", AssistantMessageView.as_view(), name="assistant_messages"),
    path("api/assistant/sessions/", AssistantSessionListView.as_view(), name="assistant_sessions"),
    path("api/assistant/sessions/<int:session_id>/messages/", AssistantSessionMessagesView.as_view(),
         name="assistant_session_messages"),
]
