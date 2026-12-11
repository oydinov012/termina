# Frontend uchun API (Termina 2.0)

Bu hujjat `front-termianl` loyihasini yangi backend'ga moslashtirish uchun.
Barcha so'rovlarda `Authorization: Bearer <access>` header'i bo'ladi (ro'yxatdan o'tish,
login va email tasdiqlashdan tashqari). To'liq sxema: `/api/docs/`.

## 1. Hozirgi frontend deploy'dan keyin ishlaydimi?

Asosiy qismi ishlaydi, chunki backend eski formatni ham qo'llab-quvvatlaydi:

| Joy | Holat |
|---|---|
| `POST /terminal/` → `output`, `current_path`, `structure` | ✅ ishlaydi (`output` matn, ranglarsiz) |
| `nano` ochish → `result.content` | ✅ ishlaydi |
| `POST /terminal/ {type: "nano_save", path, content}` | ✅ ishlaydi |
| `check` | ✅ natija darhol `output` da keladi. `check_queued` va `celery_task_id` endi yo'q, polling kodi shunchaki ishga tushmaydi |
| `GET /task/`, `GET /api/profile/`, login, register, refresh | ✅ o'zgarmagan |
| `PATCH /api/profile1/` | ⚠️ `username` va `email` endi o'zgarmaydi (e'tiborsiz qoldiriladi). Faqat `first_name`, `last_name` |
| `DELETE /api/profile1/` | ❌ endi body talab qiladi: `{"username", "password"}`. Busiz 400 qaytadi |
| `GET /api/task-status/<id>/` | ❌ o'chirilgan (Celery yo'q). Kerak ham emas |
| `help` | ⚠️ endi HTML emas, oddiy matn |

## 2. Terminal: `POST /terminal/`

So'rov:

```json
{ "command": "ls -la | grep txt", "color": true }
```

`color: true` bo'lsa, chiqishda ANSI ranglar bo'ladi (xterm.js ularni o'zi ko'rsatadi).
Oddiy `<pre>` ishlatilsa, `color` ni yubormang.

Javob:

```json
{
  "output": "a.txt\nb.txt\n",
  "chunks": [{"stream": "out", "text": "a.txt\nb.txt\n"}],
  "exit_code": 0,
  "events": [],
  "task_progress": {"task_id": 5, "done": 2, "total": 3, "ok": false},
  "cwd": "/home/ali/tasks/5",
  "current_path": "~/tasks/5",
  "prompt": "ali@termina:~/tasks/5$ ",
  "structure": ["a.txt", "b.txt"],
  "settings": {"theme": "light"}
}
```

- `chunks[].stream`: `out` (oddiy), `err` (qizil), `hint` (o'zbekcha maslahat, masalan sariq yoki kulrang).
- `task_progress`: foydalanuvchi faol topshiriq papkasida bo'lsa keladi, aks holda `null`. Progress bar uchun.
- `settings`: faqat sozlamalar o'zgarganda keladi (`termina config set`, `nano ~/.terminarc`).

### `events`: frontend bajarishi kerak bo'lgan amallar

| `type` | Maydonlar | Frontend nima qiladi |
|---|---|---|
| `clear` | — | Ekranni tozalaydi |
| `nano` | `path`, `display`, `content`, `exists`, `writable` | Muharrirni ochadi. `writable: false` bo'lsa pastda `[ File is unwritable ]` |
| `password_prompt` | `purpose: "passwd"`, `fields` | Parol oynasini ochadi (3-bo'lim) |
| `confirm_delete_account` | — | Hisobni o'chirish oynasini ochadi (username + parol) |
| `task_started` | `task_id` | Topshiriq panelini yangilaydi |
| `task_result` | `task_id`, `ok`, `done`, `total`, `missing`, `xp_gained`, `xp`, `level`, `streak`, `level_up` | Natija, XP animatsiyasi, profilni yangilash |
| `history_cleared` | — | ↑/↓ tarixini tozalaydi |

## 3. Nano va parol

**Saqlash (Ctrl+O):** `POST /terminal/nano/`

```json
{ "path": "/home/ali/a.txt", "content": "salom" }
```

`path` uchun `nano` hodisasidagi `path` ni yuboring. Xato bo'lsa 400 qaytadi:
`{"detail": "[ Error writing ...: Permission denied ]"}`. Bu matnni nano'ning pastki qatorida ko'rsating.

**Parol (`passwd`):** `POST /api/auth/password/`

```json
{ "current_password": "...", "new_password": "...", "new_password_confirm": "..." }
```

Muvaffaqiyatli bo'lsa, javobda **yangi** `access` va `refresh` keladi. Ularni saqlang, chunki eski tokenlar endi ishlamaydi.
Kiritilgan belgilarni ekranda ko'rsatmang (haqiqiy Linux'dagidek). Daqiqasiga 3 urinish.

**Hisobni o'chirish:** `DELETE /api/profile1/` body bilan: `{"username": "...", "password": "..."}`.

## 4. Qulayliklar

| Endpoint | Vazifasi |
|---|---|
| `GET /terminal/history/?limit=100` | `{"lines": [...]}`: terminal ochilganda ↑/↓ uchun bir marta yuklanadi |
| `GET /terminal/complete/?line=cd lo` | `{"matches": ["loyiha/"]}`: Tab bosilganda |
| `GET /terminal/commands/` | Buyruqlar ro'yxati (nom, tavsif, misollar) |
| `GET /task/list/` | Foydalanuvchi topshiriqlari |
| `GET /api/settings/`, `PATCH /api/settings/` | `theme`, `font_size`, `lang`, `hints`, `prompt_color` |
| `GET /api/profile/` | `[{username, email, full_name, level, xp, success_streak, ..., settings}]` |

## 5. AI yordamchi (dashboard yonidagi chat)

`POST /api/assistant/messages/`

```json
{ "message": "ls -la nima qiladi?", "session_id": null, "stream": true }
```

`stream: true` bo'lsa, javob `text/event-stream` ko'rinishida keladi:

```text
event: start
data: {"session_id": 3}

event: delta
data: {"text": "Salom! "}

event: done
data: {"session_id": 3, "message_id": 12}
```

`EventSource` faqat GET qiladi, shuning uchun `fetch` + `response.body.getReader()` ishlating.
`stream: false` bo'lsa, oddiy JSON keladi: `{"session_id", "message": {"id", "role", "content", "created_at"}}`.

Kunlik limit tugasa, 429 qaytadi. Suhbatlar: `GET /api/assistant/sessions/`,
`GET|DELETE /api/assistant/sessions/<id>/messages/`.

Hozircha AI vaqtinchalik (stub) javob qaytaradi. Keyingi bosqichda provayder ulansa, frontend o'zgarmaydi.

## 6. Tavsiya etilgan o'zgarishlar tartibi

1. `Dashboard.tsx`: Celery polling (`checkTaskStatusWithPolling`) va `nano` uchun alohida mantiqni olib tashlash.
   Hammasi `events` orqali boshqariladi.
2. `api.ts`: `API_BASE_URL` ni `import.meta.env.VITE_API_URL` dan olish.
3. Terminal komponentini xterm.js'ga o'tkazish (`color: true`), prompt sifatida `prompt` maydonini ishlatish.
4. `task_progress` uchun progress bar, `task_result` uchun natija oynasi.
5. Parol va hisobni o'chirish oynalari, sozlamalar (`settings`) bo'yicha mavzu va shrift.
6. AI chat paneli.
