"""Navigatsiya: pwd, cd, ls, tree."""

from .. import flags
from ..errors import FSError, UsageError
from ..registry import command
from ..vfs import DIR
from .util import child_path, colorize, human, ls_time, mode_string, node_bytes


@command(
    "pwd", "Joriy papkaning to'liq yo'lini ko'rsatadi", "pwd", "nav",
    description="Hozir qaysi papkada turganingizni absolyut yo'l bilan chiqaradi.",
    examples=("pwd",),
)
def pwd(ctx, args, stdin):
    ctx.out(ctx.vfs.cwd + "\n")
    return 0


@command(
    "cd", "Boshqa papkaga o'tish", "cd [papka]", "nav",
    description=(
        "Joriy papkani o'zgartiradi.\n"
        "  cd          uy papkasiga (~) qaytadi\n"
        "  cd ..       bir daraja yuqoriga\n"
        "  cd -        oldingi papkaga\n"
        "  cd /etc     absolyut yo'l bilan"
    ),
    examples=("cd loyiha", "cd ..", "cd ~/tasks", "cd -"),
)
def cd(ctx, args, stdin):
    if len(args) > 1:
        ctx.err("bash: cd: too many arguments")
        return 1
    target = args[0] if args else ctx.env["HOME"]
    if target == "-":
        target = ctx.env.get("OLDPWD")
        if not target:
            ctx.err("bash: cd: OLDPWD not set")
            return 1
    old = ctx.vfs.cwd
    try:
        ctx.vfs.chdir(target)
    except FSError as exc:
        ctx.fs_err(f"bash: cd: {target}", exc)
        return 1
    ctx.env["OLDPWD"] = old
    if args and args[0] == "-":
        ctx.out(ctx.vfs.cwd + "\n")
    return 0


def _ls_entries(ctx, entries, opts, show_total):
    if not entries:
        return "total 0" if opts.get("l") and show_total else ""
    if not opts.get("l"):
        names = [colorize(ctx, name, node) for name, node in entries]
        if opts.get("1") or not ctx.isatty:
            return "\n".join(names)
        return "  ".join(names)
    now = ctx.vfs.now()
    sizes = [human(node_bytes(n)) if opts.get("h") else str(node_bytes(n)) for _, n in entries]
    links = [
        str(2 + sum(1 for c in n["children"].values() if c["type"] == DIR)) if n["type"] == DIR else "1"
        for _, n in entries
    ]
    size_w = max(len(s) for s in sizes)
    link_w = max(len(s) for s in links)
    owner_w = max(len(n["owner"]) for _, n in entries)
    rows = []
    total_blocks = 0
    for (name, node), size, link in zip(entries, sizes, links):
        total_blocks += 4 if node["type"] == DIR or node_bytes(node) else 0
        owner = node["owner"].ljust(owner_w)
        rows.append(
            f"{mode_string(node)} {link.rjust(link_w)} {owner} {owner} {size.rjust(size_w)} "
            f"{ls_time(node['mtime'], now)} {colorize(ctx, name, node)}"
        )
    if show_total:
        rows.insert(0, f"total {total_blocks}")
    return "\n".join(rows)


def _ls_dir(ctx, path, opts, header, blocks):
    try:
        entries = ctx.vfs.listdir(path)
    except FSError as exc:
        ctx.fs_err(f"ls: cannot open directory '{path}'", exc)
        return 2
    if not opts.get("a") and not opts.get("A"):
        entries = [(n, x) for n, x in entries if not n.startswith(".")]
    shown = list(entries)
    if opts.get("a"):
        shown = [(".", ctx.vfs.stat(path)), ("..", ctx.vfs.stat(child_path(path, "..")))] + shown
    body = _ls_entries(ctx, shown, opts, show_total=True)
    blocks.append((f"{path}:\n" if header else "") + body)
    status = 0
    if opts.get("R"):
        for name, node in entries:
            if node["type"] == DIR:
                status = _ls_dir(ctx, child_path(path, name), opts, True, blocks) or status
    return status


@command(
    "ls", "Papka ichidagilarni ko'rsatadi", "ls [-l] [-a] [-h] [-R] [-1] [yo'l...]", "nav",
    description=(
        "Papkadagi fayl va papkalar ro'yxatini chiqaradi.\n"
        "  -l   batafsil: ruxsatlar, egasi, hajmi, sanasi\n"
        "  -a   yashirin fayllarni ham (nuqta bilan boshlanadigan)\n"
        "  -h   hajmni o'qishga qulay ko'rinishda (1.2K)\n"
        "  -R   ichki papkalarni ham\n"
        "  -1   har bir nom alohida qatorda"
    ),
    examples=("ls", "ls -la", "ls -lh /var/log", "ls -R"),
)
def ls(ctx, args, stdin):
    opts, paths = flags.parse(args, "lahRA1", long={"all": "a", "recursive": "R", "human-readable": "h"})
    paths = paths or ["."]
    status = 0
    files, dirs = [], []
    for path in paths:
        try:
            node = ctx.vfs.stat(path)
        except FSError as exc:
            ctx.fs_err(f"ls: cannot access '{path}'", exc)
            status = 2
            continue
        (dirs if node["type"] == DIR else files).append((path, node))
    blocks = []
    if files:
        blocks.append(_ls_entries(ctx, files, opts, show_total=False))
    header = len(paths) > 1 or bool(opts.get("R"))
    for path, _ in dirs:
        status = _ls_dir(ctx, path, opts, header, blocks) or status
    blocks = [b for b in blocks if b]
    if blocks:
        ctx.out("\n\n".join(blocks) + "\n")
    return status


@command(
    "tree", "Papka strukturasini daraxt ko'rinishida ko'rsatadi", "tree [-a] [-d] [-L daraja] [papka...]", "nav",
    description=(
        "Papka va uning ichidagilarini daraxt ko'rinishida chiqaradi.\n"
        "  -a          yashirin fayllarni ham\n"
        "  -d          faqat papkalarni\n"
        "  -L <son>    nechta daraja chuqurlikkacha"
    ),
    examples=("tree", "tree -L 2", "tree -d /var"),
)
def tree(ctx, args, stdin):
    opts, paths = flags.parse(args, "ad", value_opts="L")
    level = None
    if "L" in opts:
        if not str(opts["L"]).isdigit() or int(opts["L"]) < 1:
            raise UsageError("Invalid level, must be greater than 0.")
        level = int(opts["L"])
    counts = {"dirs": 0, "files": 0}

    def walk(path, prefix, depth):
        try:
            entries = ctx.vfs.listdir(path)
        except FSError:
            return False
        if not opts.get("a"):
            entries = [(n, x) for n, x in entries if not n.startswith(".")]
        if opts.get("d"):
            entries = [(n, x) for n, x in entries if x["type"] == DIR]
        for index, (name, node) in enumerate(entries):
            last = index == len(entries) - 1
            line = prefix + ("└── " if last else "├── ") + colorize(ctx, name, node)
            if node["type"] == DIR:
                counts["dirs"] += 1
                if level is None or depth < level:
                    sub = child_path(path, name)
                    if ctx.vfs.can(node, "r") and ctx.vfs.can(node, "x"):
                        ctx.out(line + "\n")
                        walk(sub, prefix + ("    " if last else "│   "), depth + 1)
                        continue
                    line += "  [error opening dir]"
            else:
                counts["files"] += 1
            ctx.out(line + "\n")
        return True

    status = 0
    for path in paths or ["."]:
        try:
            node = ctx.vfs.stat(path)
        except FSError:
            ctx.out(f"{path}  [error opening dir]\n")
            status = 2
            continue
        ctx.out(colorize(ctx, path, node) + "\n")
        if node["type"] == DIR:
            walk(path, "", 1)
    d, f = counts["dirs"], counts["files"]
    summary = f"{d} director{'y' if d == 1 else 'ies'}"
    if not opts.get("d"):
        summary += f", {f} file{'' if f == 1 else 's'}"
    ctx.out("\n" + summary + "\n")
    return status
