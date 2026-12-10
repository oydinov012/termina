"""Ruxsatlar: chmod."""

import re

from ..errors import FSError
from ..registry import command

OCTAL_RE = re.compile(r"^[0-7]{1,4}$")
SYMBOLIC_RE = re.compile(r"^[ugoa]*(?:[-+=][rwxX]*)+$")
SHIFTS = {"u": 6, "g": 3, "o": 0}
BITS = {"r": 4, "w": 2, "x": 1}


def parse_mode(text):
    """chmod rejimini funksiyaga aylantiradi: fn(eski_rejim, papkami) -> yangi rejim. Xato bo'lsa None."""
    if OCTAL_RE.match(text):
        value = int(text, 8) & 0o777
        return lambda old, is_dir: value
    clauses = text.split(",")
    if not all(SYMBOLIC_RE.match(c) for c in clauses):
        return None

    def apply(old, is_dir):
        mode = old
        for clause in clauses:
            who = re.match(r"^[ugoa]*", clause).group(0) or "a"
            shifts = {6, 3, 0} if "a" in who else {SHIFTS[w] for w in who}
            for op, perms in re.findall(r"([-+=])([rwxX]*)", clause):
                bits = 0
                for p in perms:
                    if p == "X":
                        if is_dir or mode & 0o111:
                            bits |= 1
                    else:
                        bits |= BITS[p]
                mask = sum(bits << s for s in shifts)
                whole = sum(7 << s for s in shifts)
                if op == "+":
                    mode |= mask
                elif op == "-":
                    mode &= ~mask
                else:
                    mode = (mode & ~whole) | mask
        return mode & 0o777

    return apply


@command(
    "chmod", "Fayl ruxsatlarini o'zgartiradi", "chmod [-R] rejim fayl...", "perms",
    description=(
        "Fayl yoki papka ruxsatlarini o'zgartiradi. Faqat egasi o'zgartira oladi.\n"
        "Raqamli shakl: har bir raqam r=4, w=2, x=1 yig'indisi (egasi, guruh, boshqalar).\n"
        "  chmod 644 a.txt     -rw-r--r--\n"
        "  chmod 755 run.sh    -rwxr-xr-x\n"
        "Belgili shakl: u (egasi), g (guruh), o (boshqalar), a (hamma) va + - =\n"
        "  chmod +x run.sh     hammaga bajarish ruxsati\n"
        "  chmod u-w a.txt     egasidan yozish ruxsatini olish\n"
        "  -R   papka ichidagilarga ham"
    ),
    examples=("chmod 600 maxfiy.txt", "chmod +x skript.sh", "chmod -R 755 bin"),
)
def chmod(ctx, args, stdin):
    recursive = False
    rest = []
    for arg in args:
        if arg in ("-R", "--recursive"):
            recursive = True
        else:
            rest.append(arg)
    if not rest:
        ctx.err("chmod: missing operand", "USAGE")
        return 1
    mode_text, *paths = rest
    if not paths:
        ctx.err(f"chmod: missing operand after '{mode_text}'", "USAGE")
        return 1
    mode_fn = parse_mode(mode_text)
    if mode_fn is None:
        ctx.err(f"chmod: invalid mode: '{mode_text}'", "USAGE")
        return 1
    status = 0
    for path in paths:
        try:
            ctx.vfs.chmod(path, mode_fn, recursive=recursive)
        except FSError as exc:
            if exc.code in ("ENOENT", "ENOTDIR"):
                ctx.fs_err(f"chmod: cannot access '{path}'", exc)
            else:
                ctx.fs_err(f"chmod: changing permissions of '{path}'", exc)
            status = 1
    return status
