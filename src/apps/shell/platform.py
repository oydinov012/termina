"""Platforma interfeysi.

Shell topshiriqlar, profil, tarix va sozlamalar bilan faqat shu interfeys
orqali ishlaydi. Django qatlami uni apps/terminal/platform.py da amalga oshiradi,
testlar esa xotiradagi oddiy versiyadan foydalanadi.
"""

from dataclasses import dataclass


@dataclass
class TaskInfo:
    id: int
    title: str
    description: str
    target: dict
    status: str
    xp: int
    expected_output: str = None


class Platform:
    # --- tarix ---
    def history(self, limit):
        """[(raqam, qator), ...] eskisidan yangisiga."""
        raise NotImplementedError

    def clear_history(self):
        raise NotImplementedError

    def last_output(self):
        """Oxirgi bajarilgan buyruqning stdout'i (tarixdan) yoki None."""
        raise NotImplementedError

    # --- topshiriqlar ---
    def list_tasks(self):
        raise NotImplementedError

    def new_task(self):
        raise NotImplementedError

    def get_task(self, task_id):
        raise NotImplementedError

    def start_task(self, task_id):
        raise NotImplementedError

    def finish_check(self, task_id, ok):
        """Natijani saqlaydi. {"xp_gained", "xp", "level", "streak", "level_up"} qaytaradi."""
        raise NotImplementedError

    # --- profil va sozlamalar ---
    def profile(self):
        raise NotImplementedError

    def get_settings(self):
        raise NotImplementedError

    def update_settings(self, values):
        raise NotImplementedError

    def reset_settings(self):
        raise NotImplementedError

    def set_full_name(self, first_name, last_name):
        raise NotImplementedError

    def request_email_change(self, email):
        """Tasdiqlash xatini yuboradi va foydalanuvchiga ko'rsatiladigan matnni qaytaradi."""
        raise NotImplementedError
