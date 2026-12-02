// =====================================================================
//  sensors.h — NTC, DHT22, elektrodlar va (ixtiyoriy) batareya o'lchovi.
//  Barcha sensorlar FAQAT o'lchash paytida quvvatlanadi.
// =====================================================================
#pragma once
#include <Arduino.h>
#include <DHT.h>
#include "driver/gpio.h"
#include "esp_sleep.h"
#include "config.h"
#include "calc.h"

static DHT dht(PIN_DHT_DATA, DHT22);

// --- ADC: bir nechta namunaning medianasi (shovqinga chidamli), mV
static float adc_median_mv(int pin, int n = ADC_SAMPLES) {
  static float buf[64];
  if (n > 64) n = 64;
  for (int i = 0; i < n; i++) { buf[i] = (float)analogReadMilliVolts(pin); delayMicroseconds(150); }
  return median_f(buf, n);
}

static void adc_setup() {
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_NTC_ADC, ADC_11db);
  analogSetPinAttenuation(PIN_EL_ADC, ADC_11db);
#if BAT_ADC_ENABLED
  analogSetPinAttenuation(PIN_BAT_ADC, ADC_11db);
#endif
}

// --- Kutish: light sleep da (tok tejaladi). Sinov rejimida oddiy delay.
static void wait_low_power(uint32_t ms, int hold_pin) {
#if TEST_MODE
  (void)hold_pin; delay(ms);
#else
  Serial.flush();
  gpio_hold_en((gpio_num_t)hold_pin);          // uyqu paytida sensor quvvati o'chib qolmasin
  esp_sleep_enable_timer_wakeup((uint64_t)ms * 1000ULL);
  esp_light_sleep_start();
  gpio_hold_dis((gpio_num_t)hold_pin);
#endif
}

// ===================== NTC (teri harorati) =====================
struct NtcResult { float temp_c; float r_ohm; float v_mv; };

static NtcResult read_ntc() {
  pinMode(PIN_NTC_PWR, OUTPUT);
  digitalWrite(PIN_NTC_PWR, HIGH);
  delay(3);                                     // RC barqarorlashuvi
  float v = adc_median_mv(PIN_NTC_ADC);
  digitalWrite(PIN_NTC_PWR, LOW);
  pinMode(PIN_NTC_PWR, INPUT);                   // o'z-o'zini isitish va oqishni yo'qotish

  NtcResult r{NAN, NAN, v};
  if (v < ADC_VALID_MIN || v > ADC_VALID_MAX) return r;   // uzilish yoki qisqa tutashuv
  r.r_ohm = ntc_resistance(v, (float)VSUP_MV, NTC_RFIX);
  r.temp_c = ntc_temp_c(r.r_ohm, NTC_R0, NTC_B);
  if (!isnan(r.temp_c)) r.temp_c += NTC_T_OFFSET;
  return r;
}

// ===================== Elektrodlar (ho'llanish) =====================
struct ElResult { float r_ohm; int8_t state; };

static ElResult read_electrodes() {
  const int CYCLES = 6;
  float vf[CYCLES], vr[CYCLES];
  pinMode(PIN_EL_A, OUTPUT);
  pinMode(PIN_EL_B, OUTPUT);
  for (int i = 0; i < CYCLES; i++) {
    // oldinga
    digitalWrite(PIN_EL_B, LOW);  digitalWrite(PIN_EL_A, HIGH);
    delayMicroseconds(800);
    vf[i] = (float)analogReadMilliVolts(PIN_EL_ADC);
    // teskari (o'rtacha DC tok ~0 bo'lishi uchun bir xil vaqt)
    digitalWrite(PIN_EL_A, LOW);  digitalWrite(PIN_EL_B, HIGH);
    delayMicroseconds(800);
    vr[i] = (float)analogReadMilliVolts(PIN_EL_ADC);
  }
  digitalWrite(PIN_EL_A, LOW); digitalWrite(PIN_EL_B, LOW);
  pinMode(PIN_EL_A, INPUT);    pinMode(PIN_EL_B, INPUT);

  float v_fwd = median_f(vf, CYCLES);
  float v_rev = median_f(vr, CYCLES);
  ElResult e;
  e.r_ohm = electrode_ohm(v_fwd, v_rev, (float)VSUP_MV, EL_RREF, ADC_VALID_MIN, ADC_VALID_MAX);
  e.state = electrode_state(e.r_ohm, EL_R_DRY, EL_R_DAMP, EL_R_WET);
  return e;
}

// ===================== DHT22 (havo namligi va harorati) =====================
struct DhtResult { float rh; float t_c; bool ok; };

static DhtResult read_dht() {
  DhtResult d{NAN, NAN, false};
  pinMode(PIN_DHT_PWR, OUTPUT);
  digitalWrite(PIN_DHT_PWR, HIGH);
  wait_low_power(2000, PIN_DHT_PWR);           // DHT22 ishga tushishi uchun ~2 s
  dht.begin();
  delay(100);
  for (int i = 0; i < 3; i++) {
    float h = dht.readHumidity(true);           // true = majburiy yangi o'qish
    float t = dht.readTemperature(false, false);// oldingi o'qish natijasi (qayta so'ramaydi)
    if (!isnan(h) && !isnan(t)) { d.rh = h; d.t_c = t; d.ok = true; break; }
    delay(2100);                                // DHT22: o'qishlar orasi >= 2 s
  }
  digitalWrite(PIN_DHT_PWR, LOW);
  pinMode(PIN_DHT_DATA, INPUT);                 // data liniyasi orqali "orqadan quvvat" bo'lmasin
  pinMode(PIN_DHT_PWR, INPUT);
  return d;
}

// ===================== Batareya (ixtiyoriy) =====================
static uint16_t read_battery_mv() {
#if BAT_ADC_ENABLED
  float v = adc_median_mv(PIN_BAT_ADC, 16) * BAT_DIVIDER;
  if (v < 2500 || v > 4500) return 0;
  return (uint16_t)lroundf(v);
#else
  return 0;
#endif
}

// ===================== Barcha o'lchovlar =====================
// Tartib: NTC va elektrodlar (tez) -> DHT22 (2 s). Wi-Fi hali YOQILMAGAN.
static Reading measure_all(uint32_t now_s, NtcResult* ntc_out = nullptr, ElResult* el_out = nullptr) {
  NtcResult n = read_ntc();
  ElResult e = read_electrodes();
  DhtResult d = read_dht();
  Reading r;
  r.t_s = now_s;
  r.skin_c100 = enc_c100(n.temp_c);
  r.air_c100 = d.ok ? enc_c100(d.t_c) : NA_I16;
  r.rh10 = d.ok ? enc_rh10(d.rh) : NA_U16;
  r.el_ohm = enc_ohm(e.r_ohm);
  r.el_state = e.state;
  r.bat_mv = read_battery_mv();
  if (ntc_out) *ntc_out = n;
  if (el_out) *el_out = e;
  return r;
}
