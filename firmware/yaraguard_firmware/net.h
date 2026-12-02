// =====================================================================
//  net.h — sozlamalarni saqlash, Wi-Fi sozlash portali, HTTPS orqali yuborish
// =====================================================================
#pragma once
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFiManager.h>        // tzapu/WiFiManager (Library Manager: "WiFiManager")
#include "esp_wifi.h"
#include "config.h"
#include "calc.h"
#include "buffer.h"

// Yakuniy versiya uchun (TLS_INSECURE=false): server domeni ildiz sertifikati (PEM).
static const char* ROOT_CA = nullptr;

// ---------------- Saqlanadigan sozlamalar (NVS) ----------------
struct AppConfig {
  String server_url;   // masalan: https://xxx.up.railway.app
  String token;        // qurilma tokeni
};
static AppConfig cfg;

static void config_load() {
  Preferences p;
  p.begin("yaraguard", true);
  cfg.server_url = p.getString("url", "");
  cfg.token = p.getString("token", "");
  p.end();
  // config.h da to'ldirilgan qiymat bo'lsa, u ustun (NVS dagi eski qiymatdan)
  String du = DEFAULT_SERVER_URL, dt = DEFAULT_DEVICE_TOKEN;
  if (du.length() && du.indexOf("SIZNING-SERVER") < 0) cfg.server_url = du;
  if (dt.length()) cfg.token = dt;
  if (!cfg.server_url.length()) cfg.server_url = du;
  cfg.server_url.trim();
  cfg.token.trim();
  while (cfg.server_url.endsWith("/")) cfg.server_url.remove(cfg.server_url.length() - 1);
}

static void config_save(const String& url, const String& token) {
  Preferences p;
  p.begin("yaraguard", false);
  p.putString("url", url);
  p.putString("token", token);
  p.end();
}

static bool config_ready() {
  return cfg.token.length() >= 16 && cfg.server_url.startsWith("http");
}

static String device_name() {
  uint64_t mac = ESP.getEfuseMac();
  char b[20];
  snprintf(b, sizeof b, "YaraGuard-%04X", (unsigned)(mac >> 32) & 0xFFFF);
  return String(b);
}

// ---------------- Sozlash portali ----------------
// Telefon "YaraGuard-XXXX" Wi-Fi tarmog'iga ulanadi (parol: yaraguard),
// ochilgan sahifada Wi-Fi, server manzili va token kiritiladi.
static bool run_config_portal() {
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);                     // LED yonadi = portal rejimi
  WiFiManager wm;
  wm.setConfigPortalTimeout(PORTAL_TIMEOUT_S);
  wm.setTitle("YaraGuard AI");
  WiFiManagerParameter p_url("url", "Server manzili (https://...)", cfg.server_url.c_str(), 120);
  WiFiManagerParameter p_tok("token", "Qurilma tokeni (botdan)", cfg.token.c_str(), 80);
  wm.addParameter(&p_url);
  wm.addParameter(&p_tok);
  bool saved = false;
  wm.setSaveParamsCallback([&]() { saved = true; });
  wm.setBreakAfterConfig(true);                   // Wi-Fi ulanmasa ham parametrlar saqlansin
  bool ok = wm.startConfigPortal(device_name().c_str(), "yaraguard");
  String url = String(p_url.getValue()); url.trim();
  String tok = String(p_tok.getValue()); tok.trim();
  if (saved && (url.length() || tok.length())) {   // faqat Save bosilganda
    config_save(url.length() ? url : cfg.server_url, tok.length() ? tok : cfg.token);
    config_load();
  }
  digitalWrite(PIN_LED, HIGH);
  pinMode(PIN_LED, INPUT);
  return ok;
}

// ---------------- Wi-Fi ----------------
// NVS da saqlangan tarmoq bormi (WiFi.mode(WIFI_STA) dan keyin chaqiriladi)
static bool wifi_has_saved() {
  wifi_config_t c;
  if (esp_wifi_get_config(WIFI_IF_STA, &c) != ESP_OK) return false;
  return c.sta.ssid[0] != 0;
}

static bool wifi_connect() {
  WiFi.persistent(true);
  WiFi.mode(WIFI_STA);
  if (strlen(DEFAULT_WIFI_SSID) > 0) {             // config.h dagi tarmoq ustun
    Serial.printf("[wifi] config.h: \"%s\" ga ulanish...\n", DEFAULT_WIFI_SSID);
    WiFi.begin(DEFAULT_WIFI_SSID, DEFAULT_WIFI_PASS);
  } else {
    Serial.println("[wifi] portalda saqlangan tarmoqqa ulanish...");
    WiFi.begin();
  }
  // SuperMini C3: yuqori quvvatda antenna muammosi bor, begin() dan keyin pasaytiriladi
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < WIFI_TIMEOUT_MS) delay(100);
  wl_status_t st = WiFi.status();
  if (st == WL_CONNECTED)
    Serial.printf("[wifi] ulandi: IP %s, RSSI %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
  else
    Serial.printf("[wifi] ulanmadi, status=%d (1=tarmoq topilmadi, 4=parol/ulanish xato, 6=uzildi)\n", (int)st);
  return st == WL_CONNECTED;
}

static void wifi_off() {
  WiFi.disconnect(true, false);                    // saqlangan sozlamalar o'chmasin
  WiFi.mode(WIFI_OFF);
}

// ---------------- Yuborish ----------------
// Javob: {"ok":true,"accepted":N,"interval_s":300}. interval_s ixtiyoriy.
RTC_DATA_ATTR static uint32_t rtc_interval_s = 0;   // serverdan kelgan interval (0 = config dagisi)

static int send_batch(uint32_t now_s) {
  if (!config_ready() || rb_count == 0) return -1;

  uint16_t n = rb_count;
  String body;
  body.reserve(220 + (size_t)n * 150);
  body += "{\"fw\":\"" FW_VERSION "\",\"boot\":";
  body += rtc_boot_count;
  body += ",\"dropped\":";
  body += rb_dropped;
  body += ",\"send_fail\":";
  body += rtc_send_fail;
  body += ",\"rssi\":";
  body += WiFi.RSSI();
  body += ",\"readings\":[";
  char item[200];
  for (uint16_t i = 0; i < n; i++) {
    reading_json(item, sizeof item, rb_at(i), now_s);
    if (i) body += ',';
    body += item;
  }
  body += "]}";

  WiFiClientSecure client;
  if (TLS_INSECURE || ROOT_CA == nullptr) client.setInsecure();
  else client.setCACert(ROOT_CA);
  client.setTimeout(HTTP_TIMEOUT_MS / 1000);

  HTTPClient http;
  http.setTimeout(HTTP_TIMEOUT_MS);
  String url = cfg.server_url + "/api/measure";
  if (!http.begin(client, url)) return -2;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " + cfg.token);
  int code = http.POST(body);
  if (code >= 200 && code < 300) {
    String resp = http.getString();
    int k = resp.indexOf("\"interval_s\":");
    if (k >= 0) {
      long v = resp.substring(k + 13).toInt();
      if (v >= 60 && v <= 3600) rtc_interval_s = (uint32_t)v;
    }
    rb_pop(n);                                     // faqat muvaffaqiyatli bo'lsa o'chiriladi
    rtc_send_fail = 0;
  } else {
    rtc_send_fail++;
  }
  http.end();
  Serial.printf("[net] POST %s -> %d (%u ta yozuv)\n", url.c_str(), code, n);
  return code;
}
