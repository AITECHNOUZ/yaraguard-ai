/*
  =====================================================================
   YaraGuard AI — ESP32-C3 SuperMini firmware  (FW 1.0.0)
   Monitoring prototipi: teri harorati (NTC), bog'lam ostidagi havo
   namligi va harorati (DHT22), bog'lamning ho'llanishi (elektrodlar).
   Tashxis vositasi emas.
  =====================================================================

  ISH SIKLI (har MEASURE_INTERVAL_S da):
    1. Uyg'onish (Wi-Fi O'CHIQ, ESP32 sovuq)
    2. O'lchash: NTC -> elektrodlar -> DHT22 (sensorlar faqat shu paytda quvvatlanadi)
    3. Yozuvni RTC xotiradagi navbatga qo'yish (uyqudan keyin ham saqlanadi)
    4. Wi-Fi -> HTTPS POST (navbatdagi barcha yozuvlar). Muvaffaqiyatsiz bo'lsa — keyingi safar.
    5. Chuqur uyqu

  SOZLASH: kalitni yoqing va 3 soniya ichida BOOT tugmasini bosing ->
           telefonda "YaraGuard-XXXX" Wi-Fi (parol: yaraguard) -> Wi-Fi, server, token.
           Token yo'q bo'lsa portal o'zi ochiladi.

  KUTUBXONALAR (Arduino IDE > Library Manager):
    - "DHT sensor library" (Adafruit) + "Adafruit Unified Sensor"
    - "WiFiManager" (tzapu)
  PLATA: esp32 core 3.x, "ESP32C3 Dev Module", USB CDC On Boot: Enabled
*/

#include <Arduino.h>
#include "esp_sleep.h"
#include "config.h"
#include "calc.h"
#include "buffer.h"
#include "sensors.h"
#include "net.h"

RTC_DATA_ATTR static uint64_t rtc_clock_ms = 0;   // qurilma ichki vaqti (ms)

static uint32_t now_s() { return (uint32_t)((rtc_clock_ms + millis()) / 1000ULL); }

static void print_reading(const Reading& r, const NtcResult* n, const ElResult* e) {
  Serial.printf("[olchov] t=%lus  teri=", (unsigned long)r.t_s);
  if (r.skin_c100 == NA_I16) Serial.print("--"); else Serial.printf("%.2f C", r.skin_c100 / 100.0);
  if (n) Serial.printf(" (V=%.0f mV, R=%.0f Ohm)", n->v_mv, n->r_ohm);
  Serial.print("  RH=");
  if (r.rh10 == NA_U16) Serial.print("--"); else Serial.printf("%.1f %%", r.rh10 / 10.0);
  Serial.print("  havo=");
  if (r.air_c100 == NA_I16) Serial.print("--"); else Serial.printf("%.2f C", r.air_c100 / 100.0);
  Serial.print("  elektrod=");
  if (r.el_ohm == EL_OPEN) Serial.print("ochiq");
  else Serial.printf("%lu Ohm", (unsigned long)r.el_ohm);
  static const char* names[] = {"quruq", "nam", "ho'l", "juda ho'l"};
  Serial.printf(" [%s]", (r.el_state >= 0 && r.el_state <= 3) ? names[r.el_state] : "?");
  (void)e;
  if (r.bat_mv) Serial.printf("  bat=%u mV", r.bat_mv);
  Serial.println();
}

static void go_to_sleep() {
  uint32_t interval_s = rtc_interval_s ? rtc_interval_s : MEASURE_INTERVAL_S;
  uint32_t awake_ms = millis();
  uint64_t period_ms = (uint64_t)interval_s * 1000ULL;
  uint64_t sleep_ms = (awake_ms + 10000ULL < period_ms) ? (period_ms - awake_ms) : 10000ULL;
  rtc_clock_ms += awake_ms + sleep_ms;            // keyingi uyg'onishdagi vaqt
  Serial.printf("[uyqu] %llu s (uyg'oq: %lu ms, navbatda: %u)\n",
                sleep_ms / 1000ULL, (unsigned long)awake_ms, rb_count);
  Serial.flush();
  esp_sleep_enable_timer_wakeup(sleep_ms * 1000ULL);
  esp_deep_sleep_start();
}

// Kalit yoqilgandan keyin PORTAL_WINDOW_MS ichida BOOT bosildimi?
static bool boot_button_pressed_window() {
  pinMode(PIN_BOOT_BTN, INPUT_PULLUP);
  uint32_t t0 = millis();
  while (millis() - t0 < PORTAL_WINDOW_MS) {
    if (digitalRead(PIN_BOOT_BTN) == LOW) return true;
    delay(20);
  }
  return false;
}

void setup() {
  Serial.begin(115200);
  delay(300);                                       // USB CDC ulanishi uchun (sinovda qulay)
  rtc_boot_count++;
  adc_setup();
  config_load();

  bool cold_boot = (esp_sleep_get_wakeup_cause() != ESP_SLEEP_WAKEUP_TIMER);
  Serial.printf("\n=== YaraGuard FW %s | %s | boot #%lu | %s ===\n", FW_VERSION,
                device_name().c_str(), (unsigned long)rtc_boot_count, cold_boot ? "yoqildi" : "uyqudan");

#if TEST_MODE
  Serial.println("SINOV REJIMI: Wi-Fi va uyqu o'chiq. Har 3 s da o'lchov.");
  for (;;) {
    NtcResult n; ElResult e;
    Reading r = measure_all(millis() / 1000, &n, &e);
    print_reading(r, &n, &e);
    delay(1000);
  }
#endif

  // ---- Sozlash portali (faqat kalit bilan yoqilganda)
  if (cold_boot) {
    WiFi.mode(WIFI_STA);
    bool need = !config_ready() || (!wifi_has_saved() && strlen(DEFAULT_WIFI_SSID) == 0);
    if (need) Serial.println("[sozlash] Token yoki Wi-Fi yo'q -> portal ochiladi");
    else Serial.println("[sozlash] Portal uchun 3 s ichida BOOT tugmasini bosing...");
    if (need || boot_button_pressed_window()) {
      run_config_portal();
    }
    wifi_off();
  }

  // ---- 1) O'lchash (Wi-Fi o'chiq)
  NtcResult n; ElResult e;
  Reading r = measure_all(now_s(), &n, &e);
  print_reading(r, &n, &e);
  rb_push(r);

  // ---- 2) Yuborish
  bool due = (rtc_boot_count % SEND_EVERY_N == 0) || cold_boot || rb_count >= BUF_CAP - 2;
  if (due && config_ready()) {
    if (wifi_connect()) {
      send_batch(now_s());
    } else {
      rtc_send_fail++;
      Serial.println("[net] Wi-Fi ga ulanib bo'lmadi, yozuvlar navbatda qoldi");
    }
    wifi_off();
  } else if (!config_ready()) {
    Serial.println("[net] Server/token sozlanmagan — faqat yozib boriladi");
  }

  // ---- 3) Uyqu
  go_to_sleep();
}

void loop() {}   // ishlatilmaydi: har sikl setup() dan boshlanadi
