"""Sozlamalar (muhit o'zgaruvchilari / .env)."""
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Telegram
    bot_token: str = ""                 # BotFather dan; bo'sh bo'lsa bot ishga tushmaydi (faqat API)
    admin_ids: str = ""                 # vergul bilan: 12345,67890 (qurilma qo'shish huquqi)

    # Ma'lumotlar bazasi: Railway Postgres (DATABASE_URL) yoki lokal SQLite
    database_url: str = "sqlite+aiosqlite:///./yaraguard.db"

    timezone: str = "Asia/Tashkent"
    app_download_url: str = ""          # APK havolasi (bo'lsa, botdagi "📱 Ilova" xabarida ko'rsatiladi)
    app_web_url: str = "https://yaraguard-ai-production.up.railway.app/app/"  # veb-ilova (PWA)

    # AI maslahat (OpenAI). Kalit bo'lmasa tugma "sozlanmagan" deydi.
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"           # OpenAI hisobingizda mavjud istalgan chat modeli
    openai_base_url: str = "https://api.openai.com/v1"
    ai_min_gap_s: int = 120                     # bir chat uchun so'rovlar orasidagi minimal vaqt
    ai_daily_limit: int = 20                    # bir chat uchun sutkalik limit

    # Qurilma intervallari (soniya)
    default_interval_s: int = 300       # odatiy o'lchov oralig'i
    alert_interval_s: int = 120         # faol ogohlantirish bo'lsa (tezroq kuzatish)

    # Tahlil parametrlari (monitoring uchun; klinik chegara EMAS)
    temp_rise_warn_c: float = 1.0       # shaxsiy bazaviy chiziqdan ko'tarilish
    temp_rise_high_c: float = 2.0
    skin_detached_below_c: float = 30.0 # bundan past -> datchik teriga yaxshi tegmayapti
    rh_saturated: float = 95.0
    rh_saturated_hours: float = 2.0
    zscore_limit: float = 3.5           # modified z-score (median/MAD)
    battery_low_mv: int = 3500
    alert_cooldown_min: int = 60
    offline_after_min: int = 20         # shuncha vaqt ma'lumot kelmasa -> "aloqa yo'q"

    @property
    def db_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        return url

    @property
    def admins(self) -> set[int]:
        return {int(x) for x in self.admin_ids.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()}

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
