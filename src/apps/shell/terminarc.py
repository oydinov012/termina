"""~/.terminarc: platforma sozlamalari virtual fayl ko'rinishida.

Ma'lumot bazada (Profile.settings) saqlanadi. Fayl `cat` qilinganda shu
qiymatlardan hosil qilinadi, `nano` yoki `>` bilan yozilganda esa tahlil qilinib
tekshiriladi va bazaga qaytariladi.
"""

from .errors import FSError
from .vfs import VirtualFile

DEFAULTS = {
    "theme": "dark",
    "font_size": 14,
    "lang": "uz",
    "hints": "on",
    "prompt_color": "green",
}

CHOICES = {
    "theme": ("dark", "light"),
    "lang": ("uz", "en", "ru"),
    "hints": ("on", "off"),
    "prompt_color": ("green", "blue", "yellow", "cyan", "magenta", "white", "red"),
}

FONT_RANGE = (10, 24)

HEADER = "# Termina sozlamalari. O'zgartirish: nano ~/.terminarc yoki termina config set <kalit> <qiymat>\n"


def validate(key, value):
    """Qiymatni tekshiradi va normal ko'rinishga keltiradi. Xato bo'lsa ValueError."""
    if key not in DEFAULTS:
        raise ValueError(f"{key}: noma'lum sozlama (mumkin: {', '.join(DEFAULTS)})")
    value = str(value).strip()
    if key == "font_size":
        low, high = FONT_RANGE
        if not value.isdigit() or not low <= int(value) <= high:
            raise ValueError(f"font_size: {low} dan {high} gacha son bo'lishi kerak")
        return int(value)
    if value not in CHOICES[key]:
        raise ValueError(f"{key}: noma'lum qiymat '{value}' (mumkin: {', '.join(CHOICES[key])})")
    return value


def merged(settings):
    result = dict(DEFAULTS)
    for key, value in (settings or {}).items():
        if key in DEFAULTS:
            result[key] = value
    return result


def render(settings):
    values = merged(settings)
    return HEADER + "".join(f"{key}={values[key]}\n" for key in DEFAULTS)


def parse(text):
    result = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f".terminarc:{lineno}: 'kalit=qiymat' ko'rinishida bo'lishi kerak")
        key, _, value = line.partition("=")
        try:
            result[key.strip()] = validate(key.strip(), value)
        except ValueError as exc:
            raise ValueError(f".terminarc:{lineno}: {exc}") from None
    return result


class TerminarcFile(VirtualFile):
    def __init__(self, platform):
        self.platform = platform

    def read(self):
        return render(self.platform.get_settings())

    def write(self, text):
        try:
            values = parse(text)
        except ValueError as exc:
            raise FSError("EINVAL", str(exc)) from None
        self.platform.update_settings(merged(values))

    def reset(self):
        self.platform.reset_settings()
