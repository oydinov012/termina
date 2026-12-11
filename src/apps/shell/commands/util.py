"""Buyruqlar uchun umumiy yordamchilar: ranglar, ruxsat satri, sana, o'qish."""

from datetime import datetime, timedelta, timezone

from ..errors import FSError
from ..vfs import DIR

TZ = timezone(timedelta(hours=5), "+05")
BLUE = "\x1b[1;34m"
GREEN = "\x1b[1;32m"
RED = "\x1b[01;31m"
MAGENTA = "\x1b[35m"
CYAN = "\x1b[36m"
RESET = "\x1b[0m"


def paint(ctx, text, color):
    return f"{color}{text}{RESET}" if ctx.color else text


def colorize(ctx, name, node):
    if node["type"] == DIR:
        return paint(ctx, name, BLUE)
    if node["mode"] & 0o111:
        return paint(ctx, name, GREEN)
    return name


def mode_string(node):
    mode = node["mode"]
    chars = "d" if node["type"] == DIR else "-"
    for shift in (6, 3, 0):
        bits = (mode >> shift) & 7
        chars += ("r" if bits & 4 else "-") + ("w" if bits & 2 else "-") + ("x" if bits & 1 else "-")
    return chars


def node_bytes(node):
    if node["type"] == DIR:
        return 4096
    return len(node["content"].encode("utf-8"))


def human(size):
    value = float(size)
    for unit in ("", "K", "M", "G"):
        if value < 1024 or unit == "G":
            if unit == "":
                return str(int(value))
            return f"{value:.1f}{unit}" if value < 10 else f"{int(round(value))}{unit}"
        value /= 1024
    return str(size)


def ls_time(mtime, now):
    moment = datetime.fromtimestamp(mtime, TZ)
    if abs(now - mtime) > 182 * 24 * 3600:
        return moment.strftime("%b %e  %Y")
    return moment.strftime("%b %e %H:%M")


def child_path(base, name):
    if base == "/":
        return "/" + name
    return base.rstrip("/") + "/" + name


def read_inputs(ctx, paths, error_format):
    """[(nom, matn), ...] — fayllar yoki stdin ('-'). Xatolarni o'zi chiqaradi.

    error_format masalan "head: cannot open '{path}' for reading: {msg}".
    (natijalar, status) qaytaradi.
    """
    results = []
    status = 0
    for path in paths or ["-"]:
        if path == "-":
            results.append(("(standard input)", ctx.stdin))
            continue
        try:
            results.append((path, ctx.vfs.read_file(path)))
        except FSError as exc:
            ctx.err(error_format.format(path=path, msg=exc.message), exc.code)
            status = 1
    return results, status
