# urdu-kontrakt

Urganch davlat universiteti kontrakt hisobi tizimi: xodimlar uchun sayt va talabalar uchun Telegram bot.

HEMIS (talaba ma'lumotlari) va Billing (shartnoma va to'lovlar) asosiy manba bo'lib qoladi. Tizim ulardan ma'lumotni xodim sessiyasi orqali o'qiydi, o'z bazasida hisob-kitob qiladi va Google Sheets o'rnini egallaydi.

## Tuzilma

| Papka | Nima | Holati |
| --- | --- | --- |
| `bot/` | urdu_kontrakt_bot (aiogram 3, SQLite). Hozircha Sheets'dan o'qiydi | Ishlab turgan versiya |
| `backend/` | Umumiy yadro `kontrakt`: baza, rollar, hisob-kitob, hisobotlar. Keyin ustiga API (FastAPI) | Yadro ajratildi, bot undan foydalanadi |
| `integrations/` | HEMIS va Billing'dan xodim sessiyasi orqali o'qish (Playwright) | Rejada |
| `web/` | Xodimlar uchun sayt (rahbariyat, dekanat, tyutor, buxgalteriya) | Rejada |

## Ish tartibi

1. Botning hisob-kitob, rol va hisobot qismlarini `backend/` ga ajratish.
2. HEMIS va Billing integratsiyasi, Sheets'dan bir martalik import.
3. Xodimlar sayti.
4. Botni yangi bazaga ulash, Sheets bilan parallel tekshirish, so'ng Sheets'ni arxivga o'tkazish.

## Maxfiylik

Bot tokeni, `service_account.json`, `.env`, baza fayllari, HEMIS/Billing sessiyalari va talabalar haqidagi Excel fayllar repozitoriyga qo'shilmaydi (`.gitignore`).
