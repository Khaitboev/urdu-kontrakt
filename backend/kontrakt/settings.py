"""Umumiy sozlamalar (muhit o'zgaruvchilaridan). .env faylini chaqiruvchi (bot yoki API) yuklaydi."""
import os

# Joriy o'quv yili: barcha hisobotlar shu yil bo'yicha
ACADEMIC_YEAR = os.getenv("ACADEMIC_YEAR", "2026-2027")
REPORT_YEAR = ACADEMIC_YEAR
DB_PATH = os.getenv("DB_PATH", "kontrakt.db")
