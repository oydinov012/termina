# Termina

Brauzerda Linux terminal buyruqlarini **xavfsiz** mashq qilish uchun backend API.
Foydalanuvchi topshiriq oladi, buyruqlar yozadi, `task check` bilan tekshiradi va
XP, daraja hamda streak yutadi.

## Qanday ishlaydi

- **Virtual fayl tizimi (VFS).** Foydalanuvchi fayllari serverning diskida emas, bazada
  JSON daraxt ko'rinishida saqlanadi. Haqiqiy fayl tizimiga yo'l yo'q, shuning uchun
  `../` hujumi ham, diskni to'ldirish ham mumkin emas.
- **Haqiqiy Linux hissi.** O'z shell parserimiz: flaglar (`-la`, `-rf`), qo'shtirnoqlar,
  pipe `|`, `>`, `>>`, `<`, `&&`, `||`, `;`, `~`, `$HOME`, glob (`*.txt`), ruxsatlar (`chmod`, `ls -l`).
  Xatolar bash'dagidek chiqadi, ostida o'zbekcha izoh beriladi.
- **Tizim qatlami.** `/etc` va `/var/log` hamma uchun umumiy va faqat o'qiladi
  (grep va log topshiriqlari uchun).
- **Kvota.** Bitta fayl ≤ 100 KB, butun daraxt ≤ 1 MB, ≤ 500 ta obyekt, chuqurlik ≤ 20.
- **Topshiriqlar.** Tekshiruv sinxron (Celery yo'q), jonli progress (`3/5 bajarildi`) va `task hint`.
- **Profil terminal orqali.** `passwd`, `chfn`, `termina profile`, `termina email`, `~/.terminarc`.
- **AI yordamchi.** Chat API tayyor (hozircha vaqtinchalik javob qaytaradi), SSE oqimi bilan.

Arxitektura va qarorlar: [docs/REJA.md](docs/REJA.md). Frontend uchun API: [docs/FRONTEND.md](docs/FRONTEND.md).

## Texnologiyalar

Python 3.12 · Django 6 · Django REST Framework · SimpleJWT · PostgreSQL 16 ·
drf-spectacular · django-import-export · WhiteNoise · Gunicorn · Caddy · Docker Compose

## Lokal ishga tushirish

Talab: Docker va Docker Compose v2.

```bash
cp src/.env.example src/.env     # qiymatlarni to'ldiring (pastga qarang)
docker compose up --build
docker compose exec web python manage.py createsuperuser
```

Konteyner ishga tushganda migratsiyalar avtomatik bajariladi va namunaviy topshiriqlar
(`seed_tasks`) yuklanadi. Kod papkasi konteynerga ulangan, o'zgarishlar darhol ko'rinadi.

| Manzil | Vazifasi |
|---|---|
| http://127.0.0.1:8000/api/docs/ | Swagger UI |
| http://127.0.0.1:8000/api/redoc/ | ReDoc |
| http://127.0.0.1:8000/admin/ | Admin panel |

### Testlar

```bash
docker compose run --rm web python manage.py test
```

Terminal yadrosi (`src/apps/shell`) Django'siz ham tekshiriladi (millisekundlarda):

```bash
cd src && python3 -m unittest discover -s apps/shell/tests -t .
```

## Serverga deploy

Serverda 3 ta asosiy konteyner ishlaydi: `db` (PostgreSQL), `web` (Django + gunicorn) va
`caddy` (HTTPS, Let's Encrypt sertifikatini o'zi oladi). Yana `backup` konteyneri har kuni
bazaning zaxira nusxasini `./backups/` ga yozadi (oxirgi 7 kun saqlanadi).

1. **Domen.** DNS'da domenning `A` yozuvini server IP manziliga yo'naltiring (masalan, `api.linux1.uz`).
2. **Docker o'rnatish** (Ubuntu):
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
3. **Kod va sozlamalar:**
   ```bash
   git clone https://github.com/oydinov012/termina.git && cd termina
   cp src/.env.example src/.env && nano src/.env
   ```
   Serverda albatta o'zgartiring:
   - `SECRET_KEY`: yangi, kamida 50 belgi: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
   - `DEBUG=False`, `SECURE_SSL_REDIRECT=True`
   - `DOMAIN=api.linux1.uz`, `ALLOWED_HOSTS=api.linux1.uz`
   - `CORS_ALLOWED_ORIGINS` va `CSRF_TRUSTED_ORIGINS`: frontend manzili (masalan, `https://linux1.uz`)
   - `DB_PASSWORD` va `POSTGRES_PASSWORD`: bir xil, kuchli parol
   - `EMAIL_*`: SMTP sozlamalari (bo'sh qoldirilsa, xatlar loglarga chiqadi)
4. **Ishga tushirish:**
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
   docker compose -f docker-compose.prod.yml exec web python manage.py seed_tasks
   ```
5. **Tekshirish:** `https://<domen>/healthz/` → `{"status": "ok"}`.

Yangilash:

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build
```

Foydali buyruqlar:

```bash
docker compose -f docker-compose.prod.yml ps              # holat
docker compose -f docker-compose.prod.yml logs -f web     # loglar
gunzip -c backups/<fayl>.sql.gz | docker compose -f docker-compose.prod.yml exec -T db \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"            # backup'dan tiklash
```

Server resurslari: 1 GB RAM uchun `GUNICORN_WORKERS=2`, 2 GB uchun `3` yetarli.

### Sozlamalar (`src/.env`)

| O'zgaruvchi | Izoh |
|---|---|
| `SECRET_KEY` | Uzun tasodifiy kalit (kamida 50 belgi) |
| `DEBUG` | Lokalda `True`, serverda `False` |
| `ALLOWED_HOSTS` | Vergul bilan: `api.linux1.uz` |
| `DOMAIN` | Caddy shu domen uchun HTTPS oladi. Domensiz sinov uchun `:80` |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Frontend manzillari |
| `SECURE_SSL_REDIRECT` | Faqat HTTPS bor serverda `True` |
| `GUNICORN_WORKERS` | Gunicorn jarayonlari soni |
| `DB_*` | Django'ning baza ulanishi. Docker'da `DB_HOST=db` |
| `POSTGRES_*` | Postgres konteyneri uchun. **`DB_*` bilan bir xil bo'lishi shart** |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` | SMTP. Gmail uchun "App password" kerak |
| `ASSISTANT_PROVIDER` | AI provayderi. Hozircha faqat `stub` |

> `.env` faylini hech qachon GitHub'ga yubormang (`.gitignore` da bor).

## Terminal buyruqlari

To'liq ro'yxat terminalda: `help`, har bir buyruq haqida: `man <buyruq>`.

| Guruh | Buyruqlar |
|---|---|
| Navigatsiya | `pwd`, `cd`, `ls -l -a -h -R -1`, `tree -a -d -L` |
| Fayllar | `mkdir -p`, `rmdir`, `touch`, `rm -r -f`, `cp -r`, `mv`, `cat -n`, `nano` |
| Matn | `echo -n -e`, `head -n`, `tail -n`, `wc -l -w -c`, `grep -i -n -v -c -l -r`, `sort -r -n -u`, `uniq -c` |
| Qidiruv | `find -name -iname -type -maxdepth` |
| Ruxsatlar | `chmod` (`755`, `+x`, `u-w,go=r`, `-R`) |
| Tizim | `whoami`, `id`, `hostname`, `uname`, `date`, `clear`, `history` |
| Yordam | `help`, `man` |
| Topshiriqlar | `task list`, `task new`, `task start <id>`, `task check`, `task hint`, `task info` |
| Profil | `termina profile`, `termina config list/set/reset`, `termina email`, `termina account delete`, `passwd`, `chfn` |

`grep` hozircha oddiy satr qidiradi (regex emas). Bo'shliq bilan boshlangan buyruq tarixga yozilmaydi.

## Topshiriqlar

Topshiriqlar admin panelda **Task templates** bo'limida yaratiladi yoki Import orqali yuklanadi.
Namunalar: `python manage.py seed_tasks` (14 ta, 3 daraja).

`target_structure` foydalanuvchi `~/tasks/<id>/` papkasida hosil qilishi kerak bo'lgan struktura:

```json
{
  "project/": {
    "readme.txt": "Bu loyiha haqida",
    "src/": {},
    "main.py": null,
    "run.sh": {"$type": "file", "$content": null, "$mode": "755"}
  },
  "secrets/": {"$mode": "700"}
}
```

- `"nom": "matn"`: fayl bo'lishi va mazmuni aynan shunday bo'lishi kerak (boshi-oxiridagi bo'shliqlar hisobga olinmaydi);
- `"nom": null`: fayl bo'lishi yetarli;
- `"nom/": {}` yoki `"nom": {...}`: papka (ichidagilari bilan);
- `{"$type": "file", "$content": ..., "$mode": "755"}`: ruxsat sharti bilan fayl;
- papka ichidagi `"$mode": "700"`: papkaning ruxsati.

`expected_output` to'ldirilsa, `task check` foydalanuvchining **oxirgi buyrug'i** natijasini
shu matn bilan solishtiradi (masalan, `grep -c ERROR /var/log/syslog` → `12`).

### Import (admin panel)

**Task templates → Import** orqali CSV, XLSX, JSON, YAML va boshqa formatlarda yuklash mumkin.
Eng oson yo'l: avval **Export** qilib, o'sha faylni namuna sifatida olish.

| Ustun | Izoh |
|---|---|
| `title` | **Kalit.** Shu nomli topshiriq bor bo'lsa yangilanadi, yo'q bo'lsa yaratiladi |
| `description`, `level` (1–3) | Majburiy |
| `target_structure` | JSON matn (CSV/XLSX) yoki obyekt (JSON/YAML). Bo'sh katak: `{}` |
| `expected_output`, `command` | Ixtiyoriy |
| `type`, `difficulty` | Ixtiyoriy (`mixed`, `easy`) |
| `categories` | Vergul bilan nomlar: `Fayllar,Matn`. Kategoriya oldindan yaratilgan bo'lishi kerak |
| `xp` (≥ 1), `is_active` | Ixtiyoriy |

Fayldagi `id` ustuni e'tiborga olinmaydi. Har bir qator saqlashdan oldin tekshiriladi:
buzuq JSON, noto'g'ri struktura, mavjud bo'lmagan kategoriya yoki `level` bo'lsa, import
tasdiqlanmaydi va xatoli qatorlar ko'rsatiladi.

### XP va daraja

- To'g'ri bajarilsa, topshiriqning `xp` qiymati qo'shiladi, streak +1.
- Ketma-ket **5** ta muvaffaqiyatdan keyin daraja +1 (maksimum 10), streak nolga tushadi.
- Xato bo'lsa, topshiriq `failed` bo'ladi va streak nolga tushadi. Tuzatib, qayta tekshirish mumkin.
- Bir topshiriq uchun XP faqat bir marta beriladi.

## Loyiha tuzilmasi

```text
termina/
├── docker-compose.yml         # lokal: db + web (runserver)
├── docker-compose.prod.yml    # server: db + web (gunicorn) + caddy + backup
├── Dockerfile
├── docker/                    # entrypoint.sh, Caddyfile, backup.sh
├── docs/                      # REJA.md, FRONTEND.md
└── src/
    ├── config/                # settings, urls, wsgi
    ├── api/                   # REST qatlam: views, serializers, urls
    └── apps/
        ├── shell/             # TERMINAL YADROSI (Django'siz): vfs, lexer, parser, executor, buyruqlar
        ├── terminal/          # Workspace, CommandHistory, Django bilan bog'lovchi servislar
        ├── task/              # Profile, topshiriqlar, XP, seed_tasks
        └── assistant/         # AI chat modellari va provayderlar
```
