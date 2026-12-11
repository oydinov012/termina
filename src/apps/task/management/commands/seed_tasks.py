"""Namunaviy topshiriqlarni yuklaydi: python manage.py seed_tasks

Qayta ishga tushirish xavfsiz: topshiriqlar nomi bo'yicha yangilanadi.
"""

from django.core.management.base import BaseCommand
from django.utils.text import slugify

from apps.task.models import TaskCategory, TaskTemplate

CATEGORIES = {
    "Asoslar": "Papka va fayllar bilan ishlash",
    "Matn": "Fayl mazmuni, echo, cat, grep",
    "Ruxsatlar": "chmod va fayl ruxsatlari",
}

TASKS = [
    # --- 1-daraja ---
    dict(title="Birinchi fayl", level=1, type="file", difficulty="easy", xp=5, categories=["Asoslar", "Matn"],
         description="`hello.txt` faylini yarating va ichiga `Salom dunyo` deb yozing.\n"
                     "Maslahat: echo \"Salom dunyo\" > hello.txt",
         target={"hello.txt": "Salom dunyo"}),
    dict(title="Birinchi papka", level=1, type="folder", difficulty="easy", xp=5, categories=["Asoslar"],
         description="`test` nomli bo'sh papka yarating.", target={"test/": {}}),
    dict(title="Papka ichida fayl", level=1, type="mixed", difficulty="easy", xp=8, categories=["Asoslar"],
         description="`project` papkasini yarating va uning ichida `birinchi fayl` matnli `a.txt` faylini yarating.",
         target={"project/": {"a.txt": "birinchi fayl"}}),
    dict(title="Ikki fayl", level=1, type="file", difficulty="easy", xp=8, categories=["Asoslar", "Matn"],
         description="Ikkita fayl yarating: `a.txt` (mazmuni: `A fayl ichidagi matn`) va "
                     "`b.txt` (mazmuni: `B fayl ichidagi matn`).",
         target={"a.txt": "A fayl ichidagi matn", "b.txt": "B fayl ichidagi matn"}),
    dict(title="Hujjatlar papkasi", level=1, type="mixed", difficulty="easy", xp=8, categories=["Asoslar"],
         description="Bo'sh `docs` papkasi va `Bu loyiha haqida qisqacha ma'lumot` matnli `readme.txt` faylini yarating.",
         target={"docs/": {}, "readme.txt": "Bu loyiha haqida qisqacha ma'lumot"}),
    dict(title="Hostname", level=1, type="command", difficulty="easy", xp=6, categories=["Matn"],
         description="Bu kompyuterning nomi `/etc/hostname` faylida yozilgan. Uni `cat` bilan ekranga chiqaring.",
         target={}, expected_output="termina", command="cat /etc/hostname"),
    # --- 2-daraja ---
    dict(title="Backend tuzilmasi", level=2, type="nested", difficulty="medium", xp=12, categories=["Asoslar"],
         description="`backend` papkasida ikkita fayl yarating: `app.py` (mazmuni: `print('Hello Backend')`) va "
                     "`models.py` (mazmuni: `class User: pass`).",
         target={"backend/": {"app.py": "print('Hello Backend')", "models.py": "class User: pass"}}),
    dict(title="Ichma-ich papkalar", level=2, type="nested", difficulty="medium", xp=12, categories=["Asoslar"],
         description="`project/src/main.py` faylini yarating, mazmuni: `print('Start app')`.\n"
                     "Maslahat: mkdir -p",
         target={"project/": {"src/": {"main.py": "print('Start app')"}}}),
    dict(title="API versiyasi", level=2, type="nested", difficulty="medium", xp=12, categories=["Asoslar"],
         description="`api/v1/users.py` faylini yarating, mazmuni: `def get_users(): return []`.",
         target={"api/": {"v1/": {"users.py": "def get_users(): return []"}}}),
    dict(title="Xatolarni sanash", level=2, type="command", difficulty="medium", xp=15, categories=["Matn"],
         description="`/var/log/syslog` faylida `ERROR` so'zi uchragan qatorlar nechta? "
                     "Shu sonni chiqaradigan buyruqni yozing.\nMaslahat: grep va wc -l yoki grep -c",
         target={}, expected_output="12", command="grep -c ERROR /var/log/syslog"),
    dict(title="Skriptni ishga tushiriladigan qilish", level=2, type="file", difficulty="medium", xp=15,
         categories=["Ruxsatlar"],
         description="`run.sh` faylini yarating va unga hamma uchun bajarish ruxsatini bering (755).\n"
                     "Maslahat: touch, chmod",
         target={"run.sh": {"$type": "file", "$content": None, "$mode": "755"}}),
    # --- 3-daraja ---
    dict(title="Django loyihasi", level=3, type="nested", difficulty="hard", xp=20, categories=["Asoslar"],
         description="Quyidagi strukturani yarating: `project/manage.py` (mazmuni: `# Django entry`) va "
                     "`project/apps/user/` ichida `models.py` (`class User(models.Model): pass`) va "
                     "`views.py` (`def user_view(request): pass`).",
         target={"project/": {
             "apps/": {"user/": {"models.py": "class User(models.Model): pass",
                                 "views.py": "def user_view(request): pass"}},
             "manage.py": "# Django entry",
         }}),
    dict(title="Maxfiy kalitlar", level=3, type="mixed", difficulty="hard", xp=20, categories=["Ruxsatlar"],
         description="`secrets` papkasini faqat o'zingiz kira oladigan qiling (700) va uning ichida faqat "
                     "o'zingiz o'qiy oladigan (600) `token.txt` faylini yarating, mazmuni: `abc123`.",
         target={"secrets/": {"$mode": "700",
                              "token.txt": {"$type": "file", "$content": "abc123", "$mode": "600"}}}),
    dict(title="Hujumchi IP", level=3, type="command", difficulty="hard", xp=25, categories=["Matn"],
         description="`/var/log/syslog` da `Failed password` qatorlari bor. Shu qatorlarning birinchisini chiqaring.\n"
                     "Maslahat: grep va head",
         target={},
         expected_output="Jan 10 08:30:18 termina sshd[1290]: WARNING: Failed password for invalid user admin from 185.220.101.4 port 40112",
         command='grep "Failed password" /var/log/syslog | head -n 1'),
]


class Command(BaseCommand):
    help = "Namunaviy kategoriyalar va topshiriqlarni yuklaydi"

    def handle(self, *args, **options):
        categories = {}
        for name, description in CATEGORIES.items():
            category, _ = TaskCategory.objects.update_or_create(
                slug=slugify(name), defaults={"name": name, "description": description}
            )
            categories[name] = category
        created = 0
        for item in TASKS:
            template, was_created = TaskTemplate.objects.update_or_create(
                title=item["title"],
                defaults={
                    "description": item["description"],
                    "target_structure": item["target"],
                    "expected_output": item.get("expected_output"),
                    "command": item.get("command"),
                    "level": item["level"],
                    "type": item["type"],
                    "difficulty": item["difficulty"],
                    "xp": item["xp"],
                    "is_active": True,
                },
            )
            template.categories.set([categories[c] for c in item["categories"]])
            created += was_created
        if options["verbosity"] > 0:
            self.stdout.write(self.style.SUCCESS(
                f"Tayyor: {len(TASKS)} ta topshiriq ({created} ta yangi), {len(categories)} ta kategoriya."
            ))
