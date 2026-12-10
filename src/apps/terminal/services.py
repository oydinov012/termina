"""Terminal servislari: Django modellari va shell yadrosini bog'laydi.

Har bir so'rovda tartib (docs/REJA.md, 11.2):
  1. tranzaksiya ochiladi va Workspace qatori select_for_update() bilan qulflanadi;
  2. daraxt VFS obyektiga yuklanadi va shell buyruqni xotirada bajaradi;
  3. daraxt o'zgargan bo'lsa saqlanadi, buyruq tarixga yoziladi;
  4. xato bo'lsa hammasi orqaga qaytadi.
"""

import re
import time

from django.db import transaction

from apps.shell.checker import ANSI_RE, evaluate
from apps.shell.commands.platform_cmds import current_task_id, task_dir
from apps.shell.errors import FSError
from apps.shell.executor import Shell
from apps.shell.terminarc import TerminarcFile, merged
from apps.shell.vfs import VFS, new_user_tree
from apps.task.models import Profile, Task
from apps.terminal.models import CommandHistory, Workspace
from apps.terminal.platform import DjangoPlatform

TRIM_EVERY = 50


def create_workspace(user):
    tree = new_user_tree(user.username)
    vfs = VFS(tree, user.username)
    return Workspace.objects.create(
        user=user, tree=tree, cwd=vfs.home,
        used_bytes=vfs.used_bytes, node_count=vfs.node_count,
    )


def ensure_workspace(user):
    if not Workspace.objects.filter(user=user).exists():
        create_workspace(user)
    Profile.objects.get_or_create(user=user)


def _build(workspace, profile, user, base_url, color=False):
    platform = DjangoPlatform(user, profile, base_url)
    home = f"/home/{user.username}"
    vfs = VFS(
        workspace.tree, user.username, cwd=workspace.cwd or home,
        virtual={f"{home}/.terminarc": TerminarcFile(platform)},
    )
    settings = merged(profile.settings)
    shell = Shell(vfs, platform, hints=settings["hints"] == "on", color=color, env={"OLDPWD": workspace.oldpwd})
    return vfs, platform, shell


def _save_workspace(workspace, vfs, shell):
    fields = []
    if vfs.dirty:
        workspace.tree = vfs.tree
        workspace.used_bytes = vfs.used_bytes
        workspace.node_count = vfs.node_count
        fields += ["tree", "used_bytes", "node_count"]
    if vfs.cwd != workspace.cwd:
        workspace.cwd = vfs.cwd
        fields.append("cwd")
    oldpwd = shell.env.get("OLDPWD", "")
    if oldpwd != workspace.oldpwd:
        workspace.oldpwd = oldpwd
        fields.append("oldpwd")
    if fields:
        workspace.save(update_fields=fields + ["updated_at"])


def _clip(text):
    text = ANSI_RE.sub("", text)
    limit = CommandHistory.OUTPUT_LIMIT
    return text if len(text) <= limit else text[:limit]


def _record(user, line, cwd, result, duration_ms, vfs):
    task_id = current_task_id(vfs, cwd)
    task = Task.objects.filter(user=user, id=task_id).first() if task_id else None
    row = CommandHistory.objects.create(
        user=user, task=task, line=line[:500], cwd=cwd,
        exit_code=result.exit_code,
        stdout=_clip(result.stream("out")),
        stderr=_clip(result.stream("err")),
        duration_ms=duration_ms,
    )
    if row.id % TRIM_EVERY == 0:
        cutoff = (
            CommandHistory.objects.filter(user=user).order_by("-id")
            .values_list("id", flat=True)[CommandHistory.LIMIT:CommandHistory.LIMIT + 1]
        )
        if cutoff:
            CommandHistory.objects.filter(user=user, id__lte=cutoff[0]).delete()


def task_progress(vfs, platform):
    """Foydalanuvchi faol topshiriq papkasida bo'lsa, jonli progress."""
    task_id = current_task_id(vfs)
    if task_id is None:
        return None
    task = platform.get_task(task_id)
    if task is None or task.status not in ("in_progress", "failed"):
        return None
    result = evaluate(
        vfs, task_dir(vfs, task_id), task.target,
        expected_output=task.expected_output, last_output=platform.last_output(),
    )
    return {"task_id": task_id, "done": result["done"], "total": result["total"], "ok": result["ok"]}


def _listing(vfs):
    try:
        return [name for name, _ in vfs.listdir(vfs.cwd) if not name.startswith(".")]
    except FSError:
        return []


def _state(vfs, user, shell=None):
    display = vfs.display(vfs.cwd)
    return {
        "cwd": vfs.cwd,
        "current_path": display,
        "prompt": f"{user.username}@termina:{display}$ ",
        "structure": _listing(vfs),
    }


def run_command(user, line, base_url="", color=False):
    ensure_workspace(user)
    started = time.monotonic()
    with transaction.atomic():
        workspace = Workspace.objects.select_for_update().get(user=user)
        profile = Profile.objects.select_for_update().get(user=user)
        vfs, platform, shell = _build(workspace, profile, user, base_url, color)
        cwd_before = vfs.cwd
        result = shell.run(line)
        _save_workspace(workspace, vfs, shell)
        duration_ms = int((time.monotonic() - started) * 1000)
        skip_history = (
            not line.strip() or line.startswith(" ")
            or any(e["type"] == "history_cleared" for e in result.events)
        )
        if not skip_history:
            _record(user, line, cwd_before, result, duration_ms, vfs)
        progress = task_progress(vfs, platform)

    response = {
        "output": result.text,
        "chunks": result.output,
        "exit_code": result.exit_code,
        "events": result.events,
        "task_progress": progress,
        **_state(vfs, user),
        "result": _legacy_result(result),
    }
    if platform.settings_changed:
        response["settings"] = platform.get_settings()
    return response


def _legacy_result(result):
    """Eski frontend uchun: `result` obyekti (type, output, content)."""
    nano = next((e for e in result.events if e["type"] == "nano"), None)
    if nano:
        return {"type": "nano", "file_path": nano["display"], "content": nano["content"],
                "status": "Fayl muvaffaqiyatli ochildi", "output": result.text}
    return {"type": "error" if result.exit_code else "output", "output": result.text}


def save_file(user, path, content, base_url=""):
    """nano'dan saqlash. (javob, xato matni) qaytaradi."""
    ensure_workspace(user)
    with transaction.atomic():
        workspace = Workspace.objects.select_for_update().get(user=user)
        profile = Profile.objects.select_for_update().get(user=user)
        vfs, platform, shell = _build(workspace, profile, user, base_url)
        try:
            vfs.write_file(path, content)
        except FSError as exc:
            return None, f"[ Error writing {path}: {exc.message} ]"
        _save_workspace(workspace, vfs, shell)
        progress = task_progress(vfs, platform)
    response = {
        "status": "saved",
        "path": vfs.resolve(path),
        "message": f"[ Wrote {len(content.splitlines())} lines ]",
        "task_progress": progress,
        **_state(vfs, user),
    }
    if platform.settings_changed:
        response["settings"] = platform.get_settings()
    return response, None


def complete(user, line):
    """Tab bilan avtoto'ldirish: oxirgi so'z uchun variantlar."""
    from apps.shell import registry

    ensure_workspace(user)
    workspace = Workspace.objects.get(user=user)
    profile = Profile.objects.get(user=user)
    vfs, _, _ = _build(workspace, profile, user, "")
    words = line.split(" ")
    word = words[-1]
    if len(words) == 1 or re.fullmatch(r".*(\||&&|;)\s*", " ".join(words[:-1])):
        return sorted(s.name for s in registry.all_commands() if s.name.startswith(word))
    directory, _, prefix = word.rpartition("/")
    base = directory or "."
    if word.startswith("/") and not directory:
        base = "/"
    lookup = base.replace("~", vfs.home, 1) if base.startswith("~") else base
    try:
        entries = vfs.listdir(lookup)
    except FSError:
        return []
    head = (directory + "/") if directory or word.startswith("/") else ""
    return [
        head + name + ("/" if node["type"] == "dir" else "")
        for name, node in entries
        if name.startswith(prefix) and (prefix.startswith(".") or not name.startswith("."))
    ]
