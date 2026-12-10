"""Tizim va yordam: whoami, id, hostname, uname, date, clear, history, help, man, sudo."""

from datetime import datetime

from .. import registry
from ..registry import GROUPS, command
from ..system_fs import HOSTNAME
from .util import TZ


def require_platform(ctx):
    if ctx.platform is None:
        ctx.err(f"{ctx.name}: bu buyruq hozir mavjud emas")
        return False
    return True


@command("whoami", "Joriy foydalanuvchi nomini ko'rsatadi", "whoami", "system", examples=("whoami",))
def whoami(ctx, args, stdin):
    ctx.out(ctx.vfs.user + "\n")
    return 0


@command(
    "id", "Foydalanuvchi va guruh identifikatorlarini ko'rsatadi", "id", "system",
    description="Linux'da har bir foydalanuvchining raqamli identifikatori (uid) va guruhlari (gid) bor.",
    examples=("id",),
)
def id_(ctx, args, stdin):
    user = ctx.vfs.user
    ctx.out(f"uid=1000({user}) gid=1000({user}) groups=1000({user})\n")
    return 0


@command("hostname", "Kompyuter (server) nomini ko'rsatadi", "hostname", "system", examples=("hostname",))
def hostname(ctx, args, stdin):
    ctx.out(HOSTNAME + "\n")
    return 0


@command(
    "uname", "Tizim haqida ma'lumot", "uname [-a]", "system",
    description="  -a   barcha ma'lumotlar: yadro nomi, kompyuter nomi, versiya, arxitektura",
    examples=("uname", "uname -a"),
)
def uname(ctx, args, stdin):
    if "-a" in args:
        ctx.out(f"Linux {HOSTNAME} 6.8.0-termina #1 SMP x86_64 GNU/Linux\n")
    else:
        ctx.out("Linux\n")
    return 0


@command("date", "Joriy sana va vaqtni ko'rsatadi", "date", "system", examples=("date",))
def date(ctx, args, stdin):
    now = datetime.fromtimestamp(ctx.vfs.now(), TZ)
    ctx.out(now.strftime("%a %b %e %H:%M:%S +05 %Y") + "\n")
    return 0


@command("clear", "Terminal ekranini tozalaydi", "clear", "system", examples=("clear",))
def clear(ctx, args, stdin):
    ctx.emit({"type": "clear"})
    return 0


@command(
    "history", "Avval yozilgan buyruqlar ro'yxati", "history [son] | history -c", "system",
    description=(
        "Oxirgi buyruqlaringizni raqamlari bilan ko'rsatadi.\n"
        "  history 5   oxirgi 5 ta\n"
        "  history -c  tarixni tozalash\n"
        "Bo'shliq bilan boshlangan buyruq tarixga yozilmaydi."
    ),
    examples=("history", "history 10", "history | grep mkdir"),
)
def history(ctx, args, stdin):
    if not require_platform(ctx):
        return 1
    if args and args[0] == "-c":
        ctx.platform.clear_history()
        ctx.emit({"type": "history_cleared"})
        return 0
    limit = 1000
    if args:
        if not args[0].isdigit():
            ctx.err(f"bash: history: {args[0]}: numeric argument required")
            return 1
        limit = int(args[0])
    for number, line in ctx.platform.history(limit):
        ctx.out(f"{number:>5}  {line}\n")
    return 0


@command(
    "help", "Barcha buyruqlar ro'yxati", "help", "help",
    examples=("help",),
)
def help_(ctx, args, stdin):
    specs = registry.all_commands()
    width = max(len(s.name) for s in specs) + 2
    ctx.out("Termina — mavjud buyruqlar. Batafsil: man <buyruq>\n")
    for key, title in GROUPS:
        group = [s for s in specs if s.group == key]
        if not group:
            continue
        ctx.out(f"\n{title}\n")
        for spec in group:
            ctx.out(f"  {spec.name.ljust(width)}{spec.summary}\n")
    ctx.out(
        "\nOperatorlar:  |  pipe     >  faylga yozish     >>  faylga qo'shish     <  fayldan o'qish\n"
        "              &&  oldingisi muvaffaqiyatli bo'lsa     ||  xato bo'lsa     ;  ketma-ket\n"
        "Maxsus belgilar:  ~  uy papkasi    *  ixtiyoriy nom    \"...\"  bo'shliqli matn\n"
    )
    return 0


@command(
    "man", "Buyruq haqida batafsil qo'llanma", "man buyruq", "help",
    examples=("man ls", "man grep"),
)
def man(ctx, args, stdin):
    if not args:
        ctx.err("What manual page do you want?\nFor example, try 'man man'.")
        return 1
    spec = registry.get(args[0])
    if spec is None:
        ctx.err(f"No manual entry for {args[0]}")
        return 16
    parts = [f"NOMI\n    {spec.name} — {spec.summary}\n", f"FOYDALANISH\n    {spec.usage}\n"]
    if spec.description:
        body = "\n".join("    " + line for line in spec.description.splitlines())
        parts.append(f"TAVSIF\n{body}\n")
    if spec.examples:
        body = "\n".join(f"    $ {example}" for example in spec.examples)
        parts.append(f"MISOLLAR\n{body}\n")
    ctx.out("\n".join(parts))
    return 0


@command(
    "sudo", "Administrator huquqi bilan bajarish (bu muhitda yo'q)", "sudo buyruq", "system",
    description="Haqiqiy serverda `sudo` buyruqni administrator (root) huquqi bilan bajaradi. Bu o'quv muhitida u o'chirilgan.",
    hidden=True,
)
def sudo(ctx, args, stdin):
    ctx.err(
        "sudo: bu o'quv muhitida sudo yo'q.\n"
        "Haqiqiy serverda u buyruqni administrator (root) huquqi bilan bajaradi.\n"
        "Bu yerda o'z fayllaringiz bilan ishlash uchun sudo kerak emas."
    )
    return 1
