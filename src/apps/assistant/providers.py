"""AI provayderlari.

Hozir faqat StubProvider bor: u vaqtinchalik javob qaytaradi. Keyingi bosqichda
haqiqiy provayder shu interfeys bo'yicha qo'shiladi va .env dagi
ASSISTANT_PROVIDER orqali yoqiladi. Kodning qolgan qismi provayder nomini bilmaydi.

Qoidalar (docs/REJA.md, 10-bo'lim): AI faqat suhbatlashadi, buyruq bajarmaydi va
foydalanuvchining fayllari, tarixi yoki topshiriq holatini ko'rmaydi.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.shell import registry


class BaseProvider:
    name = "base"
    model = ""

    def stream(self, history, system_prompt):
        """history: [{"role": "user"|"assistant", "content": ...}]. Matn bo'laklarini qaytaradi."""
        raise NotImplementedError


class StubProvider(BaseProvider):
    name = "stub"
    model = "stub"
    REPLY = (
        "Salom! Men Termina'ning AI yordamchisiman. Hozircha ishga tushirilmaganman: "
        "tez orada Linux buyruqlari bo'yicha savollaringizga javob bera olaman. "
        "Hozir yordam uchun terminalda `help`, `man <buyruq>` yoki `task hint` yozing."
    )

    def stream(self, history, system_prompt):
        words = self.REPLY.split(" ")
        for index, word in enumerate(words):
            yield word if index == len(words) - 1 else word + " "


PROVIDERS = {"stub": StubProvider}


def get_provider():
    name = getattr(settings, "ASSISTANT_PROVIDER", "stub")
    provider = PROVIDERS.get(name)
    if provider is None:
        raise ImproperlyConfigured(f"Noma'lum ASSISTANT_PROVIDER: {name!r}. Mavjud: {', '.join(PROVIDERS)}")
    return provider()


def build_system_prompt():
    """AI uchun ko'rsatma. Faqat platforma haqidagi umumiy ma'lumot, shaxsiy ma'lumot yo'q."""
    commands = "\n".join(f"- {s.name}: {s.summary} ({s.usage})" for s in registry.all_commands())
    return (
        "Sen Termina platformasidagi o'quv yordamchisisan. Termina — brauzerda Linux terminalini "
        "xavfsiz mashq qilish platformasi. Foydalanuvchilar asosan yangi boshlovchilar.\n\n"
        "Qoidalar:\n"
        "- O'zbek tilida, qisqa va tushunarli javob ber.\n"
        "- Sen buyruq bajara olmaysan va foydalanuvchining fayllarini ko'rmaysan. "
        "Foydalanuvchi muammoni o'zi tushuntiradi.\n"
        "- Topshiriqni o'rniga bajarib berma: tayyor yechim emas, yo'nalish va tushuntirish ber.\n"
        "- Faqat quyidagi buyruqlarni tavsiya qil, chunki platformada faqat shular bor:\n"
        f"{commands}\n"
    )
