"""Buyruqlar reyestri.

Har bir buyruq bu yerda nomi, tavsifi, foydalanish shakli va misollari bilan
ro'yxatdan o'tadi. Shu bitta manbadan `help`, `man`, Tab bilan avtoto'ldirish
va AI yordamchiga beriladigan buyruqlar ro'yxati olinadi.
"""

from dataclasses import dataclass, field

GROUPS = [
    ("nav", "Navigatsiya"),
    ("files", "Fayl va papkalar"),
    ("text", "Matn bilan ishlash"),
    ("search", "Qidiruv"),
    ("perms", "Ruxsatlar"),
    ("system", "Tizim"),
    ("help", "Yordam"),
    ("task", "Topshiriqlar"),
    ("account", "Profil va sozlamalar"),
]


@dataclass
class CommandSpec:
    name: str
    func: object
    summary: str
    usage: str
    group: str
    description: str = ""
    examples: tuple = field(default_factory=tuple)
    interactive: bool = False
    hidden: bool = False


REGISTRY = {}
_loaded = False


def command(name, summary, usage, group, description="", examples=(), interactive=False, hidden=False):
    def decorator(func):
        REGISTRY[name] = CommandSpec(
            name=name, func=func, summary=summary, usage=usage, group=group,
            description=description, examples=tuple(examples),
            interactive=interactive, hidden=hidden,
        )
        return func

    return decorator


def _load():
    global _loaded
    if not _loaded:
        from . import commands  # noqa: F401  (modullar import bo'lganda buyruqlar ro'yxatga tushadi)

        _loaded = True


def get(name):
    _load()
    return REGISTRY.get(name)


def all_commands(include_hidden=False):
    _load()
    return [spec for spec in REGISTRY.values() if include_hidden or not spec.hidden]
