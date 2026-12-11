"""Matn bilan ishlash: echo, head, tail, wc, grep, sort, uniq."""

import re

from .. import flags
from ..errors import FSError, UsageError
from ..registry import command
from ..vfs import DIR
from .util import GREEN, MAGENTA, RED, CYAN, child_path, paint, read_inputs

ECHO_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "a": "\a", "r": "\r", "0": "\0"}


@command(
    "echo", "Matnni chiqaradi", "echo [-n] [-e] [matn...]", "text",
    description=(
        "Argumentlarni bo'shliq bilan qo'shib chiqaradi.\n"
        "  -n   oxiriga yangi qator qo'shmaydi\n"
        "  -e   \\n va \\t kabi belgilarni ochadi\n"
        "`>` bilan birga fayl yaratish yoki to'ldirish uchun ishlatiladi."
    ),
    examples=('echo "Salom dunyo"', 'echo "birinchi qator" > a.txt', 'echo "yana" >> a.txt', 'echo $HOME'),
)
def echo(ctx, args, stdin):
    newline, interpret = True, False
    i = 0
    while i < len(args) and re.fullmatch(r"-[neE]+", args[i]):
        for ch in args[i][1:]:
            if ch == "n":
                newline = False
            elif ch == "e":
                interpret = True
            else:
                interpret = False
        i += 1
    text = " ".join(args[i:])
    if interpret:
        text = re.sub(r"\\(.)", lambda m: ECHO_ESCAPES.get(m.group(1), "\\" + m.group(1)), text)
    ctx.out(text + ("\n" if newline else ""))
    return 0


def _line_count(args):
    """`head -5` ko'rinishini `head -n 5` ga aylantiradi."""
    return [f"-n{a[1:]}" if re.fullmatch(r"-\d+", a) else a for a in args]


def _head_tail(ctx, args, name, take):
    opts, paths = flags.parse(_line_count(args), "qv", value_opts="n", long={"lines": "n"})
    count = opts.get("n", "10")
    if not str(count).isdigit():
        raise UsageError(f"invalid number of lines: '{count}'")
    count = int(count)
    inputs, status = read_inputs(ctx, paths, name + ": cannot open '{path}' for reading: {msg}")
    for index, (label, text) in enumerate(inputs):
        if len(inputs) > 1:
            ctx.out(("\n" if index else "") + f"==> {label} <==\n")
        ctx.out("".join(take(text.splitlines(keepends=True), count)))
    return status


@command(
    "head", "Faylning boshidagi qatorlarni ko'rsatadi", "head [-n son] [fayl...]", "text",
    description="Faylning birinchi 10 qatorini (yoki -n bilan berilgan sonini) chiqaradi.",
    examples=("head /var/log/syslog", "head -n 3 a.txt", "cat log.txt | head -5"),
)
def head(ctx, args, stdin):
    return _head_tail(ctx, args, "head", lambda lines, n: lines[:n])


@command(
    "tail", "Faylning oxiridagi qatorlarni ko'rsatadi", "tail [-n son] [fayl...]", "text",
    description="Faylning oxirgi 10 qatorini (yoki -n bilan berilgan sonini) chiqaradi. Loglarni ko'rishda ko'p ishlatiladi.",
    examples=("tail /var/log/syslog", "tail -n 20 /var/log/nginx/access.log"),
)
def tail(ctx, args, stdin):
    return _head_tail(ctx, args, "tail", lambda lines, n: lines[-n:] if n else [])


@command(
    "wc", "Qatorlar, so'zlar va baytlarni sanaydi", "wc [-l] [-w] [-c] [fayl...]", "text",
    description=(
        "Matndagi qatorlar, so'zlar va baytlar sonini chiqaradi.\n"
        "  -l   faqat qatorlar\n"
        "  -w   faqat so'zlar\n"
        "  -c   faqat baytlar"
    ),
    examples=("wc a.txt", "wc -l /var/log/syslog", "ls | wc -l"),
)
def wc(ctx, args, stdin):
    opts, paths = flags.parse(args, "lwc", long={"lines": "l", "words": "w", "bytes": "c"})
    columns = [k for k in "lwc" if opts.get(k)] or ["l", "w", "c"]
    inputs, status = read_inputs(ctx, paths, "wc: {path}: {msg}")
    rows = []
    totals = {"l": 0, "w": 0, "c": 0}
    for label, text in inputs:
        counts = {"l": text.count("\n"), "w": len(text.split()), "c": len(text.encode("utf-8"))}
        for key in totals:
            totals[key] += counts[key]
        rows.append((counts, None if label == "(standard input)" else label))
    if len(rows) > 1:
        rows.append((totals, "total"))
    from_stdin = not paths
    width = 7 if from_stdin and len(columns) > 1 else 1
    for counts, _ in rows:
        width = max(width, *(len(str(counts[k])) for k in columns))
    for counts, label in rows:
        line = " ".join(str(counts[k]).rjust(width) for k in columns)
        ctx.out(line + (f" {label}" if label else "") + "\n")
    return status


def _walk_files(ctx, path, errors):
    try:
        entries = ctx.vfs.listdir(path)
    except FSError as exc:
        errors.append((path, exc))
        return
    for name, node in entries:
        sub = child_path(path, name)
        if node["type"] == DIR:
            yield from _walk_files(ctx, sub, errors)
        else:
            yield sub


def _highlight(ctx, line, needle, ignore_case):
    if not ctx.color or not needle:
        return line
    hay = line.lower() if ignore_case else line
    if len(hay) != len(line):
        return line
    result, pos = "", 0
    while True:
        found = hay.find(needle, pos)
        if found < 0:
            break
        result += line[pos:found] + paint(ctx, line[found:found + len(needle)], RED)
        pos = found + len(needle)
    return result + line[pos:]


@command(
    "grep", "Matn ichidan satr qidiradi", "grep [-i] [-n] [-v] [-c] [-l] [-r] satr [fayl...]", "text",
    description=(
        "Berilgan satr uchragan qatorlarni chiqaradi. Bu versiyada oddiy satr qidiriladi (regex emas).\n"
        "  -i   katta-kichik harflarni farqlamaydi\n"
        "  -n   qator raqamini ko'rsatadi\n"
        "  -v   satr UCHRAMAGAN qatorlarni chiqaradi\n"
        "  -c   faqat mos qatorlar sonini\n"
        "  -l   faqat mos fayl nomlarini\n"
        "  -r   papka ichidagi barcha fayllardan qidiradi\n"
        "Natija: topilsa 0, topilmasa 1, xato bo'lsa 2."
    ),
    examples=("grep ERROR /var/log/syslog", "grep -in failed /var/log/syslog", "grep -r TODO .", "cat a.txt | grep salom"),
)
def grep(ctx, args, stdin):
    opts, rest = flags.parse(
        args, "invrRclFH",
        long={"ignore-case": "i", "line-number": "n", "invert-match": "v", "recursive": "r", "count": "c",
              "files-with-matches": "l", "fixed-strings": "F"},
    )
    if not rest:
        ctx.err("Usage: grep [OPTION]... PATTERNS [FILE]...", "USAGE")
        return 2
    pattern, *paths = rest
    recursive = bool(opts.get("r") or opts.get("R"))
    default_paths = not paths
    if not paths:
        paths = ["."] if recursive else ["-"]
    status = 0
    targets = []
    for path in paths:
        if path == "-":
            targets.append(("(standard input)", stdin))
            continue
        try:
            node = ctx.vfs.stat(path)
        except FSError as exc:
            ctx.err(f"grep: {path}: {exc.message}", exc.code)
            status = 2
            continue
        if node["type"] == DIR:
            if not recursive:
                ctx.err(f"grep: {path}: Is a directory")
                continue
            errors = []
            for file_path in _walk_files(ctx, path, errors):
                label = file_path[2:] if default_paths and file_path.startswith("./") else file_path
                try:
                    targets.append((label, ctx.vfs.read_file(file_path)))
                except FSError as exc:
                    ctx.err(f"grep: {file_path}: {exc.message}")
                    status = 2
            for err_path, exc in errors:
                ctx.err(f"grep: {err_path}: {exc.message}")
                status = 2
        else:
            try:
                targets.append((path, ctx.vfs.read_file(path)))
            except FSError as exc:
                ctx.err(f"grep: {path}: {exc.message}", exc.code)
                status = 2
    ignore_case = bool(opts.get("i"))
    needle = pattern.lower() if ignore_case else pattern
    show_name = len(targets) > 1 or recursive or bool(opts.get("H"))
    found = False
    for label, text in targets:
        count = 0
        for number, line in enumerate(text.splitlines(), 1):
            hay = line.lower() if ignore_case else line
            hit = needle in hay
            if opts.get("v"):
                hit = not hit
            if not hit:
                continue
            count += 1
            found = True
            if opts.get("c") or opts.get("l"):
                continue
            prefix = ""
            if show_name:
                prefix += paint(ctx, label, MAGENTA) + paint(ctx, ":", CYAN)
            if opts.get("n"):
                prefix += paint(ctx, str(number), GREEN) + paint(ctx, ":", CYAN)
            shown = line if opts.get("v") else _highlight(ctx, line, needle, ignore_case)
            ctx.out(prefix + shown + "\n")
        if opts.get("c"):
            ctx.out((f"{label}:" if show_name else "") + f"{count}\n")
        if opts.get("l") and count:
            ctx.out(label + "\n")
    if status:
        return status
    return 0 if found else 1


def _numeric_key(line):
    match = re.match(r"\s*(-?\d+(?:\.\d+)?)", line)
    return (float(match.group(1)) if match else 0.0, line)


@command(
    "sort", "Qatorlarni tartiblaydi", "sort [-r] [-n] [-u] [fayl...]", "text",
    description=(
        "Qatorlarni alifbo bo'yicha tartiblaydi.\n"
        "  -n   son bo'yicha\n"
        "  -r   teskari tartibda\n"
        "  -u   takrorlanganlarni bir marta"
    ),
    examples=("sort ismlar.txt", "sort -n sonlar.txt", "cat a.txt | sort -r"),
)
def sort(ctx, args, stdin):
    opts, paths = flags.parse(args, "rnu", long={"reverse": "r", "numeric-sort": "n", "unique": "u"})
    inputs, status = read_inputs(ctx, paths, "sort: cannot read: {path}: {msg}")
    lines = [line for _, text in inputs for line in text.splitlines()]
    if opts.get("u"):
        lines = list(dict.fromkeys(lines))
    lines.sort(key=_numeric_key if opts.get("n") else None, reverse=bool(opts.get("r")))
    if lines:
        ctx.out("\n".join(lines) + "\n")
    return status


@command(
    "uniq", "Ketma-ket takrorlangan qatorlarni bittaga qisqartiradi", "uniq [-c] [fayl]", "text",
    description=(
        "Yonma-yon turgan bir xil qatorlarni bittaga qisqartiradi. Odatda `sort` bilan birga ishlatiladi.\n"
        "  -c   har bir qator necha marta takrorlanganini ko'rsatadi"
    ),
    examples=("sort ismlar.txt | uniq", "sort log.txt | uniq -c"),
)
def uniq(ctx, args, stdin):
    opts, paths = flags.parse(args, "c", long={"count": "c"})
    inputs, status = read_inputs(ctx, paths[:1], "uniq: {path}: {msg}")
    groups = []
    for _, text in inputs:
        for line in text.splitlines():
            if groups and groups[-1][0] == line:
                groups[-1][1] += 1
            else:
                groups.append([line, 1])
    for line, count in groups:
        ctx.out((f"{count:>7} {line}" if opts.get("c") else line) + "\n")
    return status
