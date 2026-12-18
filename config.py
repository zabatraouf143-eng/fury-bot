import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
PORT = int(os.getenv("PORT", "10000"))

BOT_VERSION = "V3"

# المطورون الأساسيون (بدون @ وبأحرف صغيرة للمقارنة الآمنة)
PRIMARY_ADMIN = "raouf100k"
SHOP_ADMINS = {"raouf100k", "shad6w66"}

# قناة الإشعارات الخاصة بالمتجر
NOTIFY_CHANNEL = "@daliltika"

# قنوات الاشتراك الإجباري الافتراضية
FORCE_CHANNELS = [
    ("القنات 1", "https://t.me/daliltika", "@daliltika"),
    ("القنات 2", "https://t.me/F_ONDRAY_FF", "@F_ONDRAY_FF"),
    ("القنات 3", "https://t.me/setupvedeo", "@setupvedeo"),
    ("القنات 4", "https://t.me/shadowxtn", "@shadowxtn"),
]

# ترتيب اللغات عند الضغط على زر تغيير اللغة
LANG_CYCLE = ["ar", "fr", "en", "es"]

# عروض المتجر: (المفتاح، النقاط، عدد البوتات)
SHOP_OFFERS = {
    "offer_4": (50, 4),
    "offer_8": (90, 8),
    "offer_12": (130, 12),
}
