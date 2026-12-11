"""Lekser: buyruq qatorini so'z va operator tokenlariga bo'ladi.

So'z (Word) qismlardan iborat va har bir qism qanday yozilgani saqlanadi:
  * "bare"   — qo'shtirnoqsiz (glob, ~ va $VAR ochiladi);
  * "double" — "..." ichida ($VAR ochiladi, glob ochilmaydi);
  * "single" — '...' ichida yoki \\ bilan ekranlangan (hech narsa ochilmaydi).
`shlex` bu ma'lumotni bermaydi, shuning uchun lekser o'zimizniki.
"""

from .errors import ShellSyntaxError

OPERATORS = ("&&", "||", ">>", ";", "|", ">", "<", "&")
DOUBLE_ESCAPABLE = '"\\$`'


class Word:
    def __init__(self):
        self.parts = []

    def add(self, text, kind):
        if not text and kind == "bare":
            return
        if self.parts and self.parts[-1][1] == kind:
            self.parts[-1] = (self.parts[-1][0] + text, kind)
        else:
            self.parts.append((text, kind))

    @property
    def text(self):
        return "".join(t for t, _ in self.parts)

    def __repr__(self):
        return f"Word({self.parts!r})"


class Op:
    def __init__(self, value):
        self.value = value

    def __repr__(self):
        return f"Op({self.value!r})"


def tokenize(line):
    tokens = []
    word = None
    i, n = 0, len(line)

    def flush():
        nonlocal word
        if word is not None:
            tokens.append(word)
            word = None

    while i < n:
        c = line[i]
        if c in " \t\r\n":
            flush()
            i += 1
            continue
        if c == "#" and word is None:
            break
        op = next((o for o in OPERATORS if line.startswith(o, i)), None)
        if op:
            if op == "&":
                raise ShellSyntaxError("syntax error near unexpected token `&'")
            flush()
            tokens.append(Op(op))
            i += len(op)
            continue
        if word is None:
            word = Word()
            # Bo'sh qo'shtirnoq ("") ham so'z hisoblanadi
            word.parts = []
        if c == "'":
            end = line.find("'", i + 1)
            if end < 0:
                raise ShellSyntaxError("unexpected EOF while looking for matching `''")
            word.parts.append((line[i + 1:end], "single"))
            i = end + 1
        elif c == '"':
            i += 1
            buf = ""
            closed = False
            while i < n:
                ch = line[i]
                if ch == '"':
                    closed = True
                    i += 1
                    break
                if ch == "\\" and i + 1 < n and line[i + 1] in DOUBLE_ESCAPABLE:
                    if buf:
                        word.add(buf, "double")
                        buf = ""
                    word.add(line[i + 1], "single")
                    i += 2
                    continue
                buf += ch
                i += 1
            if not closed:
                raise ShellSyntaxError('unexpected EOF while looking for matching `"\'')
            word.parts.append((buf, "double"))
        elif c == "\\":
            if i + 1 < n:
                word.add(line[i + 1], "single")
            i += 2
        else:
            word.add(c, "bare")
            i += 1
    flush()
    return tokens
