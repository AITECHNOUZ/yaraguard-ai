# YaraGuard AI — dasturiy qism (v1.0)

Yara bog'lami ostini kuzatuvchi prototip: **ESP32-C3 firmware → server (FastAPI) → Telegram bot**.
Monitoring vositasi, tashxis qo'ymaydi.

```
[Qurilma] --HTTPS POST /api/measure (Bearer token)--> [Server: FastAPI + tahlil + baza] --> [Telegram bot]
```

| Papka | Nima |
|---|---|
| `firmware/yaraguard_firmware/` | Arduino IDE loyihasi (ESP32-C3 SuperMini) |
| `firmware/test/` | Firmware hisoblarining kompyuterdagi testi |
| `server/app/` | Server, tahlil, bot |
| `server/tests/` | Server testlari (pytest) |
| `server/tools/` | Qurilma yaratish va qurilma simulyatori |

---

## 1. Ulanish sxemasi (ESP32-C3 SuperMini)

GPIO2, GPIO8, GPIO9 — yuklash pinlari, sensorlarga ishlatilmaydi.

| Qism | Ulanish |
|---|---|
| Batareya | TP4056 **B+ / B−** |
| Quvvat | TP4056 **OUT+** → ON/OFF kalit → ESP32 **5V**; TP4056 **OUT−** → ESP32 **GND** |
| DHT22 V | **GPIO7** (faqat o'lchash paytida quvvat) |
| DHT22 D | **GPIO10** + **4.7 kΩ** pull-up **GPIO7** ga |
| DHT22 G, G | GND |
| NTC | **GPIO3** → **10 kΩ** → tugun → NTC → GND; tugun → **GPIO0** |
| Elektrodlar | **GPIO5** → **100 kΩ** (R_REF) → tugun → E1 ··· doka ··· E2 → **GPIO6**; tugun → **GPIO1** |
| Batareya o'lchovi (ixtiyoriy) | OUT+ → 100 kΩ → **GPIO4** → 100 kΩ → GND, `config.h` da `BAT_ADC_ENABLED true` |

Batareyani hech qachon **3V3** piniga ulamang.

## 2. Firmware ni yuklash

1. Arduino IDE → Boards Manager: **esp32 by Espressif** (3.x).
2. Library Manager: **DHT sensor library** (Adafruit) + **Adafruit Unified Sensor**, **WiFiManager** (tzapu).
3. Plata: **ESP32C3 Dev Module**, *USB CDC On Boot: Enabled*.
4. `firmware/yaraguard_firmware/yaraguard_firmware.ino` ni oching → Upload.

### Birinchi sozlash (telefon orqali)
1. Botda admin: `/qurilma_qosh Bemor 1` → **token** va **ulash kodi** keladi.
2. Qurilmani kalit bilan yoqing. Token kiritilmagan bo'lsa, portal o'zi ochiladi
   (keyinchalik: yoqgach 3 soniya ichida **BOOT** tugmasini bosing, ko'k LED yonadi).
3. Telefonda Wi-Fi: **YaraGuard-XXXX**, parol **yaraguard** → ochilgan sahifada
   Wi-Fi tarmog'i, **server manzili** (`https://...up.railway.app`) va **token** → Save.
4. Botda: `/ulash KOD`.

### Ish sikli
Uyg'onish (Wi-Fi o'chiq) → NTC + elektrodlar + DHT22 o'lchovi → RTC xotiradagi navbat →
Wi-Fi → barcha navbatdagi yozuvlar bitta HTTPS so'rovda → chuqur uyqu.
- Oraliq: 5 daqiqa; faol ogohlantirish bo'lsa server 2 daqiqaga o'tkazadi.
- Wi-Fi bo'lmasa 48 tagacha o'lchov (4 soat) saqlanadi va keyin yuboriladi.
- Kalit o'chirilsa navbat o'chadi (RTC xotira).

### Kalibrlash (tavsiya)
`config.h` da `TEST_MODE true` → Serial Monitor (115200) da har ~3 s o'lchov chiqadi:
- **NTC:** aniq termometr bilan solishtiring, farqni `NTC_T_OFFSET` ga yozing.
  1 mV ADC xatosi ≈ 0.035 °C.
- **Elektrodlar:** quruq doka, fiziologik eritma (0.9 % NaCl) bilan nam va ho'l doka qarshiligini yozib oling,
  `EL_R_DRY / EL_R_DAMP / EL_R_WET` chegaralarini va kerak bo'lsa `EL_RREF` ni tuzating.
- **Namlik:** gigrometr bilan, yoki yopiq idishda to'yingan osh tuzi eritmasi ustida (~75 % RH).

## 3. Server (Railway)

1. Repo ni Railway ga ulang: **New Project → Deploy from GitHub repo**. Servis sozlamasida **Root Directory = `server`** qiling (kod `server/` papkasida).
2. **Add Postgres** (DATABASE_URL avtomatik ulanadi; SQLite Railway da qayta ishga tushganda o'chadi).
3. Variables: `BOT_TOKEN`, `ADMIN_IDS` (`.env.example` ga qarang).
4. Start buyrug'i `Procfile` da: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
5. **Settings → Networking → Generate Domain** — shu manzil qurilmaga kiritiladi.

Bot **polling** rejimida server ichida ishlaydi — faqat **bitta** nusxa (replica) ishga tushiring.

### Lokal sinov
```bash
cd server
pip install -r requirements-dev.txt
pytest -q                                   # 15 ta test
python -m tools.create_device "Sinov"       # token + ulash kodi
uvicorn app.main:app --port 8000
python -m tools.simulate_device --token TOKEN --scenario infeksiya   # sun'iy ma'lumot
```

## 4. Bot buyruqlari

| Buyruq | Kim | Nima |
|---|---|---|
| `/ulash KOD` | hamma | qurilmani chatga ulash |
| `/holat` | hamma | oxirgi o'lchov va shaxsiy me'yor |
| `/grafik [soat]` | hamma | harorat, namlik, bog'lam holati grafigi |
| `/ogohlantirishlar` | hamma | oxirgi 10 ta |
| `/eksport [kun]` | hamma | CSV (Excel uchun) — ilmiy tahlil uchun |
| 🤖 AI maslahat, `/maslahat [izoh]` | hamma | OpenAI orqali tushunarli maslahat (pastga qarang) |
| `/uzish` | hamma | chatdan uzish |
| `/qurilma_qosh NOM` | admin | yangi qurilma: token + ulash kodi |
| `/qurilmalar` | admin | ro'yxat, oxirgi aloqa, RSSI |

Botda doimiy tugmalar: **📊 Holat**, **📈 Grafik**, **🤖 AI maslahat** (holat xabari ostida ham bor).

## 5. AI maslahat (OpenAI)

Tugma bosilganda server oxirgi 26 soat ma'lumotidan **raqamli xulosa** tuzadi (hozirgi harorat, shaxsiy me'yor va farq,
6 soatlik oraliq, namlik, bog'lam ho'lligi, batareya, oxirgi ogohlantirishlar, ixtiyoriy bemor izohi) va OpenAI ga yuboradi.
- **Yuborilmaydi:** ism, qurilma nomi, Telegram ID.
- Tizim ko'rsatmasi: tashxis qo'ymaslik, dori/doza aytmaslik, xavfli belgilarda shifokorga yo'naltirish, 4–7 qator.
- Cheklov: bir chat uchun 2 daqiqada 1 ta, sutkada 20 ta (`AI_MIN_GAP_S`, `AI_DAILY_LIMIT`).
- Railway Variables: `OPENAI_API_KEY` (majburiy), `OPENAI_MODEL` (standart `gpt-4o-mini`; hisobingizda mavjud istalgan chat modeli).
- AI javobi ham tibbiy maslahat emas; javob ostida eslatma chiqadi.

## 6. Tahlil (1-bosqich)

| Tur | Qoida | Daraja |
|---|---|---|
| harorat | oxirgi 30 daq. medianasi − shaxsiy me'yor (24 soat medianasi, oxirgi 1 soatsiz) ≥ 1.0 °C / ≥ 2.0 °C | ⚠️ / 🚨 |
| noodatiy | oxirgi qiymatning modified z-score (median/MAD, 24 soat) > 3.5 | ⚠️ |
| hollanish | elektrod holati "ho'l" / "juda ho'l" ga o'tdi (bufer ichidagi o'tish ham) | ⚠️ / 🚨 |
| namlik | 2 soatdan beri RH ≥ 95 % | ℹ️ |
| datchik | teri harorati < 30 °C (datchik teriga tegmayapti) | ℹ️ |
| sensor | 3 o'lchov ketma-ket DHT22 yoki NTC yo'q | ℹ️ |
| batareya | < 3.5 V (batareya o'lchovi yoqilgan bo'lsa) | ⚠️ |
| aloqa | 20 daqiqa ma'lumot kelmasa | ℹ️ |

Bir xil ogohlantirish 60 daqiqa ichida takrorlanmaydi (darajasi oshsa — yuboriladi).
Chegaralar **klinik emas**, sinov ma'lumotlari asosida `.env` orqali sozlanadi.
Keyingi bosqich (ma'lumot yig'ilgach): Isolation Forest / LSTM autoenkoder → nazoratli ansambl.

## Cheklovlar
- Firmware kompyuterda hisob-kitob testlari va soxta kutubxonalar bilan kompilyatsiyadan o'tgan,
  lekin haqiqiy platada hali sinalmagan.
- `TLS_INSECURE true` — prototip uchun; yakuniy versiyada sertifikat tekshiruvi yoqiladi.
- Ochiq yarada ishlatish uchun sterilizatsiya, tibbiy materiallar va etika qo'mitasi ruxsati kerak.
