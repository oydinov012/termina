"""Fayl va papkalar: mkdir, rmdir, touch, rm, cp, mv, cat, nano."""

import posixpath

from .. import flags
from ..errors import FSError
from ..registry import command
from ..vfs import DIR


@command(
    "mkdir", "Yangi papka yaratadi", "mkdir [-p] [-v] papka...", "files",
    description=(
        "Bir yoki bir nechta papka yaratadi.\n"
        "  -p   kerakli ota papkalarni ham yaratadi, papka bor bo'lsa xato bermaydi\n"
        "  -v   har bir yaratilgan papka haqida xabar beradi"
    ),
    examples=("mkdir loyiha", "mkdir -p loyiha/src/utils", "mkdir a b c"),
)
def mkdir(ctx, args, stdin):
    opts, paths = flags.parse(args, "pv", long={"parents": "p", "verbose": "v"})
    if not paths:
        ctx.err("mkdir: missing operand", "USAGE")
        return 1
    status = 0
    for path in paths:
        try:
            ctx.vfs.mkdir(path, parents=bool(opts.get("p")))
        except FSError as exc:
            ctx.fs_err(f"mkdir: cannot create directory '{path}'", exc)
            status = 1
            continue
        if opts.get("v"):
            ctx.out(f"mkdir: created directory '{path}'\n")
    return status


@command(
    "rmdir", "Bo'sh papkani o'chiradi", "rmdir papka...", "files",
    description="Faqat bo'sh papkani o'chiradi. Ichida narsa bo'lsa, `rm -r` ishlatiladi.",
    examples=("rmdir eski",),
)
def rmdir(ctx, args, stdin):
    _, paths = flags.parse(args)
    if not paths:
        ctx.err("rmdir: missing operand", "USAGE")
        return 1
    status = 0
    for path in paths:
        try:
            ctx.vfs.rmdir(path)
        except FSError as exc:
            ctx.fs_err(f"rmdir: failed to remove '{path}'", exc)
            status = 1
    return status


@command(
    "touch", "Bo'sh fayl yaratadi yoki fayl vaqtini yangilaydi", "touch fayl...", "files",
    description="Fayl yo'q bo'lsa, bo'sh fayl yaratadi. Bor bo'lsa, mazmuniga tegmaydi, faqat o'zgartirilgan vaqtini yangilaydi.",
    examples=("touch main.py", "touch a.txt b.txt"),
)
def touch(ctx, args, stdin):
    _, paths = flags.parse(args)
    if not paths:
        ctx.err("touch: missing file operand", "USAGE")
        return 1
    status = 0
    for path in paths:
        try:
            ctx.vfs.touch(path)
        except FSError as exc:
            ctx.fs_err(f"touch: cannot touch '{path}'", exc)
            status = 1
    return status


@command(
    "rm", "Fayl yoki papkani o'chiradi", "rm [-r] [-f] [-v] yo'l...", "files",
    description=(
        "Fayllarni o'chiradi. Papkani o'chirish uchun -r kerak.\n"
        "  -r   papkani ichidagilari bilan birga o'chiradi\n"
        "  -f   yo'q fayllar uchun xato bermaydi\n"
        "  -d   bo'sh papkani o'chiradi\n"
        "  -v   har bir o'chirilgan narsa haqida xabar beradi\n"
        "Diqqat: Linux'da savat yo'q, o'chirilgan fayl qaytmaydi."
    ),
    examples=("rm eski.txt", "rm -r build", "rm -rf tmp", "rm *.log"),
)
def rm(ctx, args, stdin):
    opts, paths = flags.parse(args, "rRfvd", long={"recursive": "r", "force": "f", "verbose": "v", "dir": "d"})
    recursive = bool(opts.get("r") or opts.get("R"))
    force = bool(opts.get("f"))
    if not paths:
        if force:
            return 0
        ctx.err("rm: missing operand", "USAGE")
        return 1
    status = 0
    for path in paths:
        if posixpath.basename(path.rstrip("/")) in (".", ".."):
            ctx.err(f"rm: refusing to remove '.' or '..' directory: skipping '{path}'")
            status = 1
            continue
        try:
            if ctx.vfs.resolve(path) == "/":
                if recursive:
                    ctx.err("rm: it is dangerous to operate recursively on '/'")
                    ctx.err("rm: use --no-preserve-root to override this failsafe")
                else:
                    ctx.err("rm: cannot remove '/': Is a directory")
                status = 1
                continue
            node = ctx.vfs.stat(path)
            is_dir = node["type"] == DIR and not node.get("virtual")
            if is_dir and opts.get("d") and not recursive:
                ctx.vfs.rmdir(path)
            else:
                ctx.vfs.remove(path, recursive=recursive)
        except FSError as exc:
            if exc.code == "ENOENT" and force:
                continue
            ctx.fs_err(f"rm: cannot remove '{path}'", exc)
            status = 1
            continue
        if opts.get("v"):
            ctx.out(f"removed directory '{path}'\n" if is_dir else f"removed '{path}'\n")
    return status


def _targets(ctx, name, paths):
    """cp/mv uchun manbalar va manzilni ajratadi. Xato bo'lsa None."""
    if not paths:
        ctx.err(f"{name}: missing file operand", "USAGE")
        return None
    if len(paths) == 1:
        ctx.err(f"{name}: missing destination file operand after '{paths[0]}'", "USAGE")
        return None
    *sources, dest = paths
    if len(sources) > 1:
        try:
            if ctx.vfs.stat(dest)["type"] != DIR:
                raise FSError("ENOTDIR")
        except FSError:
            ctx.err(f"{name}: target '{dest}' is not a directory")
            return None
    return sources, dest


@command(
    "cp", "Fayl yoki papkadan nusxa oladi", "cp [-r] [-v] manba... manzil", "files",
    description=(
        "Fayldan nusxa oladi. Manzil papka bo'lsa, nusxa uning ichiga tushadi.\n"
        "  -r   papkani ichidagilari bilan nusxalaydi\n"
        "  -v   nima nusxalanganini ko'rsatadi"
    ),
    examples=("cp a.txt b.txt", "cp a.txt b.txt backup/", "cp -r src src_eski"),
)
def cp(ctx, args, stdin):
    opts, paths = flags.parse(args, "rRvaf", long={"recursive": "r", "verbose": "v"})
    recursive = bool(opts.get("r") or opts.get("R") or opts.get("a"))
    parsed = _targets(ctx, "cp", paths)
    if parsed is None:
        return 1
    sources, dest = parsed
    status = 0
    for src in sources:
        try:
            node = ctx.vfs.stat(src)
        except FSError as exc:
            ctx.fs_err(f"cp: cannot stat '{src}'", exc)
            status = 1
            continue
        if node["type"] == DIR and not recursive:
            ctx.err(f"cp: -r not specified; omitting directory '{src}'", "EISDIR")
            status = 1
            continue
        try:
            ctx.vfs.copy(src, dest, recursive=recursive)
        except FSError as exc:
            if exc.code == "EINVAL":
                ctx.err(f"cp: '{src}' -> '{dest}': {exc.message}")
            else:
                ctx.fs_err(f"cp: cannot copy '{src}' to '{dest}'", exc)
            status = 1
            continue
        if opts.get("v"):
            ctx.out(f"'{src}' -> '{dest}'\n")
    return status


@command(
    "mv", "Fayl yoki papkani ko'chiradi yoki nomini o'zgartiradi", "mv [-v] manba... manzil", "files",
    description=(
        "Faylni boshqa joyga ko'chiradi yoki nomini o'zgartiradi.\n"
        "Manzil papka bo'lsa, fayl uning ichiga ko'chadi.\n"
        "  -v   nima ko'chirilganini ko'rsatadi"
    ),
    examples=("mv eski.txt yangi.txt", "mv a.txt docs/", "mv *.py src/"),
)
def mv(ctx, args, stdin):
    opts, paths = flags.parse(args, "vf", long={"verbose": "v", "force": "f"})
    parsed = _targets(ctx, "mv", paths)
    if parsed is None:
        return 1
    sources, dest = parsed
    status = 0
    for src in sources:
        if not ctx.vfs.exists(src):
            try:
                ctx.vfs.stat(src)
            except FSError as exc:
                ctx.fs_err(f"mv: cannot stat '{src}'", exc)
            status = 1
            continue
        try:
            ctx.vfs.move(src, dest)
        except FSError as exc:
            if exc.code == "EINVAL":
                ctx.err(f"mv: '{src}' -> '{dest}': {exc.message}")
            else:
                ctx.fs_err(f"mv: cannot move '{src}' to '{dest}'", exc)
            status = 1
            continue
        if opts.get("v"):
            ctx.out(f"renamed '{src}' -> '{dest}'\n")
    return status


@command(
    "cat", "Fayl mazmunini chiqaradi", "cat [-n] [fayl...]", "files",
    description=(
        "Fayllar mazmunini ketma-ket chiqaradi. Fayl berilmasa, stdin'ni o'qiydi.\n"
        "  -n   qatorlarni raqamlaydi"
    ),
    examples=("cat readme.txt", "cat -n main.py", "cat a.txt b.txt > ikkalasi.txt"),
)
def cat(ctx, args, stdin):
    opts, paths = flags.parse(args, "n", long={"number": "n"})
    status = 0
    chunks = []
    for path in paths or ["-"]:
        if path == "-":
            chunks.append(stdin)
            continue
        try:
            chunks.append(ctx.vfs.read_file(path))
        except FSError as exc:
            ctx.fs_err(f"cat: {path}", exc)
            status = 1
    text = "".join(chunks)
    if opts.get("n") and text:
        lines = text.splitlines(keepends=True)
        text = "".join(f"{i:>6}\t{line}" for i, line in enumerate(lines, 1))
    ctx.out(text)
    return status


@command(
    "nano", "Faylni matn muharririda ochadi", "nano fayl", "files",
    description=(
        "Faylni tahrirlash uchun ochadi. Fayl yo'q bo'lsa, saqlaganda yaratiladi.\n"
        "Saqlash: Ctrl+O, chiqish: Ctrl+X."
    ),
    examples=("nano readme.txt", "nano ~/.terminarc"),
    interactive=True,
)
def nano(ctx, args, stdin):
    if not args:
        ctx.err("nano: fayl nomini kiriting: nano <fayl>", "USAGE")
        return 1
    path = args[0]
    try:
        abs_path = ctx.vfs.resolve(path)
        exists = True
        try:
            node = ctx.vfs.stat(path)
        except FSError as exc:
            if exc.code != "ENOENT":
                raise
            exists = False
            node = None
        if node is not None:
            if node["type"] == DIR:
                ctx.err(f'nano: "{path}" is a directory', "EISDIR")
                return 1
            if not ctx.vfs.can(node, "r"):
                raise FSError("EACCES")
    except FSError as exc:
        ctx.fs_err(f"nano: {path}", exc)
        return 1
    ctx.emit({
        "type": "nano",
        "path": abs_path,
        "display": ctx.vfs.display(abs_path),
        "content": node["content"] if node else "",
        "exists": exists,
        "writable": ctx.vfs.writable(abs_path),
    })
    return 0
