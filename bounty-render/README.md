# SHATS Bug Bounty

Django/DRF backend va sayt bitta loyihada. Serverda ishlaydi: ro'yxatdan o'tish, Telegram bot, shaxs tekshiruvi, 2FA,
dasturlar (haqiqiy DNS tasdig'i bilan), hisobotlar, triage, nizolar, reyting va shaffoflik daftari.
Sayt pul o'tkazmaydi: kompaniya to'lovni o'zi qiladi va saytda belgilaydi.

## Kompyuterda ishga tushirish

    python3 ishga_tushir.py

Birinchi marta bot tokenini so'raydi, qolganini o'zi qiladi. http://localhost:8000 ni oching. Email kodlari terminalda chiqadi.
Tokenni almashtirish: `python3 ishga_tushir.py --token`. Testlar: `venv/bin/python manage.py test`

## Serverda (bug.shats.uz, Cloudflare Tunnel)

Statik IP va ochiq port kerak emas. Ubuntu va Docker yetadi.

1. Cloudflare: Zero Trust > Networks > Tunnels > Create a tunnel > Cloudflared. Nom bering, buyruqdagi `eyJ...` bilan
   boshlanadigan tokenni nusxalang.
2. Shu tunnelda Public hostname qo'shing: subdomain `bug`, domain `shats.uz`, type `HTTP`, URL `web:8000`.
   DNS yozuvini Cloudflare o'zi yaratadi.
3. Serverda loyiha papkasida: `bash serverga_ornat.sh`. U bot tokeni, SMTP va tunnel tokenini so'raydi, qolganini o'zi qiladi.
4. Administrator hisobi bilan saytga kiring, "Hisob" sahifasida 2FA ni yoqing, keyin `/admin/` ochiladi.

- Yangilash: fayllarni almashtirib (`.env` ga tegmang), skriptni qayta ishga tushiring.
- Boshqa triager qo'shish: u saytda ro'yxatdan o'tadi, keyin admin panelda Users bo'limida rolini "Triager" qilasiz.
- Baza nusxalari `backups/` da, oxirgi 7 kun. Pasport rasmlari nusxaga kirmaydi.
- `FIELD_KEY` yo'qolsa, 2FA va pasport ma'lumotlari ochilmaydi. Uni nusxalardan alohida saqlang.
- Statik IP bo'lsa, tunnel o'rniga `docker compose build web && docker compose --profile caddy up -d`.

## SEO

`bounty/seo.py`: `/dasturlar`, `/dastur/<id>-nomi`, `/xizmatlar`, `/tadqiqotchilarga`, `/savollar`, `/qoidalar`, `/sitemap.xml`, `/robots.txt`.
Faqat ochiq va tasdiqlangan dasturlar chiqadi, tekshiriladigan manzillar qidiruvga berilmaydi. Google va Yandexga qo'shish yo'li
`shats_cyber/README.md` da (SEO bo'limi), tasdiq kodlari uchun `shats_cyber/seo.sh`. Shriftlar endi saytning o'zida, Google Fonts yo'q.

## Shaxs tekshiruvi

- Foydalanuvchi email kodidan keyin pasport raqami, yuz va pasport rasmini yuboradi. Admin panelda "Identities" bo'limida
  rasmni so'ralgan harakat bilan solishtirib, tasdiqlang yoki sababini yozib rad eting. Har ochish "Identity views" ga yoziladi.
- Kamera faqat HTTPS da (yoki localhost da) ishlaydi.
- Muddati o'tgan rasmlarni `jobs` xizmati har kuni o'zi o'chiradi.
- `FIELD_KEY` endi pasport ma'lumotlarini ham ochadi. Uni baza zaxirasi bilan bir joyda saqlamang.
- Oldingi versiyada ochilgan hisoblarda shaxs yozuvi yo'q: ular qaytadan ro'yxatdan o'tishi kerak.
- Haqiqiy pasport yig'ishdan oldin: server O'zbekistonda bo'lsin, shaxsga doir ma'lumotlar bazasini ro'yxatdan o'tkazish,
  rozilik matni va 16-17 yoshlilar bo'yicha yurist bilan maslahatlashing.

## Telegram bot

1. Telegramda @BotFather ga `/newbot` yozing. Token va username ni `.env` dagi `BOT_TOKEN`, `BOT_USERNAME` ga qo'ying.
   Tokenni hech kimga bermang va gitga qo'shmang. Oshkor bo'lsa, @BotFather da `/revoke` qiling.
2. `BOT_SECRET` uchun `python -c "import secrets;print(secrets.token_urlsafe(32))"` natijasini yozing.
3. Webhook ni `serverga_ornat.sh` o'zi o'rnatadi.

Kompyuterda sinash uchun alohida bot oching: `ishga_tushir.py` ishlatgan botning serverdagi webhook i o'chadi.
`BOT_TOKEN` bo'lmasa, DEBUG rejimida Telegram bosqichi o'tkazib yuboriladi. Serverda esa sayt botsiz ishga tushmaydi.

## API

`/api/auth/`: me, register, verify, resend, login, login/2fa, logout, reset, reset/confirm, 2fa/setup|enable|disable, telegram, identity, rules

## Admin panel
Saytga administrator bo'lib kiring, "Hisob" sahifasida 2FA ni yoqing, keyin `/#admin`. Shaxs, kompaniya, foydalanuvchi va dastur qarorlari shu yerda chiqariladi va jurnalga yoziladi. `/admin/` texnik ko'rish uchun qoldirilgan.

## Sertifikat tekshiruvi
Tadqiqotchi hisobot yuborishi uchun sertifikati tasdiqlangan bo'lishi kerak.
- **SHATS CYBER 3-5-daraja:** odam CYBER da bir martalik kod oladi, shu sayt kodni CYBER serveridan ichki tarmoqda tekshiradi (`CYBER_API`, umumiy kalit `CYBER_KEY`). Ism mos kelsa, darhol tasdiqlanadi. Har kuni qayta tekshiriladi.
- **Boshqa sertifikat:** rasm va raqam bilan yuboriladi, administrator markazdan tekshiradi. Onlayn kurs rad etiladi. Qabul qilinadigan markazlar: Admin panel, Markazlar.
- CYBER manzili almashsa, `.env` dagi `CYBER_URL` ni o'zgartirib, `serverga_ornat.sh` ni qayta ishga tushiring.
- **Bosh sahifadagi 3D shahar** (`web/shahar.js`, manbasi `qurish/`): kursor, sudrash va klik bilan ishlaydi. WebGL bo'lmasa eski rasm qoladi, sekin qurilmada sifat o'zi tushadi.

## V35: sertifikatlar va tanlov

- Tadqiqotçi ikki savolga javob beradi: SHATS CYBER (raqami bilan, bazadan tekşiriladi) va boşqa sertifikat (rasm yoki PDF). Yöq bölsa «Yöq» ni bosadi. Bir neçta sertifikat kiritiş mumkin.
- CYBER 3, 4 va 5-daraja mustaqil işlaydi. Reytingga 100, 200 yoki 300 ball qöşiladi (`bounty/state.py`, `BONUS`).
- Har dasturda talab bor (`need`: 0 hammaga, 1 istalgan sertifikat, 3–5 CYBER darajasi) va `pick`: iştirokçini kompaniya tanlaydi.
- `/#mutaxassislar`: kompaniya sertifikat, yönaliş va natijaga qarab tanlaydi va taklif yuboradi.
