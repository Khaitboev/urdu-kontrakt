"""Rollar va ko'rish/tahrirlash doirasi.

Har bir foydalanuvchida:
  role             — quyidagi ROLES kalitlaridan biri
  read_faculties   — dekan / o'rinbosar ko'radigan fakultetlar (vergul bilan)
  write_faculties  — buxgalter tahrirlay oladigan fakultetlar (vergul bilan)
Tyutor faqat o'ziga biriktirilgan talabalarni ko'radi (students.tutor_id).
"""

ROLES = {
    "admin": {"name": "Administrator", "read": "all", "write": "all", "manage": True},
    "chief": {"name": "Bosh buxgalter", "read": "all", "write": "all", "manage": False},
    "accountant": {"name": "Buxgalter", "read": "all", "write": "faculties", "manage": False},
    "rector": {"name": "Rahbariyat", "read": "all", "write": "none", "manage": False},
    "academic": {"name": "O‘quv boshqarma", "read": "all", "write": "none", "manage": False},
    "dean": {"name": "Dekan", "read": "faculties", "write": "none", "manage": False},
    "deputy": {"name": "Dekan o‘rinbosari", "read": "faculties", "write": "none", "manage": False},
    "tutor": {"name": "Tyutor", "read": "tutor", "write": "none", "manage": False},
}


def split(v: str):
    return [x.strip() for x in (v or "").split(",") if x.strip()]


class Scope:
    def __init__(self, user):
        self.user = user
        self.role = ROLES[user["role"]]
        self.read_fac = set(split(user["read_faculties"]))
        self.write_fac = set(split(user["write_faculties"]))

    @property
    def manage(self):
        return self.role["manage"]

    @property
    def can_import(self):
        return self.role["write"] == "all"

    def can_read(self, s) -> bool:
        r = self.role["read"]
        if r == "all":
            return True
        if r == "faculties":
            return s["faculty"] in self.read_fac
        if r == "tutor":
            return s["tutor_id"] == self.user["id"]
        return False

    def can_write_faculty(self, faculty: str) -> bool:
        w = self.role["write"]
        if w == "all":
            return True
        if w == "faculties":
            return faculty in self.write_fac
        return False

    def can_write(self, s) -> bool:
        return bool(s) and self.can_read(s) and self.can_write_faculty(s["faculty"])

    def any_write(self) -> bool:
        return self.role["write"] == "all" or (self.role["write"] == "faculties" and bool(self.write_fac))

    def describe(self) -> str:
        r, w = self.role["read"], self.role["write"]
        if r == "all" and w == "all":
            return "Barcha fakultetlar"
        if r == "all" and w == "faculties":
            return "Barchasini ko‘rish · " + (", ".join(sorted(self.write_fac)) or "tahrir yo‘q") + " tahriri"
        if r == "all":
            return "Barcha fakultetlar"
        if r == "faculties":
            return "Faqat " + (", ".join(sorted(self.read_fac)) or "—")
        return "Biriktirilgan talabalar"
