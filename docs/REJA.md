# Termina 2.0: VFS'ga o'tish rejasi

> Holati: **reja kelishilgan, kod hali yozilmagan.**
> Har bir bosqich boshlanishidan oldin tasdiq olinadi.
> Sana: 2026-12-10

---

## 1. Maqsad

Brauzerda Linux terminalini mashq qilish platformasi, unda:

- **resurs kam sarflanadi:** haqiqiy disk, Celery va har bir foydalanuvchiga alohida konteyner yo'q;
- **xavfsiz bo'ladi:** foydalanuvchi haqiqiy fayl tizimiga umuman tegmaydi;
- **haqiqiy Linux hissi bo'ladi:** flaglar, pipe, yo'naltirishlar, ruxsatlar va bash'dagidek xato xabarlari;
- **yangi boshlovchiga qulay bo'ladi:** o'zbekcha izohlar, `man`, maslahatlar va jonli progress.

---

## 2. Kelishilgan qarorlar

| Mavzu | Qaror |
|---|---|
| Fayl tizimi | Virtual (VFS), JSON daraxt. Docker-sandbox rad etildi |
| Saqlash | PostgreSQL `JSONField`, Redis kesh hozircha yo'q |
| Daraxt formati | Tugunli: `type`, `content`, `mode`, `owner`, `mtime` |
| `/etc`, `/var` | Hammaga umumiy, faqat o'qiladi, kodda shablon sifatida turadi |
| Kvota | Fayl ≤ 100 KB, daraxt ≤ 1 MB, ≤ 500 tugun, chuqurlik ≤ 20 |
| Ruxsatlar | Egasi foydalanuvchi yoki root; `chmod` bor, `sudo` yo'q |
| Parser | O'z lekserimiz (`shlex` emas) |
| `grep` | Faqat oddiy satr qidiradi (ReDoS xavfi), regex keyinroq |
| Topshiriq buyruqlari | `task list / start / check / hint / info` |
| Tekshiruv | Sinxron, **Celery olib tashlanadi** |
| Profil | Terminal orqali: `passwd`, `chfn`, `termina ...`; username o'zgarmaydi |
| Email | O'zgarganda Django SMTP orqali tasdiqlanadi |
| Sozlamalar | Virtual `~/.terminarc` fayli, ma'lumot bazada saqlanadi |
| Interaktiv rejim | Faqat `passwd` uchun |
| AI yordamchi | Hozir faqat UI (vaqtinchalik javob). Buyruq bajara olmaydi, foydalanuvchi ma'lumotlarini ko'rmaydi |
| Mavjud ma'lumotlar | Faqat test ma'lumotlari, o'chiriladi. Migratsiyalar noldan boshlanadi |
| Frontend | Keyingi bosqichda |

---

## 3. Arxitektura

```
Brauzer (xterm.js, dashboard, AI chat)
        │  HTTPS + JWT
        ▼
Caddy (HTTPS, reverse proxy)
        ▼
Django + DRF (gunicorn)
 ├── api/            ← yupqa qatlam: view, serializer
 ├── apps/shell/     ← TERMINAL YADROSI (Django'ga bog'liq emas)
 ├── apps/task/      ← topshiriqlar, tekshiruv, XP
 ├── apps/terminal/  ← Workspace modeli, CommandHistory
 └── apps/assistant/ ← AI chat (hozircha stub)
        ▼
PostgreSQL
```

### `apps/shell/` tuzilishi

```
apps/shell/
├── vfs.py         ← daraxt, yo'llar, qatlamlar, ruxsatlar, kvota, write_file()
├── system_fs.py   ← /etc, /var shabloni (faqat o'qiladi)
├── lexer.py       ← matn → tokenlar
├── parser.py      ← tokenlar → AST
├── expand.py      ← ~, $VAR, glob
├── executor.py    ← pipe, && || ;, > >> <
├── flags.py       ← umumiy flag tahlilchisi (-rf, --, --long)
├── registry.py    ← buyruqlar reyestri (nom, tavsif, flaglar, misollar)
└── commands/      ← har bir buyruq alohida faylda
```

**Asosiy tamoyil:** `apps/shell` oddiy Python'da yoziladi. U daraxtni qabul qiladi va
o'zgargan daraxt bilan natijani qaytaradi. Baza, Django va tarmoqni bilmaydi.
Shuning uchun uni millisekundlarda ishlaydigan oddiy unit testlar bilan to'liq qoplash mumkin.

---

## 4. VFS

### 4.1. Tugun formati

```json
{
  "type": "dir", "mode": 493, "owner": "ilyos", "mtime": 1733800000,
  "children": {
    "a.txt": {"type": "file", "content": "salom", "mode": 420, "owner": "ilyos", "mtime": 1733800000}
  }
}
```

- `mode` son sifatida saqlanadi (`420` = `0o644`, `493` = `0o755`)
- Standart qiymatlar: fayl `644`, papka `755` (`umask 022`)

### 4.2. Qatlamlar

| Qatlam | Yo'llar | Qayerda | Yozish |
|---|---|---|---|
| Tizim | `/`, `/etc`, `/var` | kodda, hammaga bitta nusxa (~20–50 KB) | yo'q, egasi `root` |
| Foydalanuvchi | `/home/<user>`, `/tmp` | bazada, `Workspace.tree` | ha |

Boshlang'ich tizimda quyidagilar bo'ladi: `/etc/hostname`, `/etc/os-release`, `/etc/passwd`,
`/var/log/syslog` va `/var/log/nginx/access.log` (grep topshiriqlari uchun namuna loglar).

### 4.3. Ruxsatlar

- Fayl egasi foydalanuvchi bo'lsa **egasi** bitlari, `root` bo'lsa **boshqalar** bitlari tekshiriladi
- Barcha tekshiruvlar bitta `check_perm(node, "r"|"w"|"x")` funksiyasidan o'tadi

| Amal | Kerakli ruxsat |
|---|---|
| `cat`, `nano` bilan ochish | faylda `r` |
| `nano` bilan saqlash, `>` | faylda `w` |
| `ls papka` | papkada `r` |
| `cd papka` | papkada `x` |
| `touch`, `rm`, `mv` (yaratish, o'chirish) | ota papkada `w` + `x` |

### 4.4. Kvota

Barcha yozish amallari **bitta `write_file()` / `create_node()` funksiyasidan** o'tadi
(`touch`, `cp`, `mv`, `>`, `>>`, `nano`, `mkdir`). Kvota faqat shu yerda tekshiriladi.

- Fayl ≤ 100 KB (baytlarda hisoblanadi, belgilarda emas)
- Butun daraxt ≤ 1 MB, ≤ 500 tugun, chuqurlik ≤ 20
- `used_bytes` va `node_count` Workspace'da saqlanadi va har o'zgarishda yangilanadi

### 4.5. Maxsus holatlar

- `rm -rf /` → `rm: it is dangerous to operate recursively on '/'`
- Foydalanuvchi turgan papka o'chirilsa, keyingi buyruqda `~` ga qaytariladi
- `rm -r ~` → ichidagilar o'chadi, `/home/<user>` ning o'zi qoladi
- `sudo ...` → o'quv xabari chiqadi: *"Bu muhitda sudo yo'q…"*

---

## 5. Shell

### 5.1. Bosqichlar

```
matn → lekser → tokenlar → parser → AST → kengaytirish → bajarish
```

### 5.2. 1-versiyaga kiradigan imkoniyatlar

- Qo'shtirnoqlar: `'...'` (o'zgarmaydi), `"..."` ($VAR ochiladi), `\` bilan ekranlash
- Operatorlar: `;` `&&` `||` `|` `>` `>>` `<`
- Izoh: `#`
- Kengaytirish (shu tartibda): `~` → `$HOME` `$USER` `$PWD` → glob (`*` `?` `[abc]`)
- Qo'shtirnoq ichidagi so'z glob'da ochilmaydi. Hech narsa topilmasa, so'zning o'zi qoladi

### 5.3. AST

```
Ro'yxat (; && ||)
 └── Pipeline (|)
      └── Buyruq: argv + yo'naltirishlar
```

### 5.4. Buyruq shartnomasi

```
buyruq(ctx, args, stdin) → (stdout, stderr, exit_code)
```

- `|`: oldingi `stdout` keyingisining `stdin` iga beriladi
- `&&` / `||`: `exit_code` ga qarab keyingi buyruq bajariladi yoki o'tkazib yuboriladi
- Noma'lum buyruq: `bash: foo: command not found`, exit code 127

### 5.5. Cheklovlar

- Qator uzunligi ≤ 500 belgi
- Bitta qatorda ≤ 10 ta buyruq
- Har bir `stdout` ≤ 64 KB

### 5.6. 1-versiyaga kirmaydi

`$(...)`, backtick, `if`/`for`/`while`, funksiyalar, `&`, `2>&1`, `!!`, `export`.

### 5.7. Xato xabarlari

Xato xabarlari bash'dagidek inglizcha chiqadi, `hints=on` bo'lsa ostida o'zbekcha izoh beriladi:

```
mkdir: cannot create directory 'src': File exists
  💡 Bu nomdagi papka allaqachon bor
```

---

## 6. Buyruqlar (1-versiya, ~30 ta)

| Guruh | Buyruqlar va flaglar |
|---|---|
| Navigatsiya | `pwd`; `cd` (`~`, `-`, `..`, absolyut yo'l); `ls -l -a -h -R -1`; `tree -a -L` |
| Fayllar | `mkdir -p -v`; `rmdir`; `touch` (mavjud faylda faqat `mtime` yangilanadi); `rm -r -f -v`; `cp -r -v`; `mv -v`; `cat -n`; `nano` |
| Matn | `echo -n -e`; `head -n`; `tail -n`; `wc -l -w -c`; `grep -i -n -v -r -c` (oddiy satr); `sort -r -n`; `uniq -c` |
| Qidiruv | `find -name -type` |
| Ruxsatlar | `chmod` (raqamli va simvolli, `-R`) |
| Tizim | `whoami`, `id`, `hostname`, `date`, `history`, `clear` |
| Yordam | `help`, `man <buyruq>` (o'zbekcha) |
| Topshiriq | `task list`, `task start <id>`, `task check`, `task hint`, `task info` |
| Profil | `passwd`, `chfn`, `termina profile`, `termina email`, `termina config set/list`, `termina account delete` |

Har bir buyruq `registry.py` da ro'yxatdan o'tadi: nomi, tavsifi, flaglari va misollari bilan.
Shu bitta manbadan `man`, `help`, Tab bilan avtoto'ldirish va AI uchun buyruqlar ro'yxati olinadi.

`start` va `check` eski nom (alias) sifatida bir muddat ishlab turadi.

---

## 7. Topshiriqlar va tekshiruv

- `task start <id>` topshiriq papkasini yaratadi va foydalanuvchini shu papkaga o'tkazadi
- `task check` **sinxron** ishlaydi, natija shu javobning o'zida keladi (polling yo'q)
- `TaskChecker` `True`/`False` emas, quyidagi natijani qaytaradi:

```json
{"ok": false, "done": 3, "total": 5,
 "missing": ["loyiha/src", "loyiha/readme.txt (mazmuni farq qiladi)"]}
```

Bu natija jonli progress ("3/5 bajarildi") va `task hint` uchun ishlatiladi.

- `target_structure` oddiy formatda qoladi (`"nom": "matn" | null | {}`)
- Qo'shimcha ixtiyoriy shart: ruxsat. Masalan, `{"skript.sh": {"content": null, "mode": "755"}}`
- `expected_output`: buyruq natijasini tekshirish (modelda maydon bor, endi ishlatiladi)
- XP va daraja mantig'i (`ProgressManager`) o'zgarmaydi

---

## 8. Profil va sozlamalar

### 8.1. `passwd` (yagona interaktiv buyruq)

1. Joriy parol, yangi parol va uning takrori so'raladi
2. Parol **buyruq qatorida emas, alohida so'rovda** yuboriladi va tarixga, loglarga hamda AI'ga tushmaydi
3. Frontend kiritilgan belgilarni ko'rsatmaydi
4. Qattiqroq throttle: daqiqasiga 3 urinish
5. Muvaffaqiyatli o'zgartirilgandan keyin boshqa qurilmalardagi tokenlar bekor qilinadi
6. Pipe va `&&` ichida ishlamaydi

### 8.2. Email

`termina email yangi@mail.uz` → tasdiqlash xati yuboriladi (Django SMTP) → havola bosilgach email yangilanadi.

### 8.3. `~/.terminarc`

```
theme=dark
font_size=14
lang=uz
hints=on
prompt_color=green
```

- Ma'lumot `Profile.settings` (JSONField) da saqlanadi, fayl esa **virtual**
- `cat` qilinganda bazadagi qiymatlardan hosil qilinadi
- `nano` bilan saqlanganda tahlil qilinib tekshiriladi va bazaga yoziladi
- Noto'g'ri qiymat: `.terminarc:2: theme: noma'lum qiymat 'qizil' (mumkin: dark, light)`
- `rm ~/.terminarc` qilinsa, standart sozlamalarga qaytiladi

---

## 9. Buyruqlar tarixi

```
CommandHistory: user, task (ixtiyoriy), line, cwd, exit_code,
                stdout (≤ 500 belgi), stderr (≤ 500 belgi), duration_ms, created_at
Indeks: (user, -created_at)
```

- Bitta qatorga bitta yozuv. Xato bilan tugagan buyruqlar ham yoziladi
- **Yozilmaydi:** bo'sh qatorlar, bo'shliq bilan boshlangan qatorlar (`ignorespace`), `passwd` kiritishlari, nano fayl mazmuni
- `history`, `history <n>`, `history -c`
- Har bir foydalanuvchiga oxirgi 1000 ta yozuv saqlanadi. Tozalash yozish paytida bajariladi, cron kerak emas
- Frontend terminal ochilganda oxirgi 100 ta buyruqni yuklaydi, ↑/↓ brauzerning o'zida ishlaydi

---

## 10. AI yordamchi (tayyorgarlik)

- **Hozir:** UI to'liq ishlaydi, backend vaqtinchalik javob qaytaradi
- **AI faqat suhbatlashadi:** buyruq bajara olmaydi, foydalanuvchining fayllari, tarixi va topshiriq holatini ko'rmaydi
- AI'ga beriladigan yagona ma'lumot: platforma buyruqlari ro'yxati (reyestrdan, shaxsiy ma'lumot emas)

```
ChatSession: user, created_at
ChatMessage: session, role (user/assistant), content, tokens, model, created_at

POST /api/assistant/messages              {session_id, message}
GET  /api/assistant/sessions/<id>/messages
```

- `AssistantService` interfeysi: hozir `StubProvider`, keyin haqiqiy provayder. Sozlamasi `.env` da: `ASSISTANT_PROVIDER=stub`
- Javob oqim ko'rinishida (SSE) keladi. Frontend shunga hozirdan tayyorlanadi
- `Profile` da kunlik AI limiti maydoni bo'ladi

---

## 11. Baza va so'rov tartibi

### 11.1. Modellar

| Model | Maydonlar |
|---|---|
| `Workspace` | user (1:1), tree (JSON), cwd, used_bytes, node_count, updated_at |
| `Profile` | mavjud maydonlar + settings (JSON) + ai_daily_limit |
| `TaskCategory` | o'zgarishsiz |
| `TaskTemplate` | + expected_output ishlatiladi |
| `Task` | `check_job_id` olib tashlanadi |
| `CommandHistory` | 9-bo'limdagi tuzilma |
| `ChatSession`, `ChatMessage` | 10-bo'limdagi tuzilma |
| `EmailChangeRequest` | user, new_email, token, expires_at |

### 11.2. Har bir so'rovda bajariladigan qadamlar

```
1. JWT tekshiruvi
2. transaction.atomic()
3. Workspace.objects.select_for_update().get(user=...)
4. tree va cwd → VFS obyekti
5. apps/shell buyruqni xotirada bajaradi
6. Daraxt o'zgargan bo'lsa → UPDATE (tree, cwd, used_bytes, node_count)
7. CommandHistory → INSERT
8. task check bo'lsa → Task va Profile shu tranzaksiyada yangilanadi
9. COMMIT → javob qaytadi
```

- Qulf bitta foydalanuvchining ikki oynasidan kelgan so'rovlarda o'zgarishlar yo'qolishining oldini oladi
- Xato chiqsa, hamma narsa orqaga qaytariladi (yarim saqlangan holat bo'lmaydi)
- Lokal muhitda ham PostgreSQL ishlatiladi, chunki SQLite'da `select_for_update` ishlamaydi

### 11.3. Migratsiyalar

Test ma'lumotlari bo'lgani uchun ular noldan boshlanadi:
baza o'chiriladi → `migrations/0*.py` o'chiriladi → `makemigrations` → `migrate` →
`createsuperuser` → topshiriqlar admin'dagi Import orqali qayta yuklanadi.

---

## 12. Eski koddan o'tish

| Qoladi | Noldan yoziladi | O'chiriladi |
|---|---|---|
| `config/settings.py` (tozalanadi) | `utils/funksion.py` → `apps/shell/` | `config/celery.py` |
| JWT, ro'yxatdan o'tish, profil API | `api/views/terminal_view.py` | `apps/utils/tasks.py` |
| `Profile`, `TaskCategory`, `TaskTemplate` | `Workspace` modeli | `api/views/signals_view.py` |
| `Task` (kichik o'zgarish bilan) | `terminal/signals.py` | `celery`, `redis` paketlari |
| `TaskEngine.generate`, `ProgressManager` | `TaskChecker` | `workspaces/` papkasi |
| Admin, import-export | `CommandHistory` | bo'sh `apps/users` ilovasi |
| `templates/terminal_help.html` | | ildizdagi bo'sh `terminal` fayli, `print()` qoldiqlari |

---

## 13. Docker va deploy

### 13.1. Xizmatlar

Celery olib tashlangach, Redis ham kerak bo'lmaydi. Throttling uchun Django'ning
`DatabaseCache` keshi ishlatiladi (u gunicorn worker'lari o'rtasida umumiy bo'ladi).

| Xizmat | Vazifasi |
|---|---|
| `db` | PostgreSQL 16 |
| `web` | Django + gunicorn |
| `caddy` | HTTPS (Let's Encrypt sertifikati avtomatik olinadi), reverse proxy |

Eski 4 ta konteyner (db, redis, web, celery) o'rniga **3 ta** bo'ladi, ulardan biri yengil proxy.

### 13.2. Fayllar

```
Dockerfile                 ← production uchun: root bo'lmagan foydalanuvchi, kod image ichida
docker-compose.yml         ← lokal ishlab chiqish (kod papkasi ulanadi, DEBUG=True)
docker-compose.prod.yml    ← server (kod papkasi ulanmaydi, Caddy, restart siyosati)
Caddyfile
entrypoint.sh              ← DB ni kutish → migrate → collectstatic → gunicorn
src/.env.example           ← barcha o'zgaruvchilar
```

### 13.3. Production talablari

- Kod image ichida bo'ladi, `./src:/app` faqat lokal muhitda ulanadi
- Konteyner ichida root bo'lmagan foydalanuvchi ishlaydi
- PostgreSQL porti tashqariga ochilmaydi, faqat Caddy'ning 80 va 443 portlari ochiq bo'ladi
- `DEBUG=False`, `SECURE_SSL_REDIRECT=True`, HSTS yoqiladi
- Statik fayllar WhiteNoise orqali beriladi (hozirgidek)
- Healthcheck, `restart: unless-stopped` va loglar hajmiga cheklov qo'yiladi
- **Backup:** `pg_dump` har kuni, oxirgi 7 kunlik nusxa saqlanadi

### 13.4. Yangi `.env` o'zgaruvchilari

```
EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS, DEFAULT_FROM_EMAIL
ASSISTANT_PROVIDER=stub
DOMAIN=termina.example.uz
```

### 13.5. Serverga deploy qilish tartibi

```bash
# serverda bir marta
apt install docker.io docker-compose-v2      # yoki Docker'ning rasmiy skripti
git clone <repo> && cd termina
cp src/.env.example src/.env && nano src/.env
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser

# har bir yangilanishda
git pull && docker compose -f docker-compose.prod.yml up -d --build
```

Domenning DNS `A` yozuvi server IP manziliga yo'naltirilgan bo'lishi kerak. Caddy sertifikatni o'zi oladi.

### 13.6. Keyinroq

- ASGI (`uvicorn` worker'lari): AI chat SSE oqimi uchun
- GitHub Actions: testlar va avtomatik deploy

---

## 14. Bosqichlar

Har bir bosqich boshlanishidan oldin tasdiq so'raladi.

- [ ] **0. Tayyorgarlik:** yangi branch, `docs/REJA.md`
- [ ] **1. VFS:** `vfs.py`, `system_fs.py`, ruxsatlar, kvota va testlar
- [ ] **2. Shell:** lekser, parser, kengaytirish, executor, flaglar va testlar
- [ ] **3. Buyruqlar:** ~30 ta buyruq, reyestr, `man` sahifalari va testlar
- [ ] **4. Django integratsiyasi:** modellar, toza migratsiyalar, terminal view, tranzaksiya
- [ ] **5. Topshiriqlar:** `TaskChecker` (farqlar ro'yxati bilan), `task ...` buyruqlari, sinxron tekshiruv
- [ ] **6. Profil:** `passwd`, `chfn`, `termina ...`, `.terminarc`, SMTP orqali email tasdiqlash
- [ ] **7. Tarix:** `CommandHistory`, `history` buyrug'i
- [ ] **8. AI chat:** modellar, API, `StubProvider`
- [ ] **9. Tozalash:** Celery, Redis, eski kod va `workspaces/` o'chiriladi
- [ ] **10. Docker va deploy:** prod Dockerfile, compose, Caddy, backup, README
- [ ] **11. Frontend:** alohida bosqich

---

## 15. Ochiq savollar

1. **Server:** RAM va CPU qancha? Gunicorn worker'lari soni shunga qarab tanlanadi.
2. **Domen** bormi? Caddy HTTPS uchun domen kerak.
3. **SMTP provayderi:** Gmail, Yandex yoki boshqasi?
4. **Topshiriq papkasi nomi:** taklif `~/tasks/<id>/`. Hozir `task_<id>_papkasi`.
5. **ASGI'ga hozirdan o'tamizmi?** Bu keyinchalik AI chat uchun qayta sozlashga hojat qoldirmaydi.
