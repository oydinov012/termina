"""Testlar uchun xotiradagi platforma va qulay yordamchilar."""

from apps.shell import terminarc
from apps.shell.errors import PlatformError
from apps.shell.executor import Shell
from apps.shell.platform import Platform, TaskInfo
from apps.shell.terminarc import TerminarcFile
from apps.shell.vfs import VFS, new_user_tree

NOW = 1765000000  # 2025-12-06


class MemoryPlatform(Platform):
    def __init__(self):
        self.lines = []
        self.outputs = []
        self.tasks = {}
        self.settings = {}
        self.full_name = ""
        self.emails = []
        self.next_id = 1

    def record(self, line, stdout):
        self.lines.append(line)
        self.outputs.append(stdout)

    def history(self, limit):
        rows = self.lines[-limit:]
        start = len(self.lines) - len(rows) + 1
        return [(start + i, line) for i, line in enumerate(rows)]

    def clear_history(self):
        self.lines.clear()
        self.outputs.clear()

    def last_output(self):
        return self.outputs[-1] if self.outputs else None

    def add_task(self, target, title="Test", expected_output=None, status="pending", xp=10):
        task = TaskInfo(self.next_id, title, "Tavsif", target, status, xp, expected_output)
        self.tasks[task.id] = task
        self.next_id += 1
        return task

    def list_tasks(self):
        return list(self.tasks.values())

    def new_task(self):
        if not self.tasks and self.next_id > 100:
            raise PlatformError("topshiriq yo'q")
        return self.add_task({"a.txt": "salom"})

    def get_task(self, task_id):
        return self.tasks.get(task_id)

    def start_task(self, task_id):
        self.tasks[task_id].status = "in_progress"

    def finish_check(self, task_id, ok):
        task = self.tasks[task_id]
        task.status = "completed" if ok else "failed"
        return {"xp_gained": task.xp if ok else 0, "xp": task.xp if ok else 0, "level": 1,
                "streak": 1 if ok else 0, "level_up": False, "status": task.status}

    def profile(self):
        return {"username": "ali", "full_name": self.full_name, "email": "ali@mail.uz", "level": 1,
                "max_level": 10, "xp": 0, "streak": 0, "streak_goal": 5, "completed": 0, "failed": 0}

    def get_settings(self):
        return terminarc.merged(self.settings)

    def update_settings(self, values):
        self.settings = terminarc.merged(values)

    def reset_settings(self):
        self.settings = {}

    def set_full_name(self, first_name, last_name):
        self.full_name = f"{first_name} {last_name}".strip()

    def request_email_change(self, email):
        self.emails.append(email)
        return f"xat {email} ga yuborildi"


class ShellTestMixin:
    """setUp'da yangi VFS, platforma va shell yaratadi."""

    username = "ali"

    def setUp(self):
        self.tree = new_user_tree(self.username, NOW)
        self.platform = MemoryPlatform()
        home = f"/home/{self.username}"
        self.vfs = VFS(self.tree, self.username, now=lambda: NOW,
                       virtual={f"{home}/.terminarc": TerminarcFile(self.platform)})
        self.shell = Shell(self.vfs, self.platform, hints=False, color=False)

    def run_line(self, line):
        result = self.shell.run(line)
        if line.strip() and not line.startswith(" "):
            self.platform.record(line, result.stream("out"))
        return result

    def out(self, line):
        return self.run_line(line).stream("out")

    def err(self, line):
        return self.run_line(line).stream("err")
