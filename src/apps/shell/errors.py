"""Xatolar va ularning bash'dagi matnlari hamda o'zbekcha izohlari."""

# Linux'dagi strerror() matnlari: foydalanuvchi keyin haqiqiy tizimda ularni taniydi
MESSAGES = {
    "ENOENT": "No such file or directory",
    "EEXIST": "File exists",
    "ENOTDIR": "Not a directory",
    "EISDIR": "Is a directory",
    "EACCES": "Permission denied",
    "EPERM": "Operation not permitted",
    "ENOTEMPTY": "Directory not empty",
    "EDQUOT": "Disk quota exceeded",
    "EFBIG": "File too large",
    "EINVAL": "Invalid argument",
    "ENAMETOOLONG": "File name too long",
}

# hints=on bo'lsa, xato ostida chiqadigan o'zbekcha izohlar
HINTS = {
    "ENOENT": "Bunday fayl yoki papka yo'q. Nomini tekshiring yoki `ls` bilan qarang",
    "EEXIST": "Bu nomdagi fayl yoki papka allaqachon bor",
    "ENOTDIR": "Yo'l ichida papka emas, fayl turibdi",
    "EISDIR": "Bu papka. Papkalar uchun `-r` flagi yoki `rmdir` kerak",
    "EACCES": "Ruxsat yo'q. Ruxsatlarni `ls -l` bilan tekshiring",
    "EPERM": "Bu amalni faqat fayl egasi bajara oladi",
    "ENOTEMPTY": "Papka bo'sh emas. Ichidagilari bilan o'chirish uchun: rm -r",
    "EDQUOT": "Joy limiti tugadi (1 MB yoki 500 ta obyekt). Keraksiz fayllarni o'chiring",
    "EFBIG": "Bitta fayl 100 KB dan oshmasligi kerak",
    "EINVAL": "Noto'g'ri argument",
    "ENAMETOOLONG": "Nom yoki yo'l juda uzun",
    "USAGE": "Buyruqdan foydalanish: man {name}",
    "NOTFOUND": "Bunday buyruq yo'q. Mavjud buyruqlar ro'yxati: help",
}


class FSError(Exception):
    """Fayl tizimi xatosi. `code` errno nomi, masalan ENOENT."""

    def __init__(self, code, message=None):
        self.code = code
        self.message = message or MESSAGES.get(code, code)
        super().__init__(self.message)


class UsageError(Exception):
    """Buyruq noto'g'ri ishlatildi (noma'lum flag, argument yetishmaydi)."""


class ShellSyntaxError(Exception):
    """Buyruq qatorini tahlil qilishdagi xato."""


class PlatformError(Exception):
    """Platforma (topshiriqlar, profil) xatosi: matni foydalanuvchiga ko'rsatiladi."""
