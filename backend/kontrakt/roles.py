"""Rollar va ko'rish huquqlari. Bot ham, sayt ham shu qoidalardan foydalanadi."""
from dataclasses import dataclass
from typing import Optional

ROLE_NAMES = {
    "student": "Talaba",
    "tutor": "Tyutor",
    "dean": "Dekan o'rinbosari",
    "dekan": "Dekan",
    "prorector": "Prorektor",
    "study_head": "O'quv ishlari boshqarmasi boshlig'i",
    "auditor": "Bosh auditor",
    "accountant": "Buxgalter",
    "admin": "Administrator",
}

# staff.role uchun ruxsat etilgan qiymatlar (yangi rol qo'shilsa — shu yerga va db.SCHEMA ga)
STAFF_ROLES = ("admin", "prorector", "study_head", "auditor", "dekan", "dean", "tutor", "accountant")

# Barcha fakultetlarni ko'radigan rahbariyat rollari (prorektor bilan bir xil huquq)
UNIVERSITY_ROLES = ("prorector", "study_head", "auditor")
LEADERS = ("dekan", "dean")                      # dekan va dekan o'rinbosari — o'z fakulteti rahbariyati
FACULTY_ROLES = LEADERS + ("accountant",)        # fakultet bo'yicha ko'radiganlar
ALL_FACULTIES = UNIVERSITY_ROLES                 # barcha fakultetlarni ko'radiganlar (prorektor va b.)


@dataclass
class Profile:
    tg_id: int
    jshshir: str
    phone: str
    role: Optional[str]  # student / tutor / dean / accountant / None (bazadan o'chirilgan)
    full_name: str
    faculty_id: Optional[int]
    faculty_name: str


def can_view_student(profile, is_admin, s):
    """Talaba ma'lumotini ko'rish huquqi."""
    if is_admin:
        return True
    if not profile or not s:
        return False
    if profile.role == "tutor":
        return s["tutor_jshshir"] == profile.jshshir
    if profile.role in ALL_FACULTIES:
        return True
    if profile.role in FACULTY_ROLES:
        return s["faculty_id"] == profile.faculty_id
    if profile.role == "student":
        return s["jshshir"] == profile.jshshir
    return False


def can_view_faculty(profile, is_admin, fid):
    """Fakultet hisobotlarini ko'rish huquqi: admin va rahbariyat — hammasi, dekanat va buxgalter — o'ziniki."""
    if is_admin:
        return True
    if not profile:
        return False
    return profile.role in UNIVERSITY_ROLES or (profile.role in FACULTY_ROLES and profile.faculty_id == fid)
