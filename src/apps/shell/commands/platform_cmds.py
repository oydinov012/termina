"""Platforma buyruqlari: task, termina, passwd, chfn va eski start/check nomlari."""

import re

from .. import terminarc
from ..checker import evaluate, format_target
from ..errors import FSError, PlatformError
from ..registry import command
from .info import require_platform

STATUS_UZ = {
    "pending": "kutilmoqda",
    "in_progress": "bajarilmoqda",
    "completed": "bajarildi ✅",
    "failed": "xato ❌",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def task_dir(vfs, task_id):
    return f"{vfs.home}/tasks/{task_id}"


def current_task_id(vfs, path=None):
    """Joriy papka ~/tasks/<id> ichida bo'lsa, o'sha id."""
    path = path or vfs.cwd
    match = re.match(rf"^{re.escape(vfs.home)}/tasks/(\d+)(?:/|$)", path)
    return int(match.group(1)) if match else None


def evaluate_task(ctx, task):
    return evaluate(
        ctx.vfs, task_dir(ctx.vfs, task.id), task.target,
        expected_output=task.expected_output, last_output=ctx.platform.last_output(),
    )


def _task_from_args(ctx, rest):
    if rest:
        if not rest[0].isdigit():
            ctx.err(f"task: noto'g'ri raqam: '{rest[0]}'")
            return None
        task_id = int(rest[0])
    else:
        task_id = current_task_id(ctx.vfs)
        if task_id is None:
            ctx.err(
                "task: qaysi topshiriq? Topshiriq papkasida turing (cd ~/tasks/<id>) "
                "yoki raqamini yozing: task check <id>"
            )
            return None
    task = ctx.platform.get_task(task_id)
    if task is None:
        ctx.err(f"task: #{task_id} raqamli topshiriq topilmadi. Ro'yxat: task list")
    return task


def _describe(ctx, task):
    lines = [f"Topshiriq #{task.id}: {task.title}  ({task.xp} XP)", "", task.description.strip(), ""]
    structure = format_target(task.target)
    if structure:
        lines += ["Kerakli struktura:"] + ["  " + line for line in structure] + [""]
    if task.expected_output:
        lines += ["Kutilgan natija: oxirgi buyruq chiqargan matn quyidagiga teng bo'lishi kerak:",
                  "  " + task.expected_output.strip(), ""]
    ctx.out("\n".join(lines) + "\n")


def _task_list(ctx, rest):
    tasks = ctx.platform.list_tasks()
    if not tasks:
        ctx.out("Sizda hali topshiriq yo'q. Yangisini olish: task new\n")
        return 0
    for task in tasks:
        ctx.out(f"  #{task.id:<5} {STATUS_UZ.get(task.status, task.status):<14} {task.title}  ({task.xp} XP)\n")
    return 0


def _task_new(ctx, rest):
    task = ctx.platform.new_task()
    _describe(ctx, task)
    ctx.out(f"Boshlash uchun: task start {task.id}\n")
    return 0


def _task_start(ctx, rest):
    if not rest:
        ctx.err("task: topshiriq raqamini yozing: task start <id>", "USAGE")
        return 2
    task = _task_from_args(ctx, rest)
    if task is None:
        return 1
    if task.status == "completed":
        ctx.out("Bu topshiriqni allaqachon muvaffaqiyatli bajargansiz ✅\n")
        return 0
    path = task_dir(ctx.vfs, task.id)
    try:
        ctx.vfs.mkdir(path, parents=True)
        old = ctx.vfs.cwd
        ctx.vfs.chdir(path)
        ctx.env["OLDPWD"] = old
    except FSError as exc:
        ctx.fs_err(f"task: {ctx.vfs.display(path)} papkasini yaratib bo'lmadi", exc)
        return 1
    ctx.platform.start_task(task.id)
    _describe(ctx, task)
    ctx.out(f"Siz {ctx.vfs.display(path)} papkasidasiz. Vazifani bajaring va tugatgach yozing: task check\n")
    ctx.emit({"type": "task_started", "task_id": task.id})
    return 0


def _task_check(ctx, rest):
    task = _task_from_args(ctx, rest)
    if task is None:
        return 1
    if task.status == "completed":
        ctx.out("Bu topshiriq allaqachon bajarilgan ✅ Yangisi: task new\n")
        return 0
    if task.status == "pending":
        ctx.err(f"task: avval topshiriqni boshlang: task start {task.id}")
        return 1
    result = evaluate_task(ctx, task)
    reward = ctx.platform.finish_check(task.id, result["ok"])
    ctx.emit({"type": "task_result", "task_id": task.id, **result, **reward})
    if result["ok"]:
        ctx.out(f"✅ To'g'ri! +{reward['xp_gained']} XP. Jami: {reward['xp']} XP, daraja {reward['level']}\n")
        if reward.get("level_up"):
            ctx.out(f"🎉 Tabriklaymiz! Siz {reward['level']}-darajaga ko'tarildingiz!\n")
        ctx.out("Keyingi topshiriq: task new\n")
        return 0
    ctx.out(f"❌ Hali to'liq emas: {result['done']}/{result['total']} bajarildi.\n")
    ctx.out("Maslahat olish: task hint\n")
    return 1


def _task_hint(ctx, rest):
    task = _task_from_args(ctx, rest)
    if task is None:
        return 1
    result = evaluate_task(ctx, task)
    if result["ok"]:
        ctx.out("Hammasi joyida ko'rinadi! Endi yozing: task check\n")
    else:
        ctx.out(f"💡 {result['missing'][0]}\n")
    return 0


def _task_info(ctx, rest):
    task = _task_from_args(ctx, rest)
    if task is None:
        return 1
    _describe(ctx, task)
    if task.status in ("in_progress", "failed"):
        result = evaluate_task(ctx, task)
        ctx.out(f"Holati: {result['done']}/{result['total']} bajarildi\n")
    else:
        ctx.out(f"Holati: {STATUS_UZ.get(task.status, task.status)}\n")
    return 0


TASK_SUBCOMMANDS = {
    "list": _task_list,
    "new": _task_new,
    "start": _task_start,
    "check": _task_check,
    "hint": _task_hint,
    "info": _task_info,
}


@command(
    "task", "Topshiriqlar bilan ishlash", "task list | new | start <id> | check | hint | info", "task",
    description=(
        "  task list         topshiriqlaringiz ro'yxati\n"
        "  task new          yangi topshiriq olish\n"
        "  task start <id>   topshiriqni boshlash (~/tasks/<id> papkasi yaratiladi)\n"
        "  task check        joriy topshiriqni tekshirish\n"
        "  task hint         nima yetishmayotgani haqida maslahat\n"
        "  task info         joriy topshiriq sharti va holati"
    ),
    examples=("task new", "task start 5", "task check", "task hint"),
)
def task(ctx, args, stdin):
    if not require_platform(ctx):
        return 1
    sub = args[0] if args else "list"
    handler = TASK_SUBCOMMANDS.get(sub)
    if handler is None:
        ctx.err(f"task: noma'lum buyruq '{sub}'. Mavjud: {', '.join(TASK_SUBCOMMANDS)}", "USAGE")
        return 2
    return handler(ctx, args[1:])


@command(
    "start", "Topshiriqni boshlash (eski nom, yangisi: task start)", "start <id>", "task",
    hidden=True, examples=("start 5",),
)
def start(ctx, args, stdin):
    return task(ctx, ["start", *args], stdin)


@command(
    "check", "Topshiriqni tekshirish (eski nom, yangisi: task check)", "check", "task",
    hidden=True, examples=("check",),
)
def check(ctx, args, stdin):
    return task(ctx, ["check", *args], stdin)


# ----------------------------------------------------------------------
# Profil va sozlamalar
# ----------------------------------------------------------------------


def _termina_profile(ctx, rest):
    p = ctx.platform.profile()
    rows = [
        ("Foydalanuvchi", p["username"]),
        ("Ism", p.get("full_name") or "—"),
        ("Email", p.get("email") or "—"),
        ("Daraja", f"{p['level']}/{p['max_level']}"),
        ("XP", p["xp"]),
        ("Streak", f"{p['streak']}/{p['streak_goal']} (keyingi darajagacha)"),
        ("Bajarilgan topshiriqlar", p["completed"]),
        ("Xato urinishlar", p["failed"]),
    ]
    width = max(len(k) for k, _ in rows) + 2
    for key, value in rows:
        ctx.out(f"{(key + ':').ljust(width)}{value}\n")
    return 0


def _termina_config(ctx, rest):
    action = rest[0] if rest else "list"
    settings = terminarc.merged(ctx.platform.get_settings())
    if action == "list":
        for key in terminarc.DEFAULTS:
            ctx.out(f"{key}={settings[key]}\n")
        return 0
    if action == "get":
        if len(rest) < 2 or rest[1] not in settings:
            ctx.err(f"termina: config get <kalit> (mumkin: {', '.join(terminarc.DEFAULTS)})", "USAGE")
            return 2
        ctx.out(f"{settings[rest[1]]}\n")
        return 0
    if action == "set":
        if len(rest) != 3:
            ctx.err("termina: config set <kalit> <qiymat>", "USAGE")
            return 2
        try:
            value = terminarc.validate(rest[1], rest[2])
        except ValueError as exc:
            ctx.err(f"termina: {exc}")
            return 1
        settings[rest[1]] = value
        ctx.platform.update_settings(settings)
        ctx.out(f"{rest[1]}={value}\n")
        return 0
    if action == "reset":
        ctx.platform.reset_settings()
        ctx.out("Sozlamalar standart holatga qaytarildi.\n")
        return 0
    ctx.err("termina: config list | get <kalit> | set <kalit> <qiymat> | reset", "USAGE")
    return 2


def _termina_email(ctx, rest):
    if len(rest) != 1:
        ctx.err("termina: email <yangi@manzil>", "USAGE")
        return 2
    if not EMAIL_RE.match(rest[0]):
        ctx.err(f"termina: noto'g'ri email manzil: '{rest[0]}'")
        return 1
    ctx.out(ctx.platform.request_email_change(rest[0]) + "\n")
    return 0


def _termina_account(ctx, rest):
    if rest != ["delete"]:
        ctx.err("termina: account delete", "USAGE")
        return 2
    ctx.emit({"type": "confirm_delete_account"})
    ctx.out("Hisobni o'chirish uchun ochilgan oynada username va parolingizni kiriting.\n"
            "Diqqat: barcha fayllaringiz, topshiriqlaringiz va XP butunlay o'chadi.\n")
    return 0


TERMINA_SUBCOMMANDS = {
    "profile": _termina_profile,
    "config": _termina_config,
    "email": _termina_email,
    "account": _termina_account,
}


@command(
    "termina", "Profil, sozlamalar va hisob", "termina profile | config ... | email <manzil> | account delete", "account",
    description=(
        "  termina profile                    daraja, XP va statistika\n"
        "  termina config list                sozlamalar ro'yxati\n"
        "  termina config set <kalit> <qiymat>  sozlamani o'zgartirish\n"
        "  termina config reset               standart sozlamalar\n"
        "  termina email <yangi@manzil>       emailni o'zgartirish (tasdiqlash xati yuboriladi)\n"
        "  termina account delete             hisobni o'chirish\n"
        "Sozlamalar ~/.terminarc faylida ham turadi: nano ~/.terminarc"
    ),
    examples=("termina profile", "termina config set theme light", "termina email ali@mail.uz"),
)
def termina(ctx, args, stdin):
    if not require_platform(ctx):
        return 1
    sub = args[0] if args else "profile"
    handler = TERMINA_SUBCOMMANDS.get(sub)
    if handler is None:
        ctx.err(f"termina: noma'lum buyruq '{sub}'. Mavjud: {', '.join(TERMINA_SUBCOMMANDS)}", "USAGE")
        return 2
    try:
        return handler(ctx, args[1:])
    except PlatformError as exc:
        ctx.err(f"termina: {exc}")
        return 1


@command(
    "passwd", "Parolni o'zgartirish", "passwd", "account",
    description=(
        "Parolni o'zgartiradi: joriy parol, yangi parol va uning takrori so'raladi.\n"
        "Parol buyruq qatoriga yozilmaydi va tarixga tushmaydi.\n"
        "O'zgartirilgandan keyin boshqa qurilmalardagi seanslar yopiladi."
    ),
    examples=("passwd",),
    interactive=True,
)
def passwd(ctx, args, stdin):
    if not require_platform(ctx):
        return 1
    if args:
        ctx.err("passwd: boshqa foydalanuvchi parolini o'zgartirib bo'lmaydi")
        return 1
    ctx.out(f"Changing password for {ctx.vfs.user}.\n")
    ctx.emit({"type": "password_prompt", "purpose": "passwd",
              "fields": ["current_password", "new_password", "new_password_confirm"]})
    return 0


@command(
    "chfn", "To'liq ismni o'zgartirish", "chfn [-f \"Ism Familiya\"]", "account",
    description="To'liq ismingizni o'zgartiradi. Argumentsiz joriy ismni ko'rsatadi.",
    examples=('chfn -f "Ali Valiyev"', "chfn"),
)
def chfn(ctx, args, stdin):
    if not require_platform(ctx):
        return 1
    if not args:
        name = ctx.platform.profile().get("full_name") or "—"
        ctx.out(f"Full Name: {name}\nO'zgartirish: chfn -f \"Ism Familiya\"\n")
        return 0
    if len(args) != 2 or args[0] not in ("-f", "--full-name"):
        ctx.err('chfn: chfn -f "Ism Familiya"', "USAGE")
        return 2
    first, _, last = args[1].strip().partition(" ")
    if len(args[1]) > 150:
        ctx.err("chfn: ism juda uzun")
        return 1
    ctx.platform.set_full_name(first, last.strip())
    ctx.out("chfn: ma'lumot yangilandi.\n")
    return 0
