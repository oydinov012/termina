from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.task.models import EmailChangeRequest, Profile, Task
from apps.terminal.models import CommandHistory, Workspace

PASSWORD = "Str0ng-Pass-123"


def make_user(username):
    return User.objects.create_user(username=username, password=PASSWORD, email=f"{username}@mail.uz")


class TerminalAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("ali")
        self.client.force_authenticate(self.user)

    def run_cmd(self, command):
        response = self.client.post("/terminal/", {"command": command}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()


class WorkspaceTests(TerminalAPITestCase):
    def test_signal_creates_workspace_and_profile(self):
        ws = Workspace.objects.get(user=self.user)
        self.assertEqual(ws.cwd, "/home/ali")
        self.assertIn("ali", ws.tree["home"]["children"])
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    def test_command_changes_are_saved(self):
        data = self.run_cmd("mkdir -p loyiha/src && cd loyiha && echo salom > a.txt")
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["current_path"], "~/loyiha")
        self.assertEqual(data["prompt"], "ali@termina:~/loyiha$ ")
        self.assertEqual(data["structure"], ["a.txt", "src"])
        ws = Workspace.objects.get(user=self.user)
        self.assertEqual(ws.cwd, "/home/ali/loyiha")
        self.assertGreater(ws.used_bytes, 0)
        self.assertEqual(self.run_cmd("cat a.txt")["output"], "salom\n")

    def test_cd_dash_persists_between_requests(self):
        self.run_cmd("mkdir d && cd d")
        self.run_cmd("cd /etc")
        self.assertEqual(self.run_cmd("cd -")["output"], "/home/ali/d\n")

    def test_error_output(self):
        data = self.run_cmd("cat yoq.txt")
        self.assertEqual(data["exit_code"], 1)
        streams = [c["stream"] for c in data["chunks"]]
        self.assertEqual(streams, ["err", "hint"])

    def test_users_are_isolated(self):
        self.run_cmd("echo maxfiy > /tmp/a.txt; echo x > ~/b.txt")
        bob = make_user("bob")
        self.client.force_authenticate(bob)
        self.assertIn("No such file", self.run_cmd("cat /tmp/a.txt")["output"])
        self.assertIn("No such file", self.run_cmd("ls /home/ali")["output"])
        self.assertEqual(self.run_cmd("pwd")["output"], "/home/bob\n")

    def test_system_files_cannot_be_changed(self):
        self.assertIn("Permission denied", self.run_cmd("rm /etc/passwd")["output"])
        self.assertIn("Permission denied", self.run_cmd("echo x > /etc/hostname")["output"])
        self.assertEqual(self.run_cmd("cat /etc/hostname")["output"], "termina\n")

    def test_validation(self):
        response = self.client.post("/terminal/", {"command": "a" * 501}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/terminal/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_requires_auth(self):
        self.client.force_authenticate(None)
        response = self.client.post("/terminal/", {"command": "ls"}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_quota_is_enforced(self):
        content = "x" * 90_000
        for i in range(12):
            response = self.client.post("/terminal/nano/", {"path": f"/home/ali/f{i}", "content": content}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Disk quota exceeded", response.json()["detail"])
        self.assertLessEqual(Workspace.objects.get(user=self.user).used_bytes, 1_000_000)


class NanoTests(TerminalAPITestCase):
    def test_open_and_save(self):
        data = self.run_cmd("nano yangi.txt")
        event = data["events"][0]
        self.assertEqual(event["type"], "nano")
        self.assertEqual(event["path"], "/home/ali/yangi.txt")
        response = self.client.post("/terminal/nano/", {"path": event["path"], "content": "salom\n"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.run_cmd("cat yangi.txt")["output"], "salom\n")

    def test_save_errors(self):
        response = self.client.post("/terminal/nano/", {"path": "/etc/passwd", "content": "x"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Permission denied", response.json()["detail"])
        response = self.client.post("/terminal/nano/", {"path": "/home/ali/a", "content": "ў" * 60_000}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("File too large", response.json()["detail"])

    def test_terminarc(self):
        response = self.client.post(
            "/terminal/nano/", {"path": "/home/ali/.terminarc", "content": "theme=light\nfont_size=16\n"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["settings"]["theme"], "light")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.settings["font_size"], 16)
        response = self.client.post(
            "/terminal/nano/", {"path": "/home/ali/.terminarc", "content": "theme=qizil\n"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(".terminarc:1", response.json()["detail"])

    def test_config_command_returns_settings(self):
        data = self.run_cmd("termina config set theme light")
        self.assertEqual(data["settings"]["theme"], "light")
        self.assertEqual(self.client.get("/api/settings/").json()["theme"], "light")

    def test_hints_setting(self):
        self.run_cmd("termina config set hints off")
        data = self.run_cmd("cat yoq")
        self.assertNotIn("hint", [c["stream"] for c in data["chunks"]])


class HistoryTests(TerminalAPITestCase):
    def test_history_is_recorded(self):
        self.run_cmd("pwd")
        self.run_cmd(" maxfiy-buyruq")
        self.run_cmd("cat yoq")
        rows = list(CommandHistory.objects.filter(user=self.user).order_by("id"))
        self.assertEqual([r.line for r in rows], ["pwd", "cat yoq"])
        self.assertEqual(rows[0].stdout, "/home/ali\n")
        self.assertEqual(rows[1].exit_code, 1)
        self.assertIn("No such file", rows[1].stderr)
        self.assertEqual(self.client.get("/terminal/history/").json()["lines"], ["pwd", "cat yoq"])
        self.assertIn("    1  pwd", self.run_cmd("history")["output"])

    def test_history_clear(self):
        self.run_cmd("pwd")
        self.run_cmd("history -c")
        self.assertEqual(CommandHistory.objects.filter(user=self.user).count(), 0)

    def test_passwd_line_has_no_secret(self):
        self.run_cmd("passwd")
        self.assertEqual(CommandHistory.objects.get(user=self.user).line, "passwd")

    def test_output_is_clipped(self):
        self.run_cmd("cat /var/log/syslog")
        row = CommandHistory.objects.get(user=self.user)
        self.assertEqual(len(row.stdout), CommandHistory.OUTPUT_LIMIT)

    def test_old_rows_are_trimmed(self):
        CommandHistory.LIMIT, old = 5, CommandHistory.LIMIT
        try:
            from apps.terminal import services
            services.TRIM_EVERY, old_trim = 1, services.TRIM_EVERY
            for i in range(8):
                self.run_cmd(f"echo {i}")
            services.TRIM_EVERY = old_trim
        finally:
            CommandHistory.LIMIT = old
        self.assertEqual(CommandHistory.objects.filter(user=self.user).count(), 5)


class CompletionTests(TerminalAPITestCase):
    def test_commands_and_paths(self):
        self.run_cmd("mkdir loyiha; touch log.txt")
        self.assertEqual(self.client.get("/terminal/complete/", {"line": "mkd"}).json()["matches"], ["mkdir"])
        self.assertEqual(self.client.get("/terminal/complete/", {"line": "cd lo"}).json()["matches"],
                         ["log.txt", "loyiha/"])
        self.assertEqual(self.client.get("/terminal/complete/", {"line": "cat /etc/ho"}).json()["matches"],
                         ["/etc/hostname"])
        self.assertEqual(self.client.get("/terminal/complete/", {"line": "ls | gr"}).json()["matches"], ["grep"])
        commands = self.client.get("/terminal/commands/").json()["commands"]
        self.assertIn("ls", [c["name"] for c in commands])


class TaskFlowTests(TerminalAPITestCase):
    def setUp(self):
        super().setUp()
        call_command("seed_tasks", verbosity=0)

    def test_task_new_start_check(self):
        data = self.run_cmd("task new")
        task = Task.objects.get(user=self.user)
        self.assertIn(f"task start {task.id}", data["output"])
        self.assertEqual(task.level, 1)
        data = self.run_cmd(f"task start {task.id}")
        self.assertEqual(data["current_path"], f"~/tasks/{task.id}")
        task.refresh_from_db()
        self.assertEqual(task.status, "in_progress")
        self.assertIsNotNone(data["task_progress"])

    def make_task(self, target, expected_output=None, xp=10):
        return Task.objects.create(
            user=self.user, level=1, title="T", description="D", target_structure=target,
            expected_output=expected_output, xp=xp,
        )

    def test_check_awards_xp_once(self):
        task = self.make_task({"a.txt": "salom"})
        self.run_cmd(f"task start {task.id}")
        data = self.run_cmd("task check")
        self.assertEqual(data["exit_code"], 1)
        task.refresh_from_db()
        self.assertEqual(task.status, "failed")
        data = self.run_cmd("echo salom > a.txt")
        self.assertEqual(data["task_progress"], {"task_id": task.id, "done": 1, "total": 1, "ok": True})
        data = self.run_cmd("task check")
        self.assertEqual(data["exit_code"], 0)
        self.assertIn("+10 XP", data["output"])
        profile = Profile.objects.get(user=self.user)
        self.assertEqual((profile.xp, profile.success_streak, profile.total_completed_tasks), (10, 1, 1))
        self.run_cmd("task check")
        profile.refresh_from_db()
        self.assertEqual(profile.xp, 10)
        task.refresh_from_db()
        self.assertEqual(task.status, "completed")
        self.assertEqual(task.attempt_count, 2)

    def test_level_up_after_five(self):
        for _ in range(5):
            task = self.make_task({"a": None})
            self.run_cmd(f"task start {task.id} && touch a && task check")
        profile = Profile.objects.get(user=self.user)
        self.assertEqual((profile.level, profile.success_streak), (2, 0))

    def test_expected_output_task(self):
        task = self.make_task({}, expected_output="12")
        self.run_cmd(f"task start {task.id}")
        self.run_cmd("grep -c ERROR /var/log/syslog")
        self.assertEqual(self.run_cmd("task check")["exit_code"], 0)

    def test_other_users_task_is_invisible(self):
        task = self.make_task({"a": None})
        self.client.force_authenticate(make_user("bob"))
        self.assertIn("topilmadi", self.run_cmd(f"task start {task.id}")["output"])
        response = self.client.post("/task/", {"task_id": task.id}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_task_api(self):
        response = self.client.get("/task/")
        self.assertEqual(response.status_code, 200)
        task_id = response.json()["task_id"]
        self.assertIn("formatted_structure", response.json())
        response = self.client.post("/task/", {"task_id": task_id}, format="json")
        self.assertEqual(response.status_code, 400)
        self.run_cmd(f"task start {task_id}")
        response = self.client.post("/task/", {"task_id": task_id}, format="json")
        self.assertEqual(response.json()["status"], "wrong")
        self.assertEqual(len(self.client.get("/task/list/").json()["tasks"]), 1)

    def test_no_templates(self):
        from apps.task.models import TaskTemplate
        TaskTemplate.objects.all().delete()
        self.assertIn("hozircha topshiriqlar yo'q", self.run_cmd("task new")["output"])
        self.assertEqual(self.client.get("/task/").status_code, 404)


class AuthTests(TerminalAPITestCase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(None)

    def login(self, password=PASSWORD):
        return self.client.post("/api/auth/login/", {"username": "ali", "password": password}, format="json")

    def test_register_creates_workspace(self):
        response = self.client.post(
            "/api/auth/register/",
            {"username": "vali", "email": "vali@mail.uz", "password": PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        user = User.objects.get(username="vali")
        self.assertTrue(Workspace.objects.filter(user=user).exists())
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        self.assertEqual(self.run_cmd("pwd")["output"], "/home/vali\n")

    def test_register_rejects_bad_username(self):
        response = self.client.post(
            "/api/auth/register/", {"username": "a/b", "password": PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_password_change_revokes_old_tokens(self):
        old_access = self.login().json()["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        response = self.client.post(
            "/api/auth/password/", {"current_password": "noto'g'ri", "new_password": "Yangi-Parol-456"}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/auth/password/",
            {"current_password": PASSWORD, "new_password": "Yangi-Parol-456", "new_password_confirm": "Yangi-Parol-456"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        new_access = response.json()["access"]
        self.assertEqual(self.client.get("/api/profile/").status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")
        self.assertEqual(self.client.get("/api/profile/").status_code, 200)
        self.assertEqual(self.login("Yangi-Parol-456").status_code, 200)

    def test_password_change_is_throttled(self):
        self.client.force_authenticate(self.user)
        codes = [
            self.client.post("/api/auth/password/", {"current_password": "x", "new_password": "y"}, format="json").status_code
            for _ in range(4)
        ]
        self.assertEqual(codes[-1], 429)

    def test_weak_password_rejected(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/auth/password/", {"current_password": PASSWORD, "new_password": "123"}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_change_flow(self):
        self.client.force_authenticate(self.user)
        data = self.run_cmd("termina email yangi@mail.uz")
        self.assertIn("yuborildi", data["output"])
        self.assertEqual(len(mail.outbox), 1)
        token = EmailChangeRequest.objects.get(user=self.user).token
        self.assertIn(f"/api/auth/email/confirm/{token}/", mail.outbox[0].body)
        self.client.force_authenticate(None)
        response = self.client.get(f"/api/auth/email/confirm/{token}/")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "yangi@mail.uz")
        self.assertEqual(self.client.get(f"/api/auth/email/confirm/{token}/").status_code, 400)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_taken(self):
        make_user("bob")
        self.client.force_authenticate(self.user)
        self.assertIn("boshqa foydalanuvchiga", self.run_cmd("termina email bob@mail.uz")["output"])
        self.assertEqual(len(mail.outbox), 0)

    def test_profile_update_cannot_change_username_or_email(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/profile1/", {"username": "boshqa", "email": "x@x.uz", "first_name": "Ali"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.email, self.user.first_name), ("ali", "ali@mail.uz", "Ali"))

    def test_account_delete_requires_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.delete("/api/profile1/", {"username": "ali", "password": "xato"}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.delete("/api/profile1/", {"username": "ali", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="ali").exists())
        self.assertFalse(Workspace.objects.exists())

    def test_profile_and_settings(self):
        self.client.force_authenticate(self.user)
        profile = self.client.get("/api/profile/").json()[0]
        self.assertEqual(profile["username"], "ali")
        self.assertEqual(profile["settings"]["theme"], "dark")
        response = self.client.patch("/api/settings/", {"theme": "light"}, format="json")
        self.assertEqual(response.json()["theme"], "light")
        self.assertEqual(self.client.patch("/api/settings/", {"theme": "x"}, format="json").status_code, 400)


class HealthTests(APITestCase):
    def test_healthz(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_schema(self):
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)


class LegacyFrontendTests(TerminalAPITestCase):
    """Hozirgi (eski) frontend ishlatadigan formatlar buzilmasligi kerak."""

    def test_output_is_plain_text_without_colors(self):
        self.run_cmd("mkdir papka")
        response = self.client.post("/terminal/", {"type": "regular_command", "command": "ls"}, format="json")
        data = response.json()
        self.assertIsInstance(data["output"], str)
        self.assertNotIn("\x1b[", data["output"])
        self.assertEqual(data["result"], {"type": "output", "output": data["output"]})
        self.assertEqual(data["current_path"], "~")
        self.assertIn("papka", data["structure"])

    def test_colors_on_request(self):
        self.run_cmd("mkdir papka")
        data = self.client.post("/terminal/", {"command": "ls", "color": True}, format="json").json()
        self.assertIn("\x1b[1;34mpapka", data["output"])

    def test_nano_open_and_legacy_save(self):
        self.run_cmd("echo eski > a.txt")
        data = self.run_cmd("nano a.txt")
        self.assertEqual(data["result"]["type"], "nano")
        self.assertEqual(data["result"]["content"], "eski\n")
        response = self.client.post(
            "/terminal/", {"type": "nano_save", "path": "a.txt", "content": "yangi"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["structure"], ["README.txt", "a.txt"])
        self.assertEqual(self.run_cmd("cat a.txt")["output"], "yangi")

    def test_check_is_synchronous(self):
        task = Task.objects.create(user=self.user, level=1, title="T", description="D",
                                   target_structure={"a": None}, xp=3)
        self.run_cmd(f"start {task.id}")
        self.run_cmd("touch a")
        data = self.run_cmd("check")
        self.assertIn("To'g'ri", data["output"])
        self.assertNotIn("celery_task_id", data)
