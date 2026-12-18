# Kontrakt bot — qisqa yo'riqnoma

Talabalar, tyutorlar, dekan o'rinbosarlari va buxgalterlar Telegram orqali kontrakt shartnomasi va to'lovlar haqida ma'lumot oladi. Ma'lumot fakultetlarning Google Sheets fayllaridan avtomatik olinadi.

## 1. Kim nimani ko'radi

| Rol | Imkoniyatlar |
|---|---|
| **Talaba** | «📊 Hisob holati» — 2026-2027 bo'yicha qisqa hisob; «📄 Ma'lumotnoma (PDF)» — to'lovlar maqsadi bilan qarzdorlik ma'lumotnomasi. Buxgalterga savol yuboradi. Yangi to'lov tushsa, xabar oladi. |
| **Tyutor** | Faqat o'ziga biriktirilgan talabalarni ko'radi: ro'yxat, umumiy holat, qarzdorlar, Excel hisobot. |
| **Prorektor** | «💰 To'lovlar (kunlik)» — har kuni fakultetlar kesimida qancha to'lov tushgani; «📋 25/50/75/100% (universitet)» — «Fakultetlar jamlanmasi» bo'yicha to'lov holati (PDF/Excel). Barcha fakultetlarni ko'radi: universitet bo'yicha umumiy holat, qarzdorlar, Excel, har bir fakultet hisoboti va PDF ro'yxatlari. |
| **O'quv ishlari boshqarmasi boshlig'i**, **Bosh auditor** | Prorektor bilan bir xil: barcha fakultetlarni ko'radi. |
| **Dekan** | Faqat o'z fakultetini ko'radi. Imkoniyatlari dekan o'rinbosari bilan bir xil. |
| **Dekan o'rinbosari** | Faqat o'z fakultetini ko'radi, shu jumladan tyutorlar kesimida. «📄 Umumiy ma'lumot (PDF)» tugmasi orqali fakultet faylidagi «Umumiy ma'lumot» varag'ini PDF qilib oladi. «📋 25/50/75/100% qarzdorlar» tugmasi orqali joriy o'quv yili bo'yicha 25, 50, 75 yoki 100% to'lovdan qarzdorlar ro'yxatini PDF yoki Excel ko'rinishida yuklab oladi. Talabalarni tyutorlarga biriktiradi. |
| **Buxgalter** (har fakultetga bitta) | Savollarga javob beradi. O'z fakulteti hisobotlari, «Umumiy ma'lumot» PDF va 25/50/75/100% qarzdorlar ro'yxatini (PDF/Excel) oladi. Ma'lumotni Sheets'da yuritadi va botni «🔄 Sheets'dan yangilash» bilan darhol yangilaydi. |
| **Administrator** | Xodimlarni kiritadi va barcha fakultetlarni ko'radi. Barcha savollarga javob beradi; «📒 Savollar jurnali» — kim so'ragan, kim qanday javob bergan (Excel). |

## 2. Ro'yxatdan o'tish

1. Botda `/start` bosing.
2. **«📱 Telefon raqamni ulashish»** tugmasini bosing.
3. JSHSHIR (14 xonali) raqamingizni yuboring.

Rolni bot o'zi aniqlaydi. Bitta JSHSHIR faqat bitta Telegram hisobga bog'lanadi.

## 3. Maxfiylik

- Bot faqat shaxsiy chatda ishlaydi.
- Savolni o'z fakultetingiz buxgalteri va bot administratori ko'radi, javobni esa faqat savol bergan odam oladi.

## 4. Ma'lumot qayerdan keladi

- Bot har 15 daqiqada «Fakultetlar» papkasidagi fayllarning **Jami** va **Tushum** varaqlarini o'qiydi. Jadvallarga hech narsa yozmaydi.
- **Qarzdorlik = Jami shartnoma − Kontrakt to'lov.** Holati «Noto'g'ri» bo'lgan to'lovlar hisobga olinmaydi.
- To'lov va shartnomalarni buxgalter **avvalgidek Sheets'da** kiritadi. Darhol ko'rinishi kerak bo'lsa, botda «🔄 Sheets'dan yangilash» tugmasini bosadi.
- Sinxronlash hisobotida «farq qiladi … qatorlar: 75» kabi yozuv chiqsa, Jami varag'idagi o'sha qatorni tekshiring. Odatda summa katakka matn sifatida yozilgan bo'ladi: uni son qilib qayta yozing.

## 5. Botni ishga tushirish (bir marta, admin uchun)

1. **Python kutubxonalarini o'rnating:** `pip install -r requirements.txt`
2. **Google kalitini tayyorlang:**
   - Google Cloud'da Sheets API va Drive API'ni yoqing.
   - Service account yarating va uning JSON kalitini `service_account.json` nomi bilan bot papkasiga qo'ying.
3. **Ruxsat bering:** service account email manzilini «Fakultetlar» papkasiga va «Shartnoma 2026-2027» fayliga **Viewer** sifatida qo'shing.
4. **Sozlang:** `.env.example` faylidan `.env` nusxasini oling. Unda `BOT_TOKEN` (@BotFather'dan) va `ADMIN_IDS` ni to'ldiring. Telegram ID'ingizni bilish uchun botga `/myid` yuboring. `DATA_SOURCE=sheets` qoldiring.
5. **Ishga tushiring:** `python bot.py`

## 6. Xodimlarni kiritish

**Eng oson yo'l:** admin menyusidagi **«👤 Xodim qo'shish»** tugmasi. Bot JSHSHIR, F.I.Sh, telefon, rol va fakultetni ketma-ket so'raydi — Excel shart emas. **«👥 Xodimlar»** da xodimni tanlab telefon, F.I.Sh, rol, fakultetni o'zgartirish, Telegram bog'lanishini bekor qilish yoki o'chirish mumkin.

**Ko'p xodimni birdaniga** kiritish uchun Excel:

1. Admin botda **«📋 Shablon»** tugmasini bosib Excel shablonni oladi.
2. **Xodimlar** varag'ini to'ldiradi: JSHSHIR, FISH, Rol (*prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / dekan / dekan o'rinbosari / tyutor / buxgalter*), Fakultet. Prorektor, o'quv ishlari boshlig'i va bosh auditor uchun fakultet bo'sh qoldiriladi. Fakultet ID'larini «🏛 Fakultetlar» bo'limida ko'rish mumkin.
3. Talabalarni tyutorlarga biriktirish uchun **Biriktirish** varag'ini to'ldiradi.
4. Faylni botga yuboradi.

Shundan so'ng xodimlar va talabalar ro'yxatdan o'tishi mumkin.

## 7. Foydali buyruqlar

| Buyruq | Vazifasi |
|---|---|
| `/start` | Menyuni ochadi |
| `/cancel` | Boshlangan amalni bekor qiladi |
| `/myid` | Telegram ID'ni ko'rsatadi |
| `/reset JSHSHIR` | Admin: Telegram hisob bog'lanishini bekor qiladi (masalan, foydalanuvchi telefonini almashtirganda) |

> `service_account.json` va `.env` maxfiy fayllar, ularni hech kimga yubormang.
