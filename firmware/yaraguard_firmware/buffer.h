// =====================================================================
//  buffer.h — chuqur uyqudan keyin ham saqlanadigan (RTC xotira) navbat.
//  Wi-Fi bo'lmasa o'lchovlar yo'qolmaydi, keyingi ulanishda birga yuboriladi.
// =====================================================================
#pragma once
#include <Arduino.h>
#include "config.h"
#include "calc.h"

RTC_DATA_ATTR static Reading  rb_items[BUF_CAP];
RTC_DATA_ATTR static uint16_t rb_head = 0;     // eng eski yozuv indeksi
RTC_DATA_ATTR static uint16_t rb_count = 0;
RTC_DATA_ATTR static uint32_t rb_dropped = 0;  // bufer to'lib, o'chirilgan eski yozuvlar soni

RTC_DATA_ATTR static uint32_t rtc_boot_count = 0;
RTC_DATA_ATTR static uint32_t rtc_send_fail = 0;

static inline void rb_push(const Reading& r) {
  if (rb_count == BUF_CAP) {               // to'la: eng eskisini tashlaymiz
    rb_head = (rb_head + 1) % BUF_CAP;
    rb_count--;
    rb_dropped++;
  }
  rb_items[(rb_head + rb_count) % BUF_CAP] = r;
  rb_count++;
}
static inline const Reading& rb_at(uint16_t i) { return rb_items[(rb_head + i) % BUF_CAP]; }
static inline void rb_pop(uint16_t n) {
  if (n > rb_count) n = rb_count;
  rb_head = (rb_head + n) % BUF_CAP;
  rb_count -= n;
}
