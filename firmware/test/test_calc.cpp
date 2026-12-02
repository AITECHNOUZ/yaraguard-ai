// Kompyuterda: g++ -std=c++17 -I../yaraguard_firmware test_calc.cpp -o t && ./t
#include <cassert>
#include <initializer_list>
#include <cstdio>
#include <cmath>
#include "calc.h"

static int fails = 0;
#define CHECK(c, msg) do { if (!(c)) { printf("XATO: %s\n", msg); fails++; } else printf("ok: %s\n", msg); } while (0)
static bool near(double a, double b, double tol) { return fabs(a - b) <= tol; }

int main() {
  // --- NTC: 25 °C da R = R0 -> tugun = VS/2
  float r = ntc_resistance(1650.0f, 3300.0f, 10000.0f);
  CHECK(near(r, 10000.0, 1.0), "NTC 25C: R=10k (tugun VS/2)");
  CHECK(near(ntc_temp_c(10000.0f, 10000.0f, 3380.0f), 25.0, 0.01), "NTC: 10k -> 25.00 C");
  // B=3380 da 35 °C: R = 10k*exp(3380*(1/308.15-1/298.15)) = 6923 Ohm
  double r35 = 10000.0 * exp(3380.0 * (1.0 / 308.15 - 1.0 / 298.15));
  CHECK(near(ntc_temp_c((float)r35, 10000.0f, 3380.0f), 35.0, 0.02), "NTC: 6.92k -> 35 C");
  // tugun kuchlanishi 35 °C da
  double v35 = 3300.0 * r35 / (10000.0 + r35);
  CHECK(near(ntc_temp_c(ntc_resistance((float)v35, 3300.0f, 10000.0f), 10000.0f, 3380.0f), 35.0, 0.02),
        "NTC: tugun -> harorat (35 C)");
  CHECK(std::isnan(ntc_resistance(0.0f, 3300.0f, 10000.0f)), "NTC: 0 mV -> NAN");
  CHECK(std::isnan(ntc_resistance(3300.0f, 3300.0f, 10000.0f)), "NTC: VS -> NAN");
  // 1 mV xato qancha harorat xatosi beradi (35 C atrofida)
  double dT = ntc_temp_c(ntc_resistance((float)v35 + 1, 3300, 10000), 10000, 3380) - 35.0;
  printf("   info: 1 mV ADC xatosi ~ %.3f C (35 C da)\n", fabs(dT));

  // --- Elektrodlar
  const float VS = 3300, RREF = 100000, VMIN = 80, VMAX = 2450;
  for (double rx : {5e3, 50e3, 100e3, 500e3}) {
    float vf = VS * rx / (RREF + rx), vr = VS * RREF / (RREF + rx);
    float got = electrode_ohm(vf, vr, VS, RREF, VMIN, VMAX);
    char m[64]; snprintf(m, sizeof m, "elektrod Rx=%.0f -> %.0f", rx, got);
    CHECK(near(got, rx, rx * 0.01), m);
  }
  CHECK(std::isinf(electrode_ohm(3300, 0, VS, RREF, VMIN, VMAX)), "elektrod: ochiq zanjir -> INF");
  CHECK(electrode_ohm(0, 3300, VS, RREF, VMIN, VMAX) == 0.0f, "elektrod: qisqa tutashuv -> 0");
  CHECK(electrode_state(INFINITY, 2e6, 2e5, 2e4) == 0, "holat: INF -> quruq");
  CHECK(electrode_state(5e5, 2e6, 2e5, 2e4) == 1, "holat: 500k -> nam");
  CHECK(electrode_state(5e4, 2e6, 2e5, 2e4) == 2, "holat: 50k -> ho'l");
  CHECK(electrode_state(5e3, 2e6, 2e5, 2e4) == 3, "holat: 5k -> juda ho'l");
  CHECK(electrode_state(NAN, 2e6, 2e5, 2e4) == -1, "holat: NAN -> noma'lum");

  // --- Median
  float a[] = {5, 1, 9, 3, 7};
  CHECK(median_f(a, 5) == 5, "median toq");
  float b2[] = {4, 1, 3, 2};
  CHECK(median_f(b2, 4) == 2.5f, "median juft");

  // --- JSON
  Reading rd{1000, enc_c100(34.567f), enc_c100(31.2f), enc_rh10(87.34f), enc_ohm(INFINITY), 0, 0};
  char js[200];
  reading_json(js, sizeof js, rd, 1300);
  printf("   json: %s\n", js);
  CHECK(strstr(js, "\"age_s\":300") != nullptr, "json: age_s");
  CHECK(strstr(js, "\"skin_c\":34.57") != nullptr, "json: skin_c yaxlitlash");
  CHECK(strstr(js, "\"rh\":87.3") != nullptr, "json: rh");
  CHECK(strstr(js, "\"electrode_ohm\":null") != nullptr, "json: ochiq elektrod -> null");
  CHECK(strstr(js, "\"battery_mv\":null") != nullptr, "json: batareya yo'q -> null");
  Reading na{5, NA_I16, NA_I16, NA_U16, 12345, 2, 3870};
  reading_json(js, sizeof js, na, 5);
  printf("   json: %s\n", js);
  CHECK(strstr(js, "\"skin_c\":null,\"air_c\":null,\"rh\":null") != nullptr, "json: yo'q qiymatlar null");
  CHECK(enc_c100(200.0f) == NA_I16 && enc_rh10(101.0f) == NA_U16, "kodlash: chegaradan tashqari -> yo'q");
  printf("Reading hajmi: %zu bayt, 48 ta = %zu bayt RTC\n", sizeof(Reading), 48 * sizeof(Reading));

  printf(fails ? "\n%d ta XATO\n" : "\nHAMMASI O'TDI\n", fails);
  return fails ? 1 : 0;
}
