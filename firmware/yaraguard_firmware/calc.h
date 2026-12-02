// =====================================================================
//  calc.h — sof hisob-kitob funksiyalari (Arduino ga bog'liq emas).
//  Kompyuterda ham kompilyatsiya qilinadi va test qilinadi (firmware/test).
// =====================================================================
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// Bitta o'lchov yozuvi (RTC xotirada saqlanadi, shuning uchun ixcham)
struct Reading {
  uint32_t t_s;        // qurilma ichki vaqti (soniya, birinchi yoqilgandan beri)
  int16_t  skin_c100;  // teri harorati * 100 (°C), INT16_MIN = yo'q
  int16_t  air_c100;   // DHT22 havo harorati * 100, INT16_MIN = yo'q
  uint16_t rh10;       // nisbiy namlik * 10 (%), 0xFFFF = yo'q
  uint32_t el_ohm;     // elektrodlar orasidagi qarshilik, 0xFFFFFFFF = uzilgan (quruq)
  int8_t   el_state;   // 0 quruq, 1 nam, 2 ho'l, 3 juda ho'l, -1 noma'lum
  uint16_t bat_mv;     // batareya mV, 0 = o'lchanmagan
};

static const int16_t  NA_I16 = INT16_MIN;
static const uint16_t NA_U16 = 0xFFFF;
static const uint32_t EL_OPEN = 0xFFFFFFFFu;

// ---------- Median (kichik massivlar uchun, insertion sort) ----------
static inline float median_f(float* a, int n) {
  for (int i = 1; i < n; i++) {
    float k = a[i]; int j = i - 1;
    while (j >= 0 && a[j] > k) { a[j + 1] = a[j]; j--; }
    a[j + 1] = k;
  }
  if (n <= 0) return NAN;
  return (n % 2) ? a[n / 2] : 0.5f * (a[n / 2 - 1] + a[n / 2]);
}

// ---------- NTC ----------
// Bo'luvchi: VSUP -> RFIX -> [tugun] -> NTC -> GND.   R_ntc = RFIX * V / (VSUP - V)
static inline float ntc_resistance(float v_node_mv, float vsup_mv, float rfix) {
  if (v_node_mv <= 0.0f || v_node_mv >= vsup_mv) return NAN;
  return rfix * v_node_mv / (vsup_mv - v_node_mv);
}
// B-parametr tenglamasi: 1/T = 1/T0 + ln(R/R0)/B
static inline float ntc_temp_c(float r, float r0, float b) {
  if (!(r > 0.0f) || isnan(r)) return NAN;
  const float T0 = 298.15f;
  float invT = 1.0f / T0 + logf(r / r0) / b;
  return 1.0f / invT - 273.15f;
}

// ---------- Elektrodlar ----------
// Ikki yo'nalishda o'lchanadi (polarizatsiyani kamaytirish uchun):
//  oldinga:  A=HIGH(R_REF orqali), B=LOW  -> tugun = VS * Rx/(Rref+Rx)  -> Rx = Rref*V/(VS-V)
//  teskari:  A=LOW,  B=HIGH               -> tugun = VS * Rref/(Rref+Rx) -> Rx = Rref*(VS-V)/V
// ADC ishonchli oralig'idan tashqaridagi qiymat tashlab yuboriladi.
// Qaytaradi: Ohm; INFINITY = zanjir ochiq (quruq); NAN = noaniq.
static inline float electrode_ohm(float v_fwd, float v_rev, float vs, float rref,
                                  float vmin, float vmax) {
  float sum = 0.0f; int n = 0;
  bool fwd_open = (v_fwd > vmax);           // oldinga: quruqda tugun VS ga yaqin
  bool rev_open = (v_rev < vmin);           // teskari: quruqda tugun 0 ga yaqin
  if (v_fwd >= vmin && v_fwd <= vmax) { sum += rref * v_fwd / (vs - v_fwd); n++; }
  if (v_rev >= vmin && v_rev <= vmax) { sum += rref * (vs - v_rev) / v_rev; n++; }
  if (n > 0) return sum / n;
  if (fwd_open || rev_open) return INFINITY;
  return 0.0f;                               // ikkalasi ham "qisqa tutashuv" tomonida -> juda past qarshilik
}

static inline int8_t electrode_state(float r, float r_dry, float r_damp, float r_wet) {
  if (isnan(r)) return -1;
  if (isinf(r) || r >= r_dry) return 0;
  if (r >= r_damp) return 1;
  if (r >= r_wet) return 2;
  return 3;
}

// ---------- Kodlash yordamchilari ----------
static inline int16_t enc_c100(float c) {
  if (isnan(c) || c < -40.0f || c > 125.0f) return NA_I16;
  return (int16_t)lroundf(c * 100.0f);
}
static inline uint16_t enc_rh10(float rh) {
  if (isnan(rh) || rh < 0.0f || rh > 100.0f) return NA_U16;
  return (uint16_t)lroundf(rh * 10.0f);
}
static inline uint32_t enc_ohm(float r) {
  if (isnan(r) || isinf(r) || r >= 4.0e9f) return EL_OPEN;
  if (r < 0.0f) return 0;
  return (uint32_t)lroundf(r);
}

// ---------- JSON (bitta yozuv) ----------
// age_s = hozirgi vaqtdan necha soniya oldin o'lchangan (server shundan vaqtni tiklaydi)
static inline int reading_json(char* out, size_t cap, const Reading& r, uint32_t now_s) {
  char sk[16], ai[16], rh[16], el[16], bt[16];
  if (r.skin_c100 == NA_I16) strcpy(sk, "null"); else snprintf(sk, sizeof sk, "%.2f", r.skin_c100 / 100.0);
  if (r.air_c100 == NA_I16)  strcpy(ai, "null"); else snprintf(ai, sizeof ai, "%.2f", r.air_c100 / 100.0);
  if (r.rh10 == NA_U16)      strcpy(rh, "null"); else snprintf(rh, sizeof rh, "%.1f", r.rh10 / 10.0);
  if (r.el_ohm == EL_OPEN)   strcpy(el, "null"); else snprintf(el, sizeof el, "%lu", (unsigned long)r.el_ohm);
  if (r.bat_mv == 0)         strcpy(bt, "null"); else snprintf(bt, sizeof bt, "%u", (unsigned)r.bat_mv);
  uint32_t age = (now_s >= r.t_s) ? (now_s - r.t_s) : 0;
  return snprintf(out, cap,
    "{\"age_s\":%lu,\"skin_c\":%s,\"air_c\":%s,\"rh\":%s,\"electrode_ohm\":%s,\"electrode_state\":%d,\"battery_mv\":%s}",
    (unsigned long)age, sk, ai, rh, el, (int)r.el_state, bt);
}
