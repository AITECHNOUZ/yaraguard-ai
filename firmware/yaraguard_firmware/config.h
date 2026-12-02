// =====================================================================
//  YaraGuard AI — sozlamalar (faqat shu faylni o'zgartirish kifoya)
// =====================================================================
#pragma once

// ---------- Versiya ----------
#define FW_VERSION "1.0.0"

// ---------- Wi-Fi va server (zaxira qiymatlar) ----------
// Asosiy usul: birinchi yoqishda telefon orqali sozlash portali (README ga qarang).
// Portal ishlatilmasa, shu qiymatlar ishlatiladi.
#define DEFAULT_WIFI_SSID    ""
#define DEFAULT_WIFI_PASS    ""
#define DEFAULT_SERVER_URL   "https://SIZNING-SERVER.up.railway.app"
#define DEFAULT_DEVICE_TOKEN ""          // botdagi /qurilma_qosh buyrug'i beradi

// HTTPS: prototipda sertifikat tekshirilmaydi (true). Yakuniy versiyada false qilib,
// net.h dagi ROOT_CA ga server sertifikatini qo'ying.
#define TLS_INSECURE true

// ---------- Vaqt ----------
#define MEASURE_INTERVAL_S   300      // o'lchovlar oralig'i (5 daqiqa)
#define SEND_EVERY_N         1        // har nechta o'lchovda bir marta yuborish (1 = har safar)
#define WIFI_TIMEOUT_MS      12000    // Wi-Fi ga ulanish chegarasi
#define HTTP_TIMEOUT_MS      10000
#define PORTAL_WINDOW_MS     3000     // yoqilgandan keyin BOOT tugmasini shu vaqt ichida bossa -> sozlash portali
#define PORTAL_TIMEOUT_S     300      // portal ochiq turadigan vaqt

// ---------- Pinlar (ESP32-C3 SuperMini) ----------
// GPIO2, GPIO8, GPIO9 — yuklash (strapping) pinlari, sensorlar uchun ishlatilmaydi.
// GPIO9 = BOOT tugmasi (faqat yoqilgandan keyin o'qiladi).
#define PIN_DHT_PWR   7     // DHT22 V (o'lchash paytida quvvat)
#define PIN_DHT_DATA  10    // DHT22 D  (+4.7 kOhm pull-up PIN_DHT_PWR ga)
#define PIN_NTC_PWR   3     // NTC bo'luvchisi quvvati
#define PIN_NTC_ADC   0     // ADC1_CH0: 10k va NTC orasidagi tugun
#define PIN_EL_A      5     // elektrod: R_REF tomoni
#define PIN_EL_B      6     // elektrod: ikkinchi uchi
#define PIN_EL_ADC    1     // ADC1_CH1: R_REF va E1 orasidagi tugun
#define PIN_BOOT_BTN  9     // SuperMini dagi BOOT tugmasi (LOW = bosilgan)
#define PIN_LED       8     // SuperMini ko'k LED (LOW = yonadi)

// Batareya kuchlanishi (ixtiyoriy). Ulash: batareya+ (TP4056 OUT+, kalitdan keyin) -> 100k -> GPIO4 -> 100k -> GND
#define BAT_ADC_ENABLED  false
#define PIN_BAT_ADC      4
#define BAT_DIVIDER      2.0f     // (100k+100k)/100k

// ---------- NTC (MF5B 10K, B=3380) ----------
#define NTC_R0      10000.0f   // 25 °C dagi qarshilik
#define NTC_B       3380.0f
#define NTC_RFIX    10000.0f   // bo'luvchidagi doimiy rezistor (NTC pastda, GND tomonda)
#define NTC_T_OFFSET 0.0f      // kalibrlash: termometr bilan solishtirib tuzatish (°C)

// ---------- Elektrodlar (ho'llanish) ----------
#define EL_RREF     100000.0f  // tayanch rezistor. Quruq/ho'l doka sinovidan keyin tanlanadi
// Holat chegaralari (Ohm) — BOSHLANG'ICH taxmin, sinovda tuzatiladi:
#define EL_R_DRY    2000000.0f // bundan katta  -> quruq
#define EL_R_DAMP    200000.0f // DRY..DAMP     -> nam
#define EL_R_WET      20000.0f // DAMP..WET     -> ho'l;  WET dan kichik -> juda ho'l

// ---------- ADC ----------
#define VSUP_MV       3300     // GPIO "1" darajasi (mV). Multimetr bilan o'lchab tuzatish mumkin
#define ADC_SAMPLES   32
#define ADC_VALID_MIN 80       // ESP32-C3 ADC ishonchli oralig'i (11 dB da ~0..2500 mV)
#define ADC_VALID_MAX 2450

// ---------- Bufer ----------
#define BUF_CAP  48            // Wi-Fi bo'lmasa shuncha o'lchov saqlanadi (5 daq * 48 = 4 soat)

// ---------- Sinov rejimi ----------
// true bo'lsa: Wi-Fi/uyqu yo'q, har 3 soniyada Serial ga o'lchov chiqadi (kalibrlash uchun)
#define TEST_MODE false
