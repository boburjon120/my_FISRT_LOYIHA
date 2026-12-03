# Railway'ga joylash (o'z domeningiz bilan)

Natijada Railway loyihasida 5 ta servis bo'ladi:

| Servis | Nima | Manba |
|---|---|---|
| **Postgres** | Ma'lumotlar bazasi | Railway shabloni |
| **Redis** | Botning suhbat holati | Railway shabloni |
| **api** | FastAPI | repo, `backend/` |
| **bot** | Telegram bot | repo, `backend/` |
| **web** | Mini App (nginx) | repo, `frontend/` |

Faqat **web** servisi internetga ochiladi va sizning domeningizga ulanadi. Brauzer `/api/...` so'rovlarini web'ga yuboradi, nginx esa ularni Railway'ning ichki tarmog'i orqali api'ga uzatadi. api va bot tashqaridan ko'rinmaydi.

> Narx: Railway'da bepul sinov krediti bor. Doimiy ishlatish uchun pullik tarif kerak bo'ladi (Hobby taxminan $5/oy). Aniq narxlarni railway.com/pricing sahifasidan tekshiring.

---

## 0. Tayyorgarlik

- @BotFather'dan **bot tokeni** va bot **username**'i.
- O'zingizning **Telegram ID**'ingiz (masalan, @userinfobot orqali bilib olasiz).
- Domeningiz, masalan `qorbobo.example.uz`, va uning DNS sozlamalariga kirish huquqi.
- Kod GitHub'da bo'lishi kerak. Railway qaysi branch'ni olishini tanlaysiz: PR [#2](https://github.com/boburjon120/my_FISRT_LOYIHA/pull/2) birlashtirilgan bo'lsa `main`, aks holda `claude/loving-pasteur-l433de`.

## 1. Loyiha, Postgres va Redis

1. <https://railway.com> saytiga GitHub akkauntingiz bilan kiring.
2. **New Project → Deploy PostgreSQL** ni tanlang. Shu bilan loyiha yaratiladi va **Postgres** servisi qo'shiladi.
3. Loyiha ichida **+ Create → Database → Redis** ni bosing.

## 2. `api` servisi

1. **+ Create → GitHub Repo → `boburjon120/my_FISRT_LOYIHA`** ni tanlang. Railway'ga repo'ga ruxsat berishni so'rasa, ruxsat bering.
2. Servisni **`api`** deb nomlang: servis kartasi → Settings → nom. Nom aynan shunday bo'lishi muhim, 4-qadam shu nomga tayanadi.
3. **Settings** bo'limida:
   - **Source → Root Directory:** `/backend`
   - **Source → Branch:** kerakli branch
   - **Build:** Dockerfile avtomatik topiladi (`backend/Dockerfile`).
   - **Deploy → Pre-deploy Command:** `alembic upgrade head` (har bir deploy'dan oldin migratsiyalarni bajaradi).
   - **Deploy → Healthcheck Path:** `/api/health`
   - **Networking:** ommaviy domen **yaratmang**. api faqat ichki tarmoqda ishlaydi.
4. **Variables** bo'limiga quyidagilarni kiriting. Raw Editor orqali bir yo'la joylashtirish mumkin:

   ```env
   BOT_TOKEN=<BotFather bergan token>
   BOT_USERNAME=<bot username, @ belgisisiz>
   ADMIN_IDS=<sizning Telegram ID'ingiz>
   WEBAPP_URL=https://qorbobo.example.uz
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   REDIS_URL=${{Redis.REDIS_URL}}
   PORT=8000
   HOST=::
   ```

   - `${{...}}` Railway'ning havola o'zgaruvchisi: bazaning manzili avtomatik qo'yiladi.
   - `HOST=::` kerak, chunki Railway'ning ichki tarmog'i IPv6 orqali ishlaydi.
   - Kod Railway beradigan `postgresql://` manzilni o'zi `asyncpg` formatiga o'tkazadi.

## 3. `bot` servisi

1. Yana **+ Create → GitHub Repo →** shu repo'ni tanlang va servisni **`bot`** deb nomlang.
2. **Settings** bo'limida:
   - **Root Directory:** `/backend`
   - **Branch:** api bilan bir xil
   - **Deploy → Custom Start Command:** `python -m app.bot`
   - **Deploy → Replicas:** **1**. Long polling rejimida bot faqat bitta nusxada ishlashi kerak.
   - **Networking:** domen kerak emas.
3. **Variables** bo'limiga api'dagi bilan bir xil qiymatlarni kiriting (`PORT` va `HOST` bundan mustasno):

   ```env
   BOT_TOKEN=<token>
   BOT_USERNAME=<username>
   ADMIN_IDS=<ID>
   WEBAPP_URL=https://qorbobo.example.uz
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   REDIS_URL=${{Redis.REDIS_URL}}
   ```

   Maslahat: bir xil qiymatlarni har bir servisga qayta yozmaslik uchun ularni **Project Settings → Shared Variables** ga qo'yib, servislarga ulash mumkin.

## 4. `web` servisi (Mini App)

1. **+ Create → GitHub Repo →** shu repo'ni tanlang va servisni **`web`** deb nomlang.
2. **Settings** bo'limida:
   - **Root Directory:** `/frontend`
   - **Branch:** boshqalar bilan bir xil
3. **Variables:**

   ```env
   API_UPSTREAM=http://${{api.RAILWAY_PRIVATE_DOMAIN}}:8000
   VITE_BOT_USERNAME=<bot username>
   ```

## 5. Domenni ulash

1. **web → Settings → Networking → Custom Domain** ga kiring va `qorbobo.example.uz` ni yozing.
   - Port so'ralsa, Railway ko'rsatgan portni tanlang. nginx Railway bergan `PORT` da tinglaydi.
2. Railway sizga **CNAME** yozuvini beradi (masalan, `xxxx.up.railway.app`). Domen provayderingizning DNS panelida shu yozuvni qo'shing:
   - Turi: `CNAME`
   - Nomi: `qorbobo` (yoki ishlatmoqchi bo'lgan subdomen)
   - Qiymati: Railway bergan manzil

   Railway qo'shimcha `TXT` yozuv so'rasa, uni ham qo'shing.
3. DNS yangilanishi bir necha daqiqadan bir necha soatgacha olishi mumkin. Shundan keyin Railway HTTPS sertifikatini avtomatik chiqaradi.
4. Agar domen o'rniga butun asosiy domenni (`example.uz`) ishlatmoqchi bo'lsangiz va provayderingiz asosiy domen uchun CNAME'ni qo'llamasa, subdomen ishlatish eng oson yo'l.

## 6. BotFather sozlamalari

@BotFather → `/mybots` → botingiz → **Bot Settings**:
- **Configure Mini App → Enable Mini App:** `https://qorbobo.example.uz`
- **Menu Button** (ixtiyoriy): xuddi shu manzil.

## 7. Tekshirish

1. Brauzerda `https://qorbobo.example.uz/api/health` ni oching. Javob `{"status":"ok"}` bo'lishi kerak.
2. Telegram'da botga `/start` yozing. Til tanlash menyusi chiqishi kerak.
3. "Mini App'ni ochish" tugmasi ishlashini tekshiring.
4. Xato chiqsa, Railway'da tegishli servis → **Deployments → View logs** ni oching.

## Yangilash

Tanlangan branch'ga yangi commit push qilinganda Railway hamma servislarni avtomatik qayta yig'adi. api'ning Pre-deploy buyrug'i yangi migratsiyalarni o'zi bajaradi.

## Zaxira nusxa

- Railway Postgres uchun **Backups** funksiyasini taklif qiladi (Postgres servisi → Backups). Uni yoqing.
- Qo'shimcha xavfsizlik uchun kompyuteringizdan vaqti-vaqti bilan nusxa oling. Postgres → **Connect** bo'limidagi *public* URL'ni oling va quyidagini ishga tushiring:

  ```bash
  pg_dump "<public URL>" --format=custom > qorbobo.dump
  ```

## Tez-tez uchraydigan muammolar

| Belgi | Sabab va yechim |
|---|---|
| web'da `/api/...` 502 qaytaradi | api servisi ishlamayapti yoki nomi `api` emas. `API_UPSTREAM` qiymatini, api'dagi `PORT=8000` va `HOST=::` ni tekshiring. |
| Bot javob bermaydi | bot loglarini ko'ring. `BOT_TOKEN` noto'g'ri bo'lishi mumkin, yoki bot bir vaqtda boshqa joyda ham ishlayapti (masalan, Codespaces'da). Bitta token faqat bitta polling jarayonida ishlaydi. |
| Mini App "Telegram ichidan oching" deydi | Sahifa oddiy brauzerda ochilgan. Uni bot tugmasi orqali oching. |
| Mini App 401 xato beradi | api'dagi `BOT_TOKEN` Mini App ochilgan botning tokeni bilan bir xil emas. |
| Birinchi deploy'da bot bir marta yiqilib, keyin ishlaydi | Normal holat: bot api migratsiyalarni tugatishidan oldin ishga tushgan. Railway uni avtomatik qayta ishga tushiradi. |
| Deploy migratsiyada yiqiladi | `DATABASE_URL=${{Postgres.DATABASE_URL}}` api'da to'g'ri yozilganini tekshiring. |
