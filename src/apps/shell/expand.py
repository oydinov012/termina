"""So'zlarni kengaytirish: ~ → $VAR → glob (bash'dagi tartibda)."""

import re

VAR_RE = re.compile(r"\$(\?|[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})")
GLOB_CHARS = "*?["


def _glob_escape(text):
    return re.sub(r"([*?\[])", r"[\1]", text)


def _expand_vars(text, env):
    return VAR_RE.sub(lambda m: env.get(m.group(1).strip("{}"), ""), text)


def expand_word(word, env, vfs):
    """Bitta so'zdan argumentlar ro'yxatini qaytaradi (glob bir nechta bo'lishi mumkin)."""
    pieces = []  # (matn, glob uchun literalmi)
    for index, (text, kind) in enumerate(word.parts):
        if kind == "single":
            pieces.append((text, True))
            continue
        if kind == "bare" and index == 0 and text.startswith("~") and (len(text) == 1 or text[1] == "/"):
            pieces.append((env.get("HOME", "~"), True))
            text = text[1:]
        pieces.append((_expand_vars(text, env), kind == "double"))

    joined = "".join(t for t, _ in pieces)
    has_glob = any(not literal and any(ch in t for ch in GLOB_CHARS) for t, literal in pieces)
    if has_glob:
        pattern = "".join(_glob_escape(t) if literal else t for t, literal in pieces)
        matches = vfs.glob(pattern)
        if matches:
            return matches
    if joined == "" and all(kind == "bare" for _, kind in word.parts):
        return []
    return [joined]
