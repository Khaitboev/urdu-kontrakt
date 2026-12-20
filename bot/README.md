# Kontrakt bot

Talabalar, tyutorlar, dekan o'rinbosarlari va buxgalterlar kontrakt shartnomalari va to'lovlar bo'yicha ma'lumot oladigan Telegram bot.

## Rollar

| Rol | Nima qila oladi |
|---|---|
| **Talaba** | O'z shartnomalari, to'lovlari va qarzdorligini ko'radi (faqat o'z JSHSHIR i bo'yicha). Buxgalterga savol yuboradi va javobni oladi. Yangi to'lov qayd etilganda xabar oladi. |
| **Tyutor** | Faqat o'ziga biriktirilgan talabalarni ko'radi: ro'yxat, har bir talabaning kartasi, umumiy holat, qarzdorlar, Excel hisobot. |
| **Prorektor** | **Barcha fakultetlarni** ko'radi: universitet bo'yicha umumiy holat (fakultetlar va kurslar kesimida), qarzdorlar, Excel hisobot, istalgan talabani qidirish. «📊 Hisobotlar» orqali har bir fakultet hisoboti, Excel, «Umumiy ma'lumot» PDF va 25/50/75/100% qarzdorlar ro'yxatini oladi. Ma'lumot yuklash va admin buyruqlari unga berilmaydi. |
| **O'quv ishlari boshqarmasi boshlig'i**, **Bosh auditor** | Prorektor bilan bir xil: barcha fakultetlarni ko'radi, admin vakolatlari yo'q. |
| **Dekan** | Faqat **o'z fakultetini** ko'radi. Imkoniyatlari dekan o'rinbosari bilan bir xil. |
| **Dekan o'rinbosari** | Faqat o'z fakultetini ko'radi: fakultet hisoboti (kurs va guruhlar kesimida), **tyutorlar kesimida** to'lov holati va har bir tyutorning talabalari, qarzdorlar, Excel. Excel orqali talabalarni tyutorlarga biriktira oladi. |
| **Buxgalter** (fakultetga bitta) | O'z fakultetidagi savollarga javob beradi. Fakultet hisoboti, qarzdorlar, Excel, «Umumiy ma'lumot» PDF va 25/50/75/100% qarzdorlar ro'yxatini (PDF/Excel) oladi — faqat o'z fakulteti bo'yicha. Sheets rejimida ma'lumotni Google Sheets'da yuritadi va «🔄 Sheets'dan yangilash» bilan botni darhol yangilaydi (Excel yuklash/shablon unga berilmaydi). Excel rejimida esa ma'lumotni Excel orqali yuklaydi, to'lovni qo'lda kiritadi yoki o'chiradi (`/tolov_ochir ID`). |
| **Administrator** | **«👤 Xodim qo'shish»** orqali xodimni Excel'siz qo'shadi (JSHSHIR → F.I.Sh → telefon → rol → fakultet), **«👥 Xodimlar»** ro'yxatida xodimni tanlab **tahrirlaydi**: 📞 telefon, 👤 F.I.Sh, 🎓 rol, 🏛 fakultet, 🔓 Telegram bog'lanishini bekor qilish, 🗑 o'chirish (`/xodim JSHSHIR` — kartani to'g'ridan-to'g'ri ochadi). Yangi adminni ham shu yo'l bilan («Administrator» roli) qo'shadi. Fakultetlar va xodimlar ro'yxatini Excel orqali ham yuklaydi, barcha fakultetlar hisobotini ko'radi, `/reset JSHSHIR` bilan Telegram hisob bog'lanishini bekor qiladi. |

## Ro'yxatdan o'tish

1. Foydalanuvchi `/start` bosadi va **«📱 Telefon raqamni ulashish»** tugmasi orqali raqamini yuboradi. Faqat o'z raqami qabul qilinadi, boshqa odamning kontakti rad etiladi.
2. JSHSHIR (14 xonali raqam) ni kiritadi.
3. Bot JSHSHIR ni avval **Xodimlar** ro'yxatidan, keyin **Talabalar** ro'yxatidan qidiradi va rolni o'zi aniqlaydi.
   - Bazada telefon raqam ko'rsatilgan bo'lsa, ulashilgan raqam unga mos kelishi shart.
   - Bitta JSHSHIR faqat bitta Telegram hisobga bog'lanadi.

Rol va fakultet har bir so'rovda bazadan olinadi, shuning uchun admin xodimni boshqa fakultetga o'tkazsa, o'zgarish darhol kuchga kiradi.

## Yozishmalar maxfiyligi

- Bot faqat **shaxsiy chatda** ishlaydi, guruhlarda javob bermaydi.
- Talabaning (yoki tyutor/dekan o'rinbosarining) savoli faqat **o'z fakulteti buxgalteriga** boradi. Buxgalter savol kimdan kelganini ko'radi: rol, ism (bosilsa Telegram profili ochiladi), @username, fakultet, guruh, kurs, tyutor, JSHSHIR, telefon, vaqt. Talaba javobda kim javob berganini ko'radi.
- **Administrator** barcha fakultetlar savollarini ko'radi va javob bera oladi («📨 Savollar», «📜 Javob berilganlar»); fakultet buxgalteri botga ulanmagan bo'lsa, savol adminga yuboriladi.
- Javob faqat **savol bergan odamga** qaytadi. Boshqa talabalar, tyutorlar, dekan o'rinbosarlari va boshqa fakultet buxgalterlari yozishmani ko'rmaydi.
- Har bir tugma bosilganda ham huquq tekshiriladi, masalan tyutor boshqa tyutorning talabasini ochib ko'ra olmaydi.

## O'rnatish

```bash
cd kontrakt_bot
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # BOT_TOKEN, ADMIN_IDS, ACADEMIC_YEAR ni to'ldiring
python bot.py
```

- Token @BotFather dan olinadi.
- Admin Telegram ID sini bilish uchun botga `/myid` yuboring va uni `ADMIN_IDS` ga yozing.

Serverda doimiy ishlashi uchun systemd misoli (`/etc/systemd/system/kontrakt-bot.service`):

```ini
[Unit]
Description=Kontrakt bot
After=network.target

[Service]
WorkingDirectory=/opt/kontrakt_bot
ExecStart=/opt/kontrakt_bot/venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```

## Ma'lumotlarni yuklash (Excel)

**«📋 Shablon»** tugmasi har bir rol uchun kerakli varaqlari bor shablonni beradi. Shablonni to'ldirib, .xlsx faylni botga yuborish kifoya.

| Varaq | Ustunlar | Kim yuklaydi |
|---|---|---|
| Fakultetlar | ID, Nomi | admin |
| Xodimlar | JSHSHIR, FISH, Rol (*prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / dekan / dekan o'rinbosari / tyutor / buxgalter*), Fakultet (ID yoki nomi; prorektor, o'quv ishlari boshlig'i va bosh auditor uchun bo'sh), Telefon | admin |
| Talabalar | JSHSHIR, FISH, Fakultet, Guruh, Kurs, Tyutor JSHSHIR, Telefon | admin, buxgalter |
| Biriktirish | Talaba JSHSHIR, Tyutor JSHSHIR | admin, buxgalter, dekan o'rinbosari |
| Shartnomalar | JSHSHIR, Shartnoma raqami, O'quv yili, Summa, Sana, Turi | admin, buxgalter |
| To'lovlar | JSHSHIR, O'quv yili, Summa, Sana, Hujjat raqami, Izoh | admin, buxgalter |

- Buxgalter va dekan o'rinbosari faqat **o'z fakulteti** ma'lumotlarini yuklay oladi. Boshqa fakultet qatorlari rad etiladi va natija xabarida ko'rsatiladi.
- Mavjud yozuvlar yangilanadi. Shartnoma «JSHSHIR + raqam + o'quv yili» bo'yicha aniqlanadi.
- To'lov «JSHSHIR + sana + summa + hujjat raqami» bo'yicha takrorlanmaydi, shuning uchun bir faylni qayta yuklash xavfsiz.
- Yangi to'lov kiritilganda talabaga avtomatik xabar boradi.
- O'quv yili bo'sh qoldirilsa, `.env` dagi `ACADEMIC_YEAR` qo'yiladi.

**Boshlash tartibi:**
1. Admin: Fakultetlar va Xodimlar.
2. Admin yoki buxgalterlar: Talabalar (tyutor bilan), Shartnomalar, To'lovlar.
3. Keyin foydalanuvchilar ro'yxatdan o'tadi.

## UniContract sayti bazasidan ishlash (`DATA_SOURCE=site`, tavsiya etiladi)

Bu rejimda bot talabalar, shartnomalar va to'lovlarni sayt bazasidan (`web/data/unicontract.db`) **o'zi o'qiydi**. Google Sheets va `service_account.json` kerak emas.

- O'qish har `SYNC_INTERVAL_MIN` daqiqada (odatda 5) bajariladi. Buxgalter va admin «🔄 Saytdan yangilash» bilan darhol yangilaydi.
- Bot sayt bazasiga **hech narsa yozmaydi** (baza faqat o'qish uchun ochiladi). Shartnoma va to'lovlar saytda kiritiladi yoki import qilinadi.
- Hisob saytdagi bilan bir xil: «Noto‘g‘ri» holatdagi to'lovlar o'tkazilmaydi; Kredit alohida ko'rsatiladi; «Boshqa» kontraktga qo'shilmaydi; manfiy tuzatishlar (qaytarish) hisoblanadi.
- Avvalgi 4 o'quv yili shartnomalari yillar bo'yicha ko'rinadi. Shu yillar uchun to'langan qism (avvalgi yillar − «avvalgi yil qoldig'i») talabaga bitta «Avvalgi o'quv yillari uchun to'langan (sayt hisobi)» qatori sifatida chiqadi.
- JSHSHIRi yo'q talabalar botga o'tkazilmaydi (yangilash hisobotida soni ko'rsatiladi), chunki talaba botga JSHSHIR bilan kiradi.
- Botdagi fakultetlar sayt fakultetlariga nomi bo'yicha bog'lanadi («Tarix va huquq» = «Tarix va huquq fakulteti»), shuning uchun xodimlar, ro'yxatdan o'tgan talabalar, savollar va tyutor biriktirishlari saqlanadi.
- Saytda o'chirilgan talaba keyingi yangilashda botdan ham chiqadi.
- Sheets'dan saytga o'tgan birinchi yangilashda talabalarga eski to'lovlar haqida xabar yuborilmaydi; keyin saytga tushgan har bir yangi to'lov uchun xabar boradi.
- 25/50/75/100% (universitet) hisoboti «Fakultetlar jamlanmasi» fayli o'rniga bot bazasidan hisoblanadi (faqat «O‘qimoqda» / «Tahsil olmoqda» va joriy shartnomasi > 0 talabalar).
- «📄 Umumiy ma'lumot (PDF)» tugmasi (Google varag'ining nusxasi) bu rejimda yashiriladi: fakultet hisoboti, qarzdorlar va 25/50/75/100% ro'yxatlar (PDF/Excel) avvalgidek ishlaydi.

### Ulash

1. Botni sayt bilan bir kompyuterda, repo ichidagi `bot\` papkasidan ishga tushiring (masalan `C:\kontrakt_sayt\urdu-kontrakt\bot`). Eski bot papkasidan `.env` va `kontrakt.db` ni shu yerga ko'chiring: xodimlar, ro'yxatdan o'tganlar va savollar saqlanadi.
2. `.env` da:
   ```
   DATA_SOURCE=site
   # sayt bazasi boshqa joyda bo'lsa:
   # SITE_DB_PATH=C:\kontrakt_sayt\urdu-kontrakt\web\data\unicontract.db
   SYNC_INTERVAL_MIN=5
   ```
3. `ishga_tushirish.bat` ni ishga tushiring. Admin «🔄 Saytdan yangilash» bosib, hisobotda har bir fakultet ✅ bilan chiqqanini tekshiradi.

Orqaga qaytish kerak bo'lsa, `DATA_SOURCE=sheets` qilib botni qayta ishga tushirish kifoya.

## Google Sheets bilan to'g'ridan-to'g'ri ishlash (`DATA_SOURCE=sheets`)

Bu rejimda bot talabalar, shartnomalar va to'lovlarni fakultet ishchi fayllaridan **o'zi o'qiydi**.

- O'qish har `SYNC_INTERVAL_MIN` daqiqada (odatda 15) bajariladi.
- Bot jadvallarga **hech narsa yozmaydi**. Buxgalterlar avvalgidek Sheets'da ishlayveradi.

### Nimani qayerdan oladi

| Manba | Nima olinadi |
|---|---|
| «Fakultetlar» papkasidagi har bir «<Fakultet> 2026-2027» fayli | bitta fakultet (nomi fayl nomidan olinadi; nomida «namuna», «zaxira», «Копия» bo'lsa hisobga olinmaydi) |
| `Jami` varag'i | JSHSHIR, ism, Talaba ID, guruh, kurs, ta'lim shakli, talaba statusi, o'quv yillari ustunlari (`2022-2023` … `2026-2027`), kredit shartnoma/to'lov, «Qarzdorlik (kontrakt)» |
| `Tushum` varag'i | to'lovlar: sana, summa, to'lov tizimi, tranzaksiya ID, to'lov shakli (Kontrakt/Kredit) |
| «Shartnoma 2026-2027» (ixtiyoriy) | faqat «Тасдиқланган» shartnomalar: joriy yil shartnoma raqami va sanasi |

Ustunlar harf bo'yicha emas, **1-qator sarlavhasi bo'yicha** topiladi, shuning uchun qo'shimcha ustunli fayllar ham to'g'ri o'qiladi.

### 📄 Talaba ma'lumotnomasi (PDF)

- Talaba menyusida **«📄 Ma'lumotnoma (PDF)»**; xodimlar uchun — talaba kartasi ostidagi **«📄 PDF ma'lumotnoma»** tugmasi (o'z ko'rish doirasida: tyutor — o'z talabalari, dekan/o'rinbosar/buxgalter — o'z fakulteti, prorektor/o'quv boshlig'i/auditor/admin — hammasi).
- Ichida: talaba ma'lumotlari, 2026-2027 va barcha yillar bo'yicha hisob, shartnomalar, barcha to'lovlar **to'lov maqsadi** bilan (Tushum varag'idagi «Тўлов мақсади»; PaymentID, hisob raqamlari, `#CID/#ACC` kabi texnik qismlar olib tashlanadi), shartnoma raqami alohida ustunda.
- O'tgan yillar shartnoma raqami Sheets'da bo'lmasa, talabaning o'z to'lovlari maqsadidan aniqlanadi (`B341`**`25`**… = 2025-2026) va * bilan belgilanadi.
- To'lov maqsadida **boshqa shaxsning JSHSHIR** i yozilgan bo'lsa (masalan, ota-onasining shartnomasi uchun), qator ⚠ bilan belgilanadi va pastida izoh chiqadi.
- Pastida: ma'lumotnoma bot tomonidan shakllantirilgani, rasmiy foydalanish uchun buxgalteriya tasdig'i kerakligi.

### 📋 25/50/75/100% (universitet) — «Fakultetlar jamlanmasi 2026-2027» dan

- Prorektor, o'quv ishlari boshlig'i, bosh auditor va admin uchun. Ma'lumot «Fakultetlar» papkasidagi **«Fakultetlar jamlanmasi 2026-2027»** faylining **«Baza»** varag'idan olinadi (fayl nomi bo'yicha topiladi yoki `.env` dagi `JAMLANMA_SHEET_ID`).
- Hisob o'sha faylning «Umumiy ma'lumot» varag'idagi formulalar bilan bir xil: faqat **«O‘qimoqda»** va 2026-2027 shartnomasi > 0 talabalar («Hisobga olinadi = 1»); «T% to'laganlar», «T% to'lamaganlar», «T% gacha to'lanishi kerak» — Baza'dagi tayyor ustunlardan. Varaqdagi B3 tanlovi ishlatilmaydi — to'rttala foiz birdaniga hisoblanadi.
- Avval umumiy ko'rinish (4 foiz bir xabarda), foiz tanlansa — fakultetlar kesimida; **PDF** va **Excel**: fakultetlar, kurslar, ta'lim shakllari kesimida. Ma'lumot 10 daqiqa keshlanadi.
- Diqqat: bu bo'lim faqat «O‘qimoqda» talabalarni hisoblaydi; dekan/buxgalterdagi «25/50/75/100% qarzdorlar» ro'yxati esa fakultet faylidagi barcha statuslarni oladi — shuning uchun sonlar biroz farq qilishi mumkin.

### 📒 Savollar jurnali (admin)

Barcha savollar Excel faylda: savol vaqti, fakultet, kim yubordi (rol, F.I.Sh, JSHSHIR, guruh, telefon, Telegram), savol matni, holati, javob matni, **kim javob berdi**, javob vaqti va javob muddati (soat). Xabarda qisqa statistika: jami / javob berilgan / kutilmoqda, o'rtacha javob muddati, fakultetlar va javob beruvchilar bo'yicha.

### 💰 To'lovlar (kunlik)

Har kuni qancha **kontrakt to'lovi** tushgani (to'lov sanasi — Tushum varag'idagi «Sana»; qaytarilganlar alohida):
- **Prorektor, o'quv ishlari boshlig'i, bosh auditor, admin** — kun bo'yicha fakultetlar kesimida (soni, summasi, ulushi, oldingi kunga nisbatan o'zgarish), «⬅️ Oldingi kun» bilan orqaga varaqlash, oxirgi 30 kun bo'yicha Excel (kunlar × fakultetlar, summa va soni varaqlari).
- **Dekan, dekan o'rinbosari, buxgalter** — o'z fakulteti bo'yicha oxirgi 15 kun kunma-kun + Excel.

To'lov botda buxgalter uni Tushum varag'iga kiritgach (keyingi sinxronlashda) ko'rinadi.

### Hisobotlar davri

Barcha rollardagi hisobotlar (umumiy holat, fakultet hisoboti, tyutorlar kesimida, qarzdorlar, Excel, fakultetlar ro'yxati) **joriy o'quv yili** (`ACADEMIC_YEAR`, masalan 2026-2027) bo'yicha chiqadi. Usul «Umumiy ma'lumot» varag'i bilan bir xil:
- **shartnoma** = shu yil shartnomasi;
- **to'langan** = shu yil uchun to'langan (to'lovlar avval o'tgan yillar qarzini yopadi);
- **qarz** = shu yil bo'yicha qolgan summa.

Ko'rsatkichlar faqat shu yil shartnomasi bor talabalar bo'yicha hisoblanadi. **O'tgan yillar qarzi** va **jami qarzdorlik (barcha yillar)** alohida qatorlarda, Excel'da esa alohida ustunlarda ko'rsatiladi. Talabaning o'z hisobida ham 2026-2027 yil bloki bor.

Yangi o'quv yilida `.env` dagi `ACADEMIC_YEAR` ni o'zgartirish kifoya.

### Hisob-kitob

Hisob `Jami` varag'idagi formulalar bilan bir xil yuritiladi:
- **Qarzdorlik = Jami shartnoma − Kontrakt to'lov**, barcha yillar bo'yicha.
- Holati «Noto'g'ri» bo'lgan to'lovlar hisobga olinmaydi.
- Kredit to'lovlari alohida ko'rsatiladi.

Sinxronlashda bot har bir talaba uchun o'z hisobini `Jami!«Qarzdorlik (kontrakt)»` bilan solishtiradi. Farq bo'lsa, hisobotda **qator raqamlari** chiqadi. Ko'pincha sabab bitta: summa katakka son emas, matn sifatida yozilgan bo'ladi va `=SUM` uni hisoblamaydi.

### Yangilanishlar va bildirishnomalar

- `Tushum`'ga yangi to'lov tushsa, talabaga keyingi sinxronlashda xabar boradi.
- Buxgalter va admin **«🔄 Sheets'dan yangilash»** tugmasi bilan ma'lumotni darhol yangilashi mumkin.

### «Umumiy ma'lumot» PDF (dekan o'rinbosarlari uchun)

- Dekan o'rinbosari menyusida **«📄 Umumiy ma'lumot (PDF)»** tugmasi bor. U o'z fakulteti faylidagi «Umumiy ma'lumot» varag'ini PDF ko'rinishida oladi.
- PDF Google Sheets'ning o'z eksporti orqali olinadi: varaqdagi ranglar, ramkalar va formatlash saqlanadi (A4, albom holatida, kenglikka sig'dirilgan).
- Dekan o'rinbosari faqat **o'z fakulteti** PDF'ini oladi.
- Administrator «📊 Hisobotlar» bo'limida fakultetni tanlab, **«📄 PDF»** tugmasi orqali istalgan fakultet PDF'ini oladi.
- Bir xil PDF 10 daqiqa davomida qayta ishlatiladi (`SUMMARY_PDF_CACHE_MIN`).
- Varaq nomi `.env` dagi `SUMMARY_SHEET_NAME` bilan o'zgartiriladi (odatda `Umumiy ma'lumot`).
- Fayl egasi Sheets sozlamalarida «Viewers can download/print» ni o'chirib qo'ygan bo'lsa, eksport ishlamaydi. Shu sozlama yoqiq bo'lishi kerak.

### 25 / 50 / 75 / 100 % to'lovdan qarzdorlar ro'yxati (PDF va Excel)

- Dekan o'rinbosari menyusidagi **«📋 25/50/75/100% qarzdorlar»** tugmasi bosilganda har bir chegara bo'yicha qarzdorlar soni va kerakli summa chiqadi. Har biri uchun **PDF** va **Excel** tugmalari bor.
- Hisob joriy o'quv yili (`ACADEMIC_YEAR`, masalan 2026-2027) bo'yicha va «Umumiy ma'lumot» varag'idagi usul bilan bir xil:
  - to'lovlar avval o'tgan yillar qarzini yopadi;
  - to'lov foizi = joriy yil uchun to'langan / joriy yil shartnomasi;
  - ro'yxatga faqat joriy yil shartnomasi > 0 va foizi chegaradan kam talabalar kiradi.
- Ustunlar: F.I.Sh, JSHSHIR, guruh, kurs, joriy shartnoma, joriy yil uchun to'langan, foiz, o'tgan yillar qarzi, **«T% gacha to'lashi kerak»** (o'tgan yillar qarzi bilan birga), jami qarzdorlik. Excel'da qo'shimcha ravishda ta'lim shakli, talaba statusi, tyutor ustunlari va «Kurslar kesimida» varag'i bor.
- Dekan o'rinbosari faqat o'z fakulteti ro'yxatini oladi. Administrator esa «📊 Hisobotlar» → fakultet → «📋 25/50/75/100% qarzdorlar» orqali istalgan fakultet ro'yxatini oladi.
- PDF o'zbekcha harflar (‘ ʻ) to'g'ri chiqishi uchun `backend/kontrakt/assets/fonts/` papkasidagi DejaVu shriftidan foydalanadi.

### Sheets rejimida botda nima qoladi

- Excel orqali faqat **Fakultetlar, Xodimlar, Biriktirish** yuklanadi.
- To'lovni qo'lda kiritish o'chiriladi: to'lovlar Tushum varag'ida kiritiladi.
- Tyutor biriktirish botda saqlanadi va sinxronlashda o'chib ketmaydi.
- Jami varag'ida «Tyutor JSHSHIR» ustuni bo'lsa, biriktirish shu ustundan ham olinadi.

### Ulash (bir marta)

1. [Google Cloud Console](https://console.cloud.google.com) da loyiha oching va **Google Sheets API** hamda **Google Drive API** ni yoqing.
2. Quyidagi bo'limga o'ting: *IAM & Admin → Service Accounts*.
3. Service account yarating, so'ng *Keys → Add key → JSON* orqali kalitni yuklab oling.
4. Kalitni bot papkasiga `service_account.json` nomi bilan qo'ying.
5. Service account email manzilini (`...@...iam.gserviceaccount.com`) quyidagilarga **Viewer (Читатель)** sifatida qo'shing:
   - «Fakultetlar» papkasi;
   - «Shartnoma 2026-2027» fayli.
6. `.env` faylini to'ldiring:
   ```
   DATA_SOURCE=sheets
   GOOGLE_CREDENTIALS=service_account.json
   GSHEETS_FOLDER_ID=<Fakultetlar papkasi ID>
   SHARTNOMA_SHEET_ID=<Shartnoma 2026-2027 fayli ID>
   SYNC_INTERVAL_MIN=15
   ```
7. `python bot.py` buyrug'i bilan ishga tushiring.

Birinchi sinxronlashdan so'ng:
- Admin «🏛 Fakultetlar» bo'limida fakultet ID'larini ko'radi.
- Shu ID'lar yoki fakultet nomlari bilan «Xodimlar» varag'ini yuklaydi.
- Keyin xodimlar va talabalar ro'yxatdan o'tadi.

`service_account.json` maxfiy fayl: uni hech kimga yubormang va git'ga qo'shmang.

## Fayllar

Hisob-kitob, rollar, baza va hisobotlar repozitoriydagi `backend/kontrakt/` paketida (bot va sayt uchun umumiy).
Bot uni `config.py` orqali avtomatik topadi, shuning uchun bot faqat butun repozitoriy ichida ishlaydi
(`bot/` papkasini alohida ko'chirmang).

```
bot.py            ishga tushirish, routerlar
config.py         .env sozlamalari (umumiy sozlamalar backend/kontrakt/settings.py dan)
common.py         klaviaturalar, rol filtri, Telegram matnlari
excel_io.py       Excel import, shablon, hisobot eksporti
sheets_sync.py    Google Sheets'dan o'qish va sinxronlash
jamlanma.py       «Fakultetlar jamlanmasi» dan universitet hisobotlari
site_sync.py      UniContract sayti bazasidan o'qish (DATA_SOURCE=site)
tests/            python -m pytest bot/tests
handlers/
  debt_lists.py   foiz bo'yicha qarzdorlar menyusi
  summary_pdf.py  «Umumiy ma'lumot» varag'ini PDF qilib yuborish
  start.py        /start, ro'yxatdan o'tish, bekor qilish
  student.py      talaba bo'limi
  staff.py        tyutor / dekan o'rinbosari / buxgalter hisobotlari va qidiruv
  questions.py    savol-javob
  data_entry.py   Excel yuklash, to'lov kiritish/o'chirish
  admin.py        administrator
  fallback.py     tanilmagan xabarlar

../backend/kontrakt/
  db.py           SQLite sxemasi va so'rovlar
  calc.py         hisob-kitob qoidalari (qarz, joriy yil, 25/50/75/100%)
  roles.py        rollar va ko'rish huquqlari
  reports/        qarzdorlar ro'yxati, kunlik to'lovlar, talaba ma'lumotnomasi (PDF, Excel)
```
