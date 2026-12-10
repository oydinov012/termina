"""Bajaruvchi: AST'ni yurib, buyruqlarni pipe va yo'naltirishlar bilan bajaradi.

Har bir buyruq bitta funksiya:  func(ctx, args, stdin) -> exit_code
  * ctx.out(...)  — stdout (pipe'da keyingi buyruqqa yoki terminalga ketadi);
  * ctx.err(...)  — stderr (har doim terminalga);
  * exit_code 0   — muvaffaqiyat (&& va || shunga qarab ishlaydi).
"""

from dataclasses import dataclass, field

from . import registry
from .errors import HINTS, FSError, PlatformError, ShellSyntaxError, UsageError
from .expand import expand_word
from .lexer import tokenize
from .parser import parse
from .system_fs import HOSTNAME

MAX_LINE = 500
MAX_COMMANDS = 10
MAX_STDOUT = 64 * 1024


@dataclass
class RunResult:
    output: list = field(default_factory=list)  # [{"stream": "out"|"err"|"hint", "text": ...}]
    exit_code: int = 0
    events: list = field(default_factory=list)

    @property
    def text(self):
        return "".join(chunk["text"] for chunk in self.output)

    def stream(self, name):
        return "".join(chunk["text"] for chunk in self.output if chunk["stream"] == name)


class Ctx:
    def __init__(self, shell, name, stdin, isatty):
        self.shell = shell
        self.vfs = shell.vfs
        self.env = shell.env
        self.platform = shell.platform
        self.name = name
        self.stdin = stdin
        self.isatty = isatty
        self.color = isatty and shell.color
        self._out = []

    def out(self, text):
        self._out.append(text)

    def err(self, text, code=None):
        self.shell.emit("err", text.rstrip("\n") + "\n")
        if code:
            self.shell.hint(code, self.name)

    def fs_err(self, prefix, exc):
        self.err(f"{prefix}: {exc.message}", exc.code)

    def emit(self, event):
        self.shell.events.append(event)

    @property
    def stdout(self):
        return "".join(self._out)


class Shell:
    def __init__(self, vfs, platform=None, hints=True, color=True, env=None):
        self.vfs = vfs
        self.platform = platform
        self.hints = hints
        self.color = color
        self.env = {
            "HOME": vfs.home, "USER": vfs.user, "LOGNAME": vfs.user,
            "HOSTNAME": HOSTNAME, "SHELL": "/bin/bash", "PWD": vfs.cwd,
            "OLDPWD": "", "?": "0",
        }
        if env:
            self.env.update(env)
        self.output = []
        self.events = []
        self._hinted = set()

    # --- chiqish ---------------------------------------------------------

    def emit(self, stream, text):
        if not text:
            return
        if self.output and self.output[-1]["stream"] == stream:
            self.output[-1]["text"] += text
        else:
            self.output.append({"stream": stream, "text": text})

    def hint(self, code, name=None):
        if not self.hints or code in self._hinted or code not in HINTS:
            return
        self._hinted.add(code)
        self.emit("hint", "  💡 " + HINTS[code].format(name=name or "") + "\n")

    # --- bajarish --------------------------------------------------------

    def run(self, line):
        self.output = []
        self.events = []
        self._hinted = set()
        self.vfs.ensure_cwd()
        status = self._run(line)
        self.env["?"] = str(status)
        self.env["PWD"] = self.vfs.cwd
        return RunResult(self.output, status, self.events)

    def _run(self, line):
        if len(line) > MAX_LINE:
            self.emit("err", f"bash: buyruq qatori juda uzun (maksimum {MAX_LINE} belgi)\n")
            return 2
        try:
            ast = parse(tokenize(line))
        except ShellSyntaxError as exc:
            self.emit("err", f"bash: {exc}\n")
            return 2
        if sum(len(p.commands) for _, p in ast) > MAX_COMMANDS:
            self.emit("err", f"bash: bitta qatorda {MAX_COMMANDS} tadan ortiq buyruq bo'lishi mumkin emas\n")
            return 2
        alone = len(ast) == 1
        status = 0
        for connector, pipeline in ast:
            if connector == "&&" and status != 0:
                continue
            if connector == "||" and status == 0:
                continue
            status = self._pipeline(pipeline, alone)
            self.env["?"] = str(status)
        return status

    def _pipeline(self, pipeline, alone):
        stdin = None
        status = 0
        count = len(pipeline.commands)
        for index, cmd in enumerate(pipeline.commands):
            last = index == count - 1
            status, stdout = self._command(cmd, stdin, piped=not last, alone=alone and count == 1)
            if last:
                self.emit("out", stdout)
            else:
                stdin = stdout
        return status

    def _redirect_target(self, word):
        targets = expand_word(word, self.env, self.vfs)
        if len(targets) != 1:
            raise ShellSyntaxError(f"{word.text}: ambiguous redirect")
        return targets[0]

    def _command(self, cmd, stdin, piped, alone):
        """(exit_code, terminalga chiqadigan stdout) qaytaradi."""
        self.env["PWD"] = self.vfs.cwd
        try:
            words = [arg for word in cmd.words for arg in expand_word(word, self.env, self.vfs)]
            redirects = [(op, self._redirect_target(target)) for op, target in cmd.redirects]
        except ShellSyntaxError as exc:
            self.emit("err", f"bash: {exc}\n")
            return 1, ""

        out_target = None
        for op, target in redirects:
            try:
                if op == "<":
                    stdin = self.vfs.read_file(target)
                else:
                    # > faylni darhol bo'shatadi, >> faqat yaratadi (bash'dagidek)
                    self.vfs.write_file(target, "", append=(op == ">>"))
                    out_target = target
            except FSError as exc:
                self.emit("err", f"bash: {target}: {exc.message}\n")
                self.hint(exc.code)
                return 1, ""

        if not words:
            return 0, ""
        name, args = words[0], words[1:]
        spec = registry.get(name)
        if spec is None:
            self.emit("err", f"bash: {name}: command not found\n")
            self.hint("NOTFOUND")
            return 127, ""
        if spec.interactive and (not alone or redirects or stdin is not None):
            self.emit("err", f"{name}: interaktiv buyruqni pipe, yo'naltirish yoki && bilan ishlatib bo'lmaydi\n")
            return 1, ""

        ctx = Ctx(self, name, stdin if stdin is not None else "", isatty=out_target is None and not piped)
        try:
            status = spec.func(ctx, args, ctx.stdin)
        except UsageError as exc:
            ctx.err(f"{name}: {exc}", "USAGE")
            status = 2
        except FSError as exc:
            ctx.fs_err(name, exc)
            status = 1
        except PlatformError as exc:
            ctx.err(f"{name}: {exc}")
            status = 1

        stdout = ctx.stdout
        if len(stdout) > MAX_STDOUT:
            stdout = stdout[:MAX_STDOUT]
            self.emit("err", f"{name}: chiqish 64 KB bilan cheklandi\n")
        if out_target is not None:
            if stdout:
                try:
                    self.vfs.write_file(out_target, stdout, append=True)
                except FSError as exc:
                    self.emit("err", f"bash: {out_target}: {exc.message}\n")
                    self.hint(exc.code)
                    return 1, ""
            return status, ""
        return status, stdout
