# backend — umumiy yadro

`kontrakt` paketi botdan ajratilgan hisob-kitob, rollar, baza va hisobotlarni saqlaydi. Telegram bot (`bot/`) hozir shu paketdan foydalanadi; keyingi bosqichda xodimlar sayti uchun API (FastAPI) ham shu paket ustiga quriladi. Paket aiogram, Telegram va Google Sheets'ga bog'liq emas.

| Modul | Nima qiladi |
| --- | --- |
| `kontrakt/settings.py` | `ACADEMIC_YEAR`, `DB_PATH` (muhit o'zgaruvchilaridan) |
| `kontrakt/roles.py` | Rollar, rol guruhlari, `can_view_student`, `can_view_faculty` |
| `kontrakt/calc.py` | Hisob qoidalari: to'lovlar avval o'tgan yillar qarzini yopadi, joriy yil qarzi, 25/50/75/100% ro'yxatlari, jamlanma ko'rsatkichlar |
| `kontrakt/db.py` | SQLite sxemasi, migratsiyalar va so'rovlar |
| `kontrakt/reports/debtors.py` | 25/50/75/100% qarzdorlar ro'yxati (PDF, Excel) |
| `kontrakt/reports/payments.py` | Kunlik kontrakt to'lovlari fakultetlar kesimida (matn, Excel) |
| `kontrakt/reports/student_statement.py` | Talaba ma'lumotnomasi (PDF) |

## Testlar

```
pip install -r backend/requirements.txt pytest
python -m pytest backend/tests
```
