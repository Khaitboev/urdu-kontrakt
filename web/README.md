# UniContract — xodimlar sayti

v0.9 maketi («UniContract AI — Hisob-kitob va Billing») asosidagi ishlaydigan sayt: login, rollar, SQLite baza, Excel import, tahrir tarixi.

## Ishga tushirish (Windows)

1. Python 3.10+ o‘rnatilgan bo‘lsin (o‘rnatishda «Add python.exe to PATH» belgilansin).
2. `web\ishga_tushirish.bat` ni ikki marta bosing. Birinchi marta kutubxonalar o‘rnatiladi (internet kerak).
3. Brauzerda http://127.0.0.1:8000 ochiladi. Birinchi kirishda **administrator hisobi** yaratiladi.

Boshqa kompyuterlar (dekanatlar) lokal tarmoq orqali kirishi uchun: `ishga_tushirish.bat --lan`, so‘ng ular `http://<shu-kompyuter-IP>:8000` ga kiradi. Windows Firewall 8000-portga ruxsat so‘rashi mumkin.

Linux / macOS:

```bash
cd web
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python manage.py run
```

## Birinchi qadamlar

1. **Import** bo‘limida tartib bilan yuklang: Talabalar (HEMIS eksporti) → Shartnomalar reyestri → Billing DT-KT → To‘lovlar → Tyutorlar. Ustunlar sarlavha nomi bo‘yicha topiladi; talaba JSHSHIR (yoki HEMIS ID) bo‘yicha bog‘lanadi. Qayta yuklash xavfsiz: mavjud yozuvlar yangilanadi, o‘zgarishlar tarixga yoziladi.
2. **Foydalanuvchilar** bo‘limida xodimlarga hisob oching va rol bering.
3. Sinab ko‘rish uchun bo‘sh bazaga sun’iy ma’lumot: `venv\Scripts\python manage.py demo`.

## Rollar

| Rol | Ko‘radi | Tahrirlaydi |
| --- | --- | --- |
| Administrator | hammasi | hammasi, import, foydalanuvchilar |
| Bosh buxgalter | hammasi | hammasi, import |
| Buxgalter | hammasi | belgilangan fakultetlar |
| Rahbariyat, O‘quv boshqarma | hammasi | — |
| Dekan, Dekan o‘rinbosari | belgilangan fakultetlar | — |
| Tyutor | o‘ziga biriktirilgan talabalar | — |

Ruxsatlar serverda tekshiriladi: sahifa faqat foydalanuvchi ko‘rishi mumkin bo‘lgan talabalarni oladi.

## Buyruqlar (`web/` papkasidan)

| Buyruq | Nima qiladi |
| --- | --- |
| `python manage.py run [--lan] [--port=8000]` | saytni ishga tushiradi |
| `python manage.py create-user` | foydalanuvchi yaratadi (parol unutilsa ham) |
| `python manage.py reset-password` | parolni almashtiradi |
| `python manage.py backup` | bazani `data/backup/` ga nusxalaydi |
| `python manage.py demo` | bo‘sh bazaga sinov ma’lumotlari |
| `python manage.py yangi-yil [--tasdiqlash]` | yangi o‘quv yiliga o‘tish: avval nima bo‘lishini ko‘rsatadi, `--tasdiqlash` bilan bajaradi |
| `python manage.py inbox [--hozir]` | `data/kiruvchi/` dagi fayllarni bir marta import qiladi (`--hozir`: 10 soniya kutmasdan) |
| `python -m pytest tests` | testlar |

## Ma’lumotlar

- Baza: `web/data/unicontract.db` (SQLite). Repozitoriyga qo‘shilmaydi. Muntazam `backup` qiling.
- Sozlamalar: `web/.env` (namuna: `.env.example`) — o‘quv yili, universitet nomi, sessiya muddati.
- Hisob-kitob qoidalari bitta joyda — `app/calc.py` (brauzer uchun `static/calc.js`, ikkalasi `tests/calc_cases.json` bilan tekshiriladi). Qoida o‘zgarsa, avval shu misollarni yangilang. Qoidalar v0.9 maketidagi bilan bir xil: jami shartnoma = avvalgi 4 yil + joriy yil; jami to‘lov = avvalgi yillarda to‘langan + joriy va avvalgi yil to‘lovlari; Billing qoldig‘i = DT − KT + shartnoma + qaytarilgan − to‘langan (KT).

## Xavfsizlik: kirishlar jurnali va bloklash

- Har bir kirish, chiqish, noto‘g‘ri parol va bloklash «Foydalanuvchilar» sahifasidagi «Kirishlar jurnali»da ko‘rinadi (sana, login, kompyuter IP manzili). Har bir foydalanuvchining oxirgi kirish vaqti ham ko‘rsatiladi.
- Ketma-ket 5 marta noto‘g‘ri paroldan keyin login 15 daqiqaga bloklanadi; bu vaqtda to‘g‘ri parol ham qabul qilinmaydi. Administrator «Blokdan chiqarish» tugmasi bilan yoki `manage.py reset-password` bilan darhol ochadi.
- Bitta kompyuterdan (IP) 15 daqiqada 20 ta noto‘g‘ri urinish bo‘lsa, o‘sha kompyuter ham vaqtincha bloklanadi (saytning o‘z kompyuteri bundan mustasno).
- Sozlamalar (`web/.env`): `UNICONTRACT_LOGIN_MAX_FAILS`, `UNICONTRACT_LOCK_MINUTES`, `UNICONTRACT_IP_MAX_FAILS`.

## Yangi o‘quv yiliga o‘tish

1. `python manage.py yangi-yil` — o‘zgartirmasdan ko‘rsatadi: nechta shartnoma o‘tadi, qancha qarz va ortiqcha to‘lov ko‘chadi.
2. `python manage.py yangi-yil --tasdiqlash` — avval bazaning nusxasini oladi, so‘ng har bir shartnomadan yangi yil shartnomasini yaratadi:
   - avvalgi 4 yil ustunlari bir yilga suriladi (joriy yil summasi «avvalgi yillar»ga o‘tadi);
   - yil oxiridagi jami qarz «Avvalgi yil boshlang‘ich qarzi» bo‘ladi (ortiqcha to‘lov — manfiy);
   - yangi yil summasi 0, shartnoma «Summa aniqlanmagan» ro‘yxatida turadi — shartnomalar importi bilan to‘ldiriladi.
   - Talabaning jami qarzi o‘tishdan oldin va keyin bir xil. Eski yil shartnoma va to‘lovlari o‘chirilmaydi.
3. Buyruq `web/.env` dagi `UNICONTRACT_YEAR_START` va `bot/.env` dagi `ACADEMIC_YEAR` ni o‘zi yangilaydi. Keyin sayt va botni qayta ishga tushiring.

## Billing eksportlari (billing.edu.uz)

- «Тўлов шартномаси» (shartnomalar) fayli shartnomalar importi sifatida taniladi. Sana `12/17/2026` (oy/kun/yil) to‘g‘ri o‘qiladi. «Бекор килинди» holatidagi shartnoma o‘tkazilmaydi, summasi 0 bo‘lgan qo‘shimcha kelishuv asosiy shartnoma summasini o‘chirmaydi.
- To‘lovlar fayli to‘lovlar importi sifatida taniladi. JSHSHIR «Талаба Ф.И.Ш» ustunining boshidan olinadi. «Тўлов харакати» = «Қайтарилган» bo‘lsa summa manfiy (qaytarish) yoziladi, «Ҳолати» = «Рад этилган» bo‘lsa to‘lov «Noto‘g‘ri» bo‘ladi. «Тасдиқланган» buxgalter tekshiruvini o‘zgartirmaydi. To‘lov tizimi: Munis yoki UzASBO.
- Ikkala faylni `data/kiruvchi/` papkasiga tashlash yoki Import sahifasidan yuklash mumkin. Qayta yuklashda takror yozilmaydi.

## HEMIS va Billing'dan avtomatik yuklash (OneID)

Parol yoki OneID kaliti hech qayerda saqlanmaydi. Siz kirgan sessiyadan foydalaniladi.

1. `web\onlayn_ishga_tushirish.bat` ni ishga tushiring (birinchi marta Playwright kutubxonasi o‘rnatiladi; kompyuterdagi Chrome ishlatiladi).
2. Alohida Chrome oynasi ochiladi (o‘z profili: `web\data\brauzer`). Unda billing.edu.uz va hemis.urdu.uz ga OneID orqali kiring. Oynani yopmang, kichraytirib qo‘yish mumkin.
3. Dastur jadval bo‘yicha eksport qilib, faylni `data\kiruvchi\` ga qo‘yadi, sayt uni o‘zi import qiladi:
   - Billing to‘lovlari: kuniga 2 marta, 12:00 va 18:00 da (01.01.<o‘quv yili boshi> dan bugungacha). Kompyuter o‘sha vaqtda o‘chiq bo‘lsa, yoqilganda yuklanadi. Vaqtlarni `manbalar.json` dagi `vaqtlar` da o‘zgartirish mumkin;
   - Billing to‘lov shartnomalari: har 6 soatda;
   - HEMIS talabalar ro‘yxati: **o‘chiq**. HEMIS’ga OneID avtomatik oynada kirmaydi, shuning uchun talabalar Excel’ini HEMIS’dan (Talabalar ro‘yxati → «Export talaba») haftada 2–3 marta qo‘lda yuklab, `data\kiruvchi\` ga tashlang. Manbani yoqish: `manbalar.json` da `"ochiq": true`.
   Ish vaqti 8:00–20:00. Fayl oldingisi bilan bir xil bo‘lsa, qayta import qilinmaydi.
4. Sessiya tugasa, Import sahifasidagi «HEMIS va Billing» panelida «Qayta kirish kerak» chiqadi va `bot\.env` dagi `ADMIN_IDS` ga Telegram xabar keladi. Oynada qayta kiring, dastur o‘zi davom etadi.

Bir marta sinash: `onlayn_ishga_tushirish.bat bir-marta` (yoki `bir-marta billing_tolov`). Kirilmagan bo‘lsa, oynada kirishingizni 15 daqiqagacha kutadi (oyna yopilganda sessiya o‘chadi, shuning uchun alohida «kirish» qadami yo‘q). Doimiy rejimda sessiya tugasa, qayta kirganingizdan keyin 2 daqiqa ichida davom etadi; dastur qayta ishga tushganda eski «qayta kirish kerak» holati tozalanadi. Eksport tugmasi topilmasa, sahifa rasmi `data\onlayn\<manba>.png` ga saqlanadi. Manzillar va tugmalar `integrations\onlayn\manbalar.json` da; har o‘quv yili boshida undagi `edu_year` (Billing’dagi `eduYearId`) ni yangilang yoki `data\onlayn_manbalar.json` da o‘zgartiring. Kompyuter yoqilganda o‘zi ochilishi uchun Task Scheduler’da «At log on» vazifasi qo‘shing (foydalanuvchi kirganda, oyna ko‘rinishi uchun). Jurnal: `data\onlayn.log`.

## Avtomatik import papkasi

Sayt ishlab turganda `web/data/kiruvchi/` papkasi har daqiqada tekshiriladi. HEMIS eksporti, shartnomalar, Billing DT-KT, to‘lovlar yoki tyutorlar Excel faylini shu papkaga tashlash kifoya.

- Fayl turi nomidan aniqlanadi: «hemis»/«talaba», «shartnoma»/«kontrakt», «billing»/«dt-kt», «tolov»/«tushum», «tyutor». Nomida bo‘lmasa, sarlavhasidan aniqlanadi.
- Import oddiy import bilan bir xil ishlaydi. «Oxirgi importlar»da «Avtomatik import (papka)» nomi bilan ko‘rinadi va kerak bo‘lsa qaytariladi.
- Bajarilgan fayl `kiruvchi/bajarildi/` ga sana-vaqt bilan ko‘chiriladi, yonida natija `.txt` yoziladi; yangi tyutor loginlari ham shu `.txt` da bo‘ladi.
- O‘qilmagan fayl `kiruvchi/xato/` ga sababi bilan ko‘chiriladi. Oxirgi xatolar Import sahifasida ko‘rinadi.
- Nusxalanayotgan (10 soniyadan yangi) yoki Excel’da ochiq fayl keyingi tekshiruvgacha kutadi.
- Sozlamalar (`web/.env`): `UNICONTRACT_INBOX=0` o‘chiradi, `UNICONTRACT_INBOX_DIR` boshqa papka, `UNICONTRACT_INBOX_SECONDS` tekshiruv oralig‘i (standart 60).

Masalan, HEMIS’dan har kuni eksport qilingan faylni shu papkaga saqlab qo‘yish talabalar ro‘yxatini yangilab turadi.

## Tuzilma

```
web/
  app/main.py       API va sahifalar (FastAPI)
  app/calc.py       yagona hisob-kitob yadrosi (qarz, to‘lov, 25/50/75/100 %) — sayt, PDF va bot shundan foydalanadi
  app/static/calc.js  shu qoidalarning brauzerdagi nusxasi (tests/calc_cases.json bilan tekshiriladi)
  app/records.py    talaba / shartnoma / to‘lov: tekshiruv, saqlash, tarix
  app/importer.py   Excel import
  app/inbox.py      avtomatik import papkasi
  app/rollover.py   yangi o‘quv yiliga o‘tish
  app/roles.py      rollar va ruxsat doirasi
  app/static/       sayt (v0.9 dizayni)
  manage.py         boshqaruv buyruqlari
```

Telegram bot shu bazadan o‘qiydi: `bot/.env` da `DATA_SOURCE=site` (batafsil `bot/README.md`).

Billing avtomatik o‘qiladi (`integrations/onlayn/`), HEMIS talabalar ro‘yxati qo‘lda eksport orqali.
