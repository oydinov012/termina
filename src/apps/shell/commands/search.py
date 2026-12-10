"""Qidiruv: find."""

from fnmatch import fnmatchcase

from ..errors import FSError
from ..registry import command
from ..vfs import DIR
from .util import child_path

PREDICATES = ("-name", "-iname", "-type", "-maxdepth")


@command(
    "find", "Fayl va papkalarni nomi yoki turi bo'yicha qidiradi", "find [yo'l...] [-name naqsh] [-type f|d] [-maxdepth son]", "search",
    description=(
        "Papkani ichma-ich aylanib, shartlarga mos fayllarni topadi.\n"
        "  -name <naqsh>    nom bo'yicha (* va ? ishlatish mumkin, qo'shtirnoqqa oling)\n"
        "  -iname <naqsh>   katta-kichik harfni farqlamasdan\n"
        "  -type f          faqat fayllar\n"
        "  -type d          faqat papkalar\n"
        "  -maxdepth <son>  qancha chuqurlikkacha"
    ),
    examples=('find . -name "*.txt"', "find /var/log -type f", "find ~ -type d -maxdepth 1"),
)
def find(ctx, args, stdin):
    paths, i = [], 0
    while i < len(args) and not args[i].startswith("-"):
        paths.append(args[i])
        i += 1
    preds = []
    maxdepth = None
    while i < len(args):
        pred = args[i]
        if pred not in PREDICATES:
            ctx.err(f"find: unknown predicate `{pred}'", "USAGE")
            return 1
        if i + 1 >= len(args):
            ctx.err(f"find: missing argument to `{pred}'", "USAGE")
            return 1
        value = args[i + 1]
        if pred == "-type" and value not in ("f", "d"):
            ctx.err(f"find: Unknown argument to -type: {value}")
            return 1
        if pred == "-maxdepth":
            if not value.isdigit():
                ctx.err(f"find: Expected a positive decimal integer argument to -maxdepth, but got `{value}'")
                return 1
            maxdepth = int(value)
        else:
            preds.append((pred, value))
        i += 2

    def matches(name, node):
        for pred, value in preds:
            if pred == "-name" and not fnmatchcase(name, value):
                return False
            if pred == "-iname" and not fnmatchcase(name.lower(), value.lower()):
                return False
            if pred == "-type" and (node["type"] == DIR) != (value == "d"):
                return False
        return True

    status = 0

    def visit(path, name, node, depth):
        nonlocal status
        if matches(name, node):
            ctx.out(path + "\n")
        if node["type"] != DIR or (maxdepth is not None and depth >= maxdepth):
            return
        try:
            entries = ctx.vfs.listdir(path)
        except FSError as exc:
            ctx.err(f"find: '{path}': {exc.message}")
            status = 1
            return
        for child_name, child in entries:
            visit(child_path(path, child_name), child_name, child, depth + 1)

    for path in paths or ["."]:
        try:
            node = ctx.vfs.stat(path)
        except FSError as exc:
            ctx.err(f"find: '{path}': {exc.message}", exc.code)
            status = 1
            continue
        name = path.rstrip("/").split("/")[-1] or "/"
        visit(path, name, node, 0)
    return status
