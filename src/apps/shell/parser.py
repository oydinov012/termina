"""Parser: tokenlardan daraxt (AST) quradi.

    Ro'yxat   := Pipeline ((';' | '&&' | '||') Pipeline)* [';']
    Pipeline  := Buyruq ('|' Buyruq)*
    Buyruq    := (So'z | Yo'naltirish)+
    Yo'naltirish := ('>' | '>>' | '<') So'z
"""

from dataclasses import dataclass, field

from .errors import ShellSyntaxError
from .lexer import Op, Word

REDIRECTS = (">", ">>", "<")


@dataclass
class Command:
    words: list = field(default_factory=list)
    redirects: list = field(default_factory=list)  # [(op, Word)]


@dataclass
class Pipeline:
    commands: list


def _unexpected(token):
    value = "newline" if token is None else token.value
    return ShellSyntaxError(f"syntax error near unexpected token `{value}'")


def _parse_command(tokens, i):
    cmd = Command()
    while i < len(tokens):
        tok = tokens[i]
        if isinstance(tok, Word):
            cmd.words.append(tok)
            i += 1
        elif tok.value in REDIRECTS:
            target = tokens[i + 1] if i + 1 < len(tokens) else None
            if not isinstance(target, Word):
                raise _unexpected(target)
            cmd.redirects.append((tok.value, target))
            i += 2
        else:
            break
    if not cmd.words and not cmd.redirects:
        raise _unexpected(tokens[i] if i < len(tokens) else None)
    return cmd, i


def _parse_pipeline(tokens, i):
    cmd, i = _parse_command(tokens, i)
    commands = [cmd]
    while i < len(tokens) and isinstance(tokens[i], Op) and tokens[i].value == "|":
        i += 1
        if i >= len(tokens):
            raise _unexpected(None)
        cmd, i = _parse_command(tokens, i)
        commands.append(cmd)
    return Pipeline(commands), i


def parse(tokens):
    """[(bog'lovchi, Pipeline), ...] qaytaradi. Birinchi bog'lovchi None."""
    items = []
    connector = None
    i = 0
    while i < len(tokens):
        pipeline, i = _parse_pipeline(tokens, i)
        items.append((connector, pipeline))
        if i >= len(tokens):
            break
        op = tokens[i]
        i += 1
        if op.value == ";" and i >= len(tokens):
            break
        if i >= len(tokens):
            raise _unexpected(None)
        connector = op.value
    return items
