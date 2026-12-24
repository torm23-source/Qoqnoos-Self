# -*- coding: utf-8 -*-
"""ققنوس سلف v2 — Qoqnoos Self"""
import asyncio, random, sqlite3, json, time, os, ast, base64, logging, re, sys, html, csv, io
from datetime import datetime
from zoneinfo import ZoneInfo as _ZI
from datetime import timezone as _tz, timedelta as _td
def ZoneInfo(key):
    """اگه دیتابیس منطقه‌ی زمانی روی گوشی/سرور نصب نبود (مثل پایدروید)، تهران رو با ساعت ثابت +۰۳:۳۰ می‌سازه"""
    try: return _ZI(key)
    except Exception:
        if key == "Asia/Tehran": return _tz(_td(hours=3, minutes=30), "Asia/Tehran")
        raise

try:
    import httpx
except Exception:
    httpx = None

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.request import HTTPXRequest
from telegram.ext import (Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, InlineQueryHandler, ContextTypes, filters)
from telethon import TelegramClient, errors, events
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.functions.account import UpdateStatusRequest, UpdateProfileRequest
from telethon.tl.functions.photos import UploadProfilePhotoRequest
from telethon.tl.functions.contacts import BlockRequest, UnblockRequest
from telethon.tl import functions as tlf, types as tlt


# ======================================================================
#  بارگذار ماژول‌های داخلی — کل ربات توی همین یک فایله (بدون فایل کناری)
#  بخش‌های بعد از پایان فایل با #@@MODULE جدا شدن و موقع اجرا ساخته می‌شن.
# ======================================================================
def _load_embedded():
    import types as _t
    _MK, _DK = "#@@" + "MODULE ", "#@@" + "DATA "
    _path = globals().get("__file__") or sys.argv[0]
    with open(_path, encoding="utf-8") as _f:
        _lines = _f.read().split("\n")
    _secs, _cur = {}, None
    for _ln in _lines:
        if _ln.startswith(_MK): _cur = ("m", _ln[len(_MK):].strip()); _secs[_cur] = []
        elif _ln.startswith(_DK): _cur = ("d", _ln[len(_DK):].strip()); _secs[_cur] = []
        elif _cur is not None: _secs[_cur].append(_ln)
    data = {k[1]: "\n".join(l[3:] if l.startswith("#| ") else l.lstrip("#|") for l in v) for k, v in _secs.items() if k[0] == "d"}
    order = [k[1] for k in _secs if k[0] == "m"]
    mods = {}
    for n in order:
        m = _t.ModuleType(n); m.__file__ = _path; m._DATA = data; sys.modules[n] = m; mods[n] = m
    for n in order:
        exec(compile("\n".join(_secs[("m", n)]), f"<{n}>", "exec"), mods[n].__dict__)
    return mods

_load_embedded()
import texts, ai_brain, selfcmds, selfcmds2, ui, admin_panel

# ============ CONFIG ============
BOT_TOKEN = os.getenv("BOT_TOKEN", "8231422443:AAFdNkbf_VDwVnrMw-OdVtrV53UCedoMKJA")
ADMIN_ID = 8859202947
API_ID = 31195676
API_HASH = os.getenv("API_HASH", "5f9be8f60a8c0d85fd034ecb2d8c3752")
DB_NAME = "qoqnoos.db"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _pick_data_dir():
    """پوشه‌ی ثابت داده‌ها (دیتابیس + سشن‌ها + بکاپ‌ها) — بیرون از پوشه‌ی کد، تا با آپدیت سورس پاک نشه.
    با متغیر محیطی QOQ_DATA_DIR می‌تونی عوضش کنی. پیش‌فرض: پوشه‌ی qoqnoos_data توی home."""
    cands = []
    if os.getenv("QOQ_DATA_DIR"): cands.append(os.getenv("QOQ_DATA_DIR"))
    cands.append(os.path.join(os.path.expanduser("~"), "qoqnoos_data"))
    cands.append(os.path.join(BASE_DIR, "qoqnoos_data"))
    for d in cands:
        try:
            os.makedirs(d, exist_ok=True)
            t = os.path.join(d, ".w"); open(t, "w").write("1"); os.remove(t)
            return d
        except Exception: continue
    return BASE_DIR


DATA_DIR = _pick_data_dir()
DB_PATH = os.path.join(DATA_DIR, DB_NAME)
SESSIONS_DIR = os.path.join(DATA_DIR, "sessions")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")


def _migrate_legacy_data():
    """اگه نسخه‌ی قبلی کنار سورس دیتابیس/سشن ساخته بود، یک‌بار (کپی، نه حذف) به پوشه‌ی جدید منتقل می‌شه"""
    import shutil
    try:
        if os.path.exists(DB_PATH): return
        for base in dict.fromkeys([BASE_DIR, os.getcwd()]):
            old = os.path.join(base, DB_NAME)
            if os.path.exists(old) and os.path.abspath(old) != os.path.abspath(DB_PATH):
                shutil.copy2(old, DB_PATH)
                osd = os.path.join(base, "sessions")
                if os.path.isdir(osd) and os.path.abspath(osd) != os.path.abspath(SESSIONS_DIR):
                    os.makedirs(SESSIONS_DIR, exist_ok=True)
                    for fn in os.listdir(osd):
                        if not os.path.exists(os.path.join(SESSIONS_DIR, fn)): shutil.copy2(os.path.join(osd, fn), os.path.join(SESSIONS_DIR, fn))
                print(f"📦 داده‌های قبلی از {base} به {DATA_DIR} منتقل شد.")
                return
    except Exception as e: print(f"⚠️ انتقال داده‌های قبلی ناموفق بود: {e}")


_migrate_legacy_data()
os.makedirs(SESSIONS_DIR, exist_ok=True); os.makedirs(BACKUP_DIR, exist_ok=True)
AI_API_KEY = os.getenv("AI_API_KEY", "")
BOT_USERNAME = ""
STARTED_AT = time.time()
VERSION = "1.5"
# ============ SERVER / HOST — سرور یا هاست (اختیاری) ============
# اگه سرور (VPS) خریدی مشخصاتش رو همین‌جا پر کن؛ ربات موقع اجرا خودش رو (با دیتابیس و سشن‌ها) روی سرور نصب و روشن می‌کنه
# و دیگه لازم نیست گوشیت روشن بمونه. اگه خالی بذاری همه‌چیز مثل قبل روی همین گوشی/سیستم اجرا می‌شه (گوشی = واسط).
SERVER_HOST = ""            # آی‌پی یا دامنه‌ی سرور، مثلاً "185.10.20.30"
SERVER_PORT = 22
SERVER_USER = "root"
SERVER_PASSWORD = ""        # رمز SSH  (یا به‌جاش کلید خصوصی بده)
SERVER_KEY_FILE = ""        # مسیر فایل کلید خصوصی SSH (اختیاری)
SERVER_DIR = "/opt/qoqnoos" # پوشه‌ی نصب روی سرور
SERVER_PYTHON = "python3"
SERVER_SYNC_DATA = True     # دیتابیس و سشن‌های فعلی هم یک‌بار به سرور منتقل بشه (اگه روی سرور نباشن)
# هاست اشتراکی (cPanel/DirectAdmin) که SSH نداره: فقط فایل رو با FTP آپلود می‌کنه؛ روشن‌کردنش از «Setup Python App» خودِ هاسته.
HOST_FTP_HOST = ""
HOST_FTP_USER = ""
HOST_FTP_PASSWORD = ""
HOST_FTP_DIR = "/"
SERVER_HOST = os.getenv("QOQ_SERVER_HOST", SERVER_HOST).strip()
SERVER_PASSWORD = os.getenv("QOQ_SERVER_PASSWORD", SERVER_PASSWORD)

def deploy_to_server():
    """True = روی سرور نصب و روشن شد (اجرای محلی لازم نیست)  |  False = ناموفق/خالی → ربات روی همین دستگاه اجرا می‌شه"""
    if HOST_FTP_HOST and HOST_FTP_USER and not SERVER_HOST:
        try:
            import ftplib
            ftp = ftplib.FTP(HOST_FTP_HOST, timeout=30); ftp.login(HOST_FTP_USER, HOST_FTP_PASSWORD); ftp.cwd(HOST_FTP_DIR)
            with open(os.path.abspath(__file__), "rb") as f: ftp.storbinary("STOR qoqnoos.py", f)
            ftp.quit()
            print("✅ فایل با FTP روی هاست آپلود شد. توی پنل هاست (Setup Python App) فایل qoqnoos.py رو اجرا کن. فعلاً ربات روی همین دستگاه اجرا می‌شه.")
        except Exception as e: print(f"⚠️ آپلود FTP ناموفق: {e}")
        return False
    if not SERVER_HOST: return False
    try:
        try: import paramiko
        except ImportError:
            import subprocess; subprocess.call([sys.executable, "-m", "pip", "install", "-q", "paramiko"]); import paramiko
        print(f"🌐 اتصال به سرور {SERVER_HOST} ...")
        cl = paramiko.SSHClient(); cl.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kw = dict(hostname=SERVER_HOST, port=SERVER_PORT, username=SERVER_USER, timeout=30)
        if SERVER_KEY_FILE: kw["key_filename"] = SERVER_KEY_FILE
        if SERVER_PASSWORD: kw["password"] = SERVER_PASSWORD
        cl.connect(**kw)
        def sh(cmd, t=600):
            _, o, e = cl.exec_command(cmd, timeout=t); out = o.read().decode("utf-8", "ignore"); er = e.read().decode("utf-8", "ignore"); return o.channel.recv_exit_status(), out, er
        sh(f"mkdir -p {SERVER_DIR}/sessions")
        sf = cl.open_sftp()
        sf.put(os.path.abspath(__file__), f"{SERVER_DIR}/qoqnoos.py")
        def remote_has(path):
            try: sf.stat(path); return True
            except IOError: return False
        if SERVER_SYNC_DATA:
            dbp = DB_PATH
            if os.path.exists(dbp) and not remote_has(f"{SERVER_DIR}/{DB_NAME}"): sf.put(dbp, f"{SERVER_DIR}/{DB_NAME}")
            sd = SESSIONS_DIR
            if os.path.isdir(sd):
                for fn in os.listdir(sd):
                    if not remote_has(f"{SERVER_DIR}/sessions/{fn}"): sf.put(os.path.join(sd, fn), f"{SERVER_DIR}/sessions/{fn}")
        sf.close()
        print("📦 نصب کتابخانه‌ها روی سرور (ممکنه چند دقیقه طول بکشه) ...")
        sh(f"{SERVER_PYTHON} -m pip install -q python-telegram-bot telethon httpx tzdata 2>&1 || {SERVER_PYTHON} -m pip install -q --break-system-packages python-telegram-bot telethon httpx tzdata 2>&1")
        unit = (f"[Unit]\nDescription=Qoqnoos\nAfter=network-online.target\n[Service]\nWorkingDirectory={SERVER_DIR}\nEnvironment=QOQ_ON_SERVER=1\nEnvironment=QOQ_HOSTED=1\n"
                f"ExecStart={SERVER_PYTHON} {SERVER_DIR}/qoqnoos.py\nRestart=always\nRestartSec=5\n[Install]\nWantedBy=multi-user.target\n")
        c, _, _ = sh("command -v systemctl >/dev/null && echo ok")
        _, has_sd, _ = sh("command -v systemctl >/dev/null && echo ok")
        if "ok" in has_sd:
            sh(f"printf '%s' '{unit}' > /etc/systemd/system/qoqnoos.service && systemctl daemon-reload && systemctl enable qoqnoos >/dev/null 2>&1 && systemctl restart qoqnoos")
        else:
            sh(f"pkill -f '{SERVER_DIR}/qoqnoos.py'; cd {SERVER_DIR} && QOQ_ON_SERVER=1 QOQ_HOSTED=1 nohup {SERVER_PYTHON} qoqnoos.py > bot.log 2>&1 &")
        _, st, _ = sh("sleep 4; systemctl is-active qoqnoos 2>/dev/null || pgrep -f qoqnoos.py | head -1")
        cl.close()
        if st.strip() and st.strip() != "failed" and "inactive" not in st:
            print("✅ ربات روی سرور نصب و روشن شد؛ دیگه لازم نیست گوشی روشن بمونه. (لاگ: journalctl -u qoqnoos -f)")
            return True
        print(f"⚠️ سرویس روی سرور بالا نیومد ({st.strip()}). ربات فعلاً روی همین دستگاه اجرا می‌شه.")
    except Exception as e:
        print(f"⚠️ اتصال/نصب روی سرور ناموفق بود: {type(e).__name__}: {e}\n   ربات فعلاً روی همین دستگاه (گوشی) اجرا می‌شه.")
    return False

# ============ HOSTING / NETWORK — تنظیمات هاست و فیلترشکن ============
# اگه هاست/سرور خریدی: HOSTED = True بذار → ربات اگه خطا بخوره خودش دوباره بالا میاد و همیشه روشن می‌مونه.
# اگه هاست نداری: HOSTED = False بذار و با VPN گوشی/سیستم اجرا کن (VPN باید کل دستگاه رو بگیره).
HOSTED = False
AUTO_RESTART = None          # None = همراه HOSTED  |  True/False = دستی
KEEPALIVE_PORT = 0           # بعضی هاست‌ها (Render/Replit/Koyeb ...) پورت وب می‌خوان؛ مثلاً 8080
# اگه VPN تو به‌صورت پروکسی محلی کار می‌کنه (مثلاً v2rayNG/Nekobox) آدرسش رو اینجا بذار؛ وگرنه خالی بذار:
PROXY_URL = ""               # مثال: "socks5://127.0.0.1:10808"  یا  "http://127.0.0.1:10809"
MTPROTO_PROXY = ""           # پروکسی MTProto فقط برای سلف‌ها (اکانت‌ها): "host:port:secret"
# (همه‌ی این‌ها با متغیر محیطی هم قابل تنظیمن: QOQ_HOSTED=1 | QOQ_PROXY=... | QOQ_MTPROXY=... | PORT=...)
def _env_bool(k, d):
    v = os.getenv(k)
    return d if v is None else v.strip().lower() in ("1", "true", "yes", "on")
HOSTED = _env_bool("QOQ_HOSTED", HOSTED)
PROXY_URL = os.getenv("QOQ_PROXY", PROXY_URL).strip()
MTPROTO_PROXY = os.getenv("QOQ_MTPROXY", MTPROTO_PROXY).strip()
try: KEEPALIVE_PORT = int(os.getenv("PORT") or os.getenv("QOQ_PORT") or KEEPALIVE_PORT or 0)
except ValueError: pass
if AUTO_RESTART is None: AUTO_RESTART = HOSTED
AUTO_RESTART = _env_bool("QOQ_AUTO_RESTART", AUTO_RESTART)

def tele_net_kwargs():
    """تنظیمات شبکه‌ی Telethon (پروکسی)"""
    kw = {}
    try:
        if MTPROTO_PROXY:
            from telethon.network import connection as _cn
            h, p, sec = MTPROTO_PROXY.split(":", 2)
            kw["connection"] = _cn.ConnectionTcpMTProxyRandomizedIntermediate; kw["proxy"] = (h, int(p), sec)
        elif PROXY_URL:
            import urllib.parse as _up
            u = _up.urlparse(PROXY_URL); sch = {"socks5": "socks5", "socks5h": "socks5", "socks4": "socks4", "http": "http", "https": "http"}.get(u.scheme, "socks5")
            kw["proxy"] = (sch, u.hostname, u.port, True, u.username, u.password)
    except Exception as e: print(f"⚠️ تنظیم پروکسی خوانده نشد: {e}")
    return kw

def start_keepalive():
    if not KEEPALIVE_PORT: return
    import threading, http.server
    class _H(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"Qoqnoos OK")
        def log_message(self, *a): pass
    threading.Thread(target=lambda: http.server.ThreadingHTTPServer(("0.0.0.0", KEEPALIVE_PORT), _H).serve_forever(), daemon=True).start()

AI_BASE_URL = "https://api.groq.com/openai/v1"
AI_MODEL = "llama-3.3-70b-versatile"

DEFAULT_PRICES = {"self_activate":50,"self_per_day":10,"ai_per_minute":2,
    "daily":5,"new_user":3,"referral_bonus":50,"config":5,"bet":1}
DEFAULT_SETTINGS = {
    "paid_mode": "0", "card_name": "ابوالفضل مدنی", "card_number": "6037998218000270", "card_enabled": "1", "gw_enabled": "0",
    "gw_merchant": "", "gw_sandbox": "0", "gw_callback": "", "ref_paid_days": "2", "pay_min": "10000", "pay_max": "10000000",
    "pp_30": "150000", "pp_90": "400000", "pp_180": "700000", "auto_backup": "1", "backup_hours": "24",
    "force_channel": "", "force_channel_enabled": "0",
    "enemy_default_words": "جوابت رو بعداً می‌دم 😏\nاینقدر حرف نزن 😎\nنوبتت تموم شد 🕶\nبه من چه 🤷‍♂️",
    "friend_default_words": "سلام دوست خوبم ❤️\nخوش اومدی 🌸\nقربونت برم 🥰",
    "rafigh_default_words": "سلام رفیق 🤝\nچاکریم داداش 😎\nجانم رفیق، بگو ✌️",
    "react_enemy_emojis": "😡,🤬,👎", "react_friend_emojis": "❤️,🥰,🔥", "react_rafigh_emojis": "😎,🤝,👍",
    "trial_bonus_coins": "20", "use_12h_clock": "0", "rate_limit_per_minute": "20",
    # ویژگی‌ها (۱ = روشن)
    "feat_daily": "1", "feat_referral": "1", "feat_trial": "1", "feat_bet": "1", "feat_games": "1",
    "feat_transfer": "1", "feat_ai_brain": "1", "feat_self_sale": "1", "feat_gift": "1",
    "feat_registration": "1", "feat_support": "1", "feat_discount": "1", "maintenance": "0",
    # شرطبندی
    "bet_min": "10", "bet_max": "10000", "bet_win_pct": "45", "bet_lose_pct": "50", "bet_tie_pct": "5",
    # هدیه روزانه / انتقال / سلف
    "daily_streak_bonus": "2", "daily_max_bonus": "30", "daily_cooldown_h": "24",
    "transfer_fee_pct": "0", "transfer_min": "1", "self_default_minutes": "1440",
    # اعلان‌ها به ادمین
    "notify_new_user": "1", "notify_self": "1", "notify_ticket": "1", "notify_big_bet": "1",
    "big_bet_threshold": "5000", "notify_error": "1",
    # هوش مصنوعی
    "ai_use_api": "1", "ai_api_key": "", "ai_base_url": "", "ai_model": "",
    "cd_enemy": "0", "cd_friend": "0", "cd_rafigh": "0", "feat_league": "1", "duel_fee_pct": "5", "trophy_win": "25", "trophy_loss": "15", "duel_min": "10", "duel_max": "10000", "prize_season_1": "7", "prize_season_2": "3", "prize_season_3": "1", "prize_week_1": "500", "prize_week_2": "300", "prize_week_3": "100", "mission_bet_target": "3", "mission_bet_reward": "50", "mission_duel_target": "1", "mission_duel_reward": "80", "mission_dwin_target": "1", "mission_dwin_reward": "100", "assist_offline_min": "10", "assist_pause_min": "30", "ai_timeout": "12", "learn_max": "500", "ai_max_tokens": "300", "reply_delay_min": "1", "reply_delay_max": "3",
}
SECRETARY_COOLDOWN = 300
SPAM_MAX = 20
UNIT_TO_MIN = {"minute":1,"min":1,"m":1,"دقیقه":1,"hour":60,"h":60,"ساعت":60,
    "day":1440,"d":1440,"روز":1440,"month":43200,"ماه":43200}
WORLD_CLOCK = {"تهران":"Asia/Tehran","iran":"Asia/Tehran","japan":"Asia/Tokyo",
    "ژاپن":"Asia/Tokyo","germany":"Europe/Berlin","آلمان":"Europe/Berlin",
    "turkey":"Europe/Istanbul","ترکیه":"Europe/Istanbul","usa":"America/New_York",
    "امریکا":"America/New_York","uk":"Europe/London","انگلیس":"Europe/London",
    "uae":"Asia/Dubai","امارات":"Asia/Dubai","china":"Asia/Shanghai","چین":"Asia/Shanghai"}
CIPHER_KEY = 0x5A

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("qoqnoos")

# ============ FANCY ============
FANCY = {
    "silence_added": ["🔇✨ قربان ساکتش کردم! هر چی بگه محو میشه 😎",
        "🤫 یه مزاحم جدید ساکت شد! حالا ما حرف می‌زنیم 💅",
        "🔇 بستیم دهنش رو رئیس! آرامش برقرار شد 😌"],
    "silence_removed": ["🔊✨ صدا برگشت! دوباره می‌تونه حرف بزنه 🕊",
        "🎤 ماکروفون روشن شد!"],
    "enemy_added": ["⚔️😈 عاشق این تصمیمم! از الان هر چی بگه جواب دندون‌شکن می‌گیره 🔥",
        "💀 به لیست سیاه اضافه شد! 😎",
        "🎯 یه دشمن جدید! شکارچی‌هامون آماده‌ان 🏹"],
    "enemy_removed": ["🕊 از دشمنی خارج شد! آفرین به تساهل رئیس 😌"],
    "friend_added": ["💛🥰 سلیقه‌ت حرف نداره! از الان با محبت باهاش برخورد می‌کنیم 🌸",
        "🤝 یه دوست جدید! دنیا قشنگ‌تر شد 🎉"],
    "friend_removed": ["💔 از دوستی حذف شد."],
    "rafigh_added": ["🤝 یه رفیق جدید! حالا با هم حال می‌کنیم 😎🎉"],
    "rafigh_removed": ["🤝 از رفیق‌ها حذف شد."],
    "pin": ["📌 سنجاق شد! بالای چت دیده میشه 👌"],
    "emoji_set": ["🔥 ایموجی ست شد! از الان پیام‌ها با {e} شروع میشن ✨"],
    "emoji_removed": ["🧹 ایموجی حذف شد!"],
    "quote_on": ["💬 نقل‌قول روشن! پیام‌ها توی حباب شیک دیده میشن 🎨"],
    "quote_off": ["📝 نقل‌قول خاموش!"],
    "bold_on": ["🔠 بولد روشن! پیام‌ها ضخیم و جذاب 🌟"],
    "bold_off": ["🔡 بولد خاموش!"],
    "always_online_on": ["📶 همیشه آنلاین! کسی فکر نمی‌کنه خوابی 😎"],
    "always_online_off": ["📴 همیشه آنلاین خاموش!"],
    "nameclock_on": ["🕒 ساعت زنده توی نام فعال شد! ⏰"],
    "nameclock_off": ["🕒 ساعت از نام حذف شد!"],
    "bioclock_on": ["🕒 ساعت زنده توی بیو فعال شد! ⏰"],
    "bioclock_off": ["🕒 ساعت از بیو حذف شد!"],
    "ai_on": ["🤖✨ هوش مصنوعی فعال شد! هر دقیقه {cost} سکه کم میشه 🧠"],
    "ai_off": ["🔕 AI خاموش شد! خودت جواب بده 😅"],
    "panel_ready": ["🦅 پنل مدیریتی اکانتت آماده شد!\nبرو توی پیوی ربات، همین الان می‌فرستمش 👇"],
    "help": ["📜 *دستورات سلف*\n\n"
        "🔇 `.سکوت` / `.حذف سکوت`\n⚔️ `.دشمن` / `.حذف دشمن`\n"
        "💛 `.دوست` / `.حذف دوست`\n🤝 `.رفیق` / `.حذف رفیق`\n"
        "🗑 `.پاک` | 📌 `.پین`\n🤖 `.ai on|off` / `.ai سوال`\n"
        "🎨 `.ایموجی 🔥`\n💬 `.نقل قول` | 🔠 `.بولد`\n📶 `.همیشه آنلاین`\n"
        "🕒 `.ساعت نام` / `.ساعت بیو` / `.ساعت japan`\n🎰 `.قرعه کشی`\n"
        "🔤 `.فونت متن`\n🔐 `.رمزنگاری` / `.رمزگشایی`\n🧮 `.محاسبه 2+2`\n"
        "🆔 `.ایدی`\n✏️ `.نام` / `.بیو`\n🖼 `.عکس` / `.حذف عکس`\n"
        "🎲 `.شرط 100`\n📢 `.اسپم 5 سلام`\n🦅 `.پنل`"],
}
class HTMLText(str):
    """متن HTML (fancy) — برای تشخیص parse_mode"""

# پیام‌های خروجی سلف — رسمی، قابل‌ویرایش از پنل ادمین. متغیرها: {user} {name} {id} {username} {chat}
SMSG = {
    "silence_added": ("🔇 سکوت کاربر", "user name id username chat", ["🔇 <b>سکوت فعال شد</b>\n━━━━━━━━━━━━━━━\n👤 کاربر: {user}\n🆔 شناسه: <code>{id}</code>\nپیام‌های این کاربر از این پس به‌صورت خودکار حذف می‌شود."]),
    "silence_removed": ("🔊 رفع سکوت", "user name id username chat", ["🔊 <b>سکوت برداشته شد</b>\n━━━━━━━━━━━━━━━\n👤 کاربر: {user}\nاین کاربر دوباره می‌تواند پیام ارسال کند."]),
    "enemy_added": ("⚔️ افزودن دشمن", "user name id username chat", ["⚔️ <b>کاربر به فهرست دشمنان افزوده شد</b>\n━━━━━━━━━━━━━━━\n👤 {user}\n🆔 <code>{id}</code>\nبه پیام‌های این کاربر پاسخ خودکار داده خواهد شد."]),
    "enemy_removed": ("🕊 حذف دشمن", "user name id username chat", ["🕊 <b>کاربر از فهرست دشمنان حذف شد</b>\n👤 {user}"]),
    "friend_added": ("💛 افزودن دوست", "user name id username chat", ["💛 <b>کاربر به فهرست دوستان افزوده شد</b>\n━━━━━━━━━━━━━━━\n👤 {user}\n🆔 <code>{id}</code>"]),
    "friend_removed": ("💔 حذف دوست", "user name id username chat", ["💔 <b>کاربر از فهرست دوستان حذف شد</b>\n👤 {user}"]),
    "rafigh_added": ("🤝 افزودن رفیق", "user name id username chat", ["🤝 <b>کاربر به فهرست رفیق‌ها افزوده شد</b>\n━━━━━━━━━━━━━━━\n👤 {user}\n🆔 <code>{id}</code>"]),
    "rafigh_removed": ("🤝 حذف رفیق", "user name id username chat", ["🤝 <b>کاربر از فهرست رفیق‌ها حذف شد</b>\n👤 {user}"]),
    "banned": ("🚫 بن کاربر", "user name id username chat", ["🚫 <b>کاربر مسدود شد</b>\n━━━━━━━━━━━━━━━\n👤 {user}\n💬 گروه: {chat}"]),
    "unbanned": ("✅ رفع بن", "user name id username chat", ["✅ <b>مسدودیت کاربر برداشته شد</b>\n👤 {user}\n💬 گروه: {chat}"]),
    "blocked": ("⛔ بلاک", "user name id username", ["⛔ <b>کاربر بلاک شد</b>\n👤 {user}"]),
    "unblocked": ("✅ رفع بلاک", "user name id username", ["✅ <b>بلاک کاربر برداشته شد</b>\n👤 {user}"]),
    "quote_on": ("نقل‌قول روشن", "", ["✅ <b>نقل‌قول خودکار فعال شد.</b>"]),
    "quote_off": ("نقل‌قول خاموش", "", ["☑️ <b>نقل‌قول خودکار غیرفعال شد.</b>"]),
    "bold_on": ("بولد روشن", "", ["✅ <b>بولد خودکار فعال شد.</b>"]),
    "bold_off": ("بولد خاموش", "", ["☑️ <b>بولد خودکار غیرفعال شد.</b>"]),
    "always_online_on": ("همیشه آنلاین روشن", "", ["🟢 <b>حالت «همیشه آنلاین» فعال شد.</b>"]),
    "always_online_off": ("همیشه آنلاین خاموش", "", ["⚪ <b>حالت «همیشه آنلاین» غیرفعال شد.</b>"]),
    "nameclock_on": ("ساعت نام روشن", "", ["🕒 <b>ساعت زنده در نام فعال شد.</b>"]),
    "nameclock_off": ("ساعت نام خاموش", "", ["🕒 <b>ساعت زنده در نام غیرفعال شد.</b>"]),
    "bioclock_on": ("ساعت بیو روشن", "", ["🕒 <b>ساعت زنده در بیو فعال شد.</b>"]),
    "bioclock_off": ("ساعت بیو خاموش", "", ["🕒 <b>ساعت زنده در بیو غیرفعال شد.</b>"]),
    "emoji_set": ("تنظیم ایموجی پیشوند", "e", ["✅ ایموجی پیشوند روی {e} تنظیم شد."]),
    "emoji_removed": ("حذف ایموجی پیشوند", "", ["☑️ ایموجی پیشوند حذف شد."]),
    "self_off": ("خاموش‌شدن سلف", "", ["🔴 <b>سلف خاموش شد.</b>\nبرای روشن‌کردن: <code>.روشن</code>"]),
    "self_on": ("روشن‌شدن سلف", "", ["🟢 <b>سلف دوباره روشن شد.</b>"]),
    "ai_on": ("هوش مصنوعی روشن", "cost", ["🤖 <b>پاسخ‌گویی هوشمند فعال شد.</b>\nهزینه: {cost} سکه در دقیقه."]),
    "ai_off": ("هوش مصنوعی خاموش", "", ["🤖 <b>پاسخ‌گویی هوشمند غیرفعال شد.</b>"]),
    "panel_ready": ("پنل آماده", "", ["🦅 پنل شما آماده است."]),
    "pin": ("سنجاق", "", ["📌 پیام سنجاق شد."]),
}


def fancy(k, **kw):
    custom = get_setting(f"smsg_{k}")
    variants = [v.strip() for v in custom.split("\n===\n") if v.strip()] if custom else (SMSG[k][2] if k in SMSG else None)
    if variants:
        return HTMLText(re.sub(r"\{(\w+)\}", lambda m: str(kw.get(m.group(1), m.group(0))), random.choice(variants)))
    s = random.choice(FANCY.get(k, [k]))
    try: return s.format(**kw)
    except Exception: return s


class SelfEvt:
    """پراکسی رویداد سلف: اولین پاسخ، خودِ پیام دستور رو ویرایش می‌کنه (به‌جای ارسال پیام جدید)"""
    def __init__(self, ev): self._ev = ev; self._used = False
    def __getattr__(self, n): return getattr(self._ev, n)
    async def reply(self, text=None, **kw):
        pm = kw.pop("parse_mode", None) or ("html" if isinstance(text, HTMLText) else None)
        if not self._used and text and not kw.get("file") and len(text) < 4000:
            self._used = True
            try: return await self._ev.edit(text, parse_mode=pm, link_preview=False)
            except Exception as e:
                if "not modified" in str(e).lower(): return self._ev.message
                log.debug(f"edit-in-place failed: {e}")
        return await self._ev.reply(text, parse_mode=pm, **kw)
    async def edit(self, *a, **k): self._used = True; return await self._ev.edit(*a, **k)

# ============ FONTS / UTILS ============
_FM = {
    "bold": {**{chr(c):chr(0x1D400+c-65) for c in range(65,91)},**{chr(c):chr(0x1D41A+c-97) for c in range(97,123)}},
    "italic": {**{chr(c):chr(0x1D434+c-65) for c in range(65,91)},**{chr(c):chr(0x1D44E+c-97) for c in range(97,123)}},
    "bold_italic": {**{chr(c):chr(0x1D468+c-65) for c in range(65,91)},**{chr(c):chr(0x1D482+c-97) for c in range(97,123)}},
    "script": {**{chr(c):chr(0x1D49C+c-65) for c in range(65,91)},**{chr(c):chr(0x1D4B6+c-97) for c in range(97,123)}},
    "fraktur": {**{chr(c):chr(0x1D504+c-65) for c in range(65,91)},**{chr(c):chr(0x1D51E+c-97) for c in range(97,123)}},
    "double": {**{chr(c):chr(0x1D538+c-65) for c in range(65,91)},**{chr(c):chr(0x1D552+c-97) for c in range(97,123)}},
    "sans_bold": {**{chr(c):chr(0x1D5D4+c-65) for c in range(65,91)},**{chr(c):chr(0x1D5EE+c-97) for c in range(97,123)}},
    "sans_italic": {**{chr(c):chr(0x1D608+c-65) for c in range(65,91)},**{chr(c):chr(0x1D622+c-97) for c in range(97,123)}},
    "mono": {**{chr(c):chr(0x1D670+c-65) for c in range(65,91)},**{chr(c):chr(0x1D68A+c-97) for c in range(97,123)}},
    "circled": {**{chr(c):chr(0x24B6+c-65) for c in range(65,91)},**{chr(c):chr(0x24D0+c-97) for c in range(97,123)}},
    "squared": {**{chr(c):chr(0x1F130+c-65) for c in range(65,91)}},
    "fullwidth": {**{chr(c):chr(0xFF21+c-65) for c in range(65,91)},**{chr(c):chr(0xFF41+c-97) for c in range(97,123)}},
}
for _n, _b in {"bold": 0x1D7CE, "double": 0x1D7D8, "sans_bold": 0x1D7EC, "mono": 0x1D7F6, "fullwidth": 0xFF10}.items():
    _FM[_n].update({str(_i): chr(_b + _i) for _i in range(10)})
_FM["circled"].update({str(_i): (chr(0x2460 + _i - 1) if _i else "⓪") for _i in range(10)})
_FM["sans"] = {**{chr(c): chr(0x1D5A0 + c - 65) for c in range(65, 91)}, **{chr(c): chr(0x1D5BA + c - 97) for c in range(97, 123)},
               **{str(i): chr(0x1D7E2 + i) for i in range(10)}}
_FM["sans_bold_italic"] = {**{chr(c): chr(0x1D63C + c - 65) for c in range(65, 91)}, **{chr(c): chr(0x1D656 + c - 97) for c in range(97, 123)}}
_FN_FA = {"bold":"بولد","italic":"ایتالیک","bold_italic":"بولد ایتالیک","script":"اسکریپت",
    "fraktur":"فراکتور","double":"دابل","sans_bold":"سنس بولد","sans_italic":"سنس ایتالیک",
    "mono":"مونو","circled":"دایره‌ای","squared":"مربعی","fullwidth":"تمام‌عرض","sans":"سنس","sans_bold_italic":"سنس بولد ایتالیک","typing":"تایپی ⌨️","normal":"عادی (خاموش)"}
_FM["typing"] = {}          # فونت «تایپی»: متن تغییر نمی‌کنه، فقط به‌صورت تایپ‌شدن نمایش داده می‌شه

def style_text(t, s):
    m = _FM.get(s)
    return "".join(m.get(c, c) for c in t) if m else t

def list_fonts():
    return list(_FM.keys())

def encrypt(t):
    return base64.urlsafe_b64encode(bytes(b ^ CIPHER_KEY for b in t.encode())).decode()

def decrypt(t):
    return bytes(b ^ CIPHER_KEY for b in base64.urlsafe_b64decode(t.encode())).decode("utf-8","replace")

_SAFE = (ast.Expression,ast.BinOp,ast.UnaryOp,ast.Constant,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow,ast.Mod,ast.FloorDiv,ast.USub,ast.UAdd)

def safe_calc(e):
    n = ast.parse(e, mode="eval")
    for x in ast.walk(n):
        if not isinstance(x, _SAFE): raise ValueError("عبارت نامعتبر")
    return eval(compile(n, "<c>", "eval"))

TITLES = [(1,"🥚 نوزاد"),(10,"🌱 تازه‌کار"),(50,"🧭 جوینده"),(100,"⚡ فعال"),
    (500,"💪 باتجربه"),(1000,"💼 حرفه‌ای"),(5000,"🚀 پیشرو"),(10000,"👑 میلیونر"),
    (50000,"🦾 نیمه‌افسانه"),(100000,"🏆 سلطان"),(1000000,"🌟 اسطوره"),(float("inf"),"♾️")]

def get_title(c):
    for l, n in TITLES:
        if c < l: return n
    return TITLES[-1][1]

# ============ DB ============
db = None
SCHEMA_EXTRA = [
    "CREATE TABLE IF NOT EXISTS twallet (user_id INTEGER PRIMARY KEY, bal INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS err_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, place TEXT, msg TEXT)",
    "CREATE TABLE IF NOT EXISTS wtx (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, amount INTEGER, meta TEXT, created_at REAL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS receipts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER DEFAULT 0, kind TEXT, file_id TEXT DEFAULT '', status TEXT DEFAULT 'pending', created_at REAL DEFAULT 0, decided_by INTEGER DEFAULT 0, note TEXT DEFAULT '', authority TEXT DEFAULT '', ref_id TEXT DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, days INTEGER DEFAULT 0, price INTEGER DEFAULT 0, created_at REAL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, body TEXT, ts REAL)",
    "CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, owner_id INTEGER, created_at REAL DEFAULT 0, points INTEGER DEFAULT 0, week_points INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS team_members (user_id INTEGER PRIMARY KEY, team_id INTEGER, joined_at REAL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS bazaar (id INTEGER PRIMARY KEY AUTOINCREMENT, seller_id INTEGER, kind TEXT, qty INTEGER, price INTEGER, status TEXT DEFAULT 'open', buyer_id INTEGER DEFAULT 0, created_at REAL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS tourney (id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT DEFAULT 'reg', fee INTEGER DEFAULT 0, prize INTEGER DEFAULT 0, size INTEGER DEFAULT 8, round INTEGER DEFAULT 0, starts_at REAL DEFAULT 0, created_at REAL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS tourney_p (tid INTEGER, user_id INTEGER, alive INTEGER DEFAULT 1, PRIMARY KEY (tid, user_id))",
    "CREATE TABLE IF NOT EXISTS sched_msgs (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, send_at REAL, done INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS post_stats (id INTEGER PRIMARY KEY AUTOINCREMENT, hour INTEGER, views INTEGER DEFAULT 0, ts REAL)",
    "CREATE TABLE IF NOT EXISTS grp_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, chat_id INTEGER, user_id INTEGER, text TEXT)",
]

def dbq(q, p=()):
    c = db.cursor(); c.execute(q, p); db.commit(); return c

def one(q, p=()): return db.cursor().execute(q, p).fetchone()
def all_(q, p=()): return db.cursor().execute(q, p).fetchall()

def init_db():
    global db
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    ensure_schema()

def ensure_schema():
    """ساخت/تکمیل جدول‌ها روی اتصال فعلی (بعد از بازگردانی بکاپ هم صدا زده می‌شه)"""
    for q in SCHEMA_EXTRA + [
        "CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, credits INTEGER DEFAULT 0, is_admin INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, last_daily REAL DEFAULT 0, daily_streak INTEGER DEFAULT 0, referred_by INTEGER DEFAULT 0, created_at REAL)",
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)",
        "CREATE TABLE IF NOT EXISTS auto_replies (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, target_id INTEGER, category TEXT, reply_text TEXT)",
        "CREATE TABLE IF NOT EXISTS self_sessions (user_id INTEGER PRIMARY KEY, phone TEXT, active INTEGER DEFAULT 0, started_at REAL, expires_at REAL)",
        "CREATE TABLE IF NOT EXISTS self_prefs (user_id INTEGER PRIMARY KEY, emoji_prefix TEXT DEFAULT '', quote_mode INTEGER DEFAULT 0, bold_mode INTEGER DEFAULT 0, always_online INTEGER DEFAULT 0, nameclock_mode INTEGER DEFAULT 0, bioclock_mode INTEGER DEFAULT 0, base_name TEXT DEFAULT '', base_bio TEXT DEFAULT '', name_font TEXT DEFAULT 'normal', bio_font TEXT DEFAULT 'normal', msg_font TEXT DEFAULT 'normal', clock_font TEXT DEFAULT 'normal')",
        "CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, peer TEXT, payload TEXT, send_at REAL, delete_after INTEGER DEFAULT 0, done INTEGER DEFAULT 0, result TEXT, created_at REAL)",
        "CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, amount INTEGER, meta TEXT, created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS switch_state (user_id INTEGER, key TEXT, value INTEGER DEFAULT 0, PRIMARY KEY (user_id, key))",
        "CREATE TABLE IF NOT EXISTS pv_locks (user_id INTEGER PRIMARY KEY, gif INTEGER DEFAULT 0, sticker INTEGER DEFAULT 0, music INTEGER DEFAULT 0, voice INTEGER DEFAULT 0, video INTEGER DEFAULT 0, video_note INTEGER DEFAULT 0, link INTEGER DEFAULT 0, photo INTEGER DEFAULT 0, channel INTEGER DEFAULT 0, exempt_contacts INTEGER DEFAULT 1, whitelist TEXT DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS bad_words (user_id INTEGER, word TEXT, PRIMARY KEY (user_id, word))",
        "CREATE TABLE IF NOT EXISTS quick_replies (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, trigger TEXT, reply TEXT, enabled INTEGER DEFAULT 1)",
        "CREATE TABLE IF NOT EXISTS wallets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, address TEXT, label TEXT DEFAULT '', created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, status TEXT DEFAULT 'open', created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS admin_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, action TEXT, target TEXT, meta TEXT, created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS discount_codes (code TEXT PRIMARY KEY, percent INTEGER, max_uses INTEGER DEFAULT 1, uses INTEGER DEFAULT 0, expires_at REAL DEFAULT 0, created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS gift_codes (code TEXT PRIMARY KEY, amount INTEGER, max_uses INTEGER DEFAULT 1, uses INTEGER DEFAULT 0, expires_at REAL DEFAULT 0, created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS pending_panels (user_id INTEGER PRIMARY KEY, created_at REAL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS style_mem (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, text TEXT, ts REAL)",
        "CREATE INDEX IF NOT EXISTS ix_style_owner ON style_mem(owner_id)",
        "CREATE TABLE IF NOT EXISTS league (user_id INTEGER PRIMARY KEY, trophies INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, week_wins INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS missions (user_id INTEGER, day TEXT, kind TEXT, prog INTEGER DEFAULT 0, done INTEGER DEFAULT 0, PRIMARY KEY(user_id,day,kind))",
        "CREATE TABLE IF NOT EXISTS duel_escrow (gid TEXT PRIMARY KEY, a INTEGER, b INTEGER, amt INTEGER, ts REAL)",
        "CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, chat INTEGER, text TEXT, ts REAL, kind TEXT)",
        "CREATE TABLE IF NOT EXISTS report_groups (owner_id INTEGER PRIMARY KEY, chat_id INTEGER, topics TEXT DEFAULT '{}')",
        "CREATE TABLE IF NOT EXISTS seen_pv (owner_id INTEGER, uid INTEGER, PRIMARY KEY(owner_id,uid))",
        "CREATE TABLE IF NOT EXISTS assist_chats (owner_id INTEGER, peer_id INTEGER, state TEXT, ts REAL, PRIMARY KEY(owner_id,peer_id))",
        "CREATE TABLE IF NOT EXISTS auto_reply_settings (user_id INTEGER PRIMARY KEY, online_reply_enabled INTEGER DEFAULT 0, online_reply_text TEXT DEFAULT '', online_reply_delay INTEGER DEFAULT 5, reply_reply_enabled INTEGER DEFAULT 0, reply_reply_text TEXT DEFAULT 'چیزی نگفتی!', smart_reply_enabled INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS message_log (user_id INTEGER, day TEXT, count INTEGER DEFAULT 0, PRIMARY KEY (user_id, day))",
        "CREATE TABLE IF NOT EXISTS achievements (user_id INTEGER, key TEXT, awarded_at REAL, PRIMARY KEY (user_id, key))",
        "CREATE TABLE IF NOT EXISTS user_stats (user_id INTEGER PRIMARY KEY, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, total_bet INTEGER DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, meta TEXT, created_at REAL)",
        "CREATE TABLE IF NOT EXISTS self_grants (user_id INTEGER PRIMARY KEY, minutes INTEGER, granted_by INTEGER, created_at REAL)",
        "CREATE TABLE IF NOT EXISTS user_notes (user_id INTEGER PRIMARY KEY, note TEXT, updated_at REAL)",
        "CREATE INDEX IF NOT EXISTS ix_events_time ON events(created_at)",
        "CREATE INDEX IF NOT EXISTS ix_tx_user ON transactions(user_id, created_at)",
    ]:
        db.execute(q)
    for q in ("ALTER TABLE reminders ADD COLUMN rep INTEGER DEFAULT 0",
              "ALTER TABLE users ADD COLUMN last_seen REAL DEFAULT 0",
              "ALTER TABLE users ADD COLUMN msg_count INTEGER DEFAULT 0"):
        try: db.execute(q)
        except sqlite3.OperationalError: pass
    db.commit()
    if not one("SELECT 1 FROM users WHERE user_id=?", (ADMIN_ID,)):
        dbq("INSERT INTO users (user_id,username,credits,is_admin,created_at) VALUES (?,?,?,?,?)",
            (ADMIN_ID, "admin", 999999999, 1, time.time()))
    else:
        dbq("UPDATE users SET is_admin=1 WHERE user_id=?", (ADMIN_ID,))

USER_Q = []   # پیام‌هایی که باید برای کاربران ارسال بشه: (uid, text)

def apply_referral(uid, ref):
    """پاداش دعوت رو یک‌بار به دعوت‌کننده می‌ده. True = اعمال شد"""
    try: ref = int(ref)
    except Exception: return False
    if not ref or ref == uid or not (feat("feat_referral") or paid_mode()): return False
    if not one("SELECT 1 FROM users WHERE user_id=?", (ref,)): return False
    r = one("SELECT referred_by FROM users WHERE user_id=?", (uid,))
    if not r or r[0]: return False
    dbq("UPDATE users SET referred_by=? WHERE user_id=?", (ref, uid))
    if paid_mode(): return True          # در حالت پولی پاداش دعوت = روز سلف بعد از خرید (paid_referral_reward)
    b = get_price("referral_bonus"); add_credits(ref, b); log_tx(ref, "referral", b, {"from": uid})
    log_event(ref, "referral", {"new_user": uid})
    notify_admin(f"🔗 <b>رفرال جدید</b>\n👤 <code>{ref}</code> ← <code>{uid}</code> (+{b} سکه)")
    USER_Q.append((ref, f"🎉 <b>دعوت موفق</b>\nیک کاربر جدید با لینک اختصاصی شما وارد ربات شد.\n💰 <b>{b}</b> سکه به حساب شما افزوده شد.\n💼 موجودی فعلی: <b>{get_credits(ref)}</b> سکه"))
    return True

def ensure_user(uid, un=None, fn=None, ref=0):
    if not one("SELECT 1 FROM users WHERE user_id=?", (uid,)):
        dbq("INSERT INTO users (user_id,username,first_name,credits,referred_by,created_at,last_seen) VALUES (?,?,?,?,?,?,?)",
            (uid, un, fn, 0 if paid_mode() else get_price("new_user"), 0, time.time(), time.time()))
        if ref: apply_referral(uid, ref)
        ref = one("SELECT referred_by FROM users WHERE user_id=?", (uid,))[0]
        log_event(uid, "join", {"ref": ref})
        notify_admin(f"🆕 <b>کاربر جدید</b>\n👤 {html.escape(fn or '-')} | @{un or '-'}\n🆔 <code>{uid}</code>"
                     + (f"\n🔗 دعوت‌شده توسط <code>{ref}</code>" if ref else ""), "notify_new_user")
    else:
        dbq("UPDATE users SET username=COALESCE(?,username), first_name=COALESCE(?,first_name), last_seen=? WHERE user_id=?",
            (un, fn, time.time(), uid))

def get_user(uid): return one("SELECT * FROM users WHERE user_id=?", (uid,))
def is_admin(uid): u = get_user(uid); return bool(u and u[4])
def is_banned(uid): u = get_user(uid); return bool(u and u[5])
def get_credits(uid): u = get_user(uid); return u[3] if u else 0
def add_credits(uid, a): dbq("UPDATE users SET credits=credits+? WHERE user_id=?", (a, uid))

def spend_credits(uid, a):
    if is_admin(uid): return True
    if get_credits(uid) < a: return False
    dbq("UPDATE users SET credits=credits-? WHERE user_id=?", (a, uid)); return True

def log_tx(uid, kind, amt, meta=None):
    dbq("INSERT INTO transactions (user_id,kind,amount,meta,created_at) VALUES (?,?,?,?,?)",
        (uid, kind, amt, json.dumps(meta or {}), time.time()))

def log_admin(aid, act, tgt="", meta=None):
    dbq("INSERT INTO admin_logs (admin_id,action,target,meta,created_at) VALUES (?,?,?,?,?)",
        (aid, act, str(tgt), json.dumps(meta or {}), time.time()))

def get_price(k):
    r = one("SELECT value FROM settings WHERE key=?", (f"price_{k}",))
    if r:
        try: return int(r[0])
        except: pass
    return DEFAULT_PRICES.get(k, 0)

def set_price(k, v): dbq("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (f"price_{k}", str(v)))

def get_setting(k):
    r = one("SELECT value FROM settings WHERE key=?", (k,))
    return r[0] if r else DEFAULT_SETTINGS.get(k, "")

def set_setting(k, v): dbq("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (k, str(v)))

def get_prefs(uid):
    r = one("SELECT * FROM self_prefs WHERE user_id=?", (uid,))
    if not r:
        dbq("INSERT INTO self_prefs (user_id) VALUES (?)", (uid,))
        return {"emoji_prefix":"","quote_mode":False,"bold_mode":False,"always_online":False,
            "nameclock_mode":False,"bioclock_mode":False,"base_name":"","base_bio":"",
            "name_font":"normal","bio_font":"normal","msg_font":"normal","clock_font":"normal"}
    return {"emoji_prefix":r[1] or "","quote_mode":bool(r[2]),"bold_mode":bool(r[3]),
        "always_online":bool(r[4]),"nameclock_mode":bool(r[5]),"bioclock_mode":bool(r[6]),
        "base_name":r[7] or "","base_bio":r[8] or "",
        "name_font":r[9] or "normal","bio_font":r[10] or "normal",
        "msg_font":r[11] or "normal","clock_font":r[12] or "normal"}

def set_pref(uid, **f):
    c = get_prefs(uid); c.update(f)
    dbq("INSERT OR REPLACE INTO self_prefs (user_id,emoji_prefix,quote_mode,bold_mode,always_online,nameclock_mode,bioclock_mode,base_name,base_bio,name_font,bio_font,msg_font,clock_font) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (uid, c["emoji_prefix"], int(c["quote_mode"]), int(c["bold_mode"]), int(c["always_online"]),
         int(c["nameclock_mode"]), int(c["bioclock_mode"]), c["base_name"], c["base_bio"],
         c["name_font"], c["bio_font"], c["msg_font"], c["clock_font"]))

def get_switch(uid, k, d=0):
    r = one("SELECT value FROM switch_state WHERE user_id=? AND key=?", (uid, k))
    return bool(r[0]) if r else bool(d)

def set_switch(uid, k, v):
    dbq("INSERT OR REPLACE INTO switch_state (user_id,key,value) VALUES (?,?,?)", (uid, k, 1 if v else 0))

def toggle_switch(uid, k):
    new = not get_switch(uid, k); set_switch(uid, k, new); return new

def get_ar_setting(uid):
    r = one("SELECT * FROM auto_reply_settings WHERE user_id=?", (uid,))
    if not r:
        dbq("INSERT INTO auto_reply_settings (user_id) VALUES (?)", (uid,))
        return {"online_reply_enabled":False,"online_reply_text":"","online_reply_delay":5,
            "reply_reply_enabled":False,"reply_reply_text":"چیزی نگفتی!","smart_reply_enabled":False}
    return {"online_reply_enabled":bool(r[1]),"online_reply_text":r[2] or "",
        "online_reply_delay":r[3] or 5,"reply_reply_enabled":bool(r[4]),
        "reply_reply_text":r[5] or "چیزی نگفتی!","smart_reply_enabled":bool(r[6])}

OFFLINE_PRESETS = {
    "rasmi": "🌙 سلام، در حال حاضر آفلاین هستم و در اولین فرصت پاسخ می‌دهم. ممنون از صبوری شما.",
    "kootah": "🌙 سلام؛ فعلاً در دسترس نیستم. پیام شما را می‌بینم و پاسخ می‌دهم.",
    "kar": "💼 سلام، در حال حاضر مشغول هستم. لطفاً پیام خود را بگذارید؛ {back}پاسخ می‌دهم.",
    "khab": "😴 سلام، الان در زمان استراحت هستم. {back}پاسخ شما را خواهم داد.",
}
OFFLINE_DEFAULT = OFFLINE_PRESETS["rasmi"]

def _in_sched(spec, now=None):
    """spec مثل «23:00-08:00»؛ True اگه الان داخل بازه باشه"""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", spec or "")
    if not m: return False
    a = int(m.group(1)) * 60 + int(m.group(2)); b = int(m.group(3)) * 60 + int(m.group(4))
    n = (now or datetime.now(_tehran_tz())); cur = n.hour * 60 + n.minute
    return (a <= cur < b) if a <= b else (cur >= a or cur < b)

def offline_now(owner):
    """True اگه صاحب سلف آفلاینه: توی بازهٔ زمان‌بندی‌شده، یا مدتی پیام نفرستاده"""
    spec = get_setting(f"offline_sched_{owner}")
    if spec: return _in_sched(spec)
    return time.time() - last_out.get(owner, 0) >= get_int(f"offline_min_{owner}", get_int("offline_auto_min", 10)) * 60

def offline_text(owner, ar=None):
    ar = ar or get_ar_setting(owner)
    t = ar.get("online_reply_text") or OFFLINE_DEFAULT
    back = get_setting(f"offline_back_{owner}").strip()
    return t.replace("{back}", f"حدود ساعت {back} " if back else "")

def set_ar(uid, f, v):
    get_ar_setting(uid); dbq(f"UPDATE auto_reply_settings SET {f}=? WHERE user_id=?", (v, uid))

def add_reply(owner, target, cat, texts):
    if cat in ("silence", "enemy", "friend", "rafigh"):
        report_sync(owner, "silence" if cat == "silence" else "relation", f"➕ {cat} ← <code>{target}</code>")
    for t in texts:
        t = t.strip()
        if t: dbq("INSERT INTO auto_replies (owner_id,target_id,category,reply_text) VALUES (?,?,?,?)",
                (owner, target, cat, t))

def has_reply(owner, target, cat):
    return bool(one("SELECT 1 FROM auto_replies WHERE owner_id=? AND target_id=? AND category=?",
                    (owner, target, cat)))

def get_replies(owner, target, cat):
    return [r[0] for r in all_("SELECT reply_text FROM auto_replies WHERE owner_id=? AND target_id=? AND category=?",
                                (owner, target, cat))]

def del_reply(owner, target, cat):
    if cat in ("silence", "enemy", "friend", "rafigh"):
        report_sync(owner, "silence" if cat == "silence" else "relation", f"➖ {cat} حذف شد ← <code>{target}</code>")
    dbq("DELETE FROM auto_replies WHERE owner_id=? AND target_id=? AND category=?", (owner, target, cat))

def list_targets(owner, cat):
    return [r[0] for r in all_("SELECT DISTINCT target_id FROM auto_replies WHERE owner_id=? AND category=?",
                                (owner, cat))]

def set_self_session(uid, phone, minutes):
    now = time.time()
    dbq("INSERT OR REPLACE INTO self_sessions (user_id,phone,active,started_at,expires_at) VALUES (?,?,1,?,?)",
        (uid, phone, now, now + minutes*60))
    set_setting(f"welcome_{uid}", "1")

def deactivate_self(uid): dbq("UPDATE self_sessions SET active=0 WHERE user_id=?", (uid,))
def get_session(uid): return one("SELECT * FROM self_sessions WHERE user_id=?", (uid,))
def list_active_sessions(): return all_("SELECT user_id,phone,started_at,expires_at FROM self_sessions WHERE active=1 ORDER BY expires_at")

def add_bad_word(uid, w): dbq("INSERT OR IGNORE INTO bad_words (user_id,word) VALUES (?,?)", (uid, w.lower()))
def get_bad_words(uid): return [r[0] for r in all_("SELECT word FROM bad_words WHERE user_id=?", (uid,))]
def check_bad(uid, t):
    ws = get_bad_words(uid)
    for w in ws:
        if w in t.lower(): return w
    return None

def log_msg(uid):
    today = datetime.now().strftime("%Y-%m-%d")
    dbq("INSERT INTO message_log (user_id,day,count) VALUES (?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET count=count+1",
        (uid, today))

def today_count(uid):
    r = one("SELECT count FROM message_log WHERE user_id=? AND day=?",
            (uid, datetime.now().strftime("%Y-%m-%d")))
    return r[0] if r else 0

def track_game(uid, win, bet=0):
    if not one("SELECT 1 FROM user_stats WHERE user_id=?", (uid,)):
        dbq("INSERT INTO user_stats (user_id) VALUES (?)", (uid,))
    dbq(f"UPDATE user_stats SET {'wins' if win else 'losses'}={'wins' if win else 'losses'}+1, total_bet=total_bet+? WHERE user_id=?",
        (bet, uid))

# ============ CORE HELPERS (v3) ============
def feat(k): return get_setting(k) == "1"

def get_int(k, d=0):
    try: return int(float(get_setting(k)))
    except Exception: return d

def log_event(uid, kind, meta=None):
    try:
        dbq("INSERT INTO events (user_id,kind,meta,created_at) VALUES (?,?,?,?)",
            (uid, kind, json.dumps(meta or {}, ensure_ascii=False), time.time()))
    except Exception as e: log.warning(f"log_event: {e}")

NOTIFY_Q = []
def notify_admin(text, key=None):
    if key and not feat(key): return
    NOTIFY_Q.append(text)

async def admin_notifier(app):
    while True:
        try:
            while NOTIFY_Q:
                t = NOTIFY_Q.pop(0)
                for (aid,) in all_("SELECT user_id FROM users WHERE is_admin=1"):
                    try: await app.bot.send_message(aid, t, parse_mode="HTML")
                    except Exception: pass
            while USER_Q:
                tu, tt = USER_Q.pop(0)
                try: await app.bot.send_message(tu, tt, parse_mode="HTML")
                except Exception: pass
        except Exception as e: log.error(f"admin_notifier: {e}")
        await asyncio.sleep(2)

def fmt_dur(sec):
    sec = int(max(0, sec))
    d, r = divmod(sec, 86400); h, r = divmod(r, 3600); m = r // 60
    parts = []
    if d: parts.append(f"{d} روز")
    if h: parts.append(f"{h} ساعت")
    if m and not d: parts.append(f"{m} دقیقه")
    return " و ".join(parts) or "کمتر از یک دقیقه"

_UNITS = dict(UNIT_TO_MIN)
_UNITS.update({"هفته": 10080, "week": 10080, "w": 10080, "سال": 525600, "year": 525600, "y": 525600,
               "دقیقه‌": 1, "ثانیه": 0, "days": 1440, "hours": 60, "minutes": 1, "months": 43200})

def parse_duration(text):
    """'5 ساعت' / '2 روز' / '30m' / '3' (روز) → دقیقه؛ نامعتبر → None"""
    t = (text or "").strip().lower().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([^\d\s]*)$", t)
    if not m: return None
    num = float(m.group(1)); unit = m.group(2) or "روز"
    mul = _UNITS.get(unit)
    if not mul: return None
    mins = int(num * mul)
    return mins if mins > 0 else None

def user_label(uid):
    u = get_user(uid)
    if not u: return f"<code>{uid}</code>"
    return f"{html.escape(u[2] or '-')} (@{u[1] or '-'}) <code>{uid}</code>"

def session_active(uid):
    s = get_session(uid)
    return bool(s and s[2] and (not s[4] or s[4] > time.time()))

def ctx_prices():
    return {"price_activate": get_price("self_activate"), "price_day": get_price("self_per_day"),
            "daily": get_price("daily"), "ref": get_price("referral_bonus"), "trial": get_int("trial_bonus_coins", 20),
            "win_pct": get_int("bet_win_pct", 45), "lose_pct": get_int("bet_lose_pct", 50), "tie_pct": get_int("bet_tie_pct", 5),
            "default_days": max(1, get_int("self_default_minutes", 1440) // 1440)}

def play_bet(uid, amt):
    """شرطبندی ۱۰ توپی. برد (۳۵٪): نصف مبلغ سود | باخت (۵۰٪): کسر کل مبلغ | مساوی (۱۵٪): بدون تغییر"""
    w, l = get_int("bet_win_pct", 45), get_int("bet_lose_pct", 50)
    r = random.random() * 100
    outcome = "win" if r < w else ("lose" if r < w + l else "tie")
    if outcome == "win":
        g = random.choice([6, 7, 8, 9]); delta = max(1, amt // 2)
    elif outcome == "lose":
        g = random.choice([1, 2, 3, 4]); delta = -amt
    else:
        g = 5; delta = 0
    balls = ["🟢"] * g + ["🔴"] * (10 - g)
    random.shuffle(balls)
    if delta: add_credits(uid, delta)
    log_tx(uid, f"bet_{outcome}", delta, {"amt": amt, "green": g})
    log_event(uid, "bet", {"amt": amt, "res": outcome, "delta": delta})
    if not one("SELECT 1 FROM user_stats WHERE user_id=?", (uid,)): dbq("INSERT INTO user_stats (user_id) VALUES (?)", (uid,))
    col = {"win": "wins", "lose": "losses"}.get(outcome)
    if col: dbq(f"UPDATE user_stats SET {col}={col}+1, total_bet=total_bet+? WHERE user_id=?", (amt, uid))
    else: dbq("UPDATE user_stats SET total_bet=total_bet+? WHERE user_id=?", (amt, uid))
    if amt >= get_int("big_bet_threshold", 5000):
        notify_admin(f"🎰 <b>شرط بزرگ</b>\n{user_label(uid)}\n💵 {amt} ← {outcome} ({delta:+d})", "notify_big_bet")
    return {"outcome": outcome, "balls": balls, "green": g, "red": 10 - g, "delta": delta, "balance": get_credits(uid)}

def bet_text(res, amt):
    rows = "\n".join(" ".join(res["balls"][i:i + 5]) for i in (0, 5))
    head = {"win": texts.render("bet_win", delta=res["delta"]), "lose": texts.render("bet_lose", delta=abs(res["delta"])),
            "tie": texts.render("bet_tie")}[res["outcome"]]
    return (f"🎰 <b>شرطبندی توپ رنگی</b>\n━━━━━━━━━━━━━━━\n💵 مبلغ شرط: <b>{amt}</b>\n\n{rows}\n\n"
            f"🟢 سبز: <b>{res['green']}</b>   🔴 قرمز: <b>{res['red']}</b>\n\n{head}\n💰 موجودی: <b>{res['balance']}</b>")

def check_bet_amount(uid, amt):
    """None اگه مجازه، وگرنه متن خطا"""
    if not feat("feat_bet"): return "🚫 قابلیت شرطبندی در حال حاضر توسط مدیر غیرفعال شده است."
    lo, hi = get_int("bet_min", 10), get_int("bet_max", 10000)
    if amt < lo or amt > hi: return f"💰 مبلغ شرط باید بین {lo} تا {hi} سکه باشد."
    if get_credits(uid) < amt: return texts.render("bet_low", bal=get_credits(uid))
    return None

_PREF_SWITCH = {"clock_name": "nameclock_mode", "clock_bio": "bioclock_mode", "always_online": "always_online"}

def sw(uid, k, d=0):
    if k in _PREF_SWITCH: return bool(get_prefs(uid)[_PREF_SWITCH[k]])
    if k == "self_on": return uid not in self_paused
    return get_switch(uid, k, d)

async def toggle_sw(uid, k):
    """تغییر سوئیچ + اثرات جانبی (نام/بیو/آنلاین) → وضعیت جدید"""
    if k == "self_on":
        new = uid in self_paused
        (self_paused.discard if new else self_paused.add)(uid); return new
    if k in _PREF_SWITCH:
        new = not sw(uid, k)
        c = self_clients.get(uid); ok = bool(c and c.is_connected())
        if k == "clock_name":
            if new and ok:
                try: set_pref(uid, base_name=strip_clock((await c.get_me()).first_name or ""))
                except Exception: pass
            elif not new and ok:
                try: await c(UpdateProfileRequest(first_name=get_prefs(uid)["base_name"] or ""))
                except Exception: pass
        if k == "clock_bio":
            if new and ok:
                try: set_pref(uid, base_bio=strip_clock(getattr((await c(GetFullUserRequest("me"))).full_user, "about", "") or ""))
                except Exception: pass
            elif not new and ok:
                try: await c(UpdateProfileRequest(about=get_prefs(uid)["base_bio"] or ""))
                except Exception: pass
        if k == "always_online" and new and ok:
            try: await c(UpdateStatusRequest(offline=False))
            except Exception: pass
        set_pref(uid, **{_PREF_SWITCH[k]: new})
        if new and ok and k in ("clock_name", "clock_bio"):
            await clock_apply(uid, c, ("name",) if k == "clock_name" else ("bio",))
        return new
    return toggle_switch(uid, k)

def apply_discount(uid, price):
    code = get_setting(f"disc_{uid}")
    if not code or not feat("feat_discount"): return price, None
    r = one("SELECT percent,max_uses,uses,expires_at FROM discount_codes WHERE code=?", (code,))
    if not r or r[2] >= r[1] or (r[3] and r[3] < time.time()):
        set_setting(f"disc_{uid}", ""); return price, None
    return max(0, price - price * r[0] // 100), (code, r[0])

def consume_discount(uid, code):
    dbq("UPDATE discount_codes SET uses=uses+1 WHERE code=?", (code,)); set_setting(f"disc_{uid}", "")

async def grant_self(uid, minutes, by=0):
    """افزودن/تمدید سلف. خروجی: extended | activated | pending"""
    now = time.time(); s = get_session(uid)
    if s and s[2] and s[4] and s[4] > now:
        dbq("UPDATE self_sessions SET expires_at=expires_at+? WHERE user_id=?", (minutes * 60, uid)); mode = "extended"
    elif os.path.exists(f"{SESSIONS_DIR}/self_{uid}.session") and await ensure_connected(uid):
        set_self_session(uid, s[1] if s else "-", minutes); await setup_self_handlers(uid); mode = "activated"
    else:
        g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
        dbq("INSERT OR REPLACE INTO self_grants (user_id,minutes,granted_by,created_at) VALUES (?,?,?,?)",
            (uid, minutes + (g[0] if g else 0), by, now)); mode = "pending"
    log_event(uid, "self_grant", {"min": minutes, "by": by, "mode": mode})
    return mode

# ============ SELF CLIENTS ============
self_clients = {}
ai_enabled = {}
last_reply = {}
sec_notice = {}
sec_mode = set()
rate_bucket = {}
handlers_ready = set()
self_paused = set()

def get_client(uid):
    if uid not in self_clients:
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        self_clients[uid] = TelegramClient(f"{SESSIONS_DIR}/self_{uid}", API_ID, API_HASH,
            connection_retries=-1, retry_delay=3, timeout=60, auto_reconnect=True, **tele_net_kwargs())
    return self_clients[uid]

async def ensure_connected(uid):
    try:
        c = get_client(uid)
        if not c.is_connected(): await c.connect()
        return await c.is_user_authorized()
    except Exception as e:
        log.warning(f"connect({uid}): {e}"); return False

async def disconnect_self(uid, logout=False):
    c = self_clients.get(uid)
    if not c: return
    try:
        if logout and c.is_connected(): await c.log_out()
        elif c.is_connected(): await c.disconnect()
    except: pass
    self_clients.pop(uid, None); ai_enabled.pop(uid, None); handlers_ready.discard(uid)

_AI_CLI = None


def _ai_client():
    """یک کلاینت پایدار (اتصال دوباره استفاده می‌شه؛ ساخت اتصال جدید با پروکسی/VPN کندترین بخشه)"""
    global _AI_CLI
    if _AI_CLI is None and httpx is not None:
        kw = dict(timeout=get_int("ai_timeout", 12), limits=httpx.Limits(max_keepalive_connections=4))
        try: _AI_CLI = httpx.AsyncClient(proxy=PROXY_URL or None, **kw)
        except TypeError: _AI_CLI = httpx.AsyncClient(proxies=PROXY_URL or None, **kw)
    return _AI_CLI


AI_SYSTEM_DEFAULT = ("تو «ققنوس»، دستیار هوشمند فارسی‌زبان هستی. پاسخ‌ها را به فارسی روان و محترمانه بنویس، دقیق، کوتاه و کاربردی باشند. "
                     "اگر چیزی را نمی‌دانی صادقانه بگو و حدس‌زدن را به‌عنوان واقعیت ارائه نکن. برای پرسش‌های محاسباتی یا فنی، مرحله‌به‌مرحله و کوتاه توضیح بده. "
                     "از توهین، محتوای نامناسب و ادعاهای پزشکی/حقوقی قطعی پرهیز کن.")

async def ai_ask(prompt, system=None, history=None):
    key = (get_setting("ai_api_key") or AI_API_KEY or "").strip()
    brain = feat("feat_ai_brain"); api_ok = bool(key and feat("ai_use_api") and httpx is not None)
    if brain and not history:
        r, sc = ai_brain.reply(prompt)
        # وقتی API هست فقط تطبیق تقریباً دقیق از مغز آفلاین جواب می‌گیره تا جواب‌های کلی و کم‌کیفیت نده
        if r and (sc >= (0.96 if api_ok else 0.84)): return r
    if api_ok:
        base = (get_setting("ai_base_url") or AI_BASE_URL).rstrip("/"); model = get_setting("ai_model") or AI_MODEL
        sysmsg = (get_setting("ai_system") or AI_SYSTEM_DEFAULT) + (("\n" + system) if system else "")
        msgs = [{"role": "system", "content": sysmsg}] + list(history or []) + [{"role": "user", "content": prompt}]
        payload = {"model": model, "messages": msgs, "max_tokens": get_int("ai_max_tokens", 700), "temperature": 0.6}
        for attempt in (1, 2):
            try:
                r = await _ai_client().post(f"{base}/chat/completions", timeout=get_int("ai_timeout", 30),
                                            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json=payload)
                if r.status_code == 200:
                    d = r.json()
                    if d.get("choices"):
                        out = (d["choices"][0]["message"].get("content") or "").strip()
                        if out: return out
                log.warning(f"ai http {r.status_code}: {r.text[:150]}"); log_err("ai", f"{r.status_code} {r.text[:120]}")
                if r.status_code < 500 and r.status_code != 429: break
            except Exception as e:
                log.error(f"ai_ask: {type(e).__name__}: {e}"); log_err("ai", f"{type(e).__name__}: {e}")
            await asyncio.sleep(1.5)
    if brain: return ai_brain.reply_or_fallback(prompt)
    return "🤖 هوش مصنوعی در دسترس نیست (غیرفعال است یا کلید API تنظیم نشده)."


# ============ دستیار پی‌وی + یادگیری سبک ============
last_out = {}            # owner یا (owner, chat) → آخرین فعالیت دستی صاحب سلف
_AUTO_IDS = set()        # شناسه‌ی پیام‌هایی که خودِ سلف خودکار فرستاده (فعالیت انسانی حساب نمی‌شن)


async def auto_reply(event, text, **kw):
    m = await event.reply(text, **kw)
    try: _AUTO_IDS.add(m.id)
    except Exception: pass
    return m


def learn_store(owner, text):
    if not sw(owner, "learn", 0): return
    t = (text or "").strip()
    if len(t) < 4 or len(t) > 300 or t.startswith((".", "/", "🤖")) or re.search(r"https?://", t): return
    dbq("INSERT INTO style_mem (owner_id,text,ts) VALUES (?,?,?)", (owner, t, time.time()))
    if not is_admin(owner):                                   # ادمین: نامحدود
        cap = max(20, get_int("learn_max", 500))
        dbq("DELETE FROM style_mem WHERE owner_id=? AND id NOT IN (SELECT id FROM style_mem WHERE owner_id=? ORDER BY id DESC LIMIT ?)", (owner, owner, cap))


def style_samples(owner, query, k=18):
    rows = [r[0] for r in all_("SELECT text FROM style_mem WHERE owner_id=? ORDER BY id DESC LIMIT 400", (owner,))]
    if not rows: return []
    qw = set((query or "").split())
    scored = sorted(rows, key=lambda x: (-len(qw & set(x.split())), random.random()))
    return scored[:k // 2] + random.sample(rows, min(k - k // 2, len(rows)))


async def assistant_reply(event, owner, txt):
    cl = event.client
    async with cl.action(event.chat_id, "typing"):
        hist = []
        try:
            for m in reversed(await cl.get_messages(event.chat_id, limit=7)):
                t = (m.raw_text or "").strip()
                if t: hist.append({"role": "assistant" if m.out else "user", "content": t[:400]})
            if hist and hist[-1]["role"] == "user" and hist[-1]["content"][:400] == txt[:400]: hist.pop()
        except Exception: pass
        try: name = (await cl.get_me()).first_name or "صاحب این اکانت"
        except Exception: name = "صاحب این اکانت"
        samples = style_samples(owner, txt)
        system = (f"تو دستیار شخصی «{name}» هستی و به‌جای او با مخاطب چت می‌کنی؛ او الان آنلاین نیست. کوتاه، طبیعی و به فارسی بنویس. "
                  f"اگر چیزی نمی‌دانی (قرار، پول، اطلاعات شخصی) قول نده و بگو «{name}» خودش بعداً جواب می‌دهد.")
        if samples: system += "\nلحن و واژه‌های او را از این نمونه‌ها تقلید کن:\n" + "\n".join(f"- {x}" for x in samples)
        ans = await ai_ask(txt, system, history=hist or None)
    await auto_reply(event, "🤖 " + ans)


async def assistant_handle(event, owner, txt):
    """True = پیام توسط دستیار مدیریت شد"""
    peer = event.sender_id; now = time.time()
    if not peer or peer == owner: return False
    if now - last_out.get(owner, 0) < get_int("assist_offline_min", 10) * 60: return False       # صاحب سلف الان فعاله
    if now - last_out.get((owner, peer), 0) < get_int("assist_pause_min", 30) * 60: return False  # خودش توی همین چت جواب داده
    try:
        if getattr(await event.get_sender(), "bot", False): return False
    except Exception: pass
    r = one("SELECT state,ts FROM assist_chats WHERE owner_id=? AND peer_id=?", (owner, peer)); st = r[0] if r else None
    if st == "no": return False
    if st == "ask":
        low = txt.strip()
        if low in ("بله", "بلی", "آره", "اره", "yes", "y"):
            dbq("INSERT OR REPLACE INTO assist_chats VALUES (?,?,?,?)", (owner, peer, "yes", now)); await auto_reply(event, "🤖 دستیار فعال شد. پیام خود را بنویسید."); return True
        if low in ("خیر", "نه", "no", "n"):
            dbq("INSERT OR REPLACE INTO assist_chats VALUES (?,?,?,?)", (owner, peer, "no", now)); await auto_reply(event, "👌 پیام شما ثبت شد؛ به‌محض حضور پاسخ می‌دهند."); return True
        if now - (r[1] or 0) < 600: return True
        st = None
    if st is None:
        dbq("INSERT OR REPLACE INTO assist_chats VALUES (?,?,?,?)", (owner, peer, "ask", now))
        ok, err = await selfcmds.open_inline(event, f"assist {owner}", delete=False)
        if not ok:
            try: nm = (await event.client.get_me()).first_name or "صاحب این اکانت"
            except Exception: nm = "صاحب این اکانت"
            await auto_reply(event, f"🤖 {nm} در دسترس نیست. با دستیار او صحبت می‌کنید؟\n(پیام‌ها با هوش مصنوعی پردازش می‌شود)\nبنویسید: «بله» یا «خیر»")
        return True
    await assistant_reply(event, owner, txt); return True


# ============ SELF COMMANDS ============
async def handle_self_cmd(event, owner, cmd, parts):
    event = SelfEvt(event)
    try:
        cmd = selfcmds.ALIAS.get(cmd, cmd)
        parts[0] = cmd
        if await selfcmds.extra(event, owner, cmd, parts): return

        if cmd in ("سکوت","حذف_سکوت","دشمن","حذف_دشمن","دوست","حذف_دوست","رفیق","حذف_رفیق","پاک"):
            await _self_social(event, owner, cmd); return

        if cmd == "ai":
            await _self_ai(event, owner, parts); return

        if cmd == "پین":
            if not event.reply_to_msg_id:
                await event.reply("روی پیام ریپلای کن رئیس."); return
            rep = await event.get_reply_message()
            await event.client.pin_message(event.chat_id, rep.id, notify=False)
            await event.reply(fancy("pin")); return

        if cmd == "اسپم":
            if len(parts) < 3:
                await event.reply(".اسپم <تعداد> <متن>"); return
            try: cnt = min(int(parts[1]), SPAM_MAX)
            except: await event.reply("عدد بفرست."); return
            txt = " ".join(parts[2:])
            for _ in range(cnt):
                await event.client.send_message(event.chat_id, txt)
                await asyncio.sleep(1.2)
            return

        if cmd == "ایموجی":
            if len(parts) < 2 or parts[1] in ("خاموش","off"):
                set_pref(owner, emoji_prefix=""); await event.reply(fancy("emoji_removed"))
            else:
                set_pref(owner, emoji_prefix=parts[1]); await event.reply(fancy("emoji_set", e=parts[1]))
            return

        if cmd == "نقل_قول":
            p = get_prefs(owner); set_pref(owner, quote_mode=not p["quote_mode"])
            await event.reply(fancy("quote_off" if p["quote_mode"] else "quote_on")); return

        if cmd == "بولد":
            p = get_prefs(owner); set_pref(owner, bold_mode=not p["bold_mode"])
            await event.reply(fancy("bold_off" if p["bold_mode"] else "bold_on")); return

        if cmd == "آنلاین_همیشه":
            p = get_prefs(owner); new = not p["always_online"]
            set_pref(owner, always_online=new)
            try:
                if new: await event.client(UpdateStatusRequest(offline=False))
            except: pass
            await event.reply(fancy("always_online_on" if new else "always_online_off")); return

        if cmd == "ساعت_نام":
            p = get_prefs(owner)
            if not p["nameclock_mode"]:
                me = await event.client.get_me()
                set_pref(owner, nameclock_mode=True, base_name=strip_clock(me.first_name or ""))
                await event.reply(fancy("nameclock_on"))
            else:
                p2 = get_prefs(owner)
                try: await event.client(UpdateProfileRequest(first_name=p2["base_name"] or ""))
                except: pass
                set_pref(owner, nameclock_mode=False); await event.reply(fancy("nameclock_off"))
            return

        if cmd == "ساعت_بیو":
            p = get_prefs(owner)
            if not p["bioclock_mode"]:
                full = await event.client(GetFullUserRequest("me"))
                about = getattr(full.full_user, "about", "") or ""
                set_pref(owner, bioclock_mode=True, base_bio=about)
                await event.reply(fancy("bioclock_on"))
            else:
                p2 = get_prefs(owner)
                try: await event.client(UpdateProfileRequest(about=p2["base_bio"] or ""))
                except: pass
                set_pref(owner, bioclock_mode=False); await event.reply(fancy("bioclock_off"))
            return

        if cmd == "ساعت":
            if len(parts) < 2: await event.reply(".ساعت <کشور>"); return
            k = " ".join(parts[1:]).strip().lower()
            tz = WORLD_CLOCK.get(k)
            if not tz:
                await event.reply(f"🌍 امتحان کن: {', '.join(list(WORLD_CLOCK.keys())[:8])}"); return
            n = datetime.now(ZoneInfo(tz))
            await event.reply(f"🕒 *{k}*: `{n.strftime('%H:%M:%S')}`", parse_mode="Markdown"); return

        if cmd == "قرعه_کشی":
            n = 1
            if len(parts) > 1:
                try: n = max(1, int(parts[1]))
                except: n = 1
            try: parts_l = await event.client.get_participants(event.chat_id, limit=500)
            except Exception as e:
                await event.reply(f"فقط توی گروه: {e}"); return
            if not parts_l: await event.reply("شرکت‌کننده نیست."); return
            ws = random.sample(parts_l, min(n, len(parts_l)))
            await event.reply("🎉 *برندگان:*\n" + "\n".join(f"🏆 {w.first_name or w.id} (@{w.username or '-'})" for w in ws),
                            parse_mode="Markdown"); return

        if cmd == "فونت":
            if len(parts) < 2: await event.reply(".فونت <متن>"); return
            raw = " ".join(parts[1:])
            out = "\n".join(f"• {_FN_FA.get(n,n)}: {style_text(raw,n)}" for n in list_fonts()[:6])
            await event.reply(out); return

        if cmd == "رمزنگاری":
            raw = " ".join(parts[1:])
            if not raw: await event.reply(".رمزنگاری <متن>"); return
            await event.reply(f"🔒 `{encrypt(raw)}`", parse_mode="Markdown"); return

        if cmd == "رمزگشایی":
            raw = " ".join(parts[1:]) if len(parts) > 1 else ""
            if not raw: await event.reply(".رمزگشایی <متن>"); return
            try: await event.reply(f"🔓 {decrypt(raw)}")
            except Exception as e: await event.reply(f"خطا: {e}")
            return

        if cmd == "محاسبه":
            expr = " ".join(parts[1:])
            if not expr: await event.reply(".محاسبه <عبارت>"); return
            try: await event.reply(f"🧮 = {safe_calc(expr)}")
            except Exception as e: await event.reply(f"خطا: {e}")
            return

        if cmd in ("ایدی","whois"):
            tgt = None
            if event.reply_to_msg_id:
                try:
                    rep = await event.get_reply_message(); tgt = await rep.get_sender()
                except: pass
            if not tgt: tgt = await event.get_sender()
            await event.reply(f"🆔 `{tgt.id}`\n📛 {getattr(tgt,'first_name','') or '-'}\n🔗 @{getattr(tgt,'username',None) or '-'}",
                            parse_mode="Markdown"); return

        if cmd == "نام":
            nn = " ".join(parts[1:])
            if not nn: await event.reply(".نام <متن>"); return
            await event.client(UpdateProfileRequest(first_name=nn))
            await event.reply("✅ نام عوض شد!"); return

        if cmd == "بیو":
            nb = " ".join(parts[1:])
            await event.client(UpdateProfileRequest(about=nb))
            await event.reply("✅ بیو عوض شد!"); return

        if cmd == "عکس":
            if not event.reply_to_msg_id: await event.reply("روی عکس ریپلای کن."); return
            rep = await event.get_reply_message()
            path = await event.client.download_media(rep)
            if not path: await event.reply("عکس نیست."); return
            up = await event.client.upload_file(path)
            await event.client(UploadProfilePhotoRequest(file=up))
            try: os.remove(path)
            except: pass
            await event.reply("🖼 عکس پروفایل عوض شد!"); return

        if cmd == "حذف_عکس":
            ps = await event.client.get_profile_photos("me", limit=1)
            if ps:
                await event.client.delete_photos(ps); await event.reply("✅ عکس حذف شد.")
            else: await event.reply("عکسی نیست.")
            return
    except Exception as e:
        log.error(f"self cmd: {e}")
        try: await event.reply(f"⚠️ خطا: {e}")
        except: pass

async def _self_social(event, owner, cmd):
    if not event.reply_to_msg_id:
        await event.reply("⚠️ روی پیام کاربر ریپلای کن."); return
    try:
        rep = await event.get_reply_message(); tgt = rep.sender_id
    except Exception as e:
        await event.reply(f"خطا: {e}"); return
    if cmd == "پاک":
        try: await event.client.delete_messages(event.chat_id, [rep.id], revoke=True)
        except:
            try: await event.client.delete_messages(event.chat_id, [rep.id], revoke=False)
            except: pass
        return
    if cmd == "سکوت":
        add_reply(owner, tgt, "silence", ["_"]); await event.reply(fancy("silence_added"))
    elif cmd == "حذف_سکوت":
        del_reply(owner, tgt, "silence"); await event.reply(fancy("silence_removed"))
    elif cmd == "دشمن":
        ws = [w for w in get_setting("enemy_default_words").split("\n") if w.strip()] or ["😤"]
        add_reply(owner, tgt, "enemy", ws); await event.reply(fancy("enemy_added"))
    elif cmd == "حذف_دشمن":
        del_reply(owner, tgt, "enemy"); await event.reply(fancy("enemy_removed"))
    elif cmd == "دوست":
        ws = [w for w in get_setting("friend_default_words").split("\n") if w.strip()] or ["❤️"]
        add_reply(owner, tgt, "friend", ws); await event.reply(fancy("friend_added"))
    elif cmd == "حذف_دوست":
        del_reply(owner, tgt, "friend"); await event.reply(fancy("friend_removed"))
    elif cmd == "رفیق":
        ws = [w for w in get_setting("friend_default_words").split("\n") if w.strip()] or ["🤝"]
        add_reply(owner, tgt, "rafigh", ws); await event.reply(fancy("rafigh_added"))
    elif cmd == "حذف_رفیق":
        del_reply(owner, tgt, "rafigh"); await event.reply(fancy("rafigh_removed"))

async def _self_ai(event, owner, parts):
    if len(parts) < 2:
        await event.reply(".ai on | .ai off | .ai <سوال>"); return
    sub = parts[1].lower()
    if sub == "on":
        cost = get_price("ai_per_minute")
        if get_credits(owner) < cost:
            await event.reply(f"سکه کافی نیست (نیاز: {cost})")
        else:
            ai_enabled[owner] = True
            await event.reply(fancy("ai_on", cost=cost))
    elif sub == "off":
        ai_enabled[owner] = False; await event.reply(fancy("ai_off"))
    else:
        q = " ".join(parts[1:])
        await event.reply(await ai_ask(q, "پاسخ فارسی کوتاه و دوستانه بده"))

# ============ SELF INCOMING ============
async def on_self_incoming(event, owner):
    if event.out or owner in self_paused: return
    sid = event.sender_id; cid = event.chat_id
    try: sender = await event.get_sender()
    except Exception: sender = None
    if not sender or getattr(sender, "bot", False): return

    if has_reply(owner, sid, "silence"):
        for rv in (True, False):
            try:
                await event.client.delete_messages(cid, [event.id], revoke=rv); break
            except Exception as e:
                log.warning(f"[silence] revoke={rv} fail: {e}")
        return

    try: cache_msg(owner, event, sender)
    except Exception: pass
    await selfcmds.auto_seen(event, owner)

    if event.is_private and await selfcmds2.pv_lock_check(event, owner, sender):
        report_sync(owner, "pvlock", f"🚧 پیام ممنوعه از <code>{sid}</code> مسدود شد"); return
    if event.is_private and sid != owner and not one("SELECT 1 FROM seen_pv WHERE owner_id=? AND uid=?", (owner, sid)):
        dbq("INSERT OR IGNORE INTO seen_pv VALUES (?,?)", (owner, sid))
        nm = ((getattr(sender, "first_name", "") or "") + " " + (getattr(sender, "last_name", "") or "")).strip()
        report_sync(owner, "newpv", f"👤 <a href=\"tg://user?id={sid}\">{html.escape(nm or str(sid))}</a> (<code>{sid}</code>)\n💬 {html.escape((event.text or '')[:200])}")

    if sw(owner, "bad_words", 1) and not has_reply(owner, sid, "wl_bad"):
        bw = check_bad(owner, event.text or "")
        if bw:
            try:
                await event.client.delete_messages(cid, [event.id], revoke=True)
                await event.respond(f"⚠️ کلمه‌ی نامناسب: {bw}")
                report_sync(owner, "badword", f"از <code>{sid}</code> — «{html.escape(str(bw))}»")
            except Exception: pass
            return

    rx = get_replies(owner, sid, "react")
    if rx:
        try: await event.client(tlf.messages.SendReactionRequest(peer=await event.get_input_chat(), msg_id=event.id, reaction=[tlt.ReactionEmoji(emoticon=rx[0])]))
        except Exception as e: log.debug(f"react barrage: {e}")

    for cat in ("enemy", "friend", "rafigh"):
        texts_ = get_replies(owner, sid, cat)
        if not texts_: continue
        if "@global" in texts_:
            texts_ = [x for x in texts_ if x != "@global"] + [w for w in get_setting(f"{cat}_default_words").split("\n") if w.strip()]
            if not texts_: texts_ = ["🙂"]
        try: await selfcmds.react(event, owner, cat)
        except Exception as e: log.warning(f"react {cat}: {e}")
        cd = get_int(f"cd_{cat}", 0); now_ = time.time()
        if sw(owner, f"reply_{cat}", 1) and now_ - last_reply.get((owner, cid, cat), 0) >= cd:
            last_reply[(owner, cid, cat)] = now_          # قبل از تاخیر ثبت می‌شه تا پیام‌های هم‌زمان جواب تکراری نگیرن
            try:
                lo, hi = get_int("reply_delay_min", 1), max(get_int("reply_delay_max", 3), get_int("reply_delay_min", 1))
                await asyncio.sleep(random.uniform(lo, hi))
                await auto_reply(event, random.choice(texts_))
            except Exception as e: log.warning(f"auto reply {cat}: {e}")
        break

    if await selfcmds.reply_to_reply(event, owner): return

    txt = (event.text or "").strip()
    if txt and event.is_private and sw(owner, "tone_detect", 0):
        try:
            tg = selfcmds2.tone_guess(txt)
            if not tg.startswith("😐"): report_sync(owner, "newpv", f"🎭 لحن پیام <code>{event.sender_id}</code>: {tg}")
        except Exception as e: log.debug(f"tone: {e}")
    if txt and event.is_private and sw(owner, "assistant", 0):
        try:
            if await assistant_handle(event, owner, txt):
                report_sync(owner, "assistant", f"🤖 دستیار به <code>{event.sender_id}</code> پاسخ داد/پرسید"); return
        except Exception as e: log.warning(f"assistant: {e}")
    if ai_enabled.get(owner) and event.is_private and txt:
        if time.time() - last_reply.get(("ai", owner, cid), 0) > 60:
            try:
                await auto_reply(event, await ai_ask(txt, "پاسخ فارسی کوتاه بده"))
                last_reply[("ai", owner, cid)] = time.time()
            except Exception: pass
        return

    if txt and sw(owner, "auto_reply_manual", 1):
        for rid, trig, rep_txt, en in all_("SELECT id,trigger,reply,enabled FROM quick_replies WHERE user_id=?", (owner,)):
            if en and trig and trig in txt:
                try: await auto_reply(event, rep_txt)
                except Exception: pass
                return

    if txt and event.is_private and sw(owner, "auto_reply_smart", 0):
        if time.time() - last_reply.get(("smart", owner, cid), 0) > 60:
            try:
                await asyncio.sleep(random.randint(2, 4))
                await auto_reply(event, await ai_ask(txt, "پاسخ فارسی کوتاه و دوستانه بده"))
                last_reply[("smart", owner, cid)] = time.time()
            except Exception: pass
            return

    if event.is_private and sw(owner, "auto_reply_offline", 0):
        ar = get_ar_setting(owner); now_t = time.time()
        if offline_now(owner) and now_t - last_reply.get(("away", owner, cid), 0) > 3600:
            try:
                await auto_reply(event, offline_text(owner, ar)); last_reply[("away", owner, cid)] = now_t
                report_sync(owner, "newpv", f"🌙 پاسخ آفلاین به <code>{event.sender_id}</code> ارسال شد")
            except Exception as e: log.debug(f"offline reply: {e}")


async def make_self_handlers(owner):
    last_out.setdefault(owner, time.time())
    async def outgoing(event):
        try:
            text = (event.raw_text or "").strip()
            if not text.startswith("."):
                await asyncio.sleep(0.35)                                    # تا شناسه‌ی پیام‌های خودکار ثبت بشه
                auto = event.id in _AUTO_IDS or text.startswith("🤖") or bool(getattr(event.message, "via_bot_id", None))
                if not auto:
                    last_out[owner] = time.time()
                    if event.is_private: last_out[(owner, event.chat_id)] = time.time()
                    if text: learn_store(owner, text)
                if not auto and text in ("پنل", "panel", "Panel") and event.chat_id == owner:
                    await selfcmds.open_panel(event, owner); return        # «پنل» توی پیام‌های ذخیره‌شده
                if owner not in self_paused and not auto: await selfcmds.style_outgoing(event, owner)
                return
            parts = text[1:].split()
            if not parts: return
            if sw(owner, "rp_cmdlog", 0):
                _sec = selfcmds2.nz(parts[0]) in ("رمز", "گاوصندوق", "گاوصندوق تنظیم", "ذخیره رمز", "نمایش رمز", "password", "پسورد")
                report_sync(owner, "cmdlog", f"🧾 <code>.{html.escape(parts[0])}</code>" + ("" if _sec else f" {html.escape(' '.join(parts[1:])[:80])}"))
            if paid_mode() and selfcmds2.nz(parts[0]) in PAID_BLOCK_CMDS:
                await SelfEvt(event).reply("ℹ️ این دستور در حالت اشتراکی فعال نیست.", parse_mode="html"); return
            m2 = selfcmds2.match(parts)
            if m2:
                if owner in self_paused: return
                await selfcmds2.run(SelfEvt(event), owner, m2[0], parts[m2[1]:]); return
            parts = resolve_phrase(parts, PHRASE_SELF)
            cmd = parts[0].lower()
            if owner in self_paused and cmd not in ("روشن", "on"): return
            await handle_self_cmd(event, owner, cmd, parts)
        except Exception as e:
            log.error(f"self: {e}"); report_sync(owner, "error", f"<code>{html.escape(str(e)[:300])}</code>")

    async def incoming(event):
        try: await on_self_incoming(event, owner)
        except Exception as e: log.error(f"incoming: {e}")

    return outgoing, incoming

PAID_BLOCK_CMDS = {"چالش", "duel", "لیگ", "league", "ماموریت", "ماموریت ها", "missions", "جدول", "جدول هفته", "گردونه", "حدس", "شرطبندی", "bet", "موجودی", "انتقال", "سکه"}
PHRASE_SELF = {("حذف","سکوت"):"حذف_سکوت",("حذف","دشمن"):"حذف_دشمن",
    ("حذف","دوست"):"حذف_دوست",("حذف","رفیق"):"حذف_رفیق",
    ("نقل","قول"):"نقل_قول",("همیشه","آنلاین"):"آنلاین_همیشه",
    ("آنلاین","همیشه"):"آنلاین_همیشه",("ساعت","نام"):"ساعت_نام",
    ("ساعت","بیو"):"ساعت_بیو",("قرعه","کشی"):"قرعه_کشی",("حذف","عکس"):"حذف_عکس",
    ("my","id"):"myid",("ایدی","من"):"myid",("حذف","رابطه"):"unrel",("تگ","همه"):"tagall",
    ("تگ","ادمین"):"tagadmin",("حذف","بلاک"):"unblock",("لغو","لوکیشن"):"لغو",("نقل","قول"):"نقل_قول"}

def resolve_phrase(parts, m):
    if len(parts) >= 2 and (parts[0].lower(), parts[1].lower()) in m:
        return [m[(parts[0].lower(), parts[1].lower())]] + parts[2:]
    return parts

async def setup_self_handlers(owner):
    c = get_client(owner)
    try:
        if not c.is_connected(): await c.connect()
        if not await c.is_user_authorized(): return False
        if owner in handlers_ready: return True
        out, inc = await make_self_handlers(owner)
        c.add_event_handler(out, events.NewMessage(outgoing=True))
        c.add_event_handler(inc, events.NewMessage(incoming=True))
        try:
            on_del, on_act, on_edt, on_xin = make_extra_handlers(owner)
            c.add_event_handler(on_del, events.MessageDeleted())
            c.add_event_handler(on_act, events.ChatAction())
            c.add_event_handler(on_edt, events.MessageEdited())
            c.add_event_handler(on_xin, events.NewMessage(incoming=True))
        except Exception as e: log.warning(f"extra handlers: {e}")
        handlers_ready.add(owner); log.info(f"self {owner} ready")
        if get_setting(f"welcome_{owner}") == "1":
            set_setting(f"welcome_{owner}", "0")
            try: await c.send_message("me", "✅ <b>سلف فعال شد</b>\nبرای باز کردن پنل مدیریت، کلمه‌ی <b>پنل</b> را همین‌جا (یا هر چت دیگر با «.») بفرستید.", parse_mode="html")
            except Exception as e: log.warning(f"welcome: {e}")
        return True
    except Exception as e:
        log.error(f"setup_self({owner}): {e}"); return False

async def restore_sessions():
    for uid, phone, st, exp in list_active_sessions():
        if exp and time.time() >= exp: deactivate_self(uid); continue
        if not await setup_self_handlers(uid): deactivate_self(uid)

# ============ TASKS ============
async def task_sched(app):
    while True:
        try:
            for row in all_("SELECT id,user_id,kind,peer,payload,send_at,delete_after FROM tasks WHERE done=0 AND send_at<=?", (time.time(),)):
                asyncio.create_task(run_task(*row))
        except Exception as e: log.error(f"sched: {e}")
        await asyncio.sleep(3)

async def run_task(tid, uid, kind, peer, pj, sat, da):
    try:
        payload = json.loads(pj); c = get_client(uid)
        if not c.is_connected(): await c.connect()
        if kind == "send":
            msg = await c.send_message(peer, payload["text"])
            dbq("UPDATE tasks SET done=1,result=? WHERE id=?", (f"ok id={msg.id}", tid))
    except Exception as e:
        dbq("UPDATE tasks SET done=1,result=? WHERE id=?", (f"err: {e}", tid))

_warned = set()
async def expiry_checker(app):
    while True:
        try:
            now = time.time()
            for uid, phone, st, exp in list_active_sessions():
                if exp and now >= exp:
                    await report(uid, "expiry", "⏰ اشتراک سلف شما به پایان رسید.")
                    await disconnect_self(uid); deactivate_self(uid); _warned.discard(uid)
                    log_event(uid, "self_expired")
                    notify_admin(f"⏰ سلف {user_label(uid)} منقضی شد.", "notify_self")
                    try: await app.bot.send_message(uid, "⏰ <b>مدت سلف شما تموم شد.</b>\nاز «👻 سلف من ← 🔁 تمدید» می‌تونی تمدیدش کنی.", parse_mode="HTML")
                    except Exception: pass
                elif exp and exp - now < 86400 and uid not in _warned:
                    _warned.add(uid); await report(uid, "expiry", "⚠️ کمتر از ۲۴ ساعت به پایان اشتراک سلف مانده است.")
                    try: await app.bot.send_message(uid, f"⚠️ فقط <b>{fmt_dur(exp - now)}</b> از سلفت مونده؛ یادت نره تمدید کنی.", parse_mode="HTML")
                    except Exception: pass
        except Exception as e: log.error(f"exp: {e}")
        await asyncio.sleep(120)

async def ai_billing(app):
    while True:
        try:
            for oid in list(ai_enabled.keys()):
                if not ai_enabled.get(oid) or paid_mode(): continue
                cost = get_price("ai_per_minute")
                if cost > 0:
                    if get_credits(oid) < cost:
                        ai_enabled[oid] = False
                        try: await app.bot.send_message(oid, "🔕 AI خاموش شد: سکه کافی نیست.")
                        except: pass
                    else: add_credits(oid, -cost); log_tx(oid, "ai", -cost)
        except Exception as e: log.error(f"ai_bill: {e}")
        await asyncio.sleep(60)

CLOCK_ERR = {}
_DG = "\\d۰-۹٠-٩０-９\U0001D7CE-\U0001D7FF"
_CLK_RE = re.compile(rf"\s*(\|\s*)?(🕒\s*)?[{_DG}]{{1,2}}\s*:\s*[{_DG}]{{2}}(\s*(AM|PM|am|pm))?\s*$")
def strip_clock(t):
    """ساعتِ جامانده از دفعه‌ی قبل رو از آخر متن برمی‌داره"""
    return _CLK_RE.sub("", t or "").strip()

async def clock_apply(oid, c, which=("name", "bio")):
    """ساعت رو همین الان توی نام/بیو می‌ذاره؛ در صورت خطا متنش رو برمی‌گردونه"""
    p = get_prefs(oid); err = ""
    try: tz = ZoneInfo("Asia/Tehran")
    except Exception: tz = _tz(_td(hours=3, minutes=30))
    fmt = "%I:%M %p" if get_setting("use_12h_clock") == "1" else "%H:%M"
    clock = style_text(datetime.now(tz).strftime(fmt), p["clock_font"])
    if "name" in which and p["nameclock_mode"]:
        base = style_text(strip_clock(p["base_name"]), p["name_font"])
        try: await c(UpdateProfileRequest(first_name=(f"{base} {clock}" if base else clock)[:64]))
        except Exception as e:
            if "not modified" not in str(e).lower(): err = f"نام: {e}"; log.warning(f"clock name {oid}: {e}")
    if "bio" in which and p["bioclock_mode"]:
        base = style_text(strip_clock(p["base_bio"]), p["bio_font"])
        try: await c(UpdateProfileRequest(about=(f"{base} | {clock}" if base else clock)[:70]))
        except Exception as e:
            if "not modified" not in str(e).lower(): err = f"بیو: {e}"; log.warning(f"clock bio {oid}: {e}")
    CLOCK_ERR[oid] = err
    return err

async def clock_task(app):
    while True:
        try:
            for oid, c in list(self_clients.items()):
                if oid in self_paused: continue
                try:
                    if not c.is_connected() or not await c.is_user_authorized(): continue
                except Exception: continue
                p = get_prefs(oid)
                if p["always_online"]:
                    try: await c(UpdateStatusRequest(offline=False))
                    except Exception: pass
                if p["nameclock_mode"] or p["bioclock_mode"]: await clock_apply(oid, c)
        except Exception as e: log.error(f"clock: {e}")
        await asyncio.sleep(max(5, 60 - datetime.now().second))   # دقیقاً سر هر دقیقه

async def panel_notifier(app):
    while True:
        try:
            rows = all_("SELECT user_id FROM pending_panels")
            for (uid,) in rows:
                try:
                    await app.bot.send_message(uid, "🦅 *پنل مدیریتی اکانت*",
                        reply_markup=InlineKeyboardMarkup(ui.kb_main(uid)), parse_mode="Markdown")
                except Exception as e: log.warning(f"panel({uid}): {e}")
            if rows: dbq("DELETE FROM pending_panels")
        except Exception as e: log.error(f"panel_notif: {e}")
        await asyncio.sleep(2)

def kb_back(cb="m:main"): return [[InlineKeyboardButton("🔙 بازگشت", callback_data=cb)]]

# ============ GAMES ============
SLOT_SYM = ["🍒","🍋","🍊","🍇","💎","⭐"]
WHEEL = [("💀",0),("😢",0.5),("😐",1),("😊",1.5),("🎉",3),("💎",5)]
CARDS = [("💎",5),("🥇",3),("🥈",2),("🥉",1),("💀",0),("🍀",4)]
JOKES = ["برنامه‌نویس نون بگیره؟ API داره؟","چرا برنامه‌نویس تاریکی رو دوست داره؟ چون Light Mode ترسناکه!","bug پیدا کردم!"]
FORTUNES = ["روز خوبیه","خبر خوش می‌رسه","فرصت غیرمنتظره","انرژی مثبت"]

async def handle_game(update, ctx, kind):
    q = update.callback_query; uid = q.from_user.id
    ensure_user(uid)
    back = InlineKeyboardMarkup(kb_back("m:games"))
    async def resp(t, kb=None):
        await q.edit_message_text(t, reply_markup=kb or back)
    if kind == "slot":
        r = [random.choice(SLOT_SYM) for _ in range(3)]
        if r[0]==r[1]==r[2]: track_game(uid, True); n="🎉 جکپات!"
        elif r[0]==r[1] or r[1]==r[2]: track_game(uid, True); n="✨ جفت!"
        else: track_game(uid, False); n="دوباره."
        await resp(f"🎰 {' | '.join(r)}\n{n}")
    elif kind == "dice":
        p, b = random.randint(1,6), random.randint(1,6)
        if p>b: track_game(uid,True); t=f"🎲 {p} vs {b} 🟢"
        elif p<b: track_game(uid,False); t=f"🎲 {p} vs {b} 🔴"
        else: t=f"🎲 {p} vs {b} ⚪️"
        await resp(t)
    elif kind == "coin": await resp(f"🪙 {random.choice(['شیر','خط'])}")
    elif kind == "rps":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🪨", callback_data="f:rps:0"),
            InlineKeyboardButton("📄", callback_data="f:rps:1"), InlineKeyboardButton("✂️", callback_data="f:rps:2")],
            [InlineKeyboardButton("🔙", callback_data="m:games")]])
        await resp("انتخاب:", kb)
    elif kind.startswith("rps:"):
        p = int(kind.split(":")[1]); b = random.randint(0,2)
        ns = ["سنگ","کاغذ","قیچی"]
        if (p==0 and b==2) or (p==1 and b==0) or (p==2 and b==1): track_game(uid,True); t=f"تو {ns[p]} vs {ns[b]} 🟢"
        elif p==b: t=f"تو {ns[p]} vs {ns[b]} ⚪️"
        else: track_game(uid,False); t=f"تو {ns[p]} vs {ns[b]} 🔴"
        await resp(t)
    elif kind == "guess":
        ctx.user_data["await"] = "guess"
        ctx.user_data["guess_n"] = random.randint(1,10)
        await resp("🔢 بین ۱ تا ۱۰:")
    elif kind == "8ball":
        await resp("🎱 " + random.choice(["بله","نه","شاید","قطعاً"]))
    elif kind == "joke": await resp("😂 " + random.choice(JOKES))
    elif kind == "fortune": await resp("🔮 " + random.choice(FORTUNES))
    elif kind == "wheel": e, m = random.choice(WHEEL); await resp(f"🎡 {e} (x{m})")
    elif kind == "cards": e, m = random.choice(CARDS); await resp(f"🃏 {e} (x{m})")

# ============ TOOLS ============
async def handle_tool(update, ctx, kind):
    q = update.callback_query; uid = q.from_user.id
    mapping = {"calc":"calc", "clock":"clock", "enc":"enc", "dec":"dec", "font":"font"}
    if kind in mapping:
        ctx.user_data["await"] = mapping[kind]
        prompts = {"calc":"🧮 عبارت:", "clock":"🕒 شهر (japan/iran/...):", "enc":"🔐 متن:",
            "dec":"🔓 متن رمزشده:", "font":"🎨 متن:"}
        await q.edit_message_text(prompts[kind], reply_markup=InlineKeyboardMarkup(kb_back("m:tools")))
    else:
        await q.edit_message_text("🚧 در نسخه بعد", reply_markup=InlineKeyboardMarkup(kb_back("m:tools")))

async def refresh_bot_username(bot):
    """یوزرنیم ربات رو می‌گیره و ذخیره می‌کنه (اگه اینترنت قطع بود از ذخیره‌ی قبلی استفاده می‌شه)"""
    global BOT_USERNAME
    try:
        u = (await bot.get_me()).username or ""
        if u: BOT_USERNAME = u; set_setting("bot_username", u)
    except Exception as e: log.error(f"get_me: {e}")
    return BOT_USERNAME

# ============ بکاپ و بازگردانی ============
import zipfile, shutil, tempfile

def log_err(place, msg):
    """ثبت خطا در جدول err_log (برای صفحهٔ «خطاها» در پنل ادمین)"""
    try:
        dbq("INSERT INTO err_log (ts,place,msg) VALUES (?,?,?)", (time.time(), str(place)[:60], str(msg)[:600]))
        dbq("DELETE FROM err_log WHERE id < (SELECT COALESCE(MAX(id),0)-500 FROM err_log)")
    except Exception: pass

def _prune_backups(keep=5):
    try:
        fs = sorted([f for f in os.listdir(BACKUP_DIR) if f.startswith("qoqnoos_backup_") and f.endswith(".zip")])
        for f in fs[:-keep]:
            try: os.remove(os.path.join(BACKUP_DIR, f))
            except Exception: pass
    except Exception: pass

def make_backup_zip(prefix="qoqnoos_backup_", keep=5):
    """بکاپ کامل: دیتابیس (با sqlite backup امن) + سشن‌های سلف + meta. مسیر فایل zip رو برمی‌گردونه"""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    try: db.commit()
    except Exception: pass
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    tmpdb = os.path.join(BACKUP_DIR, f"_tmp_{ts}.db")
    src = sqlite3.connect(tmpdb)
    try: db.backup(src)
    finally: src.close()
    path = os.path.join(BACKUP_DIR, f"{prefix}{ts}.zip")
    n_sess = 0
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(tmpdb, "qoqnoos.db")
        if os.path.isdir(SESSIONS_DIR):
            for root, _, files in os.walk(SESSIONS_DIR):
                for fn in files:
                    full = os.path.join(root, fn)
                    try: z.write(full, "sessions/" + os.path.relpath(full, SESSIONS_DIR).replace(os.sep, "/")); n_sess += 1
                    except Exception as e: log.warning(f"bk sess {fn}: {e}")
        z.writestr("meta.json", json.dumps({"version": VERSION, "time": time.time(), "sessions": n_sess}))
    try: os.remove(tmpdb)
    except Exception: pass
    if prefix == "qoqnoos_backup_": _prune_backups(keep)
    return path

def _validate_db_file(path):
    """(ok, پیام) — سالم بودن sqlite و وجود جدول‌های اصلی"""
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            r = c.execute("PRAGMA integrity_check").fetchone()
            if not r or r[0] != "ok": return False, "فایل دیتابیس خراب است (integrity_check)"
            tabs = {x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"users", "settings"} <= tabs: return False, "این فایل دیتابیس ققنوس نیست (جدول users/settings ندارد)"
            n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            return True, f"{n} کاربر"
        finally: c.close()
    except Exception as e: return False, f"فایل خوانده نشد: {e}"

async def restore_from_file(path):
    """بازگردانی از فایل .db قدیمی یا zip جدید. (ok, پیام)"""
    tmp = tempfile.mkdtemp(prefix="qoq_rs_")
    try:
        dbfile = path; sess_dir = None
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                if any(n.startswith("/") or ".." in n.split("/") for n in names): return False, "فایل zip نامعتبر است"
                z.extractall(tmp)
            cand = [os.path.join(tmp, n) for n in names if n.endswith(".db") and not n.startswith("sessions/")]
            if not cand: return False, "داخل zip فایل دیتابیس (.db) پیدا نشد"
            dbfile = cand[0]
            if os.path.isdir(os.path.join(tmp, "sessions")): sess_dir = os.path.join(tmp, "sessions")
        ok, info = _validate_db_file(dbfile)
        if not ok: return False, info
        try: safety = make_backup_zip(prefix="pre_restore_")
        except Exception as e: return False, f"ساخت بکاپ ایمنی ناموفق بود: {e}"
        # سلف‌های فعال رو قطع می‌کنیم تا فایل سشن‌ها آزاد بشه
        for uid in list(self_clients.keys()):
            try: await disconnect_self(uid)
            except Exception: pass
        db.commit()
        src = sqlite3.connect(dbfile)
        try: src.backup(db)
        finally: src.close()
        ensure_schema()
        if not one("SELECT 1 FROM users WHERE user_id=?", (ADMIN_ID,)):
            dbq("INSERT INTO users (user_id,username,credits,is_admin,created_at) VALUES (?,?,?,?,?)", (ADMIN_ID, "admin", 999999999, 1, time.time()))
        else: dbq("UPDATE users SET is_admin=1 WHERE user_id=?", (ADMIN_ID,))
        ns = 0
        if sess_dir:
            os.makedirs(SESSIONS_DIR, exist_ok=True)
            for root, _, files in os.walk(sess_dir):
                for fn in files:
                    full = os.path.join(root, fn); rel = os.path.relpath(full, sess_dir); dst = os.path.join(SESSIONS_DIR, rel)
                    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(full, dst); ns += 1
        try: await restore_sessions()
        except Exception as e: log.error(f"restore sess: {e}")
        return True, f"✅ بازگردانی انجام شد ({info}، {ns} فایل سشن).\nنسخهٔ ایمنی قبلی: {os.path.basename(safety)}"
    except Exception as e:
        log.error(f"restore: {e}", exc_info=True); log_err("restore", e)
        return False, f"خطا در بازگردانی: {e}"
    finally: shutil.rmtree(tmp, ignore_errors=True)

async def send_backup(bot, auto=False):
    path = make_backup_zip()
    size = os.path.getsize(path)
    cap = f"🗄 <b>بکاپ {'خودکار ' if auto else ''}ققنوس</b>\n📅 {fa_now()}\n📦 {size // 1024} کیلوبایت"
    if size > 49 * 1024 * 1024:
        tmpdb = path[:-4] + ".db"
        with zipfile.ZipFile(path) as z, open(tmpdb, "wb") as f: f.write(z.read("qoqnoos.db"))
        path = tmpdb; cap += "\n⚠️ حجم زیاد بود؛ فقط دیتابیس ارسال شد (سشن‌ها داخل پوشهٔ بکاپ سرور هستند)."
    with open(path, "rb") as f: await bot.send_document(ADMIN_ID, f, caption=cap, parse_mode="HTML")
    if path.endswith(".db") and "_tmp" not in path:
        try: os.remove(path)
        except Exception: pass

def fa_now():
    try: return datetime.now(_tehran_tz()).strftime("%Y/%m/%d %H:%M")
    except Exception: return datetime.now().strftime("%Y-%m-%d %H:%M")

async def backup_task(app):
    await asyncio.sleep(90)
    while True:
        try:
            if get_setting("auto_backup") != "0":
                hrs = max(1, get_int("backup_hours", 24)); last = float(get_setting("last_backup") or 0)
                if time.time() - last >= hrs * 3600:
                    await send_backup(app.bot, auto=True); set_setting("last_backup", time.time())
        except Exception as e: log.error(f"backup_task: {e}"); log_err("backup", e)
        await asyncio.sleep(600)

# ============ حالت پولی: کیف پول تومانی، رسید، درگاه، خرید اشتراک ============
PLAN_DAYS = (30, 90, 180)
PLAN_DEFAULT_PRICE = {30: 150000, 90: 400000, 180: 700000}
_FA_D = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_EN_D = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٬,،", "01234567890123456789" + "   ")

def paid_mode(): return get_setting("paid_mode") == "1"
def fa(n): return str(n).translate(_FA_D)
def fmt_toman(n):
    try: n = int(n)
    except Exception: n = 0
    return f"{n:,}".replace(",", "٬").translate(_FA_D) + " تومان"
def parse_amount(text):
    """«۱۰۰٬۰۰۰» / «100,000» / «100000 تومان» → عدد؛ نامعتبر → None"""
    t = (text or "").translate(_EN_D).replace(" ", "")
    m = re.match(r"^(\d{1,12})(?:تومان|تومن|ت)?$", t)
    return int(m.group(1)) if m else None

def tw_get(uid):
    r = one("SELECT bal FROM twallet WHERE user_id=?", (uid,)); return r[0] if r else 0
def tw_add(uid, n, kind, meta=None):
    dbq("INSERT OR IGNORE INTO twallet (user_id,bal) VALUES (?,0)", (uid,))
    dbq("UPDATE twallet SET bal=bal+? WHERE user_id=?", (int(n), uid))
    dbq("INSERT INTO wtx (user_id,kind,amount,meta,created_at) VALUES (?,?,?,?,?)", (uid, kind, int(n), json.dumps(meta or {}, ensure_ascii=False), time.time()))
    return tw_get(uid)
def tw_set(uid, v, by=0):
    return tw_add(uid, int(v) - tw_get(uid), "admin_set", {"by": by})

def plan_price(days): return get_int(f"pp_{days}", PLAN_DEFAULT_PRICE.get(days, 0))
def pay_min(): return max(1000, get_int("pay_min", 10000))
def pay_max(): return max(pay_min(), get_int("pay_max", 10000000))

def code_percent(code):
    """درصد تخفیف یک کد معتبر؛ نامعتبر → None"""
    code = (code or "").strip()
    if not code: return None
    r = one("SELECT percent,max_uses,uses,expires_at FROM discount_codes WHERE code=?", (code,))
    if not r or r[2] >= r[1] or (r[3] and r[3] < time.time()): return None
    return int(r[0])

async def buy_self(uid, days, code=None):
    """خرید اشتراک سلف با کیف پول تومانی. (ok, mode|پیام، مبلغ نهایی)"""
    if days not in PLAN_DAYS: return False, "پلن نامعتبر است.", 0
    if not feat("feat_self_sale") and not is_admin(uid): return False, "فروش اشتراک موقتاً متوقف است.", 0
    price = plan_price(days); pc = code_percent(code) if code else None
    final = max(0, price - price * pc // 100) if pc else price
    if tw_get(uid) < final: return False, "low", final
    tw_add(uid, -final, "buy_self", {"days": days, "code": code or "", "pct": pc or 0})
    dbq("INSERT INTO orders (user_id,kind,days,price,created_at) VALUES (?,?,?,?,?)", (uid, "self", days, final, time.time()))
    if pc and code: dbq("UPDATE discount_codes SET uses=uses+1 WHERE code=?", (code,))
    mode = await grant_self(uid, days * 1440, uid)
    log_event(uid, "paid_self", {"days": days, "price": final})
    try: await paid_referral_reward(uid)
    except Exception as e: log.error(f"ref reward: {e}"); log_err("refreward", e)
    notify_admin(f"💳 <b>خرید اشتراک</b>\n{user_label(uid)}\n📦 {fa(days)} روز | 💵 {fmt_toman(final)}", "notify_self")
    return True, mode, final

async def paid_referral_reward(uid):
    """اگه کاربرِ دعوت‌شده اولین اشتراکش رو خرید، دعوت‌کننده N روز سلف رایگان می‌گیره"""
    days = get_int("ref_paid_days", 2)
    if days <= 0: return
    r = one("SELECT referred_by FROM users WHERE user_id=?", (uid,))
    if not r or not r[0] or r[0] == uid: return
    if get_setting(f"refpaid_{uid}") == "1": return
    set_setting(f"refpaid_{uid}", "1"); inviter = r[0]
    await grant_self(inviter, days * 1440, 0)
    log_event(inviter, "ref_paid_reward", {"from": uid, "days": days})
    USER_Q.append((inviter, f"🎁 <b>پاداش دعوت</b>\n\nیکی از دعوت‌شدگان شما اشتراک سلف خرید.\n👻 <b>{fa(days)} روز</b> سلف رایگان به حساب شما افزوده شد."))

def receipt_get(rid): return one("SELECT id,user_id,amount,kind,file_id,status,created_at,decided_by,note,authority,ref_id FROM receipts WHERE id=?", (rid,))

def receipt_approve(rid, admin_id=0, amount=None):
    """تأیید رسید/پرداخت: کیف پول شارژ می‌شه. فقط یک‌بار (status=pending). (ok, uid, amount)"""
    r = receipt_get(rid)
    if not r or r[5] != "pending": return False, 0, 0
    amt = int(amount if amount is not None else r[2])
    dbq("UPDATE receipts SET status='approved', decided_by=?, amount=? WHERE id=? AND status='pending'", (admin_id, amt, rid))
    tw_add(r[1], amt, "charge_" + r[3], {"receipt": rid})
    return True, r[1], amt

def receipt_reject(rid, admin_id=0, note=""):
    r = receipt_get(rid)
    if not r or r[5] != "pending": return False, 0
    dbq("UPDATE receipts SET status='rejected', decided_by=?, note=? WHERE id=? AND status='pending'", (admin_id, note[:200], rid))
    return True, r[1]

def create_receipt(uid, amount, kind, file_id="", authority=""):
    c = dbq("INSERT INTO receipts (user_id,amount,kind,file_id,status,created_at,authority) VALUES (?,?,?,?,'pending',?,?)",
            (uid, int(amount), kind, file_id, time.time(), authority))
    return c.lastrowid

def _gw_host(): return "sandbox.zarinpal.com" if get_setting("gw_sandbox") == "1" else "payment.zarinpal.com"

async def gw_request(uid, amount):
    """ایجاد لینک پرداخت (زرین‌پال v4). (ok, url|پیام, receipt_id)"""
    mid = (get_setting("gw_merchant") or "").strip()
    if httpx is None: return False, "کتابخانهٔ httpx نصب نیست.", 0
    if not mid: return False, "درگاه هنوز توسط ادمین تنظیم نشده است.", 0
    cb = (get_setting("gw_callback") or "").strip() or f"https://t.me/{BOT_USERNAME or 'telegram'}"
    body = {"merchant_id": mid, "amount": int(amount) * 10, "callback_url": cb, "description": f"شارژ کیف پول ققنوس - کاربر {uid}"}
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            r = await c.post(f"https://{_gw_host()}/pg/v4/payment/request.json", json=body, headers={"Accept": "application/json"})
        j = r.json(); d = j.get("data") or {}
        if d.get("code") == 100 and d.get("authority"):
            rid = create_receipt(uid, amount, "gateway", authority=d["authority"])
            return True, f"https://{_gw_host()}/pg/StartPay/{d['authority']}", rid
        errs = j.get("errors") or {}
        log_err("gw_request", j); return False, f"درگاه خطا داد (کد {errs.get('code', d.get('code', '؟'))}).", 0
    except Exception as e:
        log_err("gw_request", e); return False, "ارتباط با درگاه برقرار نشد؛ کمی بعد دوباره تلاش کنید.", 0

async def gw_verify(rid, uid):
    """بررسی پرداخت. (status, پیام) — status: ok | already | unpaid | error"""
    r = receipt_get(rid)
    if not r or r[1] != uid or r[3] != "gateway": return "error", "تراکنش پیدا نشد."
    if r[5] == "approved": return "already", "این پرداخت قبلاً تأیید و به کیف پول اضافه شده است."
    if r[5] != "pending": return "error", "این تراکنش بسته شده است."
    mid = (get_setting("gw_merchant") or "").strip()
    if httpx is None or not mid: return "error", "درگاه در دسترس نیست."
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            res = await c.post(f"https://{_gw_host()}/pg/v4/payment/verify.json", json={"merchant_id": mid, "amount": int(r[2]) * 10, "authority": r[9]}, headers={"Accept": "application/json"})
        j = res.json(); d = j.get("data") or {}
        if d.get("code") in (100, 101):
            dbq("UPDATE receipts SET ref_id=? WHERE id=?", (str(d.get("ref_id", "")), rid))
            ok, _, amt = receipt_approve(rid, 0)
            if ok:
                notify_admin(f"💳 <b>پرداخت آنلاین موفق</b>\n{user_label(uid)}\n💵 {fmt_toman(amt)}", "notify_self")
                return "ok", f"پرداخت تأیید شد و {fmt_toman(amt)} به کیف پول شما افزوده شد."
            return "already", "این پرداخت قبلاً ثبت شده است."
        return "unpaid", "پرداختی برای این تراکنش ثبت نشده است. اگر پرداخت کرده‌اید چند لحظه بعد دوباره بررسی کنید."
    except Exception as e:
        log_err("gw_verify", e); return "error", "بررسی پرداخت ناموفق بود؛ کمی بعد دوباره تلاش کنید."

def sales_report():
    now = time.time(); out = {}
    for name, since in (("today", now - 86400), ("week", now - 7 * 86400), ("month", now - 30 * 86400), ("all", 0)):
        r = one("SELECT COUNT(*),COALESCE(SUM(price),0) FROM orders WHERE created_at>?", (since,)); out[name] = (r[0], r[1])
    ch = one("SELECT COUNT(*),COALESCE(SUM(amount),0) FROM receipts WHERE status='approved'")
    out["charges"] = (ch[0], ch[1]); out["wallets"] = one("SELECT COALESCE(SUM(bal),0) FROM twallet")[0]
    return out

# ============ رقابت: کانال، تورنمنت، تیم، بازارچه، بمب گروهی، کارت پروفایل ============
CHAN_Q = []

def chan_id():
    c = (get_setting("league_channel") or "").strip()
    if not c: return None
    if c.lstrip("-").isdigit(): return int(c)
    return c if c.startswith("@") else "@" + c.lstrip("/").split("/")[-1]

def chan_post(text):
    """صف ارسال به کانال (اگه آیدی کانال از پنل ادمین تنظیم شده باشه)"""
    if chan_id() and not paid_mode(): CHAN_Q.append(text)

async def sched_task(app):
    await asyncio.sleep(40)
    while True:
        try:
            for mid, text in all_("SELECT id,text FROM sched_msgs WHERE done=0 AND send_at<=?", (time.time(),)):
                dbq("UPDATE sched_msgs SET done=1 WHERE id=?", (mid,))
                body = text if get_setting("bc_official") == "0" else f"🦅 <b>اطلاعیه رسمی | ققنوس</b>\n\n{text}\n\n— تیم ققنوس"
                n = 0
                for (uid,) in all_("SELECT user_id FROM users WHERE banned=0"):
                    try: await app.bot.send_message(uid, body, parse_mode="HTML"); n += 1
                    except Exception: pass
                    if n % 20 == 19: await asyncio.sleep(1)
                notify_admin(f"⏰ پیام زمان‌بندی‌شده #{mid} برای {n} نفر ارسال شد.")
        except Exception as e: log.error(f"sched_task: {e}")
        await asyncio.sleep(20)

async def chan_task(app):
    while True:
        try:
            while CHAN_Q:
                t = CHAN_Q.pop(0); ch = chan_id()
                if not ch: continue
                try: await app.bot.send_message(ch, t[:4000], parse_mode="HTML", disable_web_page_preview=True)
                except Exception as e: log.warning(f"chan_post: {e}"); log_err("channel", e)
                await asyncio.sleep(1.5)
        except Exception as e: log.error(f"chan_task: {e}")
        await asyncio.sleep(3)

def team_of(uid):
    r = one("SELECT t.id,t.name,t.owner_id FROM team_members m JOIN teams t ON t.id=m.team_id WHERE m.user_id=?", (uid,)); return r

def team_create(uid, name):
    name = re.sub(r"\s+", " ", (name or "").strip())[:24]
    if len(name) < 3: return False, "نام تیم باید حداقل ۳ حرف باشد."
    if team_of(uid): return False, "شما عضو یک تیم هستید؛ ابتدا از آن خارج شوید."
    if one("SELECT 1 FROM teams WHERE name=?", (name,)): return False, "این نام قبلاً استفاده شده است."
    fee = get_int("team_create_fee", 0)
    if fee and not spend_credits(uid, fee): return False, f"برای ساخت تیم {fee} سکه لازم است."
    c = dbq("INSERT INTO teams (name,owner_id,created_at) VALUES (?,?,?)", (name, uid, time.time()))
    dbq("INSERT INTO team_members (user_id,team_id,joined_at) VALUES (?,?,?)", (uid, c.lastrowid, time.time()))
    return True, c.lastrowid

def team_join(uid, tid):
    if team_of(uid): return False, "شما عضو یک تیم هستید."
    t = one("SELECT id,name FROM teams WHERE id=?", (tid,))
    if not t: return False, "تیم پیدا نشد."
    if one("SELECT COUNT(*) FROM team_members WHERE team_id=?", (tid,))[0] >= get_int("team_max_members", 10): return False, "ظرفیت تیم تکمیل است."
    dbq("INSERT INTO team_members (user_id,team_id,joined_at) VALUES (?,?,?)", (uid, tid, time.time())); return True, t[1]

def team_leave(uid):
    t = team_of(uid)
    if not t: return False, "شما عضو تیمی نیستید."
    dbq("DELETE FROM team_members WHERE user_id=?", (uid,))
    left = one("SELECT user_id FROM team_members WHERE team_id=? ORDER BY joined_at LIMIT 1", (t[0],))
    if not left: dbq("DELETE FROM teams WHERE id=?", (t[0],))
    elif t[2] == uid: dbq("UPDATE teams SET owner_id=? WHERE id=?", (left[0], t[0]))
    return True, t[1]

def team_top(n=10, col="week_points"):
    col = col if col in ("points", "week_points") else "week_points"
    return all_(f"SELECT id,name,{col},(SELECT COUNT(*) FROM team_members WHERE team_id=teams.id) FROM teams WHERE {col}>0 ORDER BY {col} DESC LIMIT ?", (n,))

def team_add_win(uid):
    try: dbq("UPDATE teams SET points=points+1, week_points=week_points+1 WHERE id=(SELECT team_id FROM team_members WHERE user_id=?)", (uid,))
    except Exception as e: log.debug(f"team pts: {e}")

# ---- تورنمنت حذفی
def tn_current():
    return one("SELECT id,status,fee,prize,size,round,starts_at FROM tourney WHERE status IN ('reg','run') ORDER BY id DESC LIMIT 1")

def tn_players(tid): return [r[0] for r in all_("SELECT user_id FROM tourney_p WHERE tid=? ORDER BY rowid", (tid,))]

def tn_create(fee, prize, size, starts_at=0):
    if tn_current(): return None
    size = size if size in (4, 8, 16, 32) else 8
    c = dbq("INSERT INTO tourney (status,fee,prize,size,starts_at,created_at) VALUES ('reg',?,?,?,?,?)", (int(fee), int(prize), size, float(starts_at or 0), time.time()))
    chan_post(f"🏟 <b>تورنمنت جدید | ققنوس</b>\n\n • ظرفیت: {fa(size)} نفر\n • ورودیه: {fa(fee)} سکه\n • جایزه: {fa(prize)} سکه + مجموع ورودیه‌ها\n\nبرای ثبت‌نام وارد ربات شوید: «🎮 بازی‌ها ← 🏟 تورنمنت»")
    return c.lastrowid

def tn_join(uid):
    t = tn_current()
    if not t or t[1] != "reg": return False, "ثبت‌نام تورنمنتی باز نیست."
    if one("SELECT 1 FROM tourney_p WHERE tid=? AND user_id=?", (t[0], uid)): return False, "شما قبلاً ثبت‌نام کرده‌اید."
    if len(tn_players(t[0])) >= t[4]: return False, "ظرفیت تکمیل است."
    if not session_active(uid) and not is_admin(uid): return False, "فقط دارندگان سلف فعال می‌توانند شرکت کنند."
    if t[2] and not spend_credits(uid, t[2]): return False, f"ورودیه {t[2]} سکه است و موجودی کافی نیست."
    if t[2]: log_tx(uid, "tourney_fee", -t[2], {"tid": t[0]})
    dbq("INSERT INTO tourney_p (tid,user_id,alive) VALUES (?,?,1)", (t[0], uid)); return True, t[0]

def tn_leave(uid):
    t = tn_current()
    if not t or t[1] != "reg" or not one("SELECT 1 FROM tourney_p WHERE tid=? AND user_id=?", (t[0], uid)): return False
    dbq("DELETE FROM tourney_p WHERE tid=? AND user_id=?", (t[0], uid))
    if t[2]: add_credits(uid, t[2]); log_tx(uid, "tourney_refund", t[2], {"tid": t[0]})
    return True

def tn_cancel(tid):
    t = one("SELECT fee,status FROM tourney WHERE id=?", (tid,))
    if not t or t[1] not in ("reg", "run"): return False
    for u in tn_players(tid):
        if t[0]: add_credits(u, t[0]); log_tx(u, "tourney_refund", t[0], {"tid": tid})
    dbq("UPDATE tourney SET status='cancelled' WHERE id=?", (tid,)); return True

async def tn_run(bot, tid):
    """قرعه‌کشی و برگزاری مرحله‌ها (هر بازی با تاس؛ تساوی تکرار می‌شود)"""
    t = one("SELECT id,status,fee,prize,size FROM tourney WHERE id=?", (tid,))
    if not t or t[1] != "reg": return
    pl = tn_players(tid)
    if len(pl) < 2: tn_cancel(tid); chan_post("🏟 تورنمنت به‌علت کمبود شرکت‌کننده لغو شد و ورودیه‌ها برگشت."); return
    dbq("UPDATE tourney SET status='run' WHERE id=?", (tid,))
    pool = t[3] + t[2] * len(pl); alive = pl[:]; random.shuffle(alive); rnd = 0
    async def dm(u, txt):
        try: await bot.send_message(u, txt, parse_mode="HTML")
        except Exception: pass
    while len(alive) > 1:
        rnd += 1; nxt = []; lines = []
        if len(alive) % 2: bye = alive.pop(); nxt.append(bye); lines.append(f" • {user_label(bye)}: بدون حریف (صعود)")
        for i in range(0, len(alive), 2):
            a, b = alive[i], alive[i + 1]
            while True:
                ra, rb = random.randint(1, 6), random.randint(1, 6)
                if ra != rb: break
            w, l = (a, b) if ra > rb else (b, a); nxt.append(w); dbq("UPDATE tourney_p SET alive=0 WHERE tid=? AND user_id=?", (tid, l))
            lines.append(f" • {user_label(a)} 🎲{ra}  ⚔️  🎲{rb} {user_label(b)} ← برنده: <b>{user_label(w)}</b>")
            await dm(w, f"🏟 در مرحلهٔ {fa(rnd)} تورنمنت پیروز شدید ✅"); await dm(l, f"🏟 در مرحلهٔ {fa(rnd)} تورنمنت حذف شدید.")
        alive = nxt; dbq("UPDATE tourney SET round=? WHERE id=?", (rnd, tid))
        chan_post(f"🏟 <b>تورنمنت | مرحلهٔ {fa(rnd)}</b>\n\n" + "\n".join(lines)); await asyncio.sleep(2)
    champ = alive[0]; add_credits(champ, pool); log_tx(champ, "tourney_prize", pool, {"tid": tid}); lg_update(champ, get_int("trophy_win", 25) * 2, True)
    dbq("UPDATE tourney SET status='done' WHERE id=?", (tid,))
    await dm(champ, f"🏆 <b>قهرمان تورنمنت شدید!</b>\n💰 {fa(pool)} سکه به حساب شما افزوده شد.")
    chan_post(f"🏆 <b>قهرمان تورنمنت | ققنوس</b>\n\n 🥇 {user_label(champ)}\n 💰 جایزه: {fa(pool)} سکه\n 👥 شرکت‌کنندگان: {fa(len(pl))}")

async def tn_task(app):
    await asyncio.sleep(30)
    while True:
        try:
            if not paid_mode():
                t = tn_current()
                if t and t[1] == "reg":
                    full = len(tn_players(t[0])) >= t[4]
                    if full or (t[6] and time.time() >= t[6]): await tn_run(app.bot, t[0])
        except Exception as e: log.error(f"tn_task: {e}"); log_err("tourney", e)
        await asyncio.sleep(20)

# ---- بازارچهٔ روز سلف
def bz_remaining_days(uid):
    s = get_session(uid)
    return (s[4] - time.time()) / 86400 if (s and s[2] and s[4] and s[4] > time.time()) else 0

def bz_list(uid, days, price):
    if days < 1 or days > 90: return False, "تعداد روز باید بین ۱ تا ۹۰ باشد."
    lo, hi = get_int("bazaar_min_price", 1), get_int("bazaar_max_price", 1000000)
    if price < lo or price > hi: return False, f"قیمت باید بین {lo} و {hi} سکه باشد."
    if bz_remaining_days(uid) < days + 1: return False, "برای فروش باید دست‌کم یک روز بیشتر از مقدار فروش، اشتراک باقی بماند."
    if one("SELECT COUNT(*) FROM bazaar WHERE seller_id=? AND status='open'", (uid,))[0] >= 3: return False, "حداکثر ۳ آگهی باز می‌توانید داشته باشید."
    dbq("UPDATE self_sessions SET expires_at=expires_at-? WHERE user_id=?", (days * 86400, uid))
    c = dbq("INSERT INTO bazaar (seller_id,kind,qty,price,status,created_at) VALUES (?,?,?,?,'open',?)", (uid, "selfday", days, price, time.time()))
    return True, c.lastrowid

async def bz_cancel(uid, bid):
    r = one("SELECT seller_id,qty,status FROM bazaar WHERE id=?", (bid,))
    if not r or r[0] != uid or r[2] != "open": return False
    dbq("UPDATE bazaar SET status='cancelled' WHERE id=?", (bid,))
    if session_active(uid): dbq("UPDATE self_sessions SET expires_at=expires_at+? WHERE user_id=?", (r[1] * 86400, uid))
    else: await grant_self(uid, r[1] * 1440, 0)
    return True

async def bz_buy(buyer, bid):
    r = one("SELECT seller_id,qty,price,status FROM bazaar WHERE id=?", (bid,))
    if not r or r[3] != "open": return False, "این آگهی دیگر فعال نیست."
    if r[0] == buyer: return False, "نمی‌توانید آگهی خودتان را بخرید."
    if not spend_credits(buyer, r[2]): return False, f"موجودی کافی نیست ({r[2]} سکه)."
    dbq("UPDATE bazaar SET status='sold', buyer_id=? WHERE id=? AND status='open'", (buyer, bid))
    fee = r[2] * max(0, min(50, get_int("bazaar_fee_pct", 5))) // 100
    add_credits(r[0], r[2] - fee); log_tx(r[0], "bazaar_sale", r[2] - fee, {"id": bid}); log_tx(buyer, "bazaar_buy", -r[2], {"id": bid})
    await grant_self(buyer, r[1] * 1440, 0)
    USER_Q.append((r[0], f"🛒 <b>آگهی شما فروخته شد</b>\n • {fa(r[1])} روز سلف\n • دریافتی: {fa(r[2] - fee)} سکه (کارمزد {fa(fee)})"))
    return True, f"{r[1]} روز سلف به حساب شما افزوده شد."

# ---- بمب گروهی
BOMB = {}

async def bomb_game(bot, chat_id):
    g = BOMB.get(chat_id)
    try:
        await asyncio.sleep(get_int("gbomb_lobby_sec", 30))
        pl = dict(g["players"]); fee = get_int("gbomb_fee", 10)
        if len(pl) < 3:
            for u in pl:
                if fee: add_credits(u, fee)
            await bot.send_message(chat_id, "💣 بازیکن کافی نبود (حداقل ۳ نفر). بازی لغو شد و ورودیه‌ها برگشت."); return
        pot = fee * len(pl); g["st"] = "run"
        await bot.send_message(chat_id, f"💣 <b>بمب گروهی شروع شد!</b> {fa(len(pl))} بازیکن\nکسی که بمب دستش است باید روی پیام یکی از بازیکنان ریپلای کند و بنویسد «ققنوس پاس».", parse_mode="HTML")
        alive = list(pl)
        while len(alive) > 1:
            g["holder"] = random.choice(alive); g["alive"] = alive
            fuse = random.randint(get_int("gbomb_fuse_min", 15), get_int("gbomb_fuse_max", 35))
            await bot.send_message(chat_id, f"💣 بمب دست <a href=\"tg://user?id={g['holder']}\">{html.escape(pl[g['holder']])}</a> است!", parse_mode="HTML")
            await asyncio.sleep(fuse)
            h = g["holder"]; alive.remove(h)
            await bot.send_message(chat_id, f"💥 بمب منفجر شد! <b>{html.escape(pl[h])}</b> حذف شد. ({fa(len(alive))} نفر باقی‌مانده)", parse_mode="HTML")
        w = alive[0]; prize = pot - pot * max(0, min(50, get_int("gbomb_fee_pct", 10))) // 100 if fee else get_int("gbomb_prize", 0)
        if prize: add_credits(w, prize); log_tx(w, "gbomb_win", prize, {"chat": chat_id})
        lg_update(w, 5, True)
        await bot.send_message(chat_id, f"🏆 برندهٔ بمب گروهی: <a href=\"tg://user?id={w}\">{html.escape(pl[w])}</a>" + (f"\n💰 جایزه: {fa(prize)} سکه" if prize else ""), parse_mode="HTML")
    except Exception as e: log.error(f"bomb: {e}"); log_err("bomb", e)
    finally: BOMB.pop(chat_id, None)

async def group_bomb_cmd(bot, m, u, chat_id, head, tgt=None):
    """هندل «ققنوس بمب» و «ققنوس پاس». خروجی: متن پاسخ یا None"""
    uid = u.id; g = BOMB.get(chat_id)
    if head == "بمب":
        if not get_user(uid): return f"⚠️ ابتدا ربات را در پیوی استارت کنید: @{BOT_USERNAME}"
        if not feat("feat_games"): return None
        fee = get_int("gbomb_fee", 10)
        if g and g["st"] == "lobby":
            if uid in g["players"]: return "ℹ️ شما قبلاً وارد شده‌اید."
            if len(g["players"]) >= 12: return "ℹ️ ظرفیت بازی تکمیل است."
            if fee and not spend_credits(uid, fee): return f"💸 ورودیه {fee} سکه است و موجودی کافی نیست."
            g["players"][uid] = u.first_name or str(uid); return f"✅ {html.escape(u.first_name or '')} وارد شد. ({fa(len(g['players']))} نفر)"
        if g: return "ℹ️ یک بازی در حال اجراست."
        if fee and not spend_credits(uid, fee): return f"💸 ورودیه {fee} سکه است و موجودی کافی نیست."
        BOMB[chat_id] = {"st": "lobby", "players": {uid: u.first_name or str(uid)}, "holder": 0}
        asyncio.create_task(bomb_game(bot, chat_id))
        return f"💣 <b>بمب گروهی</b>\nورودیه: {fa(fee)} سکه | زمان ثبت‌نام: {fa(get_int('gbomb_lobby_sec', 30))} ثانیه\nبرای ورود بنویسید: «ققنوس بمب»"
    if head == "پاس":
        if not g or g["st"] != "run" or g.get("holder") != uid: return None
        if not tgt or tgt == uid or tgt not in g.get("alive", []): return "⚠️ روی پیام یکی از بازیکنان زنده ریپلای کنید."
        g["holder"] = tgt; return f"💣 بمب به <a href=\"tg://user?id={tgt}\">{html.escape(g['players'].get(tgt, ''))}</a> پاس داده شد!"
    return None

# ---- کارت پروفایل
def profile_text(uid):
    u = get_user(uid); lg = lg_get(uid); st = one("SELECT wins,losses,total_bet FROM user_stats WHERE user_id=?", (uid,)) or (0, 0, 0); tm_ = team_of(uid)
    return (f"🦅 <b>کارت پروفایل | ققنوس</b>\n\n👤 حساب\n • نام: {html.escape((u[2] if u else '') or '-')}\n • رتبه: {lg_rank(lg[0])}\n\n"
            f"🏆 لیگ\n • جام: {fa(lg[0])}\n • برد/باخت: {fa(lg[1])}/{fa(lg[2])}\n • بردهای هفته: {fa(lg[3])}\n\n"
            f"💰 دارایی\n • موجودی: {fa(u[3] if u else 0)} سکه\n\n🛡 تیم: {html.escape(tm_[1]) if tm_ else 'بدون تیم'}")

def profile_card_png(uid):
    """کارت تصویری با Pillow؛ اگه Pillow یا فونت فارسی نبود None برمی‌گردونه"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception: return None
    fp = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/system/fonts/Roboto-Bold.ttf", "/system/fonts/DroidSans-Bold.ttf") if os.path.exists(p)), None)
    if not fp: return None
    try:
        u = get_user(uid); lg = lg_get(uid); im = Image.new("RGB", (800, 420), (24, 24, 38)); d = ImageDraw.Draw(im)
        f1 = ImageFont.truetype(fp, 44); f2 = ImageFont.truetype(fp, 30)
        d.rectangle([0, 0, 800, 12], fill=(255, 140, 0))
        d.text((40, 40), "Qoqnoos Phoenix", font=f1, fill=(255, 190, 60))
        d.text((40, 120), f"ID: {uid}", font=f2, fill=(230, 230, 230)); d.text((40, 170), f"Trophies: {lg[0]}", font=f2, fill=(230, 230, 230))
        d.text((40, 220), f"Wins/Losses: {lg[1]}/{lg[2]}", font=f2, fill=(230, 230, 230)); d.text((40, 270), f"Coins: {u[3] if u else 0}", font=f2, fill=(230, 230, 230))
        d.text((40, 320), f"Week wins: {lg[3]}", font=f2, fill=(230, 230, 230))
        bio = io.BytesIO(); bio.name = "card.png"; im.save(bio, "PNG"); bio.seek(0); return bio
    except Exception as e: log.warning(f"card: {e}"); return None

# ============ MAIN ============
async def post_init(app):
    global BOT_USERNAME
    BOT_USERNAME = get_setting("bot_username") or ""
    await refresh_bot_username(app.bot)
    try:                                            # پول دوئل‌های نیمه‌تمامِ قبل از ری‌استارت برگردونده می‌شه
        for (gid,) in all_("SELECT gid FROM duel_escrow"): duel_escrow_refund(gid)
    except Exception as e: log.error(f"escrow: {e}")
    log.info(f"bot @{BOT_USERNAME} | brain={ai_brain.count_triggers()} triggers")
    for fn in (task_sched, expiry_checker, ai_billing, clock_task, panel_notifier, admin_notifier, league_task, reminder_task, backup_task, chan_task, tn_task, sched_task):
        asyncio.create_task(fn(app))
    try: await restore_sessions()
    except Exception as e: log.error(f"restore: {e}")

# ============ لیگ سلف‌داران، دوئل، ماموریت روزانه ============
LEAGUE_RANKS = [(0, "🥉 برنز"), (200, "🥈 نقره"), (500, "🥇 طلا"), (1000, "💎 الماس"), (2000, "🦅 ققنوس")]


def _tehran_tz():
    try: return ZoneInfo("Asia/Tehran")
    except Exception: return _tz(_td(hours=3, minutes=30))


def lg_rank(t):
    r = LEAGUE_RANKS[0][1]
    for th, nm in LEAGUE_RANKS:
        if t >= th: r = nm
    return r


def lg_get(uid):
    r = one("SELECT trophies,wins,losses,week_wins FROM league WHERE user_id=?", (uid,))
    if not r:
        dbq("INSERT OR IGNORE INTO league (user_id) VALUES (?)", (uid,)); return (0, 0, 0, 0)
    return r


def lg_update(uid, dtrophy, win):
    lg_get(uid)
    if win: team_add_win(uid)
    dbq("UPDATE league SET trophies=MAX(0,trophies+?), wins=wins+?, losses=losses+?, week_wins=week_wins+? WHERE user_id=?",
        (dtrophy, 1 if win else 0, 0 if win else 1, 1 if win else 0, uid))


def lg_top(col="trophies", n=10):
    col = col if col in ("trophies", "week_wins") else "trophies"
    return all_(f"SELECT user_id,{col} FROM league WHERE {col}>0 ORDER BY {col} DESC LIMIT ?", (n,))


MISSIONS = {"bet": ("🎰 شرطبندی", "mission_bet"), "duel": ("⚔️ انجام دوئل", "mission_duel"), "dwin": ("🏆 برد در دوئل", "mission_dwin")}


def mission_state(uid):
    day = datetime.now(_tehran_tz()).strftime("%Y-%m-%d"); out = []
    for k, (title, pref) in MISSIONS.items():
        tgt = max(1, get_int(pref + "_target", 1)); rw = get_int(pref + "_reward", 0)
        r = one("SELECT prog,done FROM missions WHERE user_id=? AND day=? AND kind=?", (uid, day, k))
        out.append((k, title, min(r[0], tgt) if r else 0, tgt, rw, bool(r and r[1])))
    return out


def mission_progress(uid, kind, n=1):
    if not feat("feat_league") or kind not in MISSIONS: return
    day = datetime.now(_tehran_tz()).strftime("%Y-%m-%d"); pref = MISSIONS[kind][1]
    tgt = max(1, get_int(pref + "_target", 1)); rw = get_int(pref + "_reward", 0)
    dbq("INSERT OR IGNORE INTO missions (user_id,day,kind) VALUES (?,?,?)", (uid, day, kind))
    r = one("SELECT prog,done FROM missions WHERE user_id=? AND day=? AND kind=?", (uid, day, kind))
    if r[1]: return
    prog = r[0] + n; done = 1 if prog >= tgt else 0
    dbq("UPDATE missions SET prog=?, done=? WHERE user_id=? AND day=? AND kind=?", (prog, done, uid, day, kind))
    if done and rw:
        add_credits(uid, rw); log_tx(uid, "mission", rw, {"kind": kind})
        USER_Q.append((uid, f"🎯 <b>ماموریت روزانه انجام شد</b>\n{MISSIONS[kind][0]}\n💰 پاداش: <b>{rw}</b> سکه به حساب شما افزوده شد."))


_play_bet_orig = play_bet


def play_bet(uid, amt):
    r = _play_bet_orig(uid, amt)
    report_sync(uid, "game", f"🎰 شرط {amt} ← {r['outcome']} ({r['delta']:+d}) | موجودی {r['balance']}")
    try: mission_progress(uid, "bet")
    except Exception as e: log.warning(f"mission: {e}")
    return r


def duel_escrow_open(gid, a, b, amt):
    add_credits(a, -amt); add_credits(b, -amt); log_tx(a, "duel_bet", -amt, {"gid": gid}); log_tx(b, "duel_bet", -amt, {"gid": gid})
    dbq("INSERT OR REPLACE INTO duel_escrow VALUES (?,?,?,?,?)", (gid, a, b, amt, time.time()))


def duel_escrow_refund(gid):
    r = one("SELECT a,b,amt FROM duel_escrow WHERE gid=?", (gid,))
    if not r: return False
    add_credits(r[0], r[2]); add_credits(r[1], r[2]); dbq("DELETE FROM duel_escrow WHERE gid=?", (gid,)); return True


def duel_escrow_close(gid, winner):
    """پایان دوئل: winner=None مساوی (برگشت پول). خروجی: (کارمزد، جام برد، جام باخت)"""
    r = one("SELECT a,b,amt FROM duel_escrow WHERE gid=?", (gid,))
    if not r: return (0, 0, 0)
    a, b, amt = r; dbq("DELETE FROM duel_escrow WHERE gid=?", (gid,))
    if winner is None:
        add_credits(a, amt); add_credits(b, amt)
        for u in (a, b): mission_progress(u, "duel")
        return (0, 0, 0)
    loser = b if winner == a else a; pot = amt * 2; fee = pot * max(0, min(50, get_int("duel_fee_pct", 5))) // 100
    add_credits(winner, pot - fee); log_tx(winner, "duel_win", pot - fee, {"gid": gid}); log_event(winner, "duel_win", {"vs": loser, "amt": amt})
    tw, tl = get_int("trophy_win", 25), get_int("trophy_loss", 15)
    lg_update(winner, tw, True); lg_update(loser, -tl, False)
    for u in (a, b): mission_progress(u, "duel")
    mission_progress(winner, "dwin")
    return (fee, tw, tl)


async def league_task(app):
    """جایزه‌ی هفتگی (سکه) و فصلی (روز سلف رایگان) + برگشت پول دوئل‌های رهاشده"""
    await asyncio.sleep(20)
    while True:
        try:
            for (gid,) in all_("SELECT gid FROM duel_escrow WHERE ts<?", (time.time() - 40 * 60,)):
                if duel_escrow_refund(gid): log.info(f"duel {gid} refunded (timeout)")
            tz = _tehran_tz(); d = datetime.now(tz); wk = f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}"; mo = f"{d.year}-{d.month:02d}"
            if get_setting("lg_week") and get_setting("lg_week") != wk and feat("feat_league") and not paid_mode():
                tops = lg_top("week_wins", 10); ttop = team_top(3)
                if get_setting("chan_week_post") != "0" and (tops or ttop):
                    chan_post("🏆 <b>نتایج هفتگی لیگ | ققنوس</b>\n\n" + "\n".join(f" {['🥇','🥈','🥉'][i] if i < 3 else '▫️'} {user_label(u_)} — {fa(w_)} برد" for i, (u_, w_) in enumerate(tops)) +
                              ("\n\n🛡 <b>تیم‌های برتر</b>\n" + "\n".join(f" • {html.escape(n_)} — {fa(p_)} امتیاز" for _, n_, p_, _c in ttop) if ttop else ""))
                for i, (tid_, _n, _p, _c) in enumerate(ttop, 1):
                    c_ = get_int(f"prize_team_{i}", 0)
                    if c_:
                        for (mu,) in all_("SELECT user_id FROM team_members WHERE team_id=?", (tid_,)):
                            add_credits(mu, c_); log_tx(mu, "team_prize", c_, {"rank": i}); USER_Q.append((mu, f"🛡 <b>جایزهٔ تیمی هفته</b>\nتیم شما رتبهٔ {fa(i)} شد؛ {fa(c_)} سکه به حساب شما افزوده شد."))
                dbq("UPDATE teams SET week_points=0")
                for i, (uid, w) in enumerate(lg_top("week_wins", 3), 1):
                    c = get_int(f"prize_week_{i}", 0)
                    if c:
                        add_credits(uid, c); log_tx(uid, "weekly_prize", c, {"rank": i})
                        USER_Q.append((uid, f"🏅 <b>جایزه‌ی تورنمنت هفتگی</b>\nشما در جدول هفته رتبه‌ی <b>{i}</b> شدید ({w} برد).\n💰 <b>{c}</b> سکه به حساب شما افزوده شد."))
                dbq("UPDATE league SET week_wins=0")
            set_setting("lg_week", wk)
            if get_setting("lg_season") and get_setting("lg_season") != mo and feat("feat_league"):
                for i, (uid, t) in enumerate(lg_top("trophies", 3), 1):
                    days = get_int(f"prize_season_{i}", 0)
                    if days:
                        try:
                            await grant_self(uid, days * 1440, by=0)
                            USER_Q.append((uid, f"🏆 <b>جایزه‌ی فصل لیگ</b>\nشما در فصل گذشته رتبه‌ی <b>{i}</b> شدید ({t} جام).\n🎁 <b>{days}</b> روز سلف رایگان به حساب شما افزوده شد."))
                        except Exception as e: log.warning(f"season prize {uid}: {e}")
                dbq("UPDATE league SET trophies=trophies/2")
            set_setting("lg_season", mo)
        except Exception as e: log.error(f"league_task: {e}")
        await asyncio.sleep(300)



# ============ گروه گزارشات، ضدحذف، یادآور ============
REPORT_KINDS = [("silence", "🔇 سکوت"), ("relation", "⚔️ دشمن/دوست/رفیق"), ("deleted", "🗑 پیام حذف‌شده"), ("pvlock", "🔒 قفل پی‌وی"),
                ("badword", "🚫 کلمه‌ی نامناسب"), ("assistant", "🤖 دستیار"), ("newpv", "💬 پی‌وی جدید"), ("game", "🎰 شرط/انتقال/دوئل"),
                ("expiry", "⏰ انقضای سلف"), ("error", "⚠️ خطاها"), ("lock", "🛡 قفل گروه"), ("remind", "🔔 یادآور و زمان‌بندی"),
                ("edited", "✏️ ویرایش پیام‌ها"), ("mention", "📌 منشن‌ها و ریپلای‌ها"), ("member", "👥 ورود/خروج اعضا"), ("cmdlog", "🧾 دستورهای اجراشده"), ("newpost", "📣 پست جدید کانال‌ها")]
RP_DEFAULT_OFF = {"edited", "mention", "member", "cmdlog", "newpost"}
RK = dict(REPORT_KINDS)
MSG_CACHE = {}


def cache_msg(owner, event, sender):
    d = MSG_CACHE.setdefault(owner, {})
    name = ((getattr(sender, "first_name", "") or "") + " " + (getattr(sender, "last_name", "") or "")).strip() or str(event.sender_id)
    d[("pv" if event.is_private else event.chat_id, event.id)] = (event.sender_id, name, event.raw_text or "", bool(event.media), time.time(), event.is_private)
    if len(d) > 3000:
        for k in list(d)[:500]: d.pop(k, None)


def report_group(owner):
    r = one("SELECT chat_id,topics FROM report_groups WHERE owner_id=?", (owner,))
    return (r[0], json.loads(r[1] or "{}")) if r else (None, {})


async def report(owner, kind, text):
    try:
        gid, topics = report_group(owner)
        if not gid or not sw(owner, "rp_" + kind, 0 if kind in RP_DEFAULT_OFF else 1): return
        c = self_clients.get(owner)
        if not c or not c.is_connected(): return
        kw = {"parse_mode": "html", "link_preview": False}
        tid = topics.get(kind)
        if tid: kw["reply_to"] = int(tid)
        await c.send_message(gid, f"{RK.get(kind, kind)}\n{text}"[:3900], **kw)
    except Exception as e: log.warning(f"report {kind}: {e}")


def report_sync(owner, kind, text):
    try: asyncio.get_running_loop().create_task(report(owner, kind, text))
    except RuntimeError: pass


async def reminder_task(app):
    while True:
        try:
            now = time.time()
            for rid, owner, chat, text, ts, kind, rep_s in all_("SELECT id,owner,chat,text,ts,kind,COALESCE(rep,0) FROM reminders WHERE ts<=?", (now,)):
                c = self_clients.get(owner)
                ok = False
                try:
                    if c and c.is_connected():
                        if kind == "remind": await c.send_message("me", text, parse_mode="html"); ok = True
                        elif kind == "send": await c.send_message(chat, text, parse_mode="html"); ok = True
                        elif kind == "chan":
                            pl = json.loads(text); m = await c.get_messages(pl["src"], ids=pl["id"])
                            foot = get_setting(f"sfoot_{owner}") if get_setting(f"sfoot_on_{owner}") == "1" else ""
                            await c.send_message(chat, ((m.raw_text or "") + (f"\n\n{foot}" if foot else "")), file=m.media, formatting_entities=m.entities if not foot else None); ok = True
                except Exception as e: log.warning(f"reminder {rid}: {e}")
                if rep_s and rep_s > 0 and (ok or now - ts > 900):
                    nt = ts + rep_s
                    while nt <= now: nt += rep_s
                    dbq("UPDATE reminders SET ts=? WHERE id=?", (nt, rid))
                elif ok or now - ts > 900:
                    dbq("DELETE FROM reminders WHERE id=?", (rid,))
                    if ok: await report(owner, "remind", f"✅ ارسال شد ({kind}) #{rid}")
        except Exception as e: log.error(f"reminders: {e}")
        await asyncio.sleep(5)


def make_extra_handlers(owner):
    async def on_deleted(event):
        try:
            if owner in self_paused: return
            d = MSG_CACHE.get(owner, {}); save = sw(owner, "save_deleted", 0); rp = bool(report_group(owner)[0]) and sw(owner, "rp_deleted", 1)
            if not (save or rp): return
            for mid in event.deleted_ids or []:
                ent = d.pop((event.chat_id, mid), None) if event.chat_id else None
                if not ent: ent = d.pop(("pv", mid), None)
                if not ent or ent[0] == owner: continue
                sid, name, txt, media, ts, pv = ent
                body = (f"👤 <a href=\"tg://user?id={sid}\">{html.escape(name)}</a> (<code>{sid}</code>)\n💬 {'پی‌وی' if pv else 'گروه'}\n"
                        f"🕐 {datetime.fromtimestamp(ts, _tehran_tz()).strftime('%H:%M:%S')}\n"
                        + (f"📝 {html.escape(txt[:1500])}" if txt else "") + ("\n📎 (حاوی رسانه)" if media else ""))
                if save:
                    try: await event.client.send_message("me", "🗑 <b>پیام حذف‌شده</b>\n" + body, parse_mode="html", link_preview=False)
                    except Exception as e: log.warning(f"saved-del: {e}")
                if rp: await report(owner, "deleted", body)
        except Exception as e: log.error(f"deleted: {e}")

    async def on_action(event):
        try:
            if owner in self_paused: return
            await selfcmds2.chat_action_lock(event, owner)
            if (event.user_joined or event.user_left or event.user_added) and not event.is_private and sw(owner, "rp_member", 0):
                try: title = getattr(await event.get_chat(), "title", "") or ""
                except Exception: title = ""
                uids = event.user_ids or ([event.user_id] if event.user_id else [])
                await report(owner, "member", f"{'➕ ورود' if (event.user_joined or event.user_added) else '➖ خروج'}: {', '.join('<code>%s</code>' % u for u in uids[:5])}\n💬 {html.escape(title[:40])}")
        except Exception as e: log.warning(f"action: {e}")

    async def on_edited(event):
        try:
            if owner in self_paused or event.out or not event.is_private or not sw(owner, "rp_edited", 0): return
            sid = event.sender_id
            if not sid or sid == owner: return
            old = MSG_CACHE.get(owner, {}).get(("pv", event.id))
            await report(owner, "edited", f"👤 <code>{sid}</code> پیام خود را ویرایش کرد.\n" + (f"قبل: {html.escape(old[2][:300])}\n" if old and old[2] else "") + f"بعد: {html.escape((event.raw_text or '')[:500])}")
        except Exception as e: log.debug(f"edited: {e}")

    async def on_extra_in(event):
        try:
            if owner in self_paused or event.out: return
            if event.is_channel and not event.is_group:
                if sw(owner, "rp_newpost", 0):
                    t = getattr(await event.get_chat(), "title", "") or ""
                    await report(owner, "newpost", f"📣 {html.escape(t[:40])}\n{html.escape((event.raw_text or '📎 رسانه')[:200])}")
                return
            if event.is_private or not sw(owner, "rp_mention", 0): return
            hit = bool(event.mentioned)
            if not hit and event.is_reply:
                try: rp = await event.get_reply_message(); hit = bool(rp and rp.sender_id == owner)
                except Exception: pass
            if hit:
                t = getattr(await event.get_chat(), "title", "") or ""
                await report(owner, "mention", f"👤 <code>{event.sender_id}</code> در «{html.escape(t[:40])}»:\n{html.escape((event.raw_text or '📎')[:400])}")
        except Exception as e: log.debug(f"extra_in: {e}")
    return on_deleted, on_action, on_edited, on_extra_in

FRIEND100 = ['سلام دوست مهربونم ❤️', 'وقتت بخیر عزیزدلم 🌸', 'قربونت برم که یادم کردی 🥰', 'تو همیشه توی قلب منی 💖', 'خوشحالم که دوست توئم 🤗', 'دلم برات تنگ شده بود 💌', 'تو بهترین دوست دنیایی 🌍', 'وجودت برام یه نعمته ✨', 'هر وقت بخوای هستم، فقط بگو 🤝', 'چقدر خوبه که تو رو دارم 🌷', 'تو رو با هیچ\u200cکس عوض نمی\u200cکنم 💎', 'ایشالا همیشه شاد و سلامت باشی 🍀', 'با تو بودن حالمو خوب می\u200cکنه ☀️', 'عزیزم فدات بشم 😍', 'تو دوست واقعی منی 🫶', 'دستت درد نکنه که هستی 🙏', 'خیلی دوستت دارم رفیق مهربون ❤️\u200d🔥', 'دنیا بدون تو قشنگ نیست 🌈', 'لبخندت قشنگ\u200cترین چیز دنیاست 😊', 'هر جا باشی، دلم باهاته 💫', 'همیشه برات بهترین\u200cها رو آرزو می\u200cکنم 🌟', 'تو مایه\u200cی آرامش منی 🕊', 'قدر دوستیمون رو خیلی می\u200cدونم 🤲', 'جونم برات بگه 💕', 'خوشا به حال من که تو رو دارم 🍀', 'تو همون آدمی که همیشه روش حساب می\u200cکنم 💪', 'روزت پر از شادی عزیزم 🌞', 'چه خوب که هستی 🌹', 'نازنینم، حالت چطوره؟ 🌸', 'ممنون که همیشه کنارمی 💞', 'تو آدم خاصی هستی 🎀', 'دوستی با تو بهترین اتفاق زندگیمه 🎁', 'هر چی بخوای در خدمتم 🫡', 'مواظب خودت باش عزیزم 🛡', 'ایشالا هر چی دلت می\u200cخواد بشه 🤞', 'خدا حفظت کنه برام 🤍', 'چقدر دلنشینی 🥹', 'با تو همه چیز قشنگ\u200cتره 🎨', 'دوست خوبم، بیا حرف بزنیم ☕', 'همیشه صدات رو دوست دارم 🎶', 'قلبم برات می\u200cتپه 💓', 'یه دنیا ممنون که هستی 🌏', 'تو منبع انرژی منی ⚡', 'تو رو خدا زیاد خودتو اذیت نکن 🌿', 'یادت باشه بهت افتخار می\u200cکنم 🏅', 'تو از همه عزیزتری 👑', 'جای تو توی دلم همیشه خاصه 🏡', 'بیا که دلم برات یه ذره شده 🥺', 'خوبی دوست قشنگم؟ 🌼', 'هر وقت دلت گرفت، من هستم 🤗', 'تو بهترینی، باور کن 🥇', 'تو رو دوست دارم نه به خاطر چیزی، فقط چون خودتی ❤️', 'خیلی دلنشینی، دم\u200cگرم 🔥', 'ایشالا همیشه خندون باشی 😄', 'دعای خیرم همیشه پشتته 🤲', 'تو واقعاً بی\u200cنظیری ✨', 'همیشه یادتم، همیشه 🧿', 'با تو حرف زدن حالمو عوض می\u200cکنه 🌤', 'بدون تو چی کار می\u200cکردم؟ 😅', 'تو فرشته\u200cی منی 👼', 'دم تو گرم که همیشه هستی 🔥', 'دلخوشی منی 🧡', 'وجودت غنیمته 💰', 'به دوستیمون افتخار می\u200cکنم 🎖', 'این دوستی تا ابد 🔗', 'تو نور زندگی منی 🕯', 'همین\u200cجوری عالی بمون ✌️', 'حالت خوب باشه که حال منم خوب می\u200cشه 🌻', 'چشمت روشن، هر چی بگی 🎯', 'خیلی خوش قلبی 💚', 'هر وقت لازم داشتی بگو، دریغ نمی\u200cکنم 🤝', 'زندگیت پر از موفقیت 🚀', 'به یادتم عزیز 💭', 'همه\u200cی دعاهام برای توئه 🕊', 'برات یه دنیا آرزوی خوب دارم 🎈', 'تو لایق بهترین\u200cهایی 🏆', 'دلم می\u200cخواد همیشه شاد ببینمت 🎉', 'امروز چطور گذشت عزیز دلم؟ 🌙', 'تو خیلی باارزشی 💎', 'همیشه خوشحال می\u200cشم صدات رو بشنوم 📞', 'بابت همه\u200cچیز ممنونم 🌺', 'تو همون دوستیه که همه آرزوشو دارن 🌠', 'نگران نباش، با هم درستش می\u200cکنیم 🛠', 'چقدر خوبه که هم\u200cصحبتم تویی 💬', 'بهت اعتماد کامل دارم 🔐', 'هر وقت دلتنگی، یه پیام بده 📩', 'تو جزئی از خانواده\u200cی منی 🏠', 'با تو خاطره\u200cهام قشنگ\u200cترن 📸', 'لحظه\u200cهایی که با تو می\u200cگذره ارزشمنده ⏳', 'تو خیلی مهربونی 🍯', 'دوستت دارم تا ابد ♾', 'تو رو خدا مراقب خودت باش 🙏', 'مثل همیشه عالی\u200cای 🌟', 'همیشه روی لبخندت حساب می\u200cکنم 😁', 'تو یه دوست نابی 🍃', 'برات دعا می\u200cکنم هر روز 🕌', 'شاد باشی و سلامت 🌷', 'عشقی تو 😘', 'ماه منی 🌕', 'دنیای من با تو قشنگ\u200cتره 🌎']

def main():
    if BOT_TOKEN == "PUT_YOUR_BOT_TOKEN_HERE" or not BOT_TOKEN:
        print("⚠️ BOT_TOKEN رو جایگزین کن (یا متغیر محیطی BOT_TOKEN)."); return
    os.chdir(BASE_DIR)
    if not os.getenv("QOQ_ON_SERVER") and (SERVER_HOST or HOST_FTP_HOST) and deploy_to_server(): return
    init_db()
    if get_setting("mig_bet_45") != "1":      # یک‌بار: احتمال‌های جدید (برد ۴۵ / باخت ۵۰ / مساوی ۵)
        for _k, _v in (("bet_win_pct", 45), ("bet_lose_pct", 50), ("bet_tie_pct", 5)): set_setting(_k, _v)
        set_setting("mig_bet_45", "1")
    if get_setting("mig_friend100") != "1":      # یک‌بار: ۱۰۰ پاسخ محبت‌آمیز برای «دوست» (به لیست فعلی اضافه می‌شه)
        cur = [w for w in get_setting("friend_default_words").split("\n") if w.strip()]
        set_setting("friend_default_words", "\n".join(cur + [w for w in FRIEND100 if w not in cur])); set_setting("mig_friend100", "1")
    texts.getter = get_setting
    texts.tone_getter = lambda: get_setting("bot_tone") or "formal"
    ai_brain.set_context_provider(ctx_prices)
    me = sys.modules[__name__]
    for m in (selfcmds, selfcmds2, ui, admin_panel): m.bind(me)
    start_keepalive()
    def _mkreq():
        kw = dict(connect_timeout=60, read_timeout=60, write_timeout=60, pool_timeout=60)
        if PROXY_URL:
            try: return HTTPXRequest(proxy=PROXY_URL, **kw)
            except TypeError: return HTTPXRequest(proxy_url=PROXY_URL, **kw)
        return HTTPXRequest(**kw)
    app = Application.builder().token(BOT_TOKEN).request(_mkreq()).get_updates_request(_mkreq()).post_init(post_init).build()
    app.add_handler(CommandHandler("start", ui.cmd_start))
    app.add_handler(InlineQueryHandler(ui.on_inline))
    app.add_handler(CallbackQueryHandler(ui.cb_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ui.handle_msg))
    app.add_handler(MessageHandler(filters.COMMAND, ui.handle_msg))
    app.add_handler(MessageHandler(filters.Document.ALL, ui.handle_doc))
    app.add_handler(MessageHandler(filters.PHOTO, ui.handle_photo))
    app.add_error_handler(ui.error_handler)
    log.info("🦅 Qoqnoos v3 starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True, bootstrap_retries=-1)

def run_forever():
    """HOSTED/AUTO_RESTART: ربات رو توی یه پروسه‌ی فرزند اجرا می‌کنه و اگه افتاد، دوباره بالا میاره"""
    if os.getenv("QOQ_CHILD") or not AUTO_RESTART:
        main(); return
    import subprocess
    fails = 0
    while True:
        t0 = time.time()
        try:
            pr = subprocess.Popen([sys.executable, os.path.abspath(__file__)], env={**os.environ, "QOQ_CHILD": "1"}); code = pr.wait()
        except KeyboardInterrupt:
            try: pr.terminate()
            except Exception: pass
            break
        if code == 0: break
        fails = fails + 1 if time.time() - t0 < 120 else 1
        wait = min(120, 5 * fails); print(f"⚠️ ربات متوقف شد (کد {code}). ری‌استارت تا {wait} ثانیه دیگه...")
        try: time.sleep(wait)
        except KeyboardInterrupt: break

if __name__ == "__main__":
    run_forever()
raise SystemExit  # ← از اینجا به بعد فقط ماژول‌های داخلیه (توسط _load_embedded خونده می‌شن)


#@@MODULE texts
# -*- coding: utf-8 -*-
"""متن‌های قابل ویرایش ربات (از پنل ادمین → «پیام‌های ربات» عوض می‌شن). قالب HTML تلگرام."""
import re

getter = lambda k: ""          # توسط qoqnoos.py وصل می‌شه (get_setting)

LABELS = {
    "start": "پیام خوش‌آمد (/start)",
    "main": "متن پنل اصلی",
    "buy": "صفحه‌ی خرید اشتراک",
    "selfinfo": "توضیح «سلف چیست؟»",
    "rules": "قوانین",
    "support": "پیام پشتیبانی",
    "maintenance": "پیام حالت تعمیرات",
    "banned": "پیام کاربر مسدود",
}

DEFAULTS = {
    "start": (
        "🦅 <b>ققنوس سلف | خوش آمدید</b>\n\n"
        "👤 حساب\n • نام: {name}\n • شناسه: <code>{id}</code>\n\n"
        "💰 دارایی\n • موجودی: <b>{coins}</b> سکه\n • رتبه: {title}\n\n"
        "✨ امکانات\n • سلف: اجرای خودکار قابلیت‌ها روی حساب شما\n • هدیه روزانه و پاداش دعوت دوستان\n • دستیار هوشمند و ابزارهای کاربردی\n\n"
        "لطفاً یکی از گزینه‌های زیر را انتخاب نمایید."),
    "main": (
        "🦅 <b>پنل کاربری | ققنوس</b>\n\n"
        "👤 حساب\n • نام: {name}\n • سطح دسترسی: {role}\n • شناسه: <code>{id}</code>\n\n"
        "💰 دارایی\n • موجودی: <b>{coins}</b> سکه\n • رتبه: {title}\n\n"
        "👻 سلف: {self_state}"),
    "buy": (
        "🛒 <b>خرید اشتراک سلف</b>\n━━━━━━━━━━━━━━━\n"
        "💵 هزینه‌ی فعال‌سازی: <b>{price_activate}</b> سکه\n"
        "📆 هزینه‌ی هر روز تمدید: <b>{price_day}</b> سکه\n"
        "💰 موجودی شما: <b>{coins}</b> سکه\n\n"
        "<b>مراحل فعال‌سازی:</b>\n1️⃣ تأمین سکه (هدیه‌ی روزانه، دعوت دوستان، تست رایگان)\n"
        "2️⃣ ورود به بخش «👻 سلف من» و انتخاب «🔓 فعال‌سازی سلف»\n3️⃣ ارسال شماره‌ی تلفن\n"
        "4️⃣ وارد کردن کد تأیید با <b>کیبورد شیشه‌ای</b>\n\n"
        "🎟 کد تخفیف دارید؟ <code>/discount کد</code>"),
    "selfinfo": (
        "❓ <b>سلف چیست؟</b>\n━━━━━━━━━━━━━━━\n"
        "سلف، ربات شخصیِ متصل به حساب تلگرام شماست و کارهای تکراری را به‌صورت خودکار انجام می‌دهد.\n\n"
        "▫️ ساعت زنده در نام و بیوگرافی\n▫️ سکوت، دشمن، دوست و رفیق با پاسخ خودکار\n"
        "▫️ ضد فحش و قفل‌های پی‌وی\n▫️ پاسخ‌گویی هوشمند\n▫️ ابزارها و بازی‌ها با دستورهای نقطه‌دار\n\n"
        "🛠 در هر چتی عبارت «<code>.پنل</code>» را بنویسید تا پنل شیشه‌ای در همان چت باز شود.\n"
        "🔒 نشست حساب فقط روی همین سرور نگهداری می‌شود و هر زمان با «خروج» حذف خواهد شد."),
    "rules": (
        "📜 <b>قوانین استفاده</b>\n━━━━━━━━━━━━━━━\n"
        "1️⃣ استفاده از سلف برای مزاحمت یا آزار دیگران ممنوع است.\n"
        "2️⃣ ارسال انبوه پیام ممکن است موجب محدودیت حساب از سوی تلگرام شود؛ مسئولیت آن با کاربر است.\n"
        "3️⃣ سکه‌ها قابل تبدیل به وجه نقد نیستند.\n"
        "4️⃣ سوءاستفاده از نقص‌های سیستم منجر به مسدودی حساب می‌شود.\n"
        "5️⃣ شرطبندی صرفاً جنبه‌ی سرگرمی دارد و با سکه‌ی مجازی انجام می‌شود."),
    "support": (
        "📩 <b>پشتیبانی</b>\n━━━━━━━━━━━━━━━\n"
        "لطفاً مشکل یا پیشنهاد خود را در قالب یک پیام ارسال نمایید. پیام شما برای مدیر ارسال می‌شود و پاسخ در همین ربات اعلام خواهد شد.\n"
        "⏱ زمان پاسخ‌گویی معمولاً چند ساعت است."),
    "maintenance": "🛠 <b>ربات در حال به‌روزرسانی است.</b>\nلطفاً دقایقی بعد مجدداً تلاش نمایید.",
    "banned": "🚫 <b>دسترسی شما به ربات مسدود شده است.</b>\nدر صورت اعتقاد به وجود اشتباه، با مدیر تماس بگیرید.",
}


TONE_NAMES = {"formal": "🎩 رسمی", "normal": "🙂 معمولی", "funny": "😜 شوخ‌طبع", "pirate": "🏴‍☠️ دزد دریایی","wizard": "🧙 جادوگر","business": "💼 کارآفرین","military": "🥷 نظامی","kind": "🌸 مهربان","robot": "🤖 ربات خشک","sport": "🎙 گزارشگر ورزشی","street": "🗣 رفاقتی"}
tone_getter = lambda: "formal"       # توسط qoqnoos.py وصل می‌شه
LABELS.update({"bet_win": "نتیجه‌ی شرط: برد", "bet_lose": "نتیجه‌ی شرط: باخت", "bet_tie": "نتیجه‌ی شرط: مساوی",
               "bet_low": "موجودی کم برای شرط", "transfer_low": "موجودی کم برای انتقال"})
VARS = {"bet_win": "{delta}", "bet_lose": "{delta}", "bet_tie": "-", "bet_low": "{bal}", "transfer_low": "{need} {bal}",
        "start": "{name} {coins} {title} {id}", "main": "{name} {role} {coins} {title} {self_state} {id}"}
DEFAULTS.update({
    "bet_win": "🏆 <b>نتیجه: برد</b> — {delta} سکه به حساب شما افزوده شد",
    "bet_lose": "💀 <b>نتیجه: باخت</b> — {delta} سکه از حساب شما کسر شد",
    "bet_tie": "🤝 <b>نتیجه: مساوی</b> — موجودی تغییری نکرد",
    "bet_low": "💸 موجودی شما کافی نیست. موجودی فعلی: {bal}",
    "transfer_low": "💸 <b>انتقال انجام نشد</b>\nموجودی کافی نیست.\nنیاز: <b>{need}</b> | موجودی شما: <b>{bal}</b>",
})
TONE_SETS = {
    "normal": {
        "bet_win": "🏆 بردی! {delta} سکه اضافه شد",
        "bet_lose": "💀 باختی! {delta} سکه کم شد",
        "bet_tie": "🤝 مساوی شد، چیزی عوض نشد",
        "bet_low": "💸 موجودیت کافی نیست. الان {bal} سکه داری",
        "transfer_low": "💸 انتقال انجام نشد، موجودی کافی نیست.\nنیاز: <b>{need}</b> | موجودی تو: <b>{bal}</b>",
        "start": "🦅 <b>ققنوس سلف</b>\n━━━━━━━━━━━━━━━\nسلام {name}! خوش اومدی.\n💰 موجودی: <b>{coins}</b> سکه | 🏷 {title}\n🆔 <code>{id}</code>\nیکی از گزینه‌های زیر رو انتخاب کن:",
        "main": "🦅 <b>پنل کاربری</b>\n━━━━━━━━━━━━━━━\n{name} | {role}\n💰 {coins} سکه | 🏷 {title}\n👻 سلف: {self_state}\n🆔 <code>{id}</code>\nبخش مورد نظرت رو انتخاب کن:",
        "maintenance": "🛠 ربات الان در حال به‌روزرسانیه، چند دقیقه دیگه برگرد.",
        "banned": "🚫 دسترسی تو به ربات بسته شده. اگه فکر می‌کنی اشتباهه به پشتیبانی پیام بده.",
        "support": "📩 <b>پشتیبانی</b>\nمشکل یا پیشنهادت رو توی یک پیام بنویس. معمولاً چند ساعته جواب می‌دیم.",
    },
    "funny": {
        "bet_win": "🤑 ترکوندی! {delta} سکه رفت تو جیبت، دمت گرم 😎",
        "bet_lose": "😭 اوخ! {delta} سکه دود شد رفت هوا… دفعه بعد جبران می‌کنی 🔥",
        "bet_tie": "😅 مساوی! نه تو بردی نه من، ولی سکه‌ها سر جاشونن",
        "bet_low": "🪙 داداش جیبت خالیه! فقط {bal} سکه داری 😂",
        "transfer_low": "🙈 این‌قدر پول نداری که! نیاز: <b>{need}</b> | داری: <b>{bal}</b> 😅",
        "start": "🦅 <b>ققنوس سلف</b> 🔥\n━━━━━━━━━━━━━━━\nهی {name}! 😎 خوش اومدی به باحال‌ترین سلف تلگرام!\n💰 {coins} سکه | 🏷 {title}\n🆔 <code>{id}</code>\nبزن بریم، یکی از دکمه‌ها رو بزن 👇",
        "main": "🦅 <b>پنل کاربری</b> 😎\n━━━━━━━━━━━━━━━\n{name} جان | {role}\n💰 {coins} سکه | 🏷 {title}\n👻 سلف: {self_state}\n🆔 <code>{id}</code>\nهر کدوم رو دوست داری بزن 👇",
        "maintenance": "🛠 دارم قیافه‌ی ربات رو مرتب می‌کنم 💅 چند دقیقه دیگه بیا!",
        "banned": "🚫 اوه اوه! درت بسته شد 😬 اگه ناحقیه به پشتیبانی بگو.",
        "support": "📩 <b>پشتیبانی</b> 🛟\nحرف دلت رو توی یه پیام بنویس؛ زود جواب می‌دیم 😉",
    },
}

LABELS.update({"pay_wallet": "پولی: صفحهٔ کیف پول", "pay_plans": "پولی: لیست پلن‌ها", "pay_card": "پولی: اطلاعات کارت به کارت",
               "pay_rcpt_sent": "پولی: رسید ارسال شد", "pay_rcpt_ok": "پولی: رسید تأیید شد", "pay_rcpt_no": "پولی: رسید رد شد",
               "pay_buy_ok": "پولی: خرید موفق", "pay_buy_low": "پولی: موجودی کم", "pay_ref": "پولی: صفحهٔ رفرال", "pay_start": "پولی: پیام خوش‌آمد"})
VARS.update({"pay_wallet": "{bal} {self_state}", "pay_plans": "{bal} {p30} {p90} {p180}", "pay_card": "{amount} {card_name} {card_number}",
             "pay_rcpt_sent": "{id}", "pay_rcpt_ok": "{amount} {bal}", "pay_rcpt_no": "{id} {note}", "pay_buy_ok": "{days} {price} {bal} {next}",
             "pay_buy_low": "{need} {bal}", "pay_ref": "{link} {count} {days}", "pay_start": "{name} {bal} {self_state}"})
DEFAULTS.update({
    "pay_wallet": "🦅 <b>کیف پول | ققنوس</b>\n\n💰 دارایی\n • موجودی: <b>{bal}</b>\n\n👻 اشتراک سلف: {self_state}",
    "pay_plans": "🦅 <b>خرید اشتراک سلف | ققنوس</b>\n\n💰 دارایی\n • موجودی شما: <b>{bal}</b>\n\n📦 پلن‌ها\n • ۳۰ روزه: {p30}\n • ۹۰ روزه: {p90}\n • ۱۸۰ روزه: {p180}\n\nیکی از پلن‌ها را انتخاب کنید.",
    "pay_card": "🦅 <b>پرداخت کارت به کارت | ققنوس</b>\n\n💳 مشخصات کارت\n • به نام: <b>{card_name}</b>\n • شماره کارت: <code>{card_number}</code>\n\n💵 مبلغ قابل پرداخت: <b>{amount}</b>\n\nپس از واریز، «ارسال رسید» را بزنید و تصویر رسید را بفرستید.",
    "pay_rcpt_sent": "✅ رسید شما با شمارهٔ <b>{id}</b> ثبت و برای بررسی ارسال شد. پس از تأیید، موجودی کیف پول شما افزایش می‌یابد و به شما اطلاع داده می‌شود.",
    "pay_rcpt_ok": "✅ <b>پرداخت تأیید شد</b>\n\n • مبلغ افزوده‌شده: {amount}\n • موجودی جدید: {bal}",
    "pay_rcpt_no": "❌ <b>رسید شما تأیید نشد</b>\n\n • شمارهٔ رسید: {id}\n • توضیح: {note}\n\nدر صورت اشتباه بودن، با پشتیبانی در تماس باشید.",
    "pay_buy_ok": "🦅 <b>خرید موفق | ققنوس</b>\n\n📦 اشتراک\n • مدت: {days} روز\n • مبلغ: {price}\n\n💰 دارایی\n • موجودی باقی‌مانده: {bal}\n\n{next}",
    "pay_buy_low": "💸 موجودی کیف پول کافی نیست.\n • مبلغ مورد نیاز: <b>{need}</b>\n • موجودی شما: <b>{bal}</b>\n\nابتدا کیف پول را شارژ کنید.",
    "pay_ref": "🦅 <b>دعوت دوستان | ققنوس</b>\n\n🔗 لینک اختصاصی شما\n<code>{link}</code>\n\n🎁 پاداش\n • اگر فرد دعوت‌شده اشتراک سلف خریداری کند، <b>{days} روز</b> سلف رایگان به شما اضافه می‌شود.\n\n👥 دعوت‌شده‌ها: <b>{count}</b>",
    "pay_start": "🦅 <b>ققنوس سلف</b>\n\nسلام {name}، خوش آمدید.\n\n💰 موجودی: {bal}\n👻 اشتراک سلف: {self_state}",
})

LABELS.update({'cmd_silence_added': 'فرمان: سکوت انجام شد', 'cmd_silence_already': 'فرمان: سکوت از قبل بود', 'cmd_silence_removed': 'فرمان: لغو سکوت', 'cmd_silence_none': 'فرمان: لغو سکوت (نبود)', 'cmd_enemy_added': 'فرمان: دشمن افزوده شد', 'cmd_enemy_already': 'فرمان: دشمن از قبل بود', 'cmd_enemy_removed': 'فرمان: دشمن حذف شد', 'cmd_enemy_none': 'فرمان: دشمن نبود', 'cmd_friend_added': 'فرمان: دوست افزوده شد', 'cmd_friend_already': 'فرمان: دوست از قبل بود', 'cmd_friend_removed': 'فرمان: دوست حذف شد', 'cmd_friend_none': 'فرمان: دوست نبود', 'cmd_rafigh_added': 'فرمان: رفیق افزوده شد', 'cmd_rafigh_already': 'فرمان: رفیق از قبل بود', 'cmd_rafigh_removed': 'فرمان: رفیق حذف شد', 'cmd_rafigh_none': 'فرمان: رفیق نبود', 'cmd_error': 'فرمان: خطای کلی'})
VARS.update({'cmd_silence_added': '{user}', 'cmd_silence_already': '{user}', 'cmd_silence_removed': '{user}', 'cmd_silence_none': '{user}', 'cmd_enemy_added': '{user}', 'cmd_enemy_already': '{user}', 'cmd_enemy_removed': '{user}', 'cmd_enemy_none': '{user}', 'cmd_friend_added': '{user}', 'cmd_friend_already': '{user}', 'cmd_friend_removed': '{user}', 'cmd_friend_none': '{user}', 'cmd_rafigh_added': '{user}', 'cmd_rafigh_already': '{user}', 'cmd_rafigh_removed': '{user}', 'cmd_rafigh_none': '{user}'})
DEFAULTS.update({'cmd_silence_added': '🔇 {user} در حالت سکوت قرار گرفت.', 'cmd_silence_already': 'ℹ️ {user} در حال حاضر در حالت سکوت می\u200cباشد.', 'cmd_silence_removed': '🔊 سکوت {user} لغو شد.', 'cmd_silence_none': 'ℹ️ {user} در فهرست سکوت قرار ندارد.', 'cmd_enemy_added': '⚔️ {user} به فهرست دشمنان افزوده شد.', 'cmd_enemy_already': 'ℹ️ {user} از پیش در فهرست دشمنان قرار دارد.', 'cmd_enemy_removed': '✅ {user} از فهرست دشمنان حذف شد.', 'cmd_enemy_none': 'ℹ️ {user} در فهرست دشمنان قرار ندارد.', 'cmd_friend_added': '💛 {user} به فهرست دوستان افزوده شد.', 'cmd_friend_already': 'ℹ️ {user} از پیش در فهرست دوستان قرار دارد.', 'cmd_friend_removed': '✅ {user} از فهرست دوستان حذف شد.', 'cmd_friend_none': 'ℹ️ {user} در فهرست دوستان قرار ندارد.', 'cmd_rafigh_added': '🤝 {user} به فهرست رفیق\u200cها افزوده شد.', 'cmd_rafigh_already': 'ℹ️ {user} از پیش در فهرست رفیق\u200cها قرار دارد.', 'cmd_rafigh_removed': '✅ {user} از فهرست رفیق\u200cها حذف شد.', 'cmd_rafigh_none': 'ℹ️ {user} در فهرست رفیق\u200cها قرار ندارد.', 'cmd_error': '⚠️ دستور به\u200cدرستی اجرا نشد. {usage}'})
TONE_SETS.update({'pirate': {'bet_win': '🏴\u200d☠️ غنیمت به دست آمد! {delta} سکه به گنجینه\u200cات اضافه شد.', 'bet_lose': '🌊 کشتی\u200cات موج خورد! {delta} سکه به دریا رفت.', 'bet_tie': '⚓ دریا آرام بود؛ نه برد، نه باخت.', 'bet_low': '🪙 ناخدا، گنجینه\u200cات خالی است! فقط {bal} سکه داری.', 'transfer_low': '🏴\u200d☠️ کیسه\u200cات سبک است ناخدا!\nنیاز: <b>{need}</b> | داری: <b>{bal}</b>', 'start': '🏴\u200d☠️ <b>ققنوس سلف</b>\n\nبه کشتی ما خوش آمدی {name}!\n💰 گنجینه: {coins} سکه | {title}', 'main': '🏴\u200d☠️ <b>عرشهٔ فرماندهی</b>\n\n{name} | {role}\n💰 گنجینه: {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 کشتی در دست تعمیر است؛ کمی بعد برگرد ناخدا.', 'banned': '🚫 از کشتی اخراج شدی! اگر ناحق است به پشتیبانی بگو.', 'support': '📩 <b>پشتیبانی</b>\nپیام\u200cات را در بطری بگذار؛ به\u200cزودی پاسخ می\u200cدهیم.'}, 'wizard': {'bet_win': '🧙 طلسم کار کرد! {delta} سکه به کیسه\u200cات آمد. ✨', 'bet_lose': '🌑 طلسم برگشت! {delta} سکه ناپدید شد.', 'bet_tie': '🔮 ستاره\u200cها ساکت ماندند؛ چیزی تغییر نکرد.', 'bet_low': '🔮 ذخیرهٔ جادویی\u200cات کم است: {bal} سکه.', 'transfer_low': '🧙 افسون انتقال ناقص ماند.\nنیاز: <b>{need}</b> | داری: <b>{bal}</b>', 'start': '🧙 <b>ققنوس سلف</b> ✨\n\nسلام {name}، به برج جادو خوش آمدی.\n💰 {coins} سکه | {title}', 'main': '🧙 <b>اتاق طلسم\u200cها</b> ✨\n\n{name} | {role}\n💰 {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 جادوگران مشغول بازسازی برج\u200cاند؛ بعداً بیا.', 'banned': '🚫 طلسم مسدودی روی تو خورده. اگر اشتباه است با پشتیبانی بگو.', 'support': '📩 <b>پشتیبانی</b>\nدرخواستت را بنویس؛ جادوگران جواب می\u200cدهند.'}, 'business': {'bet_win': '📈 سود: {delta} سکه به سرمایه\u200cات اضافه شد.', 'bet_lose': '📉 زیان: {delta} سکه از سرمایه کسر شد.', 'bet_tie': '⚖️ سر به سر؛ سرمایه تغییری نکرد.', 'bet_low': '💼 سرمایه کافی نیست. موجودی: {bal} سکه.', 'transfer_low': '💼 انتقال انجام نشد؛ سرمایه ناکافی.\nنیاز: <b>{need}</b> | موجودی: <b>{bal}</b>', 'start': '💼 <b>ققنوس سلف</b>\n\n{name}، خوش آمدی. وقت ساختن است.\n💰 سرمایه: {coins} سکه | {title}', 'main': '💼 <b>داشبورد</b>\n\n{name} | {role}\n💰 سرمایه: {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 سیستم در حال بهینه\u200cسازی است؛ کمی بعد برگردید.', 'banned': '🚫 دسترسی شما مسدود شد. برای بررسی با پشتیبانی تماس بگیرید.', 'support': '📩 <b>پشتیبانی</b>\nدرخواست خود را ثبت کنید؛ سریع پیگیری می\u200cکنیم.'}, 'military': {'bet_win': '🎖 مأموریت موفق! {delta} سکه غنیمت شد.', 'bet_lose': '💥 مأموریت ناموفق! {delta} سکه از دست رفت.', 'bet_tie': '🪖 وضعیت بدون تغییر؛ ادامه بدهید.', 'bet_low': '⚠️ ذخیرهٔ مهمات کافی نیست: {bal} سکه.', 'transfer_low': '⚠️ انتقال رد شد.\nنیاز: <b>{need}</b> | موجودی: <b>{bal}</b>', 'start': '🥷 <b>ققنوس سلف</b>\n\nسرباز {name}، به پایگاه خوش آمدید.\n💰 {coins} سکه | {title}', 'main': '🥷 <b>مرکز فرماندهی</b>\n\n{name} | {role}\n💰 {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 پایگاه در حال تعمیر است؛ منتظر دستور بمانید.', 'banned': '🚫 دسترسی شما قطع شد. اعتراض را به پشتیبانی گزارش دهید.', 'support': '📩 <b>پشتیبانی</b>\nگزارش خود را کوتاه و دقیق بفرستید.'}, 'kind': {'bet_win': '🌸 تبریک! {delta} سکه به حسابت اضافه شد 💕', 'bet_lose': '🌧 ناراحت نباش؛ {delta} سکه کم شد، دفعهٔ بعد بهتر می\u200cشود 💛', 'bet_tie': '🤍 مساوی شد؛ چیزی عوض نشد.', 'bet_low': '💛 عزیزم موجودی\u200cات کافی نیست؛ {bal} سکه داری.', 'transfer_low': '💛 انتقال انجام نشد، موجودی کافی نیست.\nنیاز: <b>{need}</b> | داری: <b>{bal}</b>', 'start': '🌸 <b>ققنوس سلف</b>\n\nسلام {name} عزیز، خوش آمدی 💕\n💰 {coins} سکه | {title}', 'main': '🌸 <b>پنل شما</b>\n\n{name} عزیز | {role}\n💰 {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 کمی استراحت می\u200cکنیم؛ زود برمی\u200cگردیم 💛', 'banned': '🚫 متأسفانه دسترسی\u200cات بسته شده. اگر اشتباه است با پشتیبانی صحبت کن 🙏', 'support': '📩 <b>پشتیبانی</b>\nهر چه در دلت هست بنویس؛ با کمال میل کمک می\u200cکنیم 💕'}, 'robot': {'bet_win': 'نتیجه: برد. تغییر موجودی: {delta}.', 'bet_lose': 'نتیجه: باخت. تغییر موجودی: {delta}.', 'bet_tie': 'نتیجه: مساوی. تغییر موجودی: ۰.', 'bet_low': 'خطا: موجودی ناکافی. موجودی: {bal}.', 'transfer_low': 'خطا: انتقال رد شد. نیاز: {need}، موجودی: {bal}.', 'start': '🤖 <b>ققنوس سلف</b>\n\nکاربر: {name}\nموجودی: {coins}\nسطح: {title}', 'main': '🤖 <b>منوی اصلی</b>\n\nکاربر: {name}\nنقش: {role}\nموجودی: {coins}\nسطح: {title}\nسلف: {self_state}', 'maintenance': 'سیستم در حالت تعمیر است. بعداً تلاش کنید.', 'banned': 'دسترسی کاربر مسدود است.', 'support': '📩 <b>پشتیبانی</b>\nپیام را وارد کنید.'}, 'sport': {'bet_win': '🎙 گـــل! {delta} سکه به حساب شما واریز شد، چه برگشتی!', 'bet_lose': '🎙 دروازه باز شد! {delta} سکه از دست رفت.', 'bet_tie': '🎙 بازی مساوی تمام شد؛ بدون تغییر.', 'bet_low': '🎙 بازیکن بی\u200cانرژی! فقط {bal} سکه در حساب داری.', 'transfer_low': '🎙 پاس ناقص بود! نیاز: <b>{need}</b> | موجودی: <b>{bal}</b>', 'start': '🎙 <b>ققنوس سلف</b>\n\nسلام {name}، به استادیوم خوش آمدید!\n💰 {coins} سکه | {title}', 'main': '🎙 <b>گزارش زنده</b>\n\n{name} | {role}\n💰 {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 بازی به\u200cخاطر تعمیر چمن متوقف شده؛ کمی بعد ادامه می\u200cدهیم.', 'banned': '🚫 کارت قرمز! دسترسی شما بسته شد.', 'support': '📩 <b>پشتیبانی</b>\nپیام خود را برای کادر فنی بفرستید.'}, 'street': {'bet_win': '🔥 دمت گرم! {delta} سکه رفت تو جیبت.', 'bet_lose': '😅 این دفعه نشد؛ {delta} سکه پرید.', 'bet_tie': '🤝 مساوی شد رفیق، چیزی عوض نشد.', 'bet_low': '🙈 رفیق موجودیت کمه؛ فقط {bal} سکه داری.', 'transfer_low': '🙈 نشد رفیق، موجودی کافی نیست.\nنیاز: <b>{need}</b> | داری: <b>{bal}</b>', 'start': '🗣 <b>ققنوس سلف</b>\n\nسلام {name} جان، خوش اومدی رفیق 😎\n💰 {coins} سکه | {title}', 'main': '🗣 <b>پنل خودمونی</b>\n\n{name} جان | {role}\n💰 {coins} سکه | {title}\n👻 سلف: {self_state}', 'maintenance': '🛠 یه کم داریم درستش می\u200cکنیم، چند دقیقه دیگه بیا رفیق.', 'banned': '🚫 دسترسی\u200cات بسته شده رفیق. اگه اشتباهه به پشتیبانی بگو.', 'support': '📩 <b>پشتیبانی</b>\nبنویس چی شده، زود جواب می\u200cدیم.'}})


import contextvars
cur_uid = contextvars.ContextVar("cur_uid", default=0)


def tone_of(key: str) -> str:
    t = ""
    try: t = getter(f"tmo_{key}")
    except Exception: pass
    if t in TONE_NAMES: return t
    try:
        u = cur_uid.get()
        if u:
            t = getter(f"utone_{u}")
            if t in TONE_NAMES: return t
    except Exception: pass
    try: t = tone_getter()
    except Exception: t = "formal"
    return t if t in TONE_NAMES else "formal"


def get(key: str, tone: str = "") -> str:
    v = ""
    try: v = getter(f"txt_{key}")
    except Exception: pass
    if v: return v                              # متن ویرایش‌شده‌ی دستی همیشه برنده است
    t = tone or tone_of(key)
    return TONE_SETS.get(t, {}).get(key) or DEFAULTS.get(key, "")


def render(key: str, **kw) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(kw.get(m.group(1), m.group(0))), get(key))


#@@MODULE ai_brain
# -*- coding: utf-8 -*-
"""
ai_brain.py — مغز آفلاین هوش مصنوعی ققنوس
بیش از ۱۰۰۰ جمله‌ی قابل‌پاسخ (بدون نیاز به API). اگر کلید API داشته باشید، برای
سوال‌هایی که اینجا جوابی ندارن به API ارجاع داده می‌شه.

استفاده:
    import ai_brain
    ai_brain.set_context_provider(lambda: {"price_activate": 50})
    txt, score = ai_brain.reply("سلام")      # score: 1.0 دقیق، 0.8+ فازی، 0 = نامفهوم
"""
import random, re, difflib
from datetime import datetime
from zoneinfo import ZoneInfo as _ZI
from datetime import timezone as _tz, timedelta as _td
def ZoneInfo(key):
    """اگه دیتابیس منطقه‌ی زمانی روی گوشی/سرور نصب نبود (مثل پایدروید)، تهران رو با ساعت ثابت +۰۳:۳۰ می‌سازه"""
    try: return _ZI(key)
    except Exception:
        if key == "Asia/Tehran": return _tz(_td(hours=3, minutes=30), "Asia/Tehran")
        raise

# ----------------------------------------------------------------- نرمال‌سازی
_AR = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "أ": "ا", "إ": "ا", "ؤ": "و",
                     "‌": " ", "‏": " ", "ـ": ""})
_FA_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_DIAC = re.compile("[ً-ٰٟ]")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def norm(s: str) -> str:
    s = (s or "").lower().translate(_AR).translate(_FA_DIG)
    s = _DIAC.sub("", s)
    s = _PUNCT.sub(" ", s).replace("_", " ")
    return re.sub(r"\s+", " ", s).strip()


# ----------------------------------------------------------------- تاریخ شمسی
def g2j(gy, gm, gd):
    gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979; gy -= 1600
    else:
        jy = 0; gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + gdm[gm - 1]
    jy += 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31; jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30; jd = 1 + (days - 186) % 30
    return jy, jm, jd


_JM = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
_WD = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]


def now_info():
    n = datetime.now(ZoneInfo("Asia/Tehran"))
    jy, jm, jd = g2j(n.year, n.month, n.day)
    return {"time": n.strftime("%H:%M"), "date": f"{jd} {_JM[jm - 1]} {jy}",
            "weekday": _WD[n.weekday()], "gdate": n.strftime("%Y-%m-%d")}


# ----------------------------------------------------------------- ساخت پایگاه دانش
_KB = {}        # trigger(norm) -> category
_REPLIES = {}   # category -> [replies]
_TOPICS = {}    # topic(norm) -> answer


def _combo(prefixes, forms, suffixes=("",)):
    return [f"{p}{f}{s}" for p in prefixes for f in forms for s in suffixes]


def _add(cat, triggers, replies):
    _REPLIES.setdefault(cat, [])
    for r in replies:
        if r not in _REPLIES[cat]:
            _REPLIES[cat].append(r)
    for t in triggers:
        k = norm(t)
        if k and k not in _KB:
            _KB[k] = cat


P0 = ("", "سلام ", "ببخشید ", "راستی ", "میگم ")
P1 = ("", "لطفا ", "میشه ", "ببین ", "خب ")

# ---------- سلام و احوال‌پرسی
_add("greet",
     _combo([""], ["سلام", "درود", "hi", "hello", "hey", "های", "هلو", "سلام علیکم", "صبح بخیر", "ظهر بخیر",
                   "عصر بخیر", "وقت بخیر", "سلامتی", "سلاام", "سلامم", "درود بر شما", "هاي", "یو", "سلام خوبی"],
            ["", " ربات", " ققنوس", " بات", " سلف", " دوست من", " داداش", " رفیق"]),
     ["سلام! 👋 من ققنوسم؛ چه کاری از دستم برمیاد؟", "درود بر تو 🌟 بفرما، در خدمتم!",
      "سلام رفیق! 😊 امروز چه خبر؟", "هی! 🦅 خوشحالم که اومدی. بپرس هر چی خواستی.",
      "سلام سلام! ☀️ آماده‌ام، بگو چی کار داری."])

_add("how_are_you",
     _combo(["", "سلام ", "هی ", "خب ", "راستی "],
            ["حالت چطوره", "خوبی", "چطوری", "احوالت", "حال و احوالت چطوره", "اوضاع چطوره", "حالت خوبه",
             "خوش میگذره", "سرحالی", "سلامتی", "روزت چطوره", "چه طوری"],
            ["", " رفیق", " ربات"]),
     ["من خوبم، مرسی که پرسیدی 🙏 تو چطوری؟", "عالیم! همیشه آماده‌ام 🦅 تو حالت چطوره؟",
      "خوبِ خوبم 😄 تو چی؟ امیدوارم روزت خوب باشه.", "من که ربات‌ام و غم ندارم 😎 ولی ممنون! تو خوبی؟"])

_add("whats_up",
     _combo(["", "سلام ", "هی ", "خب "],
            ["چه خبر", "چخبر", "چیکار میکنی", "چی کار میکنی", "مشغولی", "کجایی", "بیداری", "چی میکنی",
             "چه کار داری میکنی", "سرگرمی", "داری چیکار میکنی", "الان چیکار میکنی"],
            ["", " رفیق", " ربات"]),
     ["منتظر دستور تو بودم 😄 بگو چی کار کنم؟", "همین‌جام! کنار تو 🦅", "دارم پیام‌ها رو مرتب می‌کنم و منتظرم تو چیزی بپرسی.",
      "بیدارم و آماده؛ خبر خاصی نیست، تو بگو!"])

_add("name", _combo(P0, ["اسمت چیه", "اسم تو چیه", "چی صدات کنم", "نامت چیست", "اسمت چی هست", "تو چه اسمی داری"], ["", " رفیق"]),
     ["اسم من «ققنوس» 🦅 هست؛ دستیار سلف و ربات تلگرامی شما.", "من ققنوسم! پرنده‌ای که همیشه از خاکستر برمی‌گرده 🔥"])
_add("who", _combo(P0, ["تو کی هستی", "تو کی هستی؟", "خودتو معرفی کن", "تو چی هستی", "کی هستی تو", "معرفی کن خودتو", "تو کیستی"], ["", " دقیقا"]),
     ["من ققنوس‌ام؛ ربات مدیریت سلف تلگرام 🦅 می‌تونم پاسخ خودکار بدم، ساعت زنده بذارم، بازی کنم و کلی کار دیگه.",
      "یه دستیار هوشمند فارسی‌زبان که توی تلگرام زندگی می‌کنه 😎"])
_add("creator", _combo(P0, ["کی ساختت", "کی تو رو ساخته", "سازنده ات کیه", "سازندت کیه", "کی برنامه نویسیت کرده",
                            "خالقت کیه", "کی طراحیت کرده", "مالکت کیه"], ["", " رفیق"]),
     ["منو یه برنامه‌نویس باحال ساخته و ادمین ربات مدیریتم می‌کنه 🛠", "سازنده‌م صاحب این ربات‌ـه؛ با پایتون نوشته شدم 🐍"])
_add("human_or_bot", _combo(P0, ["تو ربات هستی", "تو آدمی", "تو انسانی", "تو هوش مصنوعی هستی", "آدمی یا ربات",
                                  "ربات هستی یا آدم", "واقعی هستی", "تو زنده ای"], ["", " واقعا"]),
     ["من ربات‌ام، ولی با دل و جون جواب می‌دم 🤖❤️", "هوش مصنوعی‌ام، نه آدم؛ ولی باهات صمیمی‌ام 😄"])
_add("age", _combo(P0, ["چند سالته", "سنت چنده", "تولدت کیه", "کی به دنیا اومدی", "چند ساله ای"], ["", " رفیق"]),
     ["سن من به خط کد حساب می‌شه، یعنی هر روز جوون‌ترم 😄", "تازه به دنیا اومدم؛ هر آپدیت یه تولد جدیده 🎂"])
_add("location", _combo(P0, ["اهل کجایی", "کجا زندگی میکنی", "خونه ات کجاست", "کجایی هستی", "آدرست کجاست"], ["", " رفیق"]),
     ["خونه‌م توی سرور ابریه ☁️ ولی دلم توی تلگرامه.", "ساکن یه سرور هستم؛ ولی جای مجازی‌م همیشه کنار توئه."])
_add("gender", _combo(P0, ["دختری یا پسر", "جنسیتت چیه", "پسری", "دختری", "تو دختر هستی یا پسر"], ["", " رفیق"]),
     ["من ربات‌ام و جنسیت ندارم؛ فقط خوش‌اخلاقم 😅", "هیچ‌کدوم! من یه ققنوسم 🦅"])
_add("purpose", _combo(P0, ["اینجا چیکار میکنی", "هدفت چیه", "برای چی ساخته شدی", "به چه دردی میخوری", "وظیفه ات چیه",
                             "کارت چیه", "چه استفاده ای داری"], ["", " دقیقا"]),
     ["هدفم اینه که کارهای تکراری تلگرامت رو خودکار کنم: پاسخ‌خودکار، ساعت، سکوت، بازی و ... 🚀",
      "من اینجام که زندگیت رو توی تلگرام راحت‌تر کنم 😊"])

# ---------- ادب و احساسات
_add("thanks",
     _combo([""], ["ممنون", "مرسی", "تشکر", "سپاس", "دمت گرم", "ممنونم", "مرسی از کمکت", "خیلی ممنون", "مچکرم",
                   "دستت درد نکنه", "thanks", "thank you", "thx", "مخلصیم", "لطف کردی", "قربونت", "فدات", "عالی بود",
                   "ایول", "آفرین", "خیلی کمک کردی", "سپاسگزارم"],
            ["", " ربات", " رفیق", " عزیز", " ققنوس"]),
     ["خواهش می‌کنم 🌷", "قابلی نداشت! 😊", "وظیفه‌م بود، خوشحالم که کمک کردم 🦅", "نوش جان! هر وقت خواستی بگو."])
_add("bye",
     _combo([""], ["خداحافظ", "بای", "بدرود", "فعلا", "به امید دیدار", "میرم", "من رفتم", "تا بعد", "خدانگهدار",
                   "برم دیگه", "بعدا میبینمت", "bye", "see you", "شب بخیر", "good night", "شبت بخیر"],
            ["", " رفیق", " ربات", " دوست من", " ققنوس"]),
     ["خداحافظ! 👋 هر وقت خواستی برگرد.", "به امید دیدار 🌙", "برو به سلامت؛ منتظرتم 🦅", "شب خوش و رویاهای قشنگ 🌟"])
_add("praise",
     _combo(["", "واقعا ", "راستش ", "خدایی ", "صادقانه "],
            ["تو خیلی باحالی", "عالی هستی", "دوستت دارم", "تو بهترینی", "خیلی باهوشی", "چقدر خوبی", "عاشقتم",
             "خیلی مهربونی", "قشنگ جواب میدی", "بهترین رباتی", "نابغه ای", "فوق العاده ای", "حرف نداری"],
            ["", " ربات"]),
     ["وای مرسی! 🥰 لطف داری.", "تو هم عالی‌ای! 😍", "دلم قرص شد 🦅 ممنون از محبتت.", "با این حرفا خجالت می‌کشم 🙈"])
_add("insult",
     _combo(["", "تو ", "اه ", "ای بابا "],
            ["احمقی", "بی شعوری", "خنگی", "دیوانه ای", "گمشو", "خفه شو", "به درک", "بی ارزشی", "به درد نمیخوری",
             "مزخرفی", "چرت میگی", "بدرد نخوری", "ضایع ای", "بی مصرفی", "خنگ", "لوس"],
            ["", " ربات"]),
     ["اگه ناراحتت کردم ببخشید 🙏 بگو چی درست نبود تا بهتر بشم.", "من دلخور نمی‌شم 😌 ولی بیا با احترام حرف بزنیم.",
      "عصبانی‌ای؟ یه نفس عمیق بکش 🌬 بعد بگو مشکل چیه، کمکت می‌کنم."])
_add("sad", _combo(["", "من ", "امروز ", "خیلی ", "واقعا ", "الان ", "راستش ", "آخه "],
                   ["غمگینم", "ناراحتم", "دلم گرفته", "افسرده ام", "حالم بده", "دلم میخواد گریه کنم"]),
     ["متاسفم که اینجوری حس می‌کنی 💛 اگه دوست داری بگو چی شده، گوش می‌دم.",
      "غم هم مثل ابره، میاد و می‌ره ☁️ من کنارتم. یه نفس عمیق بکش.",
      "با یکی از عزیزانت حرف بزن، تنها نیستی ❤️"])
_add("lonely", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["تنهام", "حس تنهایی میکنم", "کسی رو ندارم", "دلم تنگ شده"]),
     ["تنها نیستی؛ من اینجام 🤗 بیا حرف بزنیم.", "تنهایی سخته، ولی حرف زدن کمک می‌کنه. بگو چی توی دلته 💬"])
_add("bored", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["حوصله ندارم", "کسل شدم", "حوصله م سر رفته", "بی حوصله ام", "بیکارم", "خسته شدم از بیکاری"]),
     ["بیا بازی کنیم! از منوی «🎮 بازی‌ها» یه گزینه انتخاب کن 🎲", "یه جوک بشنوی حالت بهتر می‌شه؟ بگو «جوک بگو» 😄",
      "یه کار کوچیک: پاشو، یه لیوان آب بخور و ۵ دقیقه قدم بزن 🚶"])
_add("tired", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["خسته ام", "خوابم میاد", "بی انرژی ام", "کلافه ام", "کوفته ام"]),
     ["استراحت یادت نره 😴 بدن هم باتری داره!", "یه چرت کوتاه یا یه لیوان آب خنک می‌تونه معجزه کنه 💧"])
_add("happy", _combo(["", "من ", "امروز ", "خیلی ", "واقعا ", "الان ", "آخه "], ["خوشحالم", "حالم عالیه", "سرحالم", "خیلی خوشبختم", "ذوق دارم"]),
     ["وای چه عالی! 🎉 بگو ببینم چی شده؟", "خوشحالیت به منم سرایت کرد 😍", "همیشه همین‌جور شاد باشی ✨"])
_add("angry", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["عصبانی ام", "دلخورم", "حرصم گرفته", "از دست همه کلافه ام", "اعصابم خرده"]),
     ["بذار ده تا نفس عمیق بکشیم 🌬 یک... دو... سه...", "عصبانیت طبیعیه؛ ولی تصمیم مهم رو توی عصبانیت نگیر 🙏"])
_add("stress", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["استرس دارم", "نگرانم", "دلشوره دارم", "مضطربم", "امتحان دارم و میترسم"]),
     ["استرس رو با تنفس ۴-۴-۴ آروم کن: ۴ ثانیه دم، ۴ ثانیه نگه‌دار، ۴ ثانیه بازدم 🌿", "کارها رو تکه‌تکه کن؛ هر تکه کوچیک قابل انجامه 💪"])
_add("hungry", _combo(["", "من ", "خیلی ", "واقعا ", "الان ", "آخه "], ["گرسنمه", "گشنمه", "تشنمه", "هوس غذا کردم", "شکمم میخواد"]),
     ["پیشنهادم یه املت داغ یا یه ساندویچ مرغ 🍳🥪 و یادت نره آب بخوری 💧", "یه میان‌وعده سالم مثل میوه و آجیل بخور 🍎"])
_add("love", _combo(["", "من ", "خیلی ", "واقعا ", "آخه "], ["عاشقم", "دلم برات تنگ شده", "دلبستم", "عاشق شدم", "دوستش دارم"]),
     ["عشق قشنگه 💞 بهش بگو چه حسی داری؛ صادقانه و محترمانه.", "آخی! 🥰 امیدوارم همه چیز خوب پیش بره."])

# ---------- درخواست‌های سرگرمی
JOKES = [
    "برنامه‌نویس رفت نونوایی؛ گفت ۱۰ تا نون بده، اگه تخم‌مرغ داشتن ۱۲ تا! برگشت با ۱۲ تا نون 😂",
    "چرا برنامه‌نویس‌ها تاریکی دوست دارن؟ چون نور باگ‌ها رو جذب می‌کنه 🐛",
    "به دوستم گفتم ۱۰۰ تا جوک بلدم؛ گفت بگو. گفتم: «اولین جوک ...» دیدم خودم یادم رفته 😅",
    "معلم: بچه‌ها حیوون‌ها رو نام ببرید. دانش‌آموز: شیر. معلم: آفرین. دانش‌آموز: شیرِ آب! 🚰",
    "کامپیوتر به آدمیزاد گفت: من حافظه‌م زیاده! آدمیزاد گفت: ولی من فراموش می‌کنم فراموش کنم 🤯",
    "به پنگوئن گفتن چرا کت و شلوار می‌پوشی؟ گفت: همیشه توی مراسمم 🐧",
    "سوال: بهترین دوست کامپیوتر چیه؟ جواب: موس؛ چون همیشه دستشو می‌گیره 🖱",
    "ماهی به ماهی گفت: آب خوبه! ماهی دوم گفت: آب دیگه چیه؟ 🐟",
    "می‌دونی چرا مداد نمی‌تونه کار کنه؟ چون همیشه تیزه و تحت فشاره ✏️",
    "یه روز دو تا کره‌ی زمین به هم رسیدن؛ یکی گفت حالت چطوره؟ گفت: گرم! 🌍",
    "مرغ چرا از خیابون رد شد؟ چون اون طرف زنگ‌زده بود: «مرغ به‌روز»! 🐔",
    "من رژیم گرفتم؛ از فردا شروع می‌کنم، فردا هم از فردا 🥲",
    "ساعت به آدم گفت: وقت طلاست! آدم گفت: پس برو خرج کن 🕒",
    "باتری موبایلم هم مثل خودم؛ تا یکی بهش می‌رسه خالی می‌شه 🔋",
    "گوشی‌ام گفت: ۲۰٪ شارژ. گفتم: منم همین‌قدر انرژی دارم 😴",
]
PROVERBS = [
    "«کار نیکو کردن از پر کردن است» — یعنی هر کاری رو با دقت انجام بده، نه با عجله.",
    "«سنگ بزرگ علامت نزدن است» — یعنی گاهی حرف نزدن از قولِ بزرگ بهتره.",
    "«هر که بامش بیش، برفش بیشتر» — یعنی هرچه دارایی بیشتر، دغدغه هم بیشتر.",
    "«آبی که از سر گذشت چه یک وجب چه صد وجب» — وقتی کار از کار گذشت، دیگه فرقی نداره.",
    "«دست بالای دست بسیار است» — همیشه کسی هست که از تو تواناتره، فروتن باش.",
    "«کار امروز را به فردا میفکن» — کارها رو عقب نینداز.",
    "«با یک گل بهار نمی‌شود» — یه موفقیت کوچیک نشونه‌ی همه‌چیز نیست.",
    "«صبر تلخ است ولی برش شیرین است» — صبر آخرش شیرینه.",
    "«قطره قطره جمع گردد، وانگهی دریا شود» — پس‌انداز و تلاش کوچیک، بزرگ می‌شه.",
    "«دوست آن باشد که گیرد دست دوست، در پریشان‌حالی و درماندگی» — دوست واقعی توی سختی پیداست.",
    "«هر کسی را بهر کاری ساخته‌اند» — همه استعداد خاص خودشون رو دارن.",
    "«عجله کار شیطان است» — تند رفتن اغلب به خطا می‌رسه.",
    "«پایان شب سیه سپید است» — بعد از هر سختی، روشنی هست.",
    "«کوه به کوه نمی‌رسد، آدم به آدم می‌رسد» — دنیا کوچیکه؛ با همه خوب باش.",
    "«جوینده یابنده است» — هر که بجوید، می‌یابد.",
]
MOTIVATION = [
    "امروز یه قدم کوچیک بردار؛ همین قدم‌های کوچیک آدم رو به قله می‌رسونه 🏔",
    "شکست یعنی یه راه رو امتحان کردی که جواب نداد؛ راه بعدی منتظره 💪",
    "هیچ‌کس از اول حرفه‌ای نبود؛ همه یه روزی تازه‌کار بودن 🌱",
    "اگه نمی‌تونی پرواز کنی بدو، اگه نمی‌تونی بدو راه برو، ولی متوقف نشو 🚶",
    "انضباط یعنی انجام کار حتی وقتی حسش نیست 🔥",
    "فردا نتیجه‌ی کاری‌ه که امروز می‌کنی ⏳",
    "به خودت ایمان داشته باش؛ تو از چیزی که فکر می‌کنی قوی‌تری ✨",
    "هدفت رو بنویس و تکه‌تکه‌ش کن؛ ذهن آدم با لیست آروم می‌شه 📝",
    "با آدم‌های مثبت بگرد؛ انرژی مسریه 🌟",
    "اشتباه کردن بخشی از یاد گرفتنه؛ بترس از نکردن نه از اشتباه 🧠",
    "امروز بهترین زمان برای شروعه، نه فردا نه هفته‌ی دیگه 🚀",
    "کوچیک‌ترین پیشرفت هم از هیچ‌چیز بهتره 📈",
]
TIPS = [
    "هر ۴۵ دقیقه کار، ۵ دقیقه استراحت کن؛ تمرکزت بهتر می‌شه 🧘",
    "اکانت‌هات رو با ورود دو مرحله‌ای (2FA) ایمن کن 🔐",
    "رمز عبور طولانی با ترکیب حروف و عدد انتخاب کن و تکراری استفاده نکن 🗝",
    "روزی حداقل ۲ لیتر آب بنوش 💧",
    "قبل از خواب یک ساعت از موبایل فاصله بگیر؛ خوابت عمیق‌تر می‌شه 😴",
    "کد ورود تلگرام رو هرگز به کسی نده؛ حتی به اسم پشتیبانی 🚫",
    "از فایل‌های مهمت بکاپ بگیر؛ دیر یا زود لازم می‌شه 💾",
    "لینک‌های ناشناس رو باز نکن؛ فیشینگ همه‌جا هست 🎣",
    "هر روز ۱۰ دقیقه مطالعه کنی، سالی ۱۸ کتاب می‌خونی 📚",
    "قبل از ارسال پیام مهم، یک بار دیگه بخونش ✍️",
    "برای تمرکز، نوتیفیکیشن‌های غیرضروری رو خاموش کن 🔕",
    "نرم‌افزارهات رو آپدیت نگه‌دار؛ بیشتر حفره‌های امنیتی اینطوری بسته می‌شن 🛡",
]
RIDDLES = [
    "هرچی بیشتر ازش برداری، بزرگ‌تر می‌شه. چیه؟ \n🔎 جواب: چاله!",
    "همیشه جلوته ولی هیچ‌وقت نمی‌تونی ببینیش. چیه؟ \n🔎 جواب: آینده!",
    "دست داره ولی نمی‌تونه دست بده، دندون داره ولی نمی‌خوره. چیه؟ \n🔎 جواب: شانه!",
    "هرچی بیشتر خشک می‌کنه، خودش خیس‌تر می‌شه. چیه؟ \n🔎 جواب: حوله!",
    "چی هست که شکسته می‌شه ولی هیچ‌وقت نمی‌افته؟ \n🔎 جواب: سحر (طلوع)... یا قول!",
    "یه خونه با ۴ دیوار که همه‌ش به سمت جنوبه. توش دبه‌ی خرسی دیدی. رنگ خرس چیه؟ \n🔎 جواب: سفید (قطب جنوب/شمال)!",
]
FACTS = [
    "عسل تنها غذایی است که هیچ‌وقت خراب نمی‌شه؛ عسل ۳۰۰۰ ساله هم توی مصر پیدا شده 🍯",
    "قلب میگو توی سرشه 🦐",
    "اختاپوس سه تا قلب و خون آبی داره 🐙",
    "نور خورشید حدود ۸ دقیقه و ۲۰ ثانیه طول می‌کشه تا به زمین برسه ☀️",
    "موز از نظر گیاه‌شناسی یه توت‌ـه، ولی توت‌فرنگی نه 🍌🍓",
    "ایران قدیمی‌ترین قنات‌های دنیا رو داره؛ بعضی‌هاشون بیش از ۲۵۰۰ سال قدمت دارن 💧",
    "مغز انسان حدود ۲٪ وزن بدنه ولی ۲۰٪ انرژی رو مصرف می‌کنه 🧠",
    "یک روز روی ونوس بلندتر از یک سال ونوسیه 🪐",
    "اولین ایمیل در سال ۱۹۷۱ فرستاده شد 📧",
    "لاک‌پشت‌ها می‌تونن از راه پوست‌شون هم نفس بکشن 🐢",
    "شطرنج بیش از ۱۴۰۰ سال قدمت داره و ریشه‌اش به هند و ایران برمی‌گرده ♟",
    "گربه‌ها حدود ۷۰٪ عمرشون رو می‌خوابن 🐈",
]
POEMS = [
    "ققنوسم و از خاکسترم برمی‌خیزم،\nهر روز با شوقی تازه می‌آمیزم 🔥",
    "شب رفت و صبح آمد، روشن شد آسمون،\nقدمی بردار امروز، دنیا بشه نشون 🌅",
    "هر که تلاش کرد، رسید به آرزو،\nدست به کار شو، نشین منتظر جادو ✨",
]
STORIES = [
    "📖 «ققنوس و جوجه»: ققنوس جوانی از سوختن می‌ترسید. پیرِ دانا گفت: «هر آتشی که تو رو بسوزونه، یه تولد تازه هم بهت می‌ده». جوجه جرأت کرد، سوخت و با بال‌هایی قوی‌تر برخاست. پایان 🦅",
    "📖 «دو قورباغه»: دو قورباغه توی کاسه‌ی شیر افتادن. یکی تسلیم شد و غرق شد؛ اون یکی تا صبح دست و پا زد و شیر کره شد و از کاسه بیرون پرید. تلاش، آخرش جواب می‌ده 🐸",
    "📖 «سنگ‌تراش»: سنگ‌تراشی صدها ضربه به سنگ زد و ترک برنداشت؛ با ضربه‌ی صد و یکم دو نیم شد. اون ضربه‌ی آخر نبود، مجموع ضربه‌ها بود 🔨",
]
_add("joke", _combo(P1, ["جوک بگو", "یه جوک بگو", "جوک تعریف کن", "یه چیز بامزه بگو", "منو بخندون", "یه خنده بده", "جوک جدید بگو", "joke"], ["", " رفیق"]), JOKES)
_add("proverb", _combo(P1, ["ضرب المثل بگو", "یه ضرب المثل بگو", "یه مثل فارسی بگو", "ضرب المثل جدید بگو", "یه اصطلاح بگو"], ["", " رفیق"]), PROVERBS)
_add("motivation", _combo(P1, ["انگیزشی بگو", "یه حرف انگیزشی بزن", "منو انگیزه بده", "یه جمله انگیزشی", "روحیه بده بهم", "یه جمله قشنگ بگو"], ["", " رفیق"]), MOTIVATION)
_add("tip", _combo(P1, ["یه نکته بگو", "نکته مفید بگو", "یه توصیه بکن", "یه ترفند بگو", "راهنمایی کن زندگیمو", "tip بده"], ["", " رفیق"]), TIPS)
_add("riddle", _combo(P1, ["یه معما بگو", "معما بپرس", "یه چیستان بگو", "بزن به معما", "یه معما بده"], ["", " رفیق"]), RIDDLES)
_add("fact", _combo(P1, ["یه چیز جالب بگو", "یه اطلاعات جالب بده", "یه حقیقت جالب بگو", "چیز جالب میدونی", "یه نکته علمی بگو", "فکت بگو"], ["", " رفیق"]), FACTS)
_add("poem", _combo(P1, ["یه شعر بگو", "شعر بخون", "یه شعر بساز", "برام شعر بگو"], ["", " رفیق"]), POEMS)
_add("story", _combo(P1, ["یه داستان بگو", "قصه بگو", "یه داستان کوتاه بگو", "برام قصه تعریف کن"], ["", " رفیق"]), STORIES)
_add("coin", _combo(P1, ["شیر یا خط", "سکه بنداز", "یه سکه بنداز", "تاس بنداز", "یه شانسی انتخاب کن"], [""]),
     ["🪙 شیر!", "🪙 خط!", "🎲 عدد ۳ اومد!", "🎲 عدد ۶! شانست بلنده ✨", "🎲 عدد ۱... دفعه بعد بهتر می‌شه 😅"])

# ---------- زمان و تاریخ (پویا)
_add("time", _combo(P1, ["ساعت چنده", "الان ساعت چنده", "ساعت چنده الان", "الان چه ساعتیه", "ساعت رو بگو", "زمان الان", "time"], ["", " رفیق"]),
     ["🕒 الان ساعت {time} به وقت تهرانه."])
_add("date", _combo(P1, ["امروز چندمه", "تاریخ امروز", "امروز چه روزیه", "امروز چه تاریخیه", "تاریخ رو بگو", "date", "امروز چه روزی هست"], ["", " رفیق"]),
     ["📅 امروز {weekday} {date} است."])

# ---------- راهنمای ربات و سلف (پویا با قیمت‌ها)
_add("help", _combo(["", "سلام ", "ببخشید ", "لطفا "],
                    ["چیکار میتونی بکنی", "قابلیت هات چیه", "راهنما", "کمک", "help", "چطور کار میکنی", "دستورات", "منو",
                     "چه کارایی بلدی", "امکاناتت چیه", "کمکم کن"], ["", " رفیق"]),
     ["🦅 من ققنوسم! بعضی کارهام: پاسخ خودکار به دشمن/دوست/رفیق، ساعت زنده در نام و بیو، ضد فحش، قفل پی‌وی، بازی و شرطبندی، ابزارها و ... برای شروع /menu رو بزن."])
_add("faq_self", _combo(P0, ["سلف چیه", "سلف چی هست", "سلف یعنی چی", "قابلیت سلف چیه", "سلف چه کاری میکنه"], ["", " ربات"]),
     ["👻 «سلف» یعنی ربات به اکانت تلگرام خودت وصل می‌شه و کارهای خودکار انجام می‌ده: ساعت زنده، پاسخ خودکار، سکوت، ضد فحش و ...؛ همه با دستورهای نقطه‌دار مثل «.پنل»."])
_add("faq_activate", _combo(P0, ["چطور سلف فعال کنم", "چجوری سلف بگیرم", "سلف رو چطوری فعال کنم", "فعال سازی سلف", "چطور سلف بخرم",
                                   "سلف چطوری میشه", "برای فعال کردن سلف چیکار کنم"], ["", " لطفا"]),
     ["🔓 از /menu وارد «👻 سلف من» شو و «فعال‌سازی سلف» رو بزن؛ شماره‌ات رو بفرست و کد رو با کیبورد شیشه‌ای وارد کن. هزینه‌ی فعال‌سازی {price_activate} سکه و هر روز {price_day} سکه است."])
_add("faq_price", _combo(P0, ["قیمت سلف چنده", "هزینه سلف چقدره", "سلف چند میشه", "تعرفه چیه", "قیمت ها چنده", "هزینه ها چقدره", "سلف گرونه"], ["", " ربات"]),
     ["💵 فعال‌سازی: {price_activate} سکه | هر روز: {price_day} سکه. سکه رو از هدیه‌ی روزانه، رفرال و تست رایگان می‌تونی جمع کنی."])
_add("faq_coin", _combo(P0, ["چطور سکه بگیرم", "سکه از کجا بیارم", "سکه رایگان میخوام", "چجوری سکه جمع کنم", "سکه ندارم", "سکه کم دارم", "راه های کسب سکه"], ["", " ربات"]),
     ["💰 سه راه رایگان: ۱) /daily هدیه‌ی روزانه ({daily} سکه) ۲) دعوت دوستان با لینک رفرال ({ref} سکه برای هر نفر) ۳) تست رایگان ({trial} سکه). برای بازی هم می‌تونی شانست رو امتحان کنی 🎰"])
_add("faq_ref", _combo(P0, ["رفرال چیه", "لینک دعوت چیه", "چطور دوستامو دعوت کنم", "رفرال چطوریه", "امتیاز دعوت چقدره"], ["", " ربات"]),
     ["🎁 از /menu → «🎁 رفرال» لینک اختصاصی‌ت رو بگیر؛ هر دوستی که با لینکت وارد بشه {ref} سکه برات می‌آره."])
_add("faq_trial", _combo(P0, ["تست رایگان چیه", "تست رایگان دارین", "نسخه آزمایشی دارین", "میشه رایگان تست کنم", "تست مجانی"], ["", " ربات"]),
     ["🧪 با دکمه‌ی «تست رایگان» توی /start یک‌بار {trial} سکه هدیه می‌گیری و می‌تونی بخش‌ها رو امتحان کنی."])
_add("faq_support", _combo(P0, ["پشتیبانی کجاست", "با ادمین حرف بزنم", "چطور با پشتیبانی تماس بگیرم", "ادمین کیه", "شکایت دارم", "مشکل دارم"], ["", " ربات"]),
     ["📩 از /start روی «پشتیبانی» بزن و مشکلت رو بنویس؛ تیکتت برای ادمین می‌ره و جواب رو همین‌جا می‌گیری."])
_add("faq_code", _combo(P0, ["کد ورود نمیاد", "کد تایید نیومد", "کد منقضی شد", "کد ورود کار نمیکنه", "چرا کد رد میشه", "کد تلگرام اشتباهه", "کد ورود چی شد"], ["", " ربات"]),
     ["🔢 تلگرام کدی رو که داخل خود چت بفرستی منقضی می‌کنه؛ برای همین کد رو فقط با «کیبورد شیشه‌ای» همون‌جا وارد کن. اگه نیومد «ارسال مجدد» رو بزن."])
_add("faq_safe", _combo(P0, ["سلف امنه", "اکانتم بن میشه", "خطر داره سلف", "ریسک داره", "امنیت سلف چطوره", "اطلاعاتم لو میره"], ["", " ربات"]),
     ["🔐 نشست اکانتت فقط روی همین سرور ذخیره می‌شه و می‌تونی هر زمان با «🚪 خروج» پاکش کنی. با این حال استفاده‌ی افراطی (اسپم و ...) می‌تونه ریسک محدودیت تلگرام داشته باشه؛ با احتیاط استفاده کن."])
_add("faq_bet", _combo(P0, ["شرطبندی چیه", "شرط بندی چطوریه", "قوانین شرط بندی", "شانس بردم چقدره", "شرطبندی چطور کار میکنه"], ["", " ربات"]),
     ["🎰 با «شرطبندی <مبلغ>» ۱۰ توپ رنگی پخش می‌شه؛ اگه سبز بیشتر باشه برنده‌ای و نصف مبلغ شرط رو سود می‌گیری، اگه قرمز بیشتر باشه کل مبلغ کم می‌شه و اگه مساوی بشه هیچی نمی‌شه. شانس‌ها: برد {win_pct}٪، باخت {lose_pct}٪، مساوی {tie_pct}٪."])
_add("faq_panel", _combo(P0, ["پنل چطور باز میشه", "پنل سلف کجاست", "چطور پنل رو باز کنم", ".پنل", "پنل رو چطوری بیارم"], ["", " ربات"]),
     ["🦅 توی هر چتی که خواستی «.پنل» رو بنویس؛ پنل شیشه‌ای همون‌جا باز می‌شه. (سلفت باید فعال باشه)"])

# ---------- تعریف موضوعات (هر موضوع با ۷ الگو)
TOPIC_ANSWERS = {
    "پایتون": "🐍 پایتون یه زبان برنامه‌نویسی ساده و قدرتمنده که برای وب، هوش مصنوعی، ربات‌ها و اتوماسیون استفاده می‌شه.",
    "جاوااسکریپت": "🟨 جاوااسکریپت زبان اصلی وب‌سایت‌های تعاملیه و روی مرورگر و سرور (Node.js) اجرا می‌شه.",
    "هوش مصنوعی": "🤖 هوش مصنوعی یعنی ماشین‌هایی که کارهایی مثل یادگیری، تشخیص تصویر و درک زبان رو شبیه انسان انجام می‌دن.",
    "یادگیری ماشین": "📊 یادگیری ماشین شاخه‌ای از هوش مصنوعیه که مدل‌ها از داده یاد می‌گیرن، بدون اینکه قانون‌ها دستی نوشته بشن.",
    "اینترنت": "🌐 اینترنت شبکه‌ی جهانی از کامپیوترهاست که با پروتکل‌های مشترک با هم حرف می‌زنن.",
    "وای فای": "📶 وای‌فای فناوری ارتباط بی‌سیم شبکه با امواج رادیوییه که دستگاه‌ها رو بدون کابل به اینترنت وصل می‌کنه.",
    "ربات تلگرام": "🤖 ربات تلگرام حسابیه که با برنامه کنترل می‌شه و از طریق Bot API پیام می‌گیره و جواب می‌ده.",
    "تلگرام": "✈️ تلگرام یه پیام‌رسان ابری و سریعه که گروه، کانال، ربات و ابزارهای زیادی داره.",
    "بیت کوین": "₿ بیت‌کوین اولین ارز دیجیتال غیرمتمرکزه که روی بلاکچین کار می‌کنه و سقف تولیدش ۲۱ میلیون واحده.",
    "بلاکچین": "⛓ بلاکچین یه دفتر کل توزیع‌شده است که تراکنش‌ها توش در بلوک‌های زنجیروار و غیرقابل‌تغییر ذخیره می‌شن.",
    "اتریوم": "💎 اتریوم یه پلتفرم بلاکچینیه که قرارداد هوشمند اجرا می‌کنه و ارز بومیش «اتر» است.",
    "تتر": "💵 تتر (USDT) یه استیبل‌کوینه که قراره ارزشش با دلار آمریکا برابر بمونه.",
    "وی پی ان": "🛡 VPN اتصال شما رو رمزنگاری و از طریق یه سرور واسط عبور می‌ده تا آی‌پی و ترافیک‌تون محافظت بشه.",
    "فایروال": "🧱 فایروال ترافیک شبکه رو بر اساس قوانین فیلتر می‌کنه تا از ورودی‌ها و خروجی‌های ناخواسته جلوگیری بشه.",
    "فیشینگ": "🎣 فیشینگ یعنی کلاهبرداری با سایت یا پیام جعلی برای دزدیدن رمز و اطلاعات؛ همیشه آدرس سایت رو چک کن.",
    "بدافزار": "🦠 بدافزار هر نرم‌افزاریه که برای آسیب زدن، جاسوسی یا سوءاستفاده ساخته شده مثل ویروس و باج‌افزار.",
    "رمز عبور قوی": "🔑 رمز قوی حداقل ۱۲ کاراکتر داره و ترکیبی از حروف بزرگ و کوچک، عدد و نماده؛ و برای هر سایت یکتاست.",
    "احراز هویت دو مرحله ای": "🔐 ورود دو مرحله‌ای یعنی علاوه بر رمز، یه کد یا تأیید دوم هم لازمه؛ امنیت حساب رو چند برابر می‌کنه.",
    "ایمیل": "📧 ایمیل پست الکترونیکیه که پیام و فایل رو بین آدرس‌ها می‌فرسته؛ مثل name@example.com.",
    "سرور": "🖥 سرور کامپیوتریه که منابع و خدمات (وب‌سایت، ربات، فایل) رو برای بقیه فراهم می‌کنه و معمولاً ۲۴ ساعته روشنه.",
    "پایگاه داده": "🗄 پایگاه داده جاییه که اطلاعات سازمان‌یافته ذخیره و جستجو می‌شه؛ مثل SQLite، MySQL و PostgreSQL.",
    "اس کیو ال": "📑 SQL زبان استاندارد پرس‌وجو و مدیریت پایگاه‌داده‌های رابطه‌ایه.",
    "ای پی آی": "🔌 API رابطیه که به برنامه‌ها اجازه می‌ده با هم حرف بزنن و داده یا سرویس رد و بدل کنن.",
    "لینوکس": "🐧 لینوکس یه سیستم‌عامل متن‌بازه که پایه‌ی بیشتر سرورها و اندروید است.",
    "ویندوز": "🪟 ویندوز سیستم‌عامل محبوب مایکروسافته که روی بیشتر رایانه‌های خانگی نصب می‌شه.",
    "اندروید": "🤖 اندروید سیستم‌عامل موبایل گوگله که بر پایه‌ی لینوکس ساخته شده.",
    "گیت": "🌿 گیت سیستم کنترل نسخه است که تاریخچه‌ی تغییرات کد رو نگه می‌داره و کار تیمی رو ممکن می‌کنه.",
    "گیت هاب": "🐙 گیت‌هاب سرویسی برای میزبانی مخزن‌های گیت و همکاری روی پروژه‌های نرم‌افزاریه.",
    "اچ تی ام ال": "🧱 HTML زبان نشانه‌گذاری ساختار صفحه‌های وبه.",
    "سی اس اس": "🎨 CSS زبان استایل‌دهی صفحه‌های وب است: رنگ، فونت، چیدمان و انیمیشن.",
    "کلود": "☁️ کلود (ابر) یعنی استفاده از منابع پردازشی و ذخیره‌سازی روی اینترنت به‌جای سخت‌افزار شخصی.",
    "پردازنده": "⚙️ پردازنده (CPU) مغز کامپیوتره و دستورهای برنامه‌ها رو اجرا می‌کنه.",
    "رم": "🧠 RAM حافظه‌ی موقت و سریع کامپیوتره که برنامه‌های در حال اجرا ازش استفاده می‌کنن.",
    "کارت گرافیک": "🎮 کارت گرافیک (GPU) پردازش تصویر و محاسبات موازی رو انجام می‌ده و برای بازی و هوش مصنوعی مهمه.",
    "اس اس دی": "💾 SSD حافظه‌ی ذخیره‌سازی بدون قطعه‌ی متحرکه و بسیار سریع‌تر از هارد معمولیه.",
    "الگوریتم": "🧩 الگوریتم دنباله‌ی مرتبی از گام‌هاست که برای حل یه مسئله انجام می‌شه.",
    "کیو آر کد": "🔳 QR کد یه بارکد دوبعدیه که با دوربین گوشی اسکن می‌شه و لینک یا متن رو باز می‌کنه.",
    "بلوتوث": "🔷 بلوتوث ارتباط بی‌سیم کوتاه‌بُرده برای اتصال هدفون، ساعت و ... است.",
    "فای جی": "📡 5G نسل پنجم شبکه‌ی موبایله با سرعت بالا و تأخیر خیلی کم.",
    "رایانش کوانتومی": "⚛️ رایانش کوانتومی از کیوبیت‌ها استفاده می‌کنه و برای بعضی مسائل خیلی سریع‌تر از کامپیوتر معمولیه.",
    "رمزنگاری": "🔐 رمزنگاری یعنی تبدیل اطلاعات به شکلی که فقط با کلید درست خونده بشه.",
    "هش": "#️⃣ هش یه اثر انگشت یک‌طرفه از داده است؛ با تغییر کوچیک ورودی، خروجی کاملاً عوض می‌شه.",
    "فتوسنتز": "🌿 فتوسنتز فرایندیه که گیاه با نور خورشید، آب و دی‌اکسیدکربن غذا (قند) و اکسیژن می‌سازه.",
    "جاذبه": "🍎 جاذبه نیرویی است که اجسام رو به‌سمت هم می‌کشه؛ زمین ما رو روی خودش نگه می‌داره.",
    "منظومه شمسی": "🪐 منظومه‌ی شمسی شامل خورشید و ۸ سیاره‌ی دور اونه: عطارد، ناهید، زمین، مریخ، مشتری، زحل، اورانوس و نپتون.",
    "ماه": "🌙 ماه تنها قمر طبیعی زمینه و حدود ۳۸۴ هزار کیلومتر ازش فاصله داره.",
    "خورشید": "☀️ خورشید ستاره‌ی مرکز منظومه‌ی شمسیه و منبع اصلی نور و گرمای زمین.",
    "زمین": "🌍 زمین سومین سیاره از خورشیده و تنها جایی که تا امروز زندگی توش شناخته شده.",
    "کهکشان": "🌌 کهکشان مجموعه‌ی عظیمی از ستاره‌ها، گاز و غباره؛ ما توی کهکشان راه شیری هستیم.",
    "سیاه چاله": "⚫ سیاه‌چاله ناحیه‌ای از فضاست که جاذبه‌اش به‌قدری زیاده که حتی نور هم ازش فرار نمی‌کنه.",
    "دی ان ای": "🧬 DNA مولکول حامل اطلاعات ژنتیکیه که دستور ساخت پروتئین‌ها رو داره.",
    "ویتامین سی": "🍊 ویتامین C آنتی‌اکسیدان مهمیه که برای ایمنی و ساخت کلاژن لازمه؛ توی مرکبات و فلفل دلمه‌ای زیاده.",
    "پروتئین": "🥚 پروتئین‌ها سازنده‌ی عضله و بافت‌ان؛ منابعشون تخم‌مرغ، مرغ، ماهی، حبوبات و لبنیاته.",
    "کالری": "🔥 کالری واحد انرژی غذاست؛ بدن برای فعالیت‌هاش به کالری نیاز داره.",
    "ورزش": "🏃 ورزش منظم قلب، ذهن و خواب رو بهتر می‌کنه؛ هفته‌ای ۱۵۰ دقیقه فعالیت متوسط پیشنهاد می‌شه.",
    "خواب": "😴 بزرگسالان معمولاً به ۷ تا ۹ ساعت خواب شبانه نیاز دارن؛ خواب کافی حافظه و خلق‌وخو رو بهتر می‌کنه.",
    "مدیتیشن": "🧘 مدیتیشن تمرین توجه و آرامشه؛ حتی ۱۰ دقیقه در روز استرس رو کم می‌کنه.",
    "استرس": "😰 استرس واکنش بدن به فشاره؛ ورزش، خواب کافی و تنفس عمیق کمکش می‌کنه.",
    "افسردگی": "💛 افسردگی یه مشکل سلامت روانه، نه ضعف؛ اگه طولانی شد حتماً با روان‌شناس یا پزشک مشورت کن.",
    "تورم": "📈 تورم یعنی افزایش عمومی قیمت‌ها که باعث کاهش قدرت خرید پول می‌شه.",
    "بورس": "📊 بورس بازاریه که سهام شرکت‌ها در اون خرید و فروش می‌شه.",
    "سهام": "🏢 سهام سهمی از مالکیت یه شرکته؛ ارزشش با عملکرد شرکت و بازار تغییر می‌کنه.",
    "پس انداز": "🐖 پس‌انداز یعنی کنار گذاشتن بخشی از درآمد؛ قاعده‌ی ساده: اول پس‌انداز کن، بعد خرج.",
    "بودجه بندی": "🧾 بودجه‌بندی یعنی تقسیم درآمد به هزینه‌های ضروری، پس‌انداز و تفریح؛ مثلاً قاعده‌ی ۵۰/۳۰/۲۰.",
    "استارتاپ": "🚀 استارتاپ یه کسب‌وکار نوپاست که با ایده‌ی جدید و رشد سریع مشکلی رو حل می‌کنه.",
    "بازاریابی": "📣 بازاریابی یعنی شناخت مشتری و رسوندن ارزش محصول به اون‌ها.",
    "نوروز": "🌸 نوروز جشن آغاز سال نو ایرانیه که با اعتدال بهاری (اول فروردین) شروع می‌شه و قدمتی چندهزارساله داره.",
    "یلدا": "🍉 یلدا بلندترین شب سال (آخر آذر) است؛ ایرانی‌ها با انار، هندوانه و شعر حافظ جشنش می‌گیرن.",
    "حافظ": "📜 حافظ شیرازی شاعر قرن هشتم هجریه و غزل‌هاش از شاهکارهای ادبیات فارسیه.",
    "سعدی": "📖 سعدی شیرازی نویسنده‌ی گلستان و بوستانه و به «استاد سخن» معروفه.",
    "فردوسی": "⚔️ فردوسی سراینده‌ی شاهنامه است؛ حماسه‌ای حدود ۵۰ هزار بیت که زبان فارسی رو زنده نگه داشت.",
    "مولانا": "🌀 مولانا شاعر و عارف قرن هفتمه؛ مثنوی معنوی و دیوان شمس از آثار اوست.",
    "تخت جمشید": "🏛 تخت‌جمشید مجموعه‌ی بزرگ هخامنشی در فارسه که از آثار ثبت‌شده‌ی جهانی یونسکو است.",
    "ایران": "🇮🇷 ایران کشوری باستانی در غرب آسیاست با تمدن چندهزارساله، چهار فصل کامل و فرهنگ غنی.",
    "تهران": "🏙 تهران پایتخت ایران و پرجمعیت‌ترین شهر کشوره.",
    "اصفهان": "🕌 اصفهان به «نصف جهان» معروفه و میدان نقش جهان و سی‌وسه‌پل رو داره.",
    "شیراز": "🌹 شیراز شهر شعر، باغ و گله؛ آرامگاه حافظ و سعدی اونجاست.",
    "قهوه": "☕ قهوه از دانه‌ی بوداده‌ی بُن تهیه می‌شه و کافئین داره؛ زیاده‌روی نکن، روزی ۳-۴ فنجان حداکثره.",
    "چای": "🍵 چای نوشیدنی محبوب ایرانیه که از برگ گیاه چای تهیه می‌شه؛ چای لاهیجان معروفه.",
    "فوتبال": "⚽ فوتبال محبوب‌ترین ورزش جهانه: دو تیم ۱۱ نفره که می‌خوان توپ رو داخل دروازه‌ی حریف بزنن.",
    "شطرنج": "♟ شطرنج بازی استراتژیکیه روی صفحه‌ی ۶۴ خونه‌ای با هدف مات کردن شاه حریف.",
    "سینما": "🎬 سینما هنر فیلم‌سازیه که تصویر، صدا و داستان رو ترکیب می‌کنه.",
    "موسیقی": "🎵 موسیقی هنر ترکیب صدا و سکوته؛ می‌تونه آرامش یا انرژی بده.",
    "عکاسی": "📷 عکاسی هنر ثبت نوره؛ سه عنصر اصلی: دیافراگم، سرعت شاتر و ISO.",
    "نقاشی": "🖌 نقاشی بیان تصویری با رنگ و خطه؛ شروعش فقط یه مداد و کاغذ می‌خواد.",
    "کتابخوانی": "📚 کتاب‌خوانی دایره‌ی لغات و تمرکز رو بالا می‌بره؛ روزی ۲۰ صفحه شروع خوبیه.",
    "زبان انگلیسی": "🔤 برای یادگیری انگلیسی: روزانه گوش بده، بخون، حرف بزن و از لغت‌های کاربردی شروع کن.",
    "آب": "💧 آب ترکیب H₂O است و حدود ۶۰٪ بدن انسان رو تشکیل می‌ده.",
    "اکسیژن": "🫁 اکسیژن گازیه که برای تنفس سلول‌ها لازمه و حدود ۲۱٪ هوا رو می‌سازه.",
    "برق": "⚡ برق جریان بارهای الکتریکیه که انرژی رو در سیم‌ها منتقل می‌کنه.",
    "انرژی خورشیدی": "🔆 انرژی خورشیدی انرژی پاک و تجدیدپذیریه که با پنل‌های فتوولتائیک به برق تبدیل می‌شه.",
    "گرم شدن زمین": "🌡 گرمایش زمین افزایش میانگین دمای کره‌ی زمینه که عمدتاً از انتشار گازهای گلخانه‌ای ناشی می‌شه.",
    "دموکراسی": "🗳 دموکراسی نظامیه که در اون مردم از راه رأی در حکومت مشارکت دارن.",
    "فلسفه": "🤔 فلسفه تلاش برای فکر کردن منظم درباره‌ی هستی، دانش، اخلاق و معناست.",
    "روانشناسی": "🧠 روانشناسی علم مطالعه‌ی ذهن و رفتار انسانه.",
    "ریاضی": "➗ ریاضی علم الگوها، عددها و منطقه و زبان بقیه‌ی علوم محسوب می‌شه.",
    "فیزیک": "⚛️ فیزیک علم بررسی ماده، انرژی و نیروهاست؛ از اتم تا کهکشان.",
    "شیمی": "🧪 شیمی علم بررسی ماده، ترکیبات و واکنش‌های اونهاست.",
    "زیست شناسی": "🧬 زیست‌شناسی علم مطالعه‌ی موجودات زنده است.",
    "تاریخ": "🏺 تاریخ مطالعه‌ی گذشته‌ی انسانه تا از تجربه‌ها درس بگیریم.",
    "اقتصاد": "💹 اقتصاد علم تولید، توزیع و مصرف منابع محدود در برابر نیازهای نامحدوده.",
    "کارآفرینی": "💡 کارآفرینی یعنی تشخیص فرصت و ساختن کسب‌وکار برای استفاده ازش.",
    "ربات سلف": "👻 ربات سلف ابزاریه که به اکانت شخصی شما وصل می‌شه و کارهای دستی تلگرام رو خودکار می‌کنه.",
    "ققنوس": "🦅 ققنوس پرنده‌ی افسانه‌ایه که از خاکستر خودش دوباره متولد می‌شه؛ نماد تولد دوباره و امید. اسم این ربات هم همینه!",
}
_TOPIC_TEMPLATES = ["{t} چیه", "{t} چیست", "{t} یعنی چی", "درباره {t} توضیح بده", "{t} رو توضیح بده", "منظور از {t} چیه", "راجب {t} بگو"]
for _t, _ans in TOPIC_ANSWERS.items():
    _k = norm(_t)
    _TOPICS[_k] = _ans
    for _tp in _TOPIC_TEMPLATES:
        _KB.setdefault(norm(_tp.format(t=_t)), f"topic::{_k}")

# پاسخ‌های عمومی وقتی چیزی پیدا نشد
FALLBACK = [
    "🤔 متوجه منظورت نشدم؛ می‌تونی یه جور دیگه بپرسی؟ مثلاً «پایتون چیه» یا «جوک بگو».",
    "هنوز این سوال رو یاد نگرفتم 😅 /menu رو بزن تا قابلیت‌هام رو ببینی.",
    "یه بار دیگه واضح‌تر بنویس تا بهتر کمکت کنم 🙏",
]
_QMARK = ("چیه", "چیست", "یعنی", "توضیح", "درباره", "راجب", "درباره ی", "معنی", "بگو", "تعریف", "چی هست", "چیه؟")


def count_triggers() -> int:
    return len(_KB)


def categories() -> dict:
    out = {}
    for v in _KB.values():
        k = "topic" if v.startswith("topic::") else v
        out[k] = out.get(k, 0) + 1
    return out


_provider = lambda: {}


def set_context_provider(fn):
    global _provider
    _provider = fn


def _fill(s: str, extra=None) -> str:
    ctx = {}
    try:
        ctx.update(_provider() or {})
    except Exception:
        pass
    ctx.update(now_info())
    if extra:
        ctx.update(extra)
    return re.sub(r"\{(\w+)\}", lambda m: str(ctx.get(m.group(1), m.group(0))), s)


_KEYS = None


def _keys():
    global _KEYS
    if _KEYS is None:
        _KEYS = list(_KB.keys())
    return _KEYS


def _answer_for(cat: str, extra=None) -> str:
    if cat.startswith("topic::"):
        return _fill(_TOPICS[cat[7:]], extra)
    return _fill(random.choice(_REPLIES[cat]), extra)


def reply(text: str, extra=None):
    """(پاسخ یا None, اطمینان)"""
    n = norm(text)
    if not n:
        return None, 0.0
    if n in _KB:
        return _answer_for(_KB[n], extra), 1.0
    # موضوع‌یابی: کلمه‌ی موضوع + نشانه‌ی پرسش
    padded = f" {n} "
    if any(q in n for q in _QMARK):
        for tk in sorted(_TOPICS, key=len, reverse=True):
            if f" {tk} " in padded:
                return _fill(_TOPICS[tk], extra), 0.9
    # فازی
    m = difflib.get_close_matches(n, _keys(), n=1, cutoff=0.84)
    if m:
        return _answer_for(_KB[m[0]], extra), round(difflib.SequenceMatcher(None, n, m[0]).ratio(), 2)
    # کلیدواژه‌های ساده
    if "ساعت" in n and ("چنده" in n or "چند" in n):
        return _answer_for("time", extra), 0.8
    if ("تاریخ" in n or "امروز" in n) and ("چند" in n or "چه روز" in n):
        return _answer_for("date", extra), 0.8
    if n.startswith("سلام"):
        return _answer_for("greet", extra), 0.8
    return None, 0.0


def reply_or_fallback(text: str, extra=None) -> str:
    r, _ = reply(text, extra)
    return r or random.choice(FALLBACK)


if __name__ == "__main__":
    print("triggers:", count_triggers())
    for k, v in sorted(categories().items(), key=lambda x: -x[1]):
        print(f"  {k:14s} {v}")


#@@MODULE selfcmds
# -*- coding: utf-8 -*-
"""دستورهای نقطه‌دار سلف (v3) + رفتارهای خودکار پیام‌های ورودی/خروجی"""
import asyncio, hashlib, html, json, os, random, time
from datetime import datetime
from zoneinfo import ZoneInfo as _ZI
from datetime import timezone as _tz, timedelta as _td
def ZoneInfo(key):
    """اگه دیتابیس منطقه‌ی زمانی روی گوشی/سرور نصب نبود (مثل پایدروید)، تهران رو با ساعت ثابت +۰۳:۳۰ می‌سازه"""
    try: return _ZI(key)
    except Exception:
        if key == "Asia/Tehran": return _tz(_td(hours=3, minutes=30), "Asia/Tehran")
        raise

C = None


def bind(core):
    global C
    C = core
    g = globals()
    for k, v in vars(core).items():
        if not k.startswith("__") and k not in g:
            g[k] = v
    WORLD_CLOCK.update({
        "france": "Europe/Paris", "فرانسه": "Europe/Paris", "russia": "Europe/Moscow", "روسیه": "Europe/Moscow",
        "canada": "America/Toronto", "کانادا": "America/Toronto", "india": "Asia/Kolkata", "هند": "Asia/Kolkata",
        "italy": "Europe/Rome", "ایتالیا": "Europe/Rome", "spain": "Europe/Madrid", "اسپانیا": "Europe/Madrid",
        "egypt": "Africa/Cairo", "مصر": "Africa/Cairo", "iraq": "Asia/Baghdad", "عراق": "Asia/Baghdad",
        "pakistan": "Asia/Karachi", "پاکستان": "Asia/Karachi", "australia": "Australia/Sydney", "استرالیا": "Australia/Sydney",
        "brazil": "America/Sao_Paulo", "برزیل": "America/Sao_Paulo", "korea": "Asia/Seoul", "کره": "Asia/Seoul",
        "saudi": "Asia/Riyadh", "عربستان": "Asia/Riyadh", "qatar": "Asia/Qatar", "قطر": "Asia/Qatar",
        "afghanistan": "Asia/Kabul", "افغانستان": "Asia/Kabul", "azerbaijan": "Asia/Baku", "آذربایجان": "Asia/Baku",
        "tokyo": "Asia/Tokyo", "paris": "Europe/Paris", "london": "Europe/London", "newyork": "America/New_York",
        "لندن": "Europe/London", "پاریس": "Europe/Paris", "توکیو": "Asia/Tokyo", "دبی": "Asia/Dubai", "استانبول": "Europe/Istanbul",
    })


STOP = {}          # owner -> True وقتی «توقف» زده شده
RUNNING = {}       # owner -> نام کار در حال اجرا

ALIAS = {
    "menu": "پنل", "منو": "پنل", "راهنما": "help", "calc": "محاسبه", "time": "ساعت", "id": "ایدی",
    "setname": "نام", "setbio": "بیو", "setpfp": "عکس", "delpfp": "حذف_عکس", "nameclock": "ساعت_نام",
    "bioclock": "ساعت_بیو", "online": "آنلاین_همیشه", "mute": "سکوت", "unmute": "حذف_سکوت",
    "setfriend": "دوست", "setenemy": "دشمن", "setbuddy": "رفیق", "quote": "نقل_قول", "swrite": "فونت",
    "تاس": "dice", "دارت": "dart", "بسکتبال": "basketball", "فوتبال": "football", "بولینگ": "bowling", "اسلات": "slot",
    "شرط": "شرطبندی", "bet": "شرطبندی", "spam": "اسپم", "stopspam": "توقف", "کنسل": "توقف", "لغو": "توقف", "stop": "توقف",
    "on": "روشن", "off": "خاموش", "بلاک": "block", "حذف_بلاک": "unblock", "ping": "ping", "پینگ": "ping",
    "whois": "ایدی", "balance": "موجودی", "bal": "موجودی", "coins": "موجودی", "سکه": "موجودی", "expire": "انقضا", "expiry": "انقضا", "اعتبار": "انقضا", "transfer": "انتقال", "pay": "انتقال", "ایدی_من": "myid", "ری_اکشن": "react_info", "بن": "ban_info",
}

# نام دستورها (همون‌طور که توی commands.json اومده) که توی این نسخه واقعاً کار می‌کنن
IMPL = {
    "ping", "alive", "prefix", "خاموش", "روشن", "menu", "help", "نقل قول", "swrite", "setfont", "بولد", "online",
    "nameclock", "bioclock", "setname", "setbio", "setpfp", "delpfp", "clone", "ai", "قرعه کشی", "calc", "time",
    "رمزنگاری", "رمزگشایی", "id", "my id", "whois", "chatinfo", "getpfp", "spam", "stopspam", "setfriend", "setenemy",
    "setbuddy", "unrel", "mute", "unmute", "block", "unblock", "تگ ادمین", "تگ همه", "dice", "dart", "basketball",
    "football", "bowling", "slot", "flip", "rand", "love", "شرطبندی", "پنل",
}

_CAT = None


REMOVED_CMDS = {"حمله", "فحش بده", "فحش کشش کن", "فحش رگباری", "ناموسی"}
EXTRA_DESC = {
    "توپ جادویی": "توپ جادویی؛ پاسخ بله/خیر", "گردونه": "گردونهٔ شانس", "کارت": "کشیدن یک کارت تصادفی", "شیر یا خط": "پرتاب سکه",
    "حدس": "بازی حدس عدد", "سرگرمی": "فهرست بازی‌ها و سرگرمی‌ها", "رمز": "ساخت رمز عبور قوی", "قدرت رمز": "سنجش قدرت یک رمز",
    "گاوصندوق تنظیم": "تنظیم گذرواژهٔ گاوصندوق (رمزنگاری‌شده)", "ذخیره رمز": "ذخیرهٔ رمز در گاوصندوق", "نمایش رمز": "نمایش رمز ذخیره‌شده",
    "لیست رمزها": "فهرست نام رمزهای ذخیره‌شده", "حذف رمز": "حذف یک رمز", "یادآور": "یادآور زمان‌دار", "تایمر": "تایمر",
    "زمانبندی": "ارسال متن در ساعت مشخص", "شمارش معکوس": "شمارش معکوس تا یک تاریخ", "لیست یادآورها": "فهرست یادآورها", "حذف یادآور": "حذف یادآور",
    "تبدیل تاریخ": "تبدیل تاریخ شمسی/میلادی", "سن": "محاسبهٔ سن از تاریخ تولد", "درصد": "محاسبهٔ درصد", "تبدیل واحد": "تبدیل واحدها",
    "انتخاب": "انتخاب تصادفی از چند گزینه", "رندوم": "عدد تصادفی", "استخراج لینک": "استخراج لینک‌های یک پیام", "شمارش کلمه": "شمارش کلمات و حروف",
    "معکوس": "معکوس‌کردن متن", "بزرگ": "تبدیل به حروف بزرگ", "کوچک": "تبدیل به حروف کوچک", "ip": "اطلاعات یک آی‌پی", "dns": "جستجوی DNS دامنه",
    "وضعیت سایت": "بررسی آنلاین‌بودن یک سایت", "آمار چت": "آمار پیام‌های چت", "فعال ترین ها": "فعال‌ترین اعضای چت", "لیست ادمین ها": "فهرست ادمین‌های گروه",
    "نظرسنجی": "ساخت نظرسنجی", "گروه گزارشات": "ساخت/اتصال گروه گزارشات", "گزارشات اینجا": "ثبت همین چت به‌عنوان مقصد گزارش", "گزارشات": "روشن/خاموش گزارش‌ها",
    "ضدحذف": "ذخیرهٔ پیام‌های حذف‌شده", "چالش": "دوئل سکه‌ای با کاربر دیگر", "لیگ": "وضعیت لیگ", "ماموریت": "ماموریت‌های روزانه", "جدول": "جدول رده‌بندی",
    "فراموش": "پاک‌کردن حافظهٔ یادگیری", "امضا": "امضای خودکار زیر پیام‌ها", "کد": "ارسال متن به‌صورت کد", "چت های مرده": "فهرست چت‌های بی‌فعالیت",
    "یادداشت": "دفترچه یادداشت", "بررسی لینک": "بررسی ظاهری امنیت یک لینک", "کوتاه": "کوتاه‌کردن لینک", "خلاصه": "خلاصهٔ پیام‌های اخیر چت با هوش مصنوعی",
    "یادآوری تکرار": "یادآور دوره‌ای (قبض/اشتراک)", "تشخیص لحن": "تشخیص لحن یک پیام",
}
PAID_HIDDEN_CMDS = {"چالش", "لیگ", "ماموریت", "جدول", "شرطبندی", "گردونه", "حدس"}


def catalog():
    """فهرست دستورها: بدون موارد حذف‌شده، بدون «به‌زودی»‌ها، و با دستورهای افزوده‌ی خارج از فایل JSON"""
    global _CAT
    if _CAT is None:
        try: raw = json.loads(_DATA["commands.json"])
        except Exception as e:
            log.warning(f"commands.json: {e}"); raw = []
        m2 = sys.modules.get("selfcmds2"); covered = set(); out = []
        for c in raw:
            if "تبچی" in c["name"]: continue
            cmds = [k for k in c["cmds"] if k["name"] not in REMOVED_CMDS and "تبچی" not in k["name"] and is_impl(k["name"])]
            if m2:
                for k in cmds:
                    f = m2.CMDS.get(m2.nz(k["name"]))
                    if f: covered.add(f)
            if cmds: out.append({**c, "cmds": cmds})
        if m2:
            seen = set(); extra = []
            for al, f in m2.CMDS.items():
                if f in covered or f in seen: continue
                seen.add(f); extra.append({"name": al, "desc": EXTRA_DESC.get(al, (f.__doc__ or "").strip().split("\n")[0][:60] or "دستور سلف"), "ex": "." + al})
            if extra: out.append({"name": "🧩 سایر دستورها", "cmds": extra})
        _CAT = out
    return _CAT


def is_impl(name):
    if name.lower() in IMPL or name in ("موجودی", "انقضا", "انتقال"): return True
    m2 = sys.modules.get("selfcmds2")
    return bool(m2 and m2.nz(name) in m2.CMDS)


def digits(s):
    return (s or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


async def hreply(event, text):
    return await event.reply(text, parse_mode="html")


async def resolve_target(event, parts):
    """ریپلای ← آیدی/یوزرنیم ← خود پی‌وی. خروجی: (id, entity|None)"""
    try:
        if event.reply_to_msg_id:
            rep = await event.get_reply_message()
            return rep.sender_id, await rep.get_sender()
        if len(parts) > 1:
            a = digits(parts[1].strip())
            ent = await event.client.get_entity(int(a) if a.lstrip("-").isdigit() else a)
            return ent.id, ent
        if event.is_private:
            ent = await event.get_chat(); return ent.id, ent
    except Exception as e:
        log.warning(f"resolve_target: {e}")
    return None, None


def _words(key, default):
    ws = [w for w in get_setting(key).split("\n") if w.strip()]
    return ws or [default]


def _social_msg(cmd, tgt, had):
    cat = {"سکوت": "silence", "حذف_سکوت": "silence", "دشمن": "enemy", "حذف_دشمن": "enemy", "دوست": "friend", "حذف_دوست": "friend", "رفیق": "rafigh", "حذف_رفیق": "rafigh"}[cmd]
    adding = not cmd.startswith("حذف")
    k = f"cmd_{cat}_" + (("already" if had else "added") if adding else ("removed" if had else "none"))
    return texts.render(k, user=f'<a href="tg://user?id={tgt}">کاربر</a>')


async def social(event, owner, cmd, tgt, ent=None):
    cat0 = {"سکوت": "silence", "حذف_سکوت": "silence", "دشمن": "enemy", "حذف_دشمن": "enemy", "دوست": "friend", "حذف_دوست": "friend", "رفیق": "rafigh", "حذف_رفیق": "rafigh"}[cmd]
    had = has_reply(owner, tgt, cat0)
    key = {"سکوت": "silence_added", "حذف_سکوت": "silence_removed", "دشمن": "enemy_added", "حذف_دشمن": "enemy_removed", "دوست": "friend_added",
           "حذف_دوست": "friend_removed", "رفیق": "rafigh_added", "حذف_رفیق": "rafigh_removed"}[cmd]
    chat = ""
    try:
        if not event.is_private: chat = getattr(await event.get_chat(), "title", "") or ""
    except Exception: pass
    if cmd == "سکوت":
        if not had: add_reply(owner, tgt, "silence", ["_"])
        if not event.is_private:                       # در گروه اگه دسترسی داشته باشی خودِ کاربر هم محدود می‌شه
            try: await event.client.edit_permissions(event.chat_id, tgt, send_messages=False)
            except Exception: pass
    elif cmd == "حذف_سکوت":
        del_reply(owner, tgt, "silence")
        if not event.is_private:
            try: await event.client.edit_permissions(event.chat_id, tgt, send_messages=True)
            except Exception: pass
    elif cmd in ("دشمن", "دوست", "رفیق"):
        cat = {"دشمن": "enemy", "دوست": "friend", "رفیق": "rafigh"}[cmd]; del_reply(owner, tgt, cat); add_reply(owner, tgt, cat, ["@global"])
    else:
        del_reply(owner, tgt, {"حذف_دشمن": "enemy", "حذف_دوست": "friend", "حذف_رفیق": "rafigh"}[cmd])
    log_event(owner, "self_social", {"cmd": cmd, "target": tgt})
    await event.reply(_social_msg(cmd, tgt, had))


async def open_inline(event, query, delete=True):
    """یه نتیجه‌ی inline ربات رو با اکانت کاربر همون‌جا (توی همون چت) می‌فرسته. خروجی: (موفق؟, علت خطا)"""
    uname = BOT_USERNAME_(); err = ""
    if not uname: return False, "یوزرنیم ربات خونده نشده"
    for _ in (1, 2):
        try:
            res = await event.client.inline_query(uname, query)
            if res:
                await res[0].click(event.chat_id)
                if delete:
                    try: await event.delete()
                    except Exception: pass
                return True, ""
            err = "ربات به inline جواب خالی داد (توی BotFather: /setinline)"; break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"; await asyncio.sleep(1.2)
    return False, err


async def open_panel(event, owner):
    """پنل شیشه‌ای رو از طریق inline همون‌جا که دستور زده شده باز می‌کنه"""
    err = ""
    uname = BOT_USERNAME_()
    if not uname:
        err = "یوزرنیم ربات خونده نشده (ربات درست استارت نشده یا get_me خطا داده)"
    else:
        for attempt in (1, 2):
            try:
                res = await event.client.inline_query(uname, "panel")
                if res:
                    await res[0].click(event.chat_id)
                    try: await event.delete()
                    except Exception: pass
                    return
                err = "ربات به inline جواب خالی داد"
                break
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                log.warning(f"inline panel (try {attempt}): {err}")
                await asyncio.sleep(1.5)
    dbq("INSERT OR REPLACE INTO pending_panels (user_id,created_at) VALUES (?,?)", (owner, time.time()))
    await event.reply("⚠️ پنل inline باز نشد.\n🔎 علت: <code>" + html.escape(err[:200]) + "</code>\n"
                      "✅ چک کن: @BotFather ← /setinline ← ربات @" + (uname or "?") + " ← یه متن دلخواه (مثلاً panel) بفرست.\n"
                      "📩 فعلاً پنل رو توی پیوی ربات فرستادم.", parse_mode="html")


def BOT_USERNAME_():
    return C.BOT_USERNAME


async def extra(event, owner, cmd, parts):
    arg = " ".join(parts[1:]).strip()
    cl = event.client

    if cmd == "پنل":
        await open_panel(event, owner); return True

    if cmd == "موجودی":
        c = get_credits(owner)
        await hreply(event, f"💰 <b>موجودی سکه</b>\n━━━━━━━━━━━━━━━\n💼 <b>{c}</b> سکه\n🏷 {get_title(c)}"); return True

    if cmd == "انقضا":
        s = get_session(owner)
        if not (s and s[2] and session_active(owner)):
            await hreply(event, "⛔ <b>سلف فعال نیست.</b>\nاز ربات «👻 سلف من ← فعال‌سازی» رو بزن."); return True
        exp = s[4]
        if not exp: await hreply(event, "♾ سلف تو <b>نامحدوده</b>."); return True
        d = datetime.fromtimestamp(exp, ZoneInfo("Asia/Tehran")); jy, jm, jd = ai_brain.g2j(d.year, d.month, d.day)
        left = exp - time.time()
        await hreply(event, f"⏳ <b>اعتبار سلف</b>\n━━━━━━━━━━━━━━━\n🕐 باقی‌مانده: <b>{fmt_dur(left)}</b>\n"
                            f"📅 انقضا: <b>{jd} {ai_brain._JM[jm - 1]} {jy}</b> ساعت {d.strftime('%H:%M')}\n"
                            f"{'⚠️ کمتر از یک روز مونده! از ربات تمدید کن.' if left < 86400 else '🟢 وضعیت: فعال'}"); return True

    if cmd == "انتقال":
        tid = amt = None
        try:
            if event.reply_to_msg_id:
                rep_ = await event.get_reply_message(); tid = rep_.sender_id; amt = int(digits(parts[1]))
            elif len(parts) >= 3: tid, amt = int(digits(parts[1])), int(digits(parts[2]))
        except Exception: tid = amt = None
        if tid is None or amt is None:
            await hreply(event, "🔁 روی پیام شخص ریپلای کن: <code>.انتقال 100</code>\nیا: <code>.انتقال آیدی_عددی 100</code>"); return True
        ok, t = sys.modules["ui"].transfer_core(owner, tid, amt)
        await hreply(event, t)
        return True

    if cmd == "help":
        cat = catalog()
        if arg:
            q = arg.lower().lstrip(".")
            for c in cat:
                for k in c["cmds"]:
                    if q == k["name"].lower() or q in k["name"].lower():
                        mark = "✅ فعال" if is_impl(k["name"]) else "🚧 به‌زودی"
                        await hreply(event, f"📖 <b>.{html.escape(k['name'])}</b> ({mark})\n{html.escape(k['desc'])}\n↳ <code>{html.escape(k['ex'])}</code>")
                        return True
            await event.reply("❓ همچین دستوری پیدا نشد."); return True
        lines = ["📜 <b>دستورهای سلف</b>", "━━━━━━━━━━━━━━━"]
        for c in cat:
            n = len(c["cmds"]); ok = sum(1 for k in c["cmds"] if is_impl(k["name"]))
            lines.append(f"{c['name']}  <b>{ok}/{n}</b>")
        lines += ["━━━━━━━━━━━━━━━", "🔎 جزئیات یه دستور: <code>.help ping</code>", "🦅 لیست کامل با دکمه: <code>.پنل</code> ← 📜 دستورها",
                  "✅ = فعال  |  🚧 = در نسخه‌های بعد"]
        m = await hreply(event, "\n".join(lines))
        await asyncio.sleep(25)
        try: await m.delete()
        except Exception: pass
        return True

    if cmd == "ping":
        t0 = time.perf_counter(); m = await event.reply("🏓")
        await m.edit(f"🏓 <b>پونگ!</b> <code>{int((time.perf_counter() - t0) * 1000)}ms</code>", parse_mode="html"); return True

    if cmd == "alive":
        s = get_session(owner); rem = fmt_dur(s[4] - time.time()) if s and s[4] else "-"
        await hreply(event, f"🦅 <b>ققنوس سلف {VERSION} زنده‌ست</b>\n━━━━━━━━━━━━━━━\n⏱ آپتایم ربات: {fmt_dur(time.time() - STARTED_AT)}\n"
                            f"⏳ سلف: {rem}\n💰 موجودی: {get_credits(owner)}\n🧠 مغز AI: {ai_brain.count_triggers()} جمله\n"
                            f"{'🔴 سلف خاموشه' if owner in self_paused else '🟢 سلف روشنه'}"); return True

    if cmd == "prefix":
        await event.reply("🔹 پیشوند دستورها: <code>.</code>", parse_mode="html"); return True

    if cmd == "خاموش":
        self_paused.add(owner); await event.reply(fancy("self_off")); return True
    if cmd == "روشن":
        self_paused.discard(owner); await event.reply(fancy("self_on")); return True

    if cmd == "شرطبندی":
        try: amt = int(digits(parts[1])) if len(parts) > 1 else 0
        except Exception: amt = 0
        if not amt:
            await hreply(event, f"🎰 <b>شرطبندی</b>\nمثال: <code>.شرطبندی 100</code>\n💰 بین {get_int('bet_min', 10)} تا {get_int('bet_max', 10000)} سکه\n"
                                f"🏆 برد {get_int('bet_win_pct', 35)}٪ (نصف مبلغ سود) | 💀 باخت {get_int('bet_lose_pct', 50)}٪ | 🤝 مساوی {get_int('bet_tie_pct', 15)}٪"); return True
        err = check_bet_amount(owner, amt)
        if err: await event.reply(err); return True
        res = play_bet(owner, amt)
        await hreply(event, bet_text(res, amt)); return True

    if cmd in ("اسپم", "spam"):
        if len(parts) < 2: await event.reply(".اسپم <تعداد> <متن>  یا ریپلای + .اسپم 5"); return True
        try: cnt = min(int(digits(parts[1])), SPAM_MAX)
        except Exception: await event.reply("عدد بفرست."); return True
        txt = " ".join(parts[2:])
        if not txt and event.reply_to_msg_id:
            rep = await event.get_reply_message(); txt = rep.raw_text or ""
        if not txt: await event.reply("متنی برای ارسال نیست."); return True
        STOP[owner] = False; RUNNING[owner] = "spam"
        try:
            for _ in range(cnt):
                if STOP.get(owner): break
                await cl.send_message(event.chat_id, txt); await asyncio.sleep(1.2)
        finally: RUNNING.pop(owner, None)
        return True

    if cmd == "توقف":
        if RUNNING.get(owner):
            STOP[owner] = True; await event.reply(f"⛔ «{RUNNING[owner]}» متوقف شد.")
        else: await event.reply("چیزی در حال اجرا نیست 🙂")
        return True

    if cmd in ("flip",):
        await event.reply(random.choice(["🪙 شیر", "🪙 خط"])); return True

    if cmd == "rand":
        try: a, b = int(digits(parts[1])), int(digits(parts[2]))
        except Exception: await event.reply(".rand 1 100"); return True
        await event.reply(f"🎲 {random.randint(min(a, b), max(a, b))}"); return True

    if cmd == "love":
        if len(parts) < 3: await event.reply(".love علی سارا"); return True
        a, b = sorted([parts[1].lower(), parts[2].lower()])
        pct = int(hashlib.md5(f"{a}|{b}".encode()).hexdigest(), 16) % 101
        bar = "❤️" * (pct // 10) + "🤍" * (10 - pct // 10)
        await hreply(event, f"💘 <b>{html.escape(parts[1])}</b> + <b>{html.escape(parts[2])}</b>\n{bar}\nدرصد عشق: <b>{pct}٪</b>"); return True

    DICE = {"dice": ("🎲", {}), "dart": ("🎯", {"وسط": 6}), "basketball": ("🏀", {"گل": 5}),
            "football": ("⚽", {"گل": 4}), "bowling": ("🎳", {"استرایک": 6}),
            "slot": ("🎰", {"777": 64, "انگور": 22, "لیمو": 43, "بار": 1})}
    if cmd in DICE:
        emo, words = DICE[cmd]; want = None
        if arg:
            a = digits(arg.strip())
            want = words.get(a) or (int(a) if a.isdigit() else None)
        STOP[owner] = False; RUNNING[owner] = cmd
        try:
            for _ in range(12 if want else 1):
                if STOP.get(owner): break
                m = await cl.send_file(event.chat_id, tlt.InputMediaDice(emoticon=emo))
                val = getattr(getattr(m, "media", None), "value", None)
                if not want or val == want: break
                await asyncio.sleep(1.0)
                try: await m.delete()
                except Exception: pass
        finally: RUNNING.pop(owner, None)
        try: await event.delete()
        except Exception: pass
        return True

    if cmd == "ساعت":
        if not arg: await event.reply(".ساعت <کشور/شهر>   مثال: .ساعت ژاپن | .time Europe/Paris"); return True
        key = arg.strip(); tz = WORLD_CLOCK.get(key.lower()) or WORLD_CLOCK.get(key)
        if not tz:
            try: ZoneInfo(key); tz = key
            except Exception:
                try: ZoneInfo(key.title().replace(" ", "_")); tz = key.title().replace(" ", "_")
                except Exception: tz = None
        if not tz: await event.reply("🌍 ناشناخته؛ مثال: ژاپن، france، Europe/Paris"); return True
        n = datetime.now(ZoneInfo(tz))
        await hreply(event, f"🕒 <b>{html.escape(key)}</b>\n<code>{n.strftime('%H:%M:%S')}</code>  —  {n.strftime('%Y-%m-%d')}\n🌐 {tz}"); return True

    if cmd == "myid":
        me = await cl.get_me()
        await hreply(event, f"🆔 <code>{me.id}</code>\n📛 {html.escape(me.first_name or '-')} {html.escape(me.last_name or '')}\n🔗 @{me.username or '-'}\n📱 {me.phone or '-'}"); return True

    if cmd == "chatinfo":
        try:
            ch = await event.get_chat(); total = (await cl.get_messages(event.chat_id, limit=0)).total
            kind = "پی‌وی" if event.is_private else ("گروه" if event.is_group else "کانال")
            title = getattr(ch, "title", None) or getattr(ch, "first_name", "-")
            mem = ""
            if not event.is_private:
                mem = f"\n👥 اعضا: {(await cl.get_participants(ch, limit=0)).total}"
            await hreply(event, f"ℹ️ <b>{html.escape(str(title))}</b>\n🆔 <code>{event.chat_id}</code>\n📂 نوع: {kind}{mem}\n💬 تعداد پیام: {total}")
        except Exception as e: await event.reply(f"⚠️ {e}")
        return True

    if cmd == "getpfp":
        tid, ent = await resolve_target(event, parts)
        if not ent: await event.reply("کاربر پیدا نشد."); return True
        path = await cl.download_profile_photo(ent)
        if not path: await event.reply("عکس پروفایل نداره."); return True
        await cl.send_file(event.chat_id, path, caption="🖼 عکس پروفایل")
        try: os.remove(path)
        except Exception: pass
        return True

    if cmd == "clone":
        tid, ent = await resolve_target(event, parts)
        if not ent: await event.reply("روی کاربر ریپلای کن."); return True
        try:
            full = await cl(GetFullUserRequest(ent)); u = full.users[0]
            about = getattr(full.full_user, "about", "") or ""
            await cl(UpdateProfileRequest(first_name=u.first_name or "", last_name=u.last_name or "", about=about[:70]))
            path = await cl.download_profile_photo(u)
            if path and os.path.getsize(path) <= 10 * 1024 * 1024:
                await cl(UploadProfilePhotoRequest(file=await cl.upload_file(path)))
            if path:
                try: os.remove(path)
                except Exception: pass
            await event.reply("🎭 کلون شد!")
        except Exception as e: await event.reply(f"⚠️ {e}")
        return True

    if cmd in ("block", "unblock"):
        tid, ent = await resolve_target(event, parts)
        if not ent: await event.reply("کاربر مشخص نیست."); return True
        try:
            await cl((BlockRequest if cmd == "block" else UnblockRequest)(id=ent))
            await event.reply("🚫 بلاک شد." if cmd == "block" else "✅ از بلاک خارج شد.")
        except Exception as e: await event.reply(f"⚠️ {e}")
        return True

    if cmd in ("سکوت", "حذف_سکوت", "دشمن", "حذف_دشمن", "دوست", "حذف_دوست", "رفیق", "حذف_رفیق"):
        tid, ent = await resolve_target(event, parts)
        if not tid: await event.reply("⚠️ کاربر مشخص نیست؛ روی پیامش ریپلای کنید، شناسه بدهید یا در پی‌وی همان فرد بنویسید."); return True
        await social(event, owner, cmd, tid, ent); return True

    if cmd == "unrel":
        tid, ent = await resolve_target(event, parts)
        if not tid: await event.reply("⚠️ ریپلای کن یا آیدی بده."); return True
        for c in ("enemy", "friend", "rafigh"): del_reply(owner, tid, c)
        await event.reply("🧹 از همه‌ی لیست‌های دوست/دشمن/رفیق حذف شد."); return True

    if cmd in ("tagall", "tagadmin"):
        if event.is_private: await event.reply("فقط توی گروه."); return True
        try:
            kw = {"filter": tlt.ChannelParticipantsAdmins()} if cmd == "tagadmin" else {}
            users = [u for u in await cl.get_participants(event.chat_id, limit=200, **kw) if not u.bot and not u.deleted]
        except Exception as e: await event.reply(f"⚠️ {e}"); return True
        STOP[owner] = False; RUNNING[owner] = "تگ"
        try:
            for i in range(0, len(users), 5):
                if STOP.get(owner): break
                tags = " ".join(f"<a href='tg://user?id={u.id}'>{html.escape((u.first_name or 'کاربر')[:12])}</a>" for u in users[i:i + 5])
                await cl.send_message(event.chat_id, f"{html.escape(arg)}\n{tags}".strip(), parse_mode="html"); await asyncio.sleep(1.5)
        finally: RUNNING.pop(owner, None)
        return True

    if cmd == "فونت":
        raw = arg
        if not raw and event.reply_to_msg_id: raw = (await event.get_reply_message()).raw_text or ""
        if not raw: await event.reply(".فونت <متن>"); return True
        out = "\n".join(f"• {_FN_FA.get(n, n)}: {style_text(raw, n)}" for n in list_fonts())
        await event.reply(out); return True

    if cmd == "setfont":
        if not arg: await event.reply(".setfont bold | normal"); return True
        f = arg.strip().lower()
        if f != "normal" and f not in list_fonts(): await event.reply("فونت ناشناخته؛ از .فونت متن لیست رو ببین."); return True
        set_pref(owner, msg_font=f); await event.reply(f"✅ فونت پیام‌ها: {_FN_FA.get(f, f)}"); return True

    if cmd == "نقل_قول" and arg.lower() in ("on", "off", "روشن", "خاموش"):
        new = arg.lower() in ("on", "روشن"); set_pref(owner, quote_mode=new)
        await event.reply(fancy("quote_on" if new else "quote_off")); return True

    if cmd == "react_info":
        await event.reply("ℹ️ واکنش خودکار از پنل: سوئیچ‌ها ← «واکنش به دشمنان/دوستان/رفیق‌ها»."); return True

    return await sys.modules["selfcmds2"].quick_fallback(event, owner, parts)


# ----------------------------------------------------------------- رفتارهای خودکار
async def style_outgoing(event, owner):
    p = get_prefs(owner)
    sig = get_setting(f"sig_{owner}") if sw(owner, "signature", 0) else ""
    if not (p["emoji_prefix"] or p["quote_mode"] or p["bold_mode"] or p["msg_font"] != "normal" or sig): return
    m = event.message
    if not m or m.media or m.fwd_from or m.via_bot_id or m.entities or not m.raw_text or len(m.raw_text) > 3500: return
    txt = m.raw_text
    typing_fx = p["msg_font"] == "typing"
    if p["msg_font"] != "normal": txt = style_text(txt, p["msg_font"])
    out = html.escape(txt)
    if p["emoji_prefix"]: out = f"{html.escape(p['emoji_prefix'])} {out}"
    if typing_fx:
        # کمتر از ۲۰۰ کاراکتر: حرف‌به‌حرف | بیشتر: کلمه‌به‌کلمه (با سقف تعداد ویرایش تا تلگرام FloodWait نده)
        import re as _re
        units = list(txt) if len(txt) < 200 else _re.findall(r"\S+\s*", txt)
        step = max(1, -(-len(units) // 18)); pre = (html.escape(p["emoji_prefix"]) + " ") if p["emoji_prefix"] else ""
        try:
            for i in range(step, len(units), step):
                await event.edit(pre + html.escape("".join(units[:i])) + "▌", parse_mode="html"); await asyncio.sleep(0.65)
        except Exception as e: log.debug(f"typing fx: {e}")
    if p["bold_mode"]: out = f"<b>{out}</b>"
    if sig: out += f"\n\n{html.escape(sig)}"
    if p["quote_mode"]:
        try: await event.edit(f"<blockquote>{out}</blockquote>", parse_mode="html"); return
        except Exception: pass
    try: await event.edit(out, parse_mode="html")
    except Exception as e: log.debug(f"style: {e}")


async def auto_seen(event, owner):
    key = "auto_seen_pv" if event.is_private else ("auto_seen_group" if event.is_group else "auto_seen_channel")
    if sw(owner, key, 0):
        try: await event.mark_read()
        except Exception: pass


async def react(event, owner, cat):
    if not sw(owner, f"react_{cat}", 0): return
    ems = [e.strip() for e in get_setting(f"react_{cat}_emojis").split(",") if e.strip()]
    if not ems: return
    try:
        await event.client(tlf.messages.SendReactionRequest(
            peer=await event.get_input_chat(), msg_id=event.id, reaction=[tlt.ReactionEmoji(emoticon=random.choice(ems))]))
    except Exception as e:
        log.debug(f"react: {e}")


async def reply_to_reply(event, owner):
    if not sw(owner, "reply_to_reply", 0): return False
    hit = bool(getattr(event.message, "mentioned", False))
    if not hit and event.is_reply:
        try:
            rep = await event.get_reply_message(); hit = bool(rep and rep.out)
        except Exception: pass
    if not hit or time.time() - last_reply.get(("rtr", owner, event.chat_id), 0) < 60: return False
    text = get_ar_setting(owner)["reply_reply_text"] or "چیزی نگفتی!"
    try:
        await asyncio.sleep(random.randint(1, 3)); await event.reply(text)
        last_reply[("rtr", owner, event.chat_id)] = time.time(); return True
    except Exception: return False


#@@MODULE selfcmds2
# -*- coding: utf-8 -*-
"""دستورهای تکمیلی سلف (v3.1): ترجمه، آب‌وهوا، ویکی، پاکسازی، مدیریت گروه، قفل پی‌وی، کلیپ‌بورد، ولت، تقویم و ..."""
import asyncio, html, io, json, os, random, re, sys, time, urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo as _ZI
from datetime import timezone as _tz, timedelta as _td
def ZoneInfo(key):
    """اگه دیتابیس منطقه‌ی زمانی روی گوشی/سرور نصب نبود (مثل پایدروید)، تهران رو با ساعت ثابت +۰۳:۳۰ می‌سازه"""
    try: return _ZI(key)
    except Exception:
        if key == "Asia/Tehran": return _tz(_td(hours=3, minutes=30), "Asia/Tehran")
        raise

C = None
CMDS = {}      # کلید نرمال‌شده → تابع


def bind(core):
    global C
    C = core
    g = globals()
    for k, v in vars(core).items():
        if not k.startswith("__") and k not in g:
            g[k] = v


def nz(s):
    s = (s or "").lower().replace("‌", " ").replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ه")
    s = s.replace("ئو", "یو").replace("أ", "ا").replace("إ", "ا")
    s = re.sub(r"[\u064B-\u065F]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def reg(*names):
    def deco(fn):
        for n in names: CMDS[nz(n)] = fn
        return fn
    return deco


def match(parts):
    for n in (4, 3, 2, 1):
        if len(parts) >= n:
            k = nz(" ".join(parts[:n]))
            if k in CMDS: return k, n
    return None


def esc(x): return html.escape(str(x if x is not None else "-"))


def dg(s): return (s or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


def fa(n): return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


async def say(ev, text):
    return await ev.reply(text, parse_mode="html")


async def err(ev, text):
    return await say(ev, f"⚠️ <b>خطا در اجرای دستور</b>\n{text}")


async def run(ev, owner, key, args):
    try:
        await CMDS[key](ev, owner, args)
        if getattr(ev, "_used", True) is False:          # دستور فقط فایل/رسانه فرستاده؛ پیام دستور پاک می‌شه
            try: await ev.delete()
            except Exception: pass
    except Exception as e:
        log.warning(f"cmd2 {key}: {type(e).__name__}: {e}")
        try: await err(ev, esc(f"{type(e).__name__}: {e}")[:300])
        except Exception: pass


# ----------------------------------------------------------------------------- ابزار شبکه
def _client():
    if C.httpx is None: raise RuntimeError("کتابخانه‌ی httpx نصب نیست (pip install httpx)")
    kw = dict(timeout=25, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
    px = getattr(C, "PROXY_URL", "") or None
    try: return C.httpx.AsyncClient(proxy=px, **kw)
    except TypeError: return C.httpx.AsyncClient(proxies=px, **kw)


async def http(method, url, **kw):
    async with _client() as cli:
        r = await cli.request(method, url, **kw)
        r.raise_for_status()
        return r


async def target(ev, a):
    """ریپلای ← آیدی/یوزرنیم ← خود پی‌وی. خروجی (id, entity)"""
    cl = ev.client
    try:
        if ev.reply_to_msg_id:
            rep = await ev.get_reply_message()
            return rep.sender_id, await rep.get_sender()
        if a:
            x = dg(a[0].strip())
            ent = await cl.get_entity(int(x) if x.lstrip("-").isdigit() else x)
            return ent.id, ent
        if ev.is_private:
            ent = await ev.get_chat(); return ent.id, ent
    except Exception as e:
        log.debug(f"target: {e}")
    return None, None


def mention(uid, ent=None):
    name = esc(getattr(ent, "first_name", None) or getattr(ent, "title", None) or uid)
    return f'<a href="tg://user?id={uid}">{name}</a>'


def uvars(uid, ent=None, chat=""):
    return dict(user=mention(uid, ent), name=esc(getattr(ent, "first_name", None) or uid), id=uid,
                username=("@" + ent.username) if getattr(ent, "username", None) else "-", chat=esc(chat))


def _sm():
    return sys.modules["selfcmds"]


# ============================================================================= عمومی
HTTP_ERR = {
    "400": ("درخواست نامعتبر", "ساختار درخواست ایراد دارد.", "آدرس و پارامترها را بررسی کنید."),
    "401": ("احراز هویت لازم است", "نام‌کاربری/توکن ارسال نشده یا اشتباه است.", "دوباره وارد شوید یا کلید را درست بدهید."),
    "403": ("دسترسی ممنوع", "سرور شما را می‌شناسد ولی اجازه‌ی دسترسی نداده؛ گاهی به‌خاطر IP یا کشور است.", "VPN را عوض کنید یا با دسترسی درست وارد شوید."),
    "404": ("پیدا نشد", "صفحه حذف شده یا آدرس اشتباه است.", "آدرس را دوباره بررسی کنید."),
    "405": ("متد مجاز نیست", "نوع درخواست (GET/POST) برای این آدرس پذیرفته نمی‌شود.", "نوع درخواست را درست کنید."),
    "408": ("پایان مهلت درخواست", "ارسال درخواست بیش از حد طول کشیده.", "اینترنت را بررسی و دوباره تلاش کنید."),
    "410": ("برای همیشه حذف شده", "منبع دیگر وجود ندارد.", "لینک جدید را پیدا کنید."),
    "413": ("حجم درخواست زیاد است", "فایل/داده‌ی ارسالی بزرگ‌تر از حد مجاز است.", "حجم را کم کنید."),
    "429": ("درخواست‌های زیاد", "در مدت کوتاه خیلی درخواست فرستاده‌اید (محدودیت نرخ).", "چند دقیقه صبر کنید."),
    "500": ("خطای داخلی سرور", "مشکل از سمت سایت است.", "کمی بعد دوباره امتحان کنید."),
    "502": ("دروازه‌ی نامناسب", "سرور واسط پاسخ معتبر نگرفته.", "کمی بعد تلاش کنید."),
    "503": ("سرویس در دسترس نیست", "سایت شلوغ است یا در تعمیر.", "بعداً دوباره امتحان کنید."),
    "504": ("پایان مهلت دروازه", "سرور واسط جواب نگرفته.", "بعداً تلاش کنید."),
    "520": ("خطای ناشناخته‌ی کلادفلر", "سرور مبدأ پاسخ نامعتبر داده.", "اگر صاحب سایت نیستید، بعداً تلاش کنید."),
    "521": ("سرور مبدأ خاموش است", "کلادفلر به سرور اصلی وصل نشد.", "منتظر روشن‌شدن سرور بمانید."),
    "522": ("اتصال به مبدأ منقضی شد", "سرور اصلی دیر جواب داد.", "بعداً امتحان کنید."),
    "523": ("مبدأ در دسترس نیست", "مسیر شبکه تا سرور اصلی قطع است.", "بعداً امتحان کنید."),
    "524": ("مهلت زمانی تمام شد", "سرور اصلی وصل شد ولی خیلی دیر پاسخ داد.", "بعداً تلاش کنید."),
    "525": ("خطای SSL", "هماهنگی SSL با سرور اصلی ناموفق بود.", "صاحب سایت باید گواهی را درست کند."),
    "526": ("گواهی SSL نامعتبر", "گواهی سرور اصلی معتبر نیست.", "صاحب سایت باید گواهی را اصلاح کند."),
    "1020": ("دسترسی رد شد (کلادفلر)", "قانون فایروال سایت، درخواست شما را مسدود کرده.", "VPN/IP را عوض کنید."),
    "1015": ("محدودیت نرخ (کلادفلر)", "تعداد درخواست‌ها بیش از حد بوده.", "مدتی صبر کنید."),
    "1010": ("امضای مرورگر مسدود شد", "سایت مرورگر/ابزار شما را ربات تشخیص داده.", "با مرورگر عادی وارد شوید."),
}


@reg("درباره خطا", "about error")
async def c_errinfo(ev, owner, a):
    k = dg(a[0]) if a else ""
    if k not in HTTP_ERR:
        await say(ev, "ℹ️ <b>راهنمای کدهای خطا</b>\nنمونه: <code>.درباره خطا 403</code>\nکدهای پشتیبانی‌شده:\n<code>" + " ".join(HTTP_ERR) + "</code>"); return
    t, c, s = HTTP_ERR[k]
    await say(ev, f"🌐 <b>خطای {k} — {t}</b>\n━━━━━━━━━━━━━━━\n📌 علت: {c}\n🛠 راه‌حل: {s}")


MAIL = "https://api.mail.tm"


async def _mail_login(owner):
    d = get_setting(f"mail_{owner}")
    if not d: return None, None
    j = json.loads(d)
    r = await http("POST", f"{MAIL}/token", json={"address": j["a"], "password": j["p"]})
    return j, r.json()["token"]


@reg("ساخت ایمیل فیک")
async def c_mail_new(ev, owner, a):
    dom = (await http("GET", f"{MAIL}/domains")).json()["hydra:member"][0]["domain"]
    name = re.sub(r"[^a-z0-9._]", "", (a[0].lower() if a else "")) or "q" + os.urandom(4).hex()
    addr, pwd = f"{name}@{dom}", os.urandom(6).hex()
    await http("POST", f"{MAIL}/accounts", json={"address": addr, "password": pwd})
    set_setting(f"mail_{owner}", json.dumps({"a": addr, "p": pwd}))
    await say(ev, f"📧 <b>ایمیل موقت ساخته شد</b>\n<code>{esc(addr)}</code>\nبرای دیدن نامه‌ها: <code>.صندوق ایمیل فیک</code>")


@reg("ایمیل فیک من")
async def c_mail_me(ev, owner, a):
    d = get_setting(f"mail_{owner}")
    await say(ev, f"📧 ایمیل شما: <code>{esc(json.loads(d)['a'])}</code>" if d else "ℹ️ هنوز ایمیلی نساخته‌اید: <code>.ساخت ایمیل فیک</code>")


@reg("صندوق ایمیل فیک")
async def c_mail_box(ev, owner, a):
    j, tok = await _mail_login(owner)
    if not j: await say(ev, "ℹ️ ابتدا ایمیل بسازید: <code>.ساخت ایمیل فیک</code>"); return
    H = {"Authorization": f"Bearer {tok}"}
    msgs = (await http("GET", f"{MAIL}/messages", headers=H)).json()["hydra:member"]
    if a and dg(a[0]).isdigit():
        i = int(dg(a[0])) - 1
        if not (0 <= i < len(msgs)): await say(ev, "❌ شماره‌ی نامه نامعتبر است."); return
        m = (await http("GET", f"{MAIL}/messages/{msgs[i]['id']}", headers=H)).json()
        await say(ev, f"✉️ <b>{esc(m.get('subject'))}</b>\nاز: {esc(m['from']['address'])}\n━━━━━━━━━━━━━━━\n{esc((m.get('text') or '')[:3000])}"); return
    if not msgs: await say(ev, f"📭 صندوق <code>{esc(j['a'])}</code> خالی است."); return
    await say(ev, f"📬 <b>صندوق ورودی</b> ({len(msgs)})\n" + "\n".join(f"{i}. {esc(m['from']['address'])} — {esc(m['subject'])[:50]}" for i, m in enumerate(msgs[:15], 1)) +
              "\n\nخواندن نامه: <code>.صندوق ایمیل فیک 1</code>")


# ============================================================================= ابزار
CLIP = lambda owner: json.loads(get_setting(f"clip_{owner}") or "[]")


@reg("کپی", "copy")
async def c_copy(ev, owner, a):
    if not ev.reply_to_msg_id: await say(ev, "ℹ️ روی پیام موردنظر ریپلای کنید و بنویسید: <code>.کپی</code>"); return
    rep = await ev.get_reply_message()
    lst = CLIP(owner); lst.insert(0, {"t": rep.raw_text or "", "c": ev.chat_id, "m": rep.id, "media": bool(rep.media)})
    set_setting(f"clip_{owner}", json.dumps(lst[:10], ensure_ascii=False))
    await say(ev, f"📋 <b>کپی شد</b> ({'رسانه' if rep.media else 'متن'})\nبرای ارسال: <code>.پیست</code> — فهرست: <code>.کلیپ</code>")


@reg("پیست", "paste")
async def c_paste(ev, owner, a):
    lst = CLIP(owner); n = int(dg(a[0])) if a and dg(a[0]).isdigit() else 1
    if not lst or not (1 <= n <= len(lst)): await say(ev, "ℹ️ موردی برای ارسال وجود ندارد؛ ابتدا <code>.کپی</code> بزنید."); return
    it = lst[n - 1]
    if it["media"]:
        m = await ev.client.get_messages(it["c"], ids=it["m"])
        await ev.client.send_message(ev.chat_id, m)
    else:
        await ev.client.send_message(ev.chat_id, it["t"])
    try: await ev.delete()
    except Exception: pass


@reg("کلیپ", "clip")
async def c_clip(ev, owner, a):
    lst = CLIP(owner)
    if a and a[0] == "پاک":
        if len(a) > 1 and dg(a[1]).isdigit() and 1 <= int(dg(a[1])) <= len(lst): lst.pop(int(dg(a[1])) - 1)
        else: lst = []
        set_setting(f"clip_{owner}", json.dumps(lst, ensure_ascii=False)); await say(ev, "🧹 کلیپ‌بورد به‌روزرسانی شد."); return
    await say(ev, "📋 <b>کلیپ‌بورد</b>\n" + ("\n".join(f"{i}. {'🖼' if x['media'] else '📝'} {esc((x['t'] or 'رسانه')[:40])}" for i, x in enumerate(lst, 1)) or "خالی است") +
              "\n\n<code>.پیست 2</code> ارسال | <code>.کلیپ پاک 2</code> حذف")


FN = ["علی", "محمد", "رضا", "حسین", "امیر", "سارا", "مریم", "زهرا", "نرگس", "مهدی", "پویا", "نیلوفر", "کیان", "آرین", "ملیکا"]
LN = ["احمدی", "رضایی", "محمدی", "حسینی", "کریمی", "موسوی", "جعفری", "قاسمی", "صادقی", "نوروزی", "رحیمی", "کاظمی"]
CT = ["تهران", "اصفهان", "شیراز", "تبریز", "مشهد", "کرج", "رشت", "اهواز", "یزد", "قم"]
ST = ["ولیعصر", "آزادی", "شریعتی", "بهار", "گلستان", "امام", "مطهری", "ملاصدرا"]


@reg("فیک", "fake")
async def c_fake(ev, owner, a):
    n = min(int(dg(a[0])), 5) if a and dg(a[0]).isdigit() else 1
    out = []
    for _ in range(n):
        f, l = random.choice(FN), random.choice(LN); u = "".join(random.choices("abcdefghjkmnpqrstuvwxyz", k=6)) + str(random.randint(10, 99))
        out.append(f"👤 {f} {l}\n📍 {random.choice(CT)}، خیابان {random.choice(ST)}، پلاک {random.randint(1, 120)}\n📞 09{random.randint(10, 39)}{random.randint(1000000, 9999999)}\n"
                   f"📧 {u}@example.com\n🆔 @{u}")
    await say(ev, "🎭 <b>هویت آزمایشی (فرضی)</b>\n━━━━━━━━━━━━━━━\n" + "\n\n".join(out) + "\n\nℹ️ فقط برای تست؛ اطلاعات تصادفی است.")


@reg("کیوآر", "qr")
async def c_qr(ev, owner, a):
    txt = " ".join(a)
    if not txt and ev.reply_to_msg_id: txt = (await ev.get_reply_message()).raw_text or ""
    if not txt: await say(ev, "ℹ️ متن یا لینک را بنویسید: <code>.کیوآر https://example.com</code>"); return
    r = await http("GET", "https://api.qrserver.com/v1/create-qr-code/", params={"size": "500x500", "format": "png", "data": txt})
    bio = io.BytesIO(r.content); bio.name = "qr.png"
    await ev.client.send_file(ev.chat_id, bio, caption=f"🔳 کد QR\n{txt[:100]}", reply_to=ev.reply_to_msg_id or None)
    try: await ev.delete()
    except Exception: pass


def _jmonth(jy, jm):
    g = datetime(jy + 621, 3, 1)
    for i in range(0, 470):
        d = g + timedelta(days=i)
        if ai_brain.g2j(d.year, d.month, d.day) == (jy, jm, 1): break
    else: return None, 0
    n = 0; x = d
    while ai_brain.g2j(x.year, x.month, x.day)[1] == jm: n += 1; x += timedelta(days=1)
    return d, n


@reg("تقویم", "calendar")
async def c_cal(ev, owner, a):
    n = datetime.now(ZoneInfo("Asia/Tehran")); jy, jm, jd = ai_brain.g2j(n.year, n.month, n.day)
    if a:
        w = a[0]
        if w in ("بعد", "next"): jm += 1
        elif w in ("قبل", "prev"): jm -= 1
        elif "/" in dg(w):
            try: jy, jm = [int(x) for x in dg(w).split("/")[:2]]
            except Exception: pass
        if jm > 12: jm, jy = 1, jy + 1
        if jm < 1: jm, jy = 12, jy - 1
    d, ln = _jmonth(jy, jm)
    if not d: await say(ev, "❌ تاریخ نامعتبر است."); return
    off = (d.weekday() + 2) % 7
    cells = ["  "] * off + [f"{i:2d}" for i in range(1, ln + 1)]
    rows = [" ".join(cells[i:i + 7]) for i in range(0, len(cells), 7)]
    today = f"\n📍 امروز: {fa(ai_brain.g2j(n.year, n.month, n.day)[2])} {ai_brain._JM[ai_brain.g2j(n.year, n.month, n.day)[1] - 1]}" if (jy, jm) == ai_brain.g2j(n.year, n.month, n.day)[:2] else ""
    await say(ev, f"📅 <b>{ai_brain._JM[jm - 1]} {fa(jy)}</b>  |  میلادی: {d.strftime('%Y/%m/%d')}\n<pre>ش  ی  د  س  چ  پ  ج\n" + "\n".join(rows) + f"</pre>{today}")


# ============================================================================= رسانه (انیمیشن متن)
async def _ed(ev, text):
    try: await ev.edit(text, parse_mode="html")
    except Exception as e:
        if "wait" in str(e).lower(): await asyncio.sleep(3)


@reg("تایپی", "typing")
async def a_type(ev, owner, a):
    t = " ".join(a)[:60] or "سلام"; st = max(1, len(t) // 10)
    for i in range(st, len(t) + st, st):
        await _ed(ev, esc(t[:i]) + "▌"); await asyncio.sleep(0.8)
    await _ed(ev, esc(t))


@reg("موجی", "wave")
async def a_wave(ev, owner, a):
    w = (" ".join(a)[:80] or "سلام دنیا").split()
    for i in range(len(w)):
        await _ed(ev, "🌊 " + " ".join(f"<b>{esc(x)}</b>" if j == i else esc(x) for j, x in enumerate(w))); await asyncio.sleep(0.8)
    await _ed(ev, " ".join(esc(x) for x in w))


@reg("قلبی", "hearts")
async def a_heart(ev, owner, a):
    t = esc(" ".join(a)[:60] or "عشق")
    for h in ["❤️", "🧡", "💛", "💚", "💙", "💜", "🤎", "🖤"]:
        await _ed(ev, f"{h} {t} {h}"); await asyncio.sleep(0.8)
    await _ed(ev, f"❤️ {t} ❤️")


@reg("ابشاری", "waterfall")
async def a_fall(ev, owner, a):
    w = (" ".join(a)[:80] or "سلام دنیا").split()
    for k in range(1, len(w) + 1):
        await _ed(ev, "💧 " + " ".join(esc(x) for x in w[:k]) + ("\n⬇️" if k < len(w) else "")); await asyncio.sleep(0.8)


@reg("save", "ذخیره")
async def c_save(ev, owner, a):
    if not ev.reply_to_msg_id: await say(ev, "ℹ️ روی پیام ریپلای کنید: <code>.save</code>"); return
    rep = await ev.get_reply_message()
    try: await ev.client.forward_messages("me", rep)
    except Exception:
        if rep.media:
            p = await rep.download_media(); await ev.client.send_file("me", p, caption=rep.raw_text or ""); os.remove(p)
        else: await ev.client.send_message("me", rep.raw_text or "—")
    await say(ev, "💾 پیام در «پیام‌های ذخیره‌شده» ذخیره شد.")


# ============================================================================= ترجمه / آنلاین
LANGS = {"translate": ("en", "انگلیسی"), "ترجمه": ("fa", "فارسی"), "arabic": ("ar", "عربی"), "turkish": ("tr", "ترکی"), "russian": ("ru", "روسی"),
         "chinese": ("zh-CN", "چینی"), "german": ("de", "آلمانی"), "french": ("fr", "فرانسوی"), "spanish": ("es", "اسپانیایی")}


async def gtr(text, lang):
    r = await http("GET", "https://translate.googleapis.com/translate_a/single",
                   params={"client": "gtx", "sl": "auto", "tl": lang, "dt": "t", "q": text})
    return "".join(x[0] for x in r.json()[0] if x[0])


def _mk_tr(code, name):
    async def fn(ev, owner, a):
        txt = " ".join(a)
        if not txt and ev.reply_to_msg_id: txt = (await ev.get_reply_message()).raw_text or ""
        if not txt: await say(ev, "ℹ️ متن را بنویسید یا روی پیام ریپلای کنید."); return
        res = await gtr(txt, code)
        await say(ev, f"🌐 <b>ترجمه به {name}</b>\n━━━━━━━━━━━━━━━\n{esc(res)}")
    return fn


for _k, (_c, _n) in LANGS.items(): CMDS[nz(_k)] = _mk_tr(_c, _n)


@reg("weather", "هوا")
async def c_weather(ev, owner, a):
    city = " ".join(a) or "tehran"
    j = (await http("GET", f"https://wttr.in/{urllib.parse.quote(city)}", params={"format": "j1", "lang": "fa"})).json()
    c = j["current_condition"][0]; desc = (c.get("lang_fa") or c.get("weatherDesc") or [{"value": "-"}])[0]["value"]
    await say(ev, f"🌤 <b>آب‌وهوای {esc(city)}</b>\n━━━━━━━━━━━━━━━\n🌡 دما: <b>{c['temp_C']}°C</b> (احساس: {c['FeelsLikeC']}°)\n☁️ وضعیت: {esc(desc)}\n"
                  f"💧 رطوبت: {c['humidity']}٪\n💨 باد: {c['windspeedKmph']} km/h")


@reg("wiki", "ویکی")
async def c_wiki(ev, owner, a):
    q = " ".join(a)
    if not q: await say(ev, "ℹ️ نمونه: <code>.wiki انیشتین</code>"); return
    s = (await http("GET", "https://fa.wikipedia.org/w/api.php", params={"action": "opensearch", "search": q, "limit": 1, "format": "json"})).json()
    if not s[1]: await say(ev, "❌ نتیجه‌ای پیدا نشد."); return
    j = (await http("GET", "https://fa.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(s[1][0].replace(" ", "_")))).json()
    await say(ev, f"📖 <b>{esc(j.get('title'))}</b>\n━━━━━━━━━━━━━━━\n{esc((j.get('extract') or '')[:1500])}\n\n🔗 {esc(j.get('content_urls', {}).get('desktop', {}).get('page', ''))}")


@reg("گیت یوزر", "github user")
async def c_ghu(ev, owner, a):
    if not a: await say(ev, "ℹ️ نمونه: <code>.گیت یوزر torvalds</code>"); return
    j = (await http("GET", f"https://api.github.com/users/{urllib.parse.quote(a[0])}")).json()
    await say(ev, f"🐙 <b>{esc(j.get('name') or j['login'])}</b> (@{esc(j['login'])})\n📝 {esc(j.get('bio'))}\n📦 مخزن‌ها: {j['public_repos']} | 👥 دنبال‌کننده: {j['followers']} | دنبال‌شونده: {j['following']}\n"
                  f"🏢 {esc(j.get('company'))} | 📍 {esc(j.get('location'))}\n📅 عضویت: {esc(j['created_at'][:10])}\n🔗 {esc(j['html_url'])}")


@reg("گیت دانلود", "گیت دانلود", "git dl")
async def c_ghd(ev, owner, a):
    m = re.search(r"([\w.-]+)/([\w.-]+)", " ".join(a).replace("https://github.com/", ""))
    if not m: await say(ev, "ℹ️ نمونه: <code>.گیت دانلود owner/repo</code>"); return
    o, r = m.group(1), m.group(2).removesuffix(".git")
    info = (await http("GET", f"https://api.github.com/repos/{o}/{r}")).json()
    if info.get("size", 0) > 90000: await say(ev, "❌ حجم مخزن بیش از ۹۰ مگابایت است."); return
    z = await http("GET", f"https://api.github.com/repos/{o}/{r}/zipball")
    bio = io.BytesIO(z.content); bio.name = f"{r}.zip"
    await ev.client.send_file(ev.chat_id, bio, caption=f"🐙 <b>{esc(info['full_name'])}</b> ⭐ {info['stargazers_count']}\n{esc(info.get('description'))}", parse_mode="html")


# ============================================================================= سرگرمی / بازی
@reg("joke", "جوک")
async def c_joke(ev, owner, a): await say(ev, "😂 " + esc(random.choice(ai_brain.JOKES)))


@reg("shans", "فال شانس")
async def c_shans(ev, owner, a): await say(ev, "🔮 <b>فال امروز</b>\n" + esc(random.choice(FORTUNES)))


@reg("rps", "سنگ کاغذ قیچی")
async def c_rps(ev, owner, a):
    m = {"سنگ": 0, "کاغذ": 1, "قیچی": 2}; ns = ["🪨 سنگ", "📄 کاغذ", "✂️ قیچی"]
    if not a or a[0] not in m: await say(ev, "ℹ️ نمونه: <code>.rps سنگ</code> (سنگ | کاغذ | قیچی)"); return
    p, b = m[a[0]], random.randint(0, 2)
    r = "🟢 شما بردید" if (p, b) in ((0, 2), (1, 0), (2, 1)) else ("⚪ مساوی" if p == b else "🔴 شما باختید")
    await say(ev, f"✊ <b>سنگ کاغذ قیچی</b>\nشما: {ns[p]}\nحریف: {ns[b]}\n{r}")


# ============================================================================= سرگرمی (دستورهای متنی بخش بازی‌ها)
_FALS = ["امروز یه خبر خوب از راه دوری می‌رسه 🌟", "کاری رو که عقب انداختی همین امروز شروع کن؛ نتیجه‌ش شیرینه 🍯", "یه دوست قدیمی بهت پیام می‌ده 💌",
         "پول یا فرصتی غیرمنتظره در راهه 💰", "صبور باش؛ گره‌ای که داری باز می‌شه 🔓", "امروز زیاد خرج نکن، فردا بهش نیاز داری 🧧",
         "عشق یا دوستی تازه‌ای نزدیکه ❤️", "به حرف دلت گوش بده، درست می‌گه 🧭", "یه سفر کوتاه حالت رو خوب می‌کنه 🚗", "از یه اشتباه قدیمی چیز بزرگی یاد می‌گیری 📚",
         "امروز شانس با توئه؛ ریسک کوچیک بکن 🍀", "کسی پشت سرت خوب حرف می‌زنه 😉", "استراحت کن؛ انرژی‌ت داره تموم می‌شه 🔋", "یه هدیه‌ی کوچیک در انتظارته 🎁"]
_TRUTH = ["آخرین دروغی که گفتی چی بود؟", "بزرگ‌ترین ترست چیه؟", "اگه می‌تونستی یه چیز از گذشته‌ت رو عوض کنی چی بود؟", "از کی خوشت میاد؟ (اسم نگو، فقط ویژگی‌ش)",
          "خجالت‌آورترین لحظه‌ی زندگیت؟", "آخرین باری که گریه کردی کی بود و چرا؟", "یه راز کوچیک بگو که کسی نمی‌دونه 🤫", "بدترین هدیه‌ای که گرفتی چی بود؟"]
_DARE = ["یه ویس ۱۰ ثانیه‌ای آواز بخون 🎤", "آخرین عکس گالریت رو بفرست 📸", "تا ۵ دقیقه فقط با ایموجی حرف بزن 😜", "به سومین نفر لیست چت‌هات بگو «دوستت دارم» 😅",
         "اسم بامزه‌ترین نفر مخاطبینت رو بگو", "یه جوک بگو که همه بخندن", "۱۰ تا شنا برو و ویدیو بفرست 💪", "استیکر دلخواهت رو بفرست و دلیلش رو بگو"]
_FACTS = ["عسل هیچ‌وقت خراب نمی‌شه؛ عسل ۳۰۰۰ ساله هم خوردنیه 🍯", "قلب میگوی دریایی توی سرشه 🦐", "اختاپوس سه تا قلب داره 🐙",
          "موزها کمی پرتوزا هستن (پتاسیم) 🍌", "در ونوس هر روز از هر سالش طولانی‌تره ♀️", "زرافه‌ها تارهای صوتی ندارن 🦒", "ایران قدیمی‌ترین سرزمین قنات‌داره 💧",
          "نور خورشید حدود ۸ دقیقه تا زمین راه داره ☀️", "گربه‌ها بیش از ۱۰۰ صدا درمیارن 🐱", "مغز انسان حدود ۲۰٪ انرژی بدن رو مصرف می‌کنه 🧠"]
_MOVIES = [("The Shawshank Redemption", "1994", "درام"), ("The Godfather", "1972", "جنایی"), ("The Dark Knight", "2008", "اکشن"), ("Pulp Fiction", "1994", "جنایی"),
           ("Forrest Gump", "1994", "درام"), ("Inception", "2010", "علمی‌تخیلی"), ("Fight Club", "1999", "درام"), ("The Matrix", "1999", "علمی‌تخیلی"),
           ("Interstellar", "2014", "علمی‌تخیلی"), ("Gladiator", "2000", "تاریخی"), ("Se7en", "1995", "هیجانی"), ("Whiplash", "2014", "موسیقی"),
           ("A Separation (جدایی نادر از سیمین)", "2011", "درام ایرانی"), ("The Salesman (فروشنده)", "2016", "درام ایرانی"), ("Parasite", "2019", "هیجانی"),
           ("Spirited Away", "2001", "انیمیشن"), ("The Lion King", "1994", "انیمیشن"), ("Coco", "2017", "انیمیشن"), ("Back to the Future", "1985", "کمدی علمی‌تخیلی"),
           ("Léon: The Professional", "1994", "اکشن")]

@reg("fal", "فال")
async def c_fal(ev, owner, a): await say(ev, "🔮 <b>فال امروز تو</b>\n" + esc(random.choice(_FALS)))

@reg("fun", "جرئت حقیقت", "جرات حقیقت")
async def c_fun(ev, owner, a):
    t = random.choice(["حقیقت", "جرئت"]); await say(ev, f"🎭 <b>{t}</b>\n" + esc(random.choice(_TRUTH if t == "حقیقت" else _DARE)))

@reg("fun2", "دانستنی")
async def c_fun2(ev, owner, a): await say(ev, "💡 <b>می‌دونستی؟</b>\n" + esc(random.choice(_FACTS)))

@reg("topmovies", "فیلم برتر", "فیلم های برتر")
async def c_topmovies(ev, owner, a):
    await say(ev, "🎬 <b>فیلم‌های برتر</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(f"{i}. {esc(n)} ({y}) — {g}" for i, (n, y, g) in enumerate(_MOVIES[:15], 1)))

@reg("movie", "فیلم")
async def c_movie(ev, owner, a):
    n, y, g = random.choice(_MOVIES); await say(ev, f"🍿 <b>پیشنهاد امشب</b>\n🎬 {esc(n)} ({y})\n🎭 ژانر: {g}")

@reg("توپ جادویی", "8ball")
async def c_8ball(ev, owner, a): await say(ev, "🎱 " + random.choice(["بله ✅", "نه ❌", "شاید 🤔", "قطعاً! 💯", "بعداً بپرس ⏳", "بعید می‌دونم 😅"]))

@reg("گردونه")
async def c_wheel(ev, owner, a):
    e, m = random.choice(WHEEL); await say(ev, f"🎡 <b>گردونه</b>: {e} (×{m})")

@reg("کارت")
async def c_cards(ev, owner, a):
    e, m = random.choice(CARDS); await say(ev, f"🃏 <b>کارت</b>: {e} (×{m})")

@reg("شیر یا خط", "شیرخط", "سکه")
async def c_coin(ev, owner, a): await say(ev, f"🪙 <b>{random.choice(['شیر', 'خط'])}</b>")

@reg("حدس")
async def c_guess(ev, owner, a):
    n = random.randint(1, 10)
    try: g = int(dg(a[0]))
    except Exception: await say(ev, "🔢 یه عدد ۱ تا ۱۰ حدس بزن: <code>.حدس 5</code>"); return
    await say(ev, f"🎉 <b>درست حدس زدی!</b> عدد {n} بود." if g == n else f"❌ نه! عدد <b>{n}</b> بود.")

@reg("سرگرمی", "بازی ها")
async def c_funlist(ev, owner, a):
    await say(ev, "🎮 <b>دستورهای سرگرمی</b>\n━━━━━━━━━━━━━━━\n<code>.تاس</code> <code>.دارت</code> <code>.بسکتبال</code> <code>.فوتبال</code> <code>.بولینگ</code> <code>.اسلات</code>\n"
              "<code>.جوک</code> <code>.فال</code> <code>.فال شانس</code> <code>.جرئت حقیقت</code> <code>.دانستنی</code>\n<code>.شیر یا خط</code> <code>.توپ جادویی</code> <code>.گردونه</code> <code>.کارت</code> <code>.حدس 5</code>\n"
              "<code>.rps سنگ</code> <code>.فیلم</code> <code>.فیلم برتر</code>\n❌⭕ <code>.دوز</code> — بازی دونفره/با ربات\n🎰 <code>.شرطبندی 100</code>")

@reg("dooz", "دوز")
async def c_dooz(ev, owner, a):
    q = "dooz" + (" robot" if a and nz(a[0]) in ("robot", "ربات") else "")
    ok, er = await sys.modules["selfcmds"].open_inline(ev, q)
    if not ok:
        await say(ev, "⚠️ دوز باز نشد.\n🔎 علت: <code>" + esc(er[:200]) + "</code>\n✅ توی @BotFather برای ربات /setinline بزن.")


# ============================================================================= دانلودر، رسانه، رمز و گاوصندوق، ابزارهای مفید
import base64, shutil, tempfile, secrets, string, hashlib


def _tmpdir(): return tempfile.mkdtemp(prefix="qoq_")
def _rm(d): shutil.rmtree(d, ignore_errors=True)
def _ffmpeg(): return shutil.which("ffmpeg")


async def _run_proc(*cmd, timeout=240):
    p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try: await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        p.kill(); raise RuntimeError("زمان اجرا تمام شد")
    return p.returncode


async def _need_reply_media(ev, say_fn=None):
    if not ev.reply_to_msg_id: await say(ev, "ℹ️ روی یک پیام (عکس/ویدیو/صدا) ریپلای کنید."); return None
    rp = await ev.get_reply_message()
    if not rp or not rp.media: await say(ev, "ℹ️ پیام ریپلای‌شده فایل ندارد."); return None
    return rp


async def _need_ff(ev):
    if _ffmpeg(): return True
    await say(ev, "⚠️ این دستور به <b>ffmpeg</b> نیاز دارد که روی این دستگاه نصب نیست.\nروی سرور/لینوکس: <code>apt install ffmpeg</code> — روی پایدروید معمولاً ممکن نیست.")
    return False


def _pil():
    try:
        from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont, ImageOps
        return Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont, ImageOps
    except Exception: return None


# ---------------------------------------------------------------- دانلودر
_URL = re.compile(r"https?://\S+")


def _ydl_sync(q, audio, outdir):
    import yt_dlp
    o = {"outtmpl": os.path.join(outdir, "%(title).70s.%(ext)s"), "quiet": True, "no_warnings": True, "noplaylist": True,
         "max_filesize": 48 * 1024 * 1024, "default_search": "ytsearch1", "socket_timeout": 20, "retries": 2,
         "format": "bestaudio[ext=m4a]/bestaudio/best" if audio else "best[ext=mp4][filesize<48M]/best[ext=mp4]/best"}
    if C.PROXY_URL: o["proxy"] = C.PROXY_URL
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(q, download=True)
        if info.get("entries"): info = info["entries"][0]
        return y.prepare_filename(info), info.get("title") or "", info.get("uploader") or ""


async def _download(ev, owner, q, audio):
    d = _tmpdir()
    try:
        await say(ev, "⏳ در حال دانلود… (ممکن است چند دقیقه طول بکشد)")
        m = _URL.search(q)
        try: import yt_dlp  # noqa
        except Exception:
            if m and re.search(r"\.(mp4|mp3|jpg|jpeg|png|gif|pdf|zip|ogg|m4a|webm)(\?|$)", m.group(0), re.I):
                r = await http("GET", m.group(0))
                if len(r.content) > 48 * 1024 * 1024: await say(ev, "❌ حجم فایل بیشتر از ۴۸ مگابایت است."); return
                path = os.path.join(d, os.path.basename(m.group(0).split("?")[0]) or "file"); open(path, "wb").write(r.content); title = os.path.basename(path); up = ""
            else:
                await say(ev, "⚠️ برای دانلود از یوتیوب/اینستاگرام/تیک‌تاک… کتابخانه‌ی <b>yt-dlp</b> لازم است:\n<code>pip install yt-dlp</code>\n(لینک مستقیم فایل بدون آن هم کار می‌کند)"); return
        else:
            loop = asyncio.get_running_loop()
            path, title, up = await asyncio.wait_for(loop.run_in_executor(None, _ydl_sync, q, audio, d), 420)
        if not os.path.exists(path):
            fl = os.listdir(d)
            if not fl: await say(ev, "❌ فایلی دانلود نشد."); return
            path = os.path.join(d, fl[0])
        if os.path.getsize(path) > 48 * 1024 * 1024: await say(ev, "❌ فایل از ۴۸ مگابایت بزرگ‌تر است."); return
        await ev.client.send_file(ev.chat_id, path, caption=f"🎬 {title}\n{up}"[:900], supports_streaming=True)
        await say(ev, f"✅ ارسال شد: {esc(title[:80])}")
    except asyncio.TimeoutError: await say(ev, "⏱ دانلود بیش از حد طول کشید و متوقف شد.")
    except Exception as e: await say(ev, f"❌ دانلود ناموفق بود (ممکن است لینک خصوصی/مسدود باشد یا نیاز به فیلترشکن باشد).\n<code>{esc(str(e)[:200])}</code>")
    finally: _rm(d)


@reg("dl", "دانلود")
async def c_dl(ev, owner, a):
    q = " ".join(a)
    if not q and ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); q = (rp.raw_text or "") if rp else ""
    if not _URL.search(q): await say(ev, "ℹ️ لینک را بدهید: <code>.dl لینک</code> (یوتیوب، اینستاگرام، تیک‌تاک، توییتر و …)"); return
    await _download(ev, owner, _URL.search(q).group(0), False)


@reg("music", "موزیک", "آهنگ")
async def c_music(ev, owner, a):
    q = " ".join(a)
    if not q: await say(ev, "ℹ️ نام آهنگ یا لینک: <code>.music نام آهنگ</code>"); return
    await _download(ev, owner, q, True)


# ---------------------------------------------------------------- رسانه (Pillow / ffmpeg)
async def _get_media(ev):
    rp = await _need_reply_media(ev)
    if not rp: return None, None, None
    d = _tmpdir(); path = await rp.download_media(file=d + "/")
    return rp, path, d


@reg("tophoto", "تبدیل به عکس")
async def c_tophoto(ev, owner, a):
    P = _pil()
    if not P: await say(ev, "⚠️ کتابخانه‌ی Pillow لازم است: <code>pip install pillow</code>"); return
    rp, path, d = await _get_media(ev)
    if not path: return
    try:
        out = os.path.join(d, "p.png"); P[0].open(path).convert("RGBA").save(out); await ev.client.send_file(ev.chat_id, out); await say(ev, "✅ تبدیل شد.")
    finally: _rm(d)


@reg("عکس به pdf", "عکس به پی دی اف")
async def c_img2pdf(ev, owner, a):
    P = _pil()
    if not P: await say(ev, "⚠️ کتابخانه‌ی Pillow لازم است: <code>pip install pillow</code>"); return
    rp, path, d = await _get_media(ev)
    if not path: return
    try:
        out = os.path.join(d, "photo.pdf"); P[0].open(path).convert("RGB").save(out, "PDF"); await ev.client.send_file(ev.chat_id, out); await say(ev, "✅ PDF ساخته شد.")
    finally: _rm(d)


@reg("فیلتر")
async def c_filter(ev, owner, a):
    P = _pil(); names = "سیاه‌سفید، قدیمی، تار، شارپ، گرم، سرد، معکوس، کنتراست، روشن"
    if not P: await say(ev, "⚠️ کتابخانه‌ی Pillow لازم است: <code>pip install pillow</code>"); return
    f = nz(a[0]) if a else ""
    if f not in ("سیاه سفید", "سیاهسفید", "bw", "قدیمی", "sepia", "تار", "blur", "شارپ", "گرم", "سرد", "معکوس", "کنتراست", "روشن"):
        await say(ev, f"🎨 فیلتر را بنویسید (با ریپلای روی عکس):\n<code>.فیلتر قدیمی</code>\n{names}"); return
    rp, path, d = await _get_media(ev)
    if not path: return
    Image, IF, IE, ID, IFo, IO = P
    try:
        im = Image.open(path).convert("RGB")
        if f in ("سیاه سفید", "سیاهسفید", "bw"): im = IO.grayscale(im).convert("RGB")
        elif f in ("قدیمی", "sepia"):
            g = IO.grayscale(im); im = IO.colorize(g, "#2b1a0a", "#f1e2c4")
        elif f in ("تار", "blur"): im = im.filter(IF.GaussianBlur(4))
        elif f == "شارپ": im = im.filter(IF.SHARPEN).filter(IF.SHARPEN)
        elif f == "گرم": r, g_, b = im.split(); im = Image.merge("RGB", (r.point(lambda x: min(255, x + 25)), g_, b.point(lambda x: max(0, x - 20))))
        elif f == "سرد": r, g_, b = im.split(); im = Image.merge("RGB", (r.point(lambda x: max(0, x - 20)), g_, b.point(lambda x: min(255, x + 25))))
        elif f == "معکوس": im = IO.invert(im)
        elif f == "کنتراست": im = IE.Contrast(im).enhance(1.5)
        elif f == "روشن": im = IE.Brightness(im).enhance(1.3)
        out = os.path.join(d, "f.jpg"); im.save(out, quality=92); await ev.client.send_file(ev.chat_id, out); await say(ev, f"✅ فیلتر «{esc(f)}» اعمال شد.")
    finally: _rm(d)


@reg("واترمارک")
async def c_wm(ev, owner, a):
    P = _pil()
    if not P: await say(ev, "⚠️ کتابخانه‌ی Pillow لازم است: <code>pip install pillow</code>"); return
    txt = " ".join(a)
    if not txt: await say(ev, "ℹ️ با ریپلای روی عکس: <code>.واترمارک متن شما</code> (برای متن فارسی بهتر است انگلیسی بنویسید)"); return
    rp, path, d = await _get_media(ev)
    if not path: return
    Image, IF, IE, ID, IFo, IO = P
    try:
        im = Image.open(path).convert("RGBA"); lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); dr = ID.Draw(lay)
        try: fnt = IFo.load_default(size=max(14, im.size[0] // 18))
        except TypeError: fnt = IFo.load_default()
        box = dr.textbbox((0, 0), txt, font=fnt); w, h = box[2] - box[0], box[3] - box[1]
        dr.text((im.size[0] - w - 16, im.size[1] - h - 16), txt, font=fnt, fill=(255, 255, 255, 170))
        out = os.path.join(d, "w.png"); Image.alpha_composite(im, lay).convert("RGB").save(out); await ev.client.send_file(ev.chat_id, out); await say(ev, "✅ واترمارک زده شد.")
    finally: _rm(d)


@reg("لوگو")
async def c_logo(ev, owner, a):
    P = _pil()
    if not P: await say(ev, "⚠️ کتابخانه‌ی Pillow لازم است: <code>pip install pillow</code>"); return
    txt = " ".join(a)
    if not txt: await say(ev, "ℹ️ <code>.لوگو Qoqnoos</code> (حروف انگلیسی بهتر نمایش داده می‌شود)"); return
    Image, IF, IE, ID, IFo, IO = P; d = _tmpdir()
    try:
        W = 900; im = Image.new("RGB", (W, 400)); px = im.load(); c1, c2 = [tuple(random.randint(20, 200) for _ in range(3)) for _ in range(2)]
        for x in range(W):
            t = x / W; col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
            for y in range(400): px[x, y] = col
        dr = ID.Draw(im)
        try: fnt = IFo.load_default(size=130)
        except TypeError: fnt = IFo.load_default()
        box = dr.textbbox((0, 0), txt, font=fnt); dr.text(((W - (box[2] - box[0])) / 2, (400 - (box[3] - box[1])) / 2 - 10), txt, font=fnt, fill="white", stroke_width=4, stroke_fill=(0, 0, 0))
        out = os.path.join(d, "logo.png"); im.save(out); await ev.client.send_file(ev.chat_id, out); await say(ev, "✅ لوگو ساخته شد.")
    finally: _rm(d)


async def _ff_convert(ev, args_fn, ext, send_kw, ok_text):
    if not await _need_ff(ev): return
    rp, path, d = await _get_media(ev)
    if not path: return
    try:
        out = os.path.join(d, "out." + ext); rc = await _run_proc("ffmpeg", "-y", "-i", path, *args_fn, out)
        if rc != 0 or not os.path.exists(out): await say(ev, "❌ تبدیل ناموفق بود (فرمت فایل پشتیبانی نمی‌شود)."); return
        await ev.client.send_file(ev.chat_id, out, **send_kw); await say(ev, ok_text)
    finally: _rm(d)


@reg("تبدیل به گیف", "گیف")
async def c_togif(ev, owner, a):
    try:
        from telethon.tl.types import DocumentAttributeAnimated
        kw = {"attributes": [DocumentAttributeAnimated()]}
    except Exception: kw = {}
    await _ff_convert(ev, ["-an", "-vf", "scale='min(480,iw)':-2", "-movflags", "+faststart", "-pix_fmt", "yuv420p", "-t", "15"], "mp4", kw, "✅ به گیف تبدیل شد.")


@reg("تبدیل به ویس")
async def c_tovoice(ev, owner, a): await _ff_convert(ev, ["-vn", "-c:a", "libopus", "-b:a", "48k"], "ogg", {"voice_note": True}, "✅ به ویس تبدیل شد.")


@reg("تبدیل به اهنگ", "تبدیل به آهنگ")
async def c_tomusic(ev, owner, a): await _ff_convert(ev, ["-vn", "-c:a", "libmp3lame", "-b:a", "128k"], "mp3", {}, "✅ به فایل آهنگ تبدیل شد.")


@reg("گرد")
async def c_round(ev, owner, a):
    await _ff_convert(ev, ["-vf", "crop='min(iw,ih)':'min(iw,ih)',scale=384:384", "-t", "60", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"], "mp4", {"video_note": True}, "✅ به ویدیومسیج دایره‌ای تبدیل شد.")


@reg("مربع")
async def c_square(ev, owner, a):
    rp, path, d = await _get_media(ev)
    if not path: return
    try: await ev.client.send_file(ev.chat_id, path, video_note=False, supports_streaming=True); await say(ev, "✅ به ویدیوی معمولی تبدیل شد.")
    finally: _rm(d)


@reg("گفتار", "tts")
async def c_tts(ev, owner, a):
    txt = " ".join(a)
    if not txt and ev.reply_to_msg_id: rp = await ev.get_reply_message(); txt = (rp.raw_text or "") if rp else ""
    if not txt: await say(ev, "ℹ️ <code>.گفتار سلام دنیا</code> یا ریپلای روی یک متن"); return
    d = _tmpdir()
    try:
        data = b""
        for i in range(0, min(len(txt), 600), 180):
            r = await http("GET", "https://translate.google.com/translate_tts", params={"ie": "UTF-8", "q": txt[i:i + 180], "tl": "fa", "client": "tw-ob"}, headers={"User-Agent": "Mozilla/5.0"})
            data += r.content
        p = os.path.join(d, "speech.mp3"); open(p, "wb").write(data)
        await ev.client.send_file(ev.chat_id, p, voice_note=False); await say(ev, "✅ گفتار ساخته شد.")
    finally: _rm(d)


def _docx_bytes(text):
    import zipfile
    body = "".join(f'<w:p><w:pPr><w:bidi/></w:pPr><w:r><w:rPr><w:rtl/></w:rPr><w:t xml:space="preserve">{html.escape(l)}</w:t></w:r></w:p>' for l in text.split("\n"))
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>'
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", doc)
    return bio.getvalue()


@reg("متن به ورد")
async def c_txt2word(ev, owner, a):
    txt = " ".join(a)
    if not txt and ev.reply_to_msg_id: rp = await ev.get_reply_message(); txt = (rp.raw_text or "") if rp else ""
    if not txt: await say(ev, "ℹ️ <code>.متن به ورد متن شما</code> یا ریپلای روی یک متن"); return
    f = io.BytesIO(_docx_bytes(txt)); f.name = "qoqnoos.docx"; await ev.client.send_file(ev.chat_id, f, force_document=True); await say(ev, "✅ فایل ورد ساخته شد.")


@reg("اسکن")
async def c_scan(ev, owner, a):
    rp, path, d = await _get_media(ev)
    if not path: return
    try:
        try:
            import cv2
            val, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(path))
        except ImportError: await say(ev, "⚠️ برای خواندن QR کتابخانه‌ی <b>opencv-python</b> لازم است (<code>pip install opencv-python-headless</code>)."); return
        await say(ev, f"🔍 <b>نتیجه‌ی اسکن</b>\n<code>{esc(val)}</code>" if val else "❌ کد QR قابل‌خواندن پیدا نشد.")
    finally: _rm(d)


@reg("متن عکس", "ocr")
async def c_ocr(ev, owner, a):
    rp, path, d = await _get_media(ev)
    if not path: return
    try:
        try:
            import pytesseract
            from PIL import Image
            t = pytesseract.image_to_string(Image.open(path), lang="fas+eng").strip()
        except Exception as e: await say(ev, f"⚠️ OCR به <b>pytesseract</b> و برنامه‌ی tesseract (با زبان فارسی) نیاز دارد.\n<code>{esc(str(e)[:120])}</code>"); return
        await say(ev, f"📝 <b>متن عکس</b>\n{esc(t[:3500])}" if t else "❌ متنی پیدا نشد.")
    finally: _rm(d)


# ---------------------------------------------------------------- قیمت، خبر، ولت
@reg("قیمت", "price")
async def c_price(ev, owner, a):
    ids = {"btc": "bitcoin", "eth": "ethereum", "ton": "the-open-network", "trx": "tron", "sol": "solana", "doge": "dogecoin", "usdt": "tether", "bnb": "binancecoin"}
    want = [ids.get(x.lower()) for x in a if x.lower() in ids] or ["bitcoin", "ethereum", "the-open-network", "tron", "solana", "dogecoin"]
    j = (await http("GET", "https://api.coingecko.com/api/v3/simple/price", params={"ids": ",".join(want), "vs_currencies": "usd", "include_24hr_change": "true"})).json()
    nm = {v: k.upper() for k, v in ids.items()}
    L = ["💰 <b>قیمت لحظه‌ای ارز دیجیتال</b>", "━━━━━━━━━━━━━━━"]
    for k in want:
        if k in j: ch = j[k].get("usd_24h_change") or 0; L.append(f"{'🟢' if ch >= 0 else '🔴'} {nm.get(k, k)}: <b>${j[k]['usd']:,}</b> ({ch:+.1f}٪)")
    await say(ev, "\n".join(L) + "\n\nمنبع: CoinGecko (دلار). نمونه: <code>.قیمت btc eth</code>")


@reg("news", "اخبار")
async def c_news(ev, owner, a):
    r = await http("GET", "https://www.isna.ir/rss", headers={"User-Agent": "Mozilla/5.0"})
    items = re.findall(r"<item>.*?<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>.*?<link>(.*?)</link>", r.text, re.S)[:10]
    if not items: await say(ev, "❌ خبری دریافت نشد."); return
    await say(ev, "📰 <b>ده خبر مهم</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(f'{i}. <a href="{esc(l.strip())}">{esc(t.strip())}</a>' for i, (t, l) in enumerate(items, 1)))


@reg("چک ولت", "ولت")
async def c_checkwallet(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.چک ولت آدرس_TON</code>"); return
    j = (await http("GET", "https://toncenter.com/api/v2/getAddressBalance", params={"address": a[0]})).json()
    if not j.get("ok"): await say(ev, "❌ آدرس نامعتبر است."); return
    await say(ev, f"💎 <b>موجودی ولت TON</b>\n<code>{esc(a[0])}</code>\n💰 <b>{int(j['result']) / 1e9:,.4f}</b> TON")


# ---------------------------------------------------------------- رمز و گاوصندوق (رمزنگاری‌شده)
def _strength(p):
    sc = (len(p) >= 8) + (len(p) >= 12) + (len(p) >= 16) + bool(re.search(r"[a-z]", p)) + bool(re.search(r"[A-Z]", p)) + bool(re.search(r"\d", p)) + bool(re.search(r"[^\w]", p))
    return sc, ("🔴 ضعیف" if sc <= 3 else "🟠 متوسط" if sc <= 5 else "🟢 قوی" if sc == 6 else "💪 عالی")


def gen_password(n=16, symbols=True):
    pool = string.ascii_letters + string.digits + ("!@#$%^&*-_=+?" if symbols else "")
    while True:
        p = "".join(secrets.choice(pool) for _ in range(n))
        if re.search(r"[a-z]", p) and re.search(r"[A-Z]", p) and re.search(r"\d", p) and (not symbols or re.search(r"[^\w]", p)): return p


@reg("رمز", "password", "پسورد")
async def c_pass(ev, owner, a):
    n = 16; sym = True
    for w in a:
        x = dg(w)
        if x.isdigit(): n = max(8, min(64, int(x)))
        elif nz(w) in ("ساده", "simple"): sym = False
    p = gen_password(n, sym); sc, lb = _strength(p)
    await say(ev, f"🔐 <b>رمز قوی ساخته شد</b>\n<code>{esc(p)}</code>\n{lb} ({n} کاراکتر)\n⚠️ این پیام را بعد از کپی حذف کنید.")


@reg("قدرت رمز")
async def c_passcheck(ev, owner, a):
    p = " ".join(a)
    if not p: await say(ev, "ℹ️ <code>.قدرت رمز رمز_شما</code>"); return
    sc, lb = _strength(p)
    tips = [t for ok, t in ((len(p) >= 12, "حداقل ۱۲ کاراکتر"), (re.search(r"[A-Z]", p), "حرف بزرگ"), (re.search(r"\d", p), "عدد"), (re.search(r"[^\w]", p), "نماد (!@#)")) if not ok]
    await say(ev, f"🔎 <b>قدرت رمز</b>: {lb} ({sc}/7)" + (("\n💡 پیشنهاد: " + "، ".join(tips)) if tips else "") + "\n⚠️ پیام را حذف کنید.")
    try: await asyncio.sleep(8); await ev.delete()
    except Exception: pass


def _vault_init():
    C.dbq("CREATE TABLE IF NOT EXISTS vault_meta (owner_id INTEGER PRIMARY KEY, salt BLOB, ver BLOB)")
    C.dbq("CREATE TABLE IF NOT EXISTS vault (owner_id INTEGER, name TEXT, blob TEXT, ts REAL, PRIMARY KEY(owner_id,name))")


def _vkey(owner, master, create=False):
    _vault_init(); r = C.one("SELECT salt,ver FROM vault_meta WHERE owner_id=?", (owner,))
    if not r:
        if not create: return None
        salt = os.urandom(16); k = hashlib.pbkdf2_hmac("sha256", master.encode(), salt, 150000, 32)
        C.dbq("INSERT INTO vault_meta VALUES (?,?,?)", (owner, salt, hmac.new(k, b"qoq-ok", "sha256").digest())); return k
    k = hashlib.pbkdf2_hmac("sha256", master.encode(), r[0], 150000, 32)
    return k if hmac.compare_digest(hmac.new(k, b"qoq-ok", "sha256").digest(), r[1]) else None


def _stream(k, nonce, n):
    out = b""; i = 0
    while len(out) < n: out += hmac.new(k, nonce + i.to_bytes(4, "big"), "sha256").digest(); i += 1
    return out[:n]


def _enc(k, text):
    raw = text.encode(); nonce = os.urandom(16); ct = bytes(x ^ y for x, y in zip(raw, _stream(k, nonce, len(raw))))
    return base64.b64encode(nonce + hmac.new(k, nonce + ct, "sha256").digest() + ct).decode()


def _dec(k, blob):
    b = base64.b64decode(blob); nonce, tag, ct = b[:16], b[16:48], b[48:]
    if not hmac.compare_digest(tag, hmac.new(k, nonce + ct, "sha256").digest()): raise ValueError("bad")
    return bytes(x ^ y for x, y in zip(ct, _stream(k, nonce, len(ct)))).decode()


import hmac


async def _vault_cleanup(ev, sec=30):
    await asyncio.sleep(sec)
    try: await ev.delete()
    except Exception: pass


@reg("گاوصندوق تنظیم", "گاوصندوق")
async def c_vault_set(ev, owner, a):
    _vault_init()
    if not a:
        await say(ev, "🔐 <b>گاوصندوق رمزنگاری‌شده</b>\n1) <code>.گاوصندوق تنظیم رمز_اصلی</code> (فقط یک‌بار)\n2) <code>.ذخیره رمز سایت یوزر رمز رمز_اصلی</code>\n3) <code>.نمایش رمز سایت رمز_اصلی</code>\n4) <code>.لیست رمزها</code> / <code>.حذف رمز سایت</code>\n"
                    "🔒 داده‌ها با رمز اصلی شما رمزنگاری می‌شوند؛ رمز اصلی هیچ‌جا ذخیره نمی‌شود و فراموش‌کردنش قابل‌بازیابی نیست.\n💡 بهتر است در «پیام‌های ذخیره‌شده» استفاده کنید."); return
    if a[0] == "تنظیم": a = a[1:]
    if not a or len(" ".join(a)) < 6: await say(ev, "❌ رمز اصلی باید حداقل ۶ کاراکتر باشد."); return
    if C.one("SELECT 1 FROM vault_meta WHERE owner_id=?", (owner,)): await say(ev, "ℹ️ گاوصندوق قبلاً ساخته شده است."); return
    _vkey(owner, " ".join(a), True); await say(ev, "✅ گاوصندوق ساخته شد. رمز اصلی را جایی امن یادداشت کنید.")


@reg("ذخیره رمز")
async def c_vault_save(ev, owner, a):
    if len(a) < 4: await say(ev, "ℹ️ <code>.ذخیره رمز نام_سایت یوزر رمز رمز_اصلی</code>"); return
    k = _vkey(owner, a[-1])
    if not k: await say(ev, "❌ رمز اصلی اشتباه است یا گاوصندوق ساخته نشده (<code>.گاوصندوق</code>)."); return
    C.dbq("INSERT OR REPLACE INTO vault VALUES (?,?,?,?)", (owner, a[0].lower(), _enc(k, json.dumps({"u": a[1], "p": " ".join(a[2:-1])})), time.time()))
    await say(ev, f"✅ اطلاعات «{esc(a[0])}» رمزنگاری و ذخیره شد.")


@reg("نمایش رمز")
async def c_vault_show(ev, owner, a):
    if len(a) < 2: await say(ev, "ℹ️ <code>.نمایش رمز نام_سایت رمز_اصلی</code>"); return
    k = _vkey(owner, a[-1])
    if not k: await say(ev, "❌ رمز اصلی اشتباه است."); return
    r = C.one("SELECT blob FROM vault WHERE owner_id=? AND name=?", (owner, a[0].lower()))
    if not r: await say(ev, "❌ موردی با این نام نیست."); return
    d = json.loads(_dec(k, r[0]))
    await say(ev, f"🔑 <b>{esc(a[0])}</b>\n👤 <code>{esc(d['u'])}</code>\n🔐 <code>{esc(d['p'])}</code>\n⏳ این پیام تا ۳۰ ثانیه‌ی دیگر خودکار حذف می‌شود.")
    asyncio.create_task(_vault_cleanup(ev))


@reg("لیست رمزها")
async def c_vault_list(ev, owner, a):
    _vault_init(); rows = C.all_("SELECT name FROM vault WHERE owner_id=? ORDER BY name", (owner,))
    await say(ev, "🔐 <b>گاوصندوق</b>\n" + ("\n".join(f"• {esc(r[0])}" for r in rows) if rows else "خالی است."))


@reg("حذف رمز")
async def c_vault_del(ev, owner, a):
    _vault_init()
    if not a: await say(ev, "ℹ️ <code>.حذف رمز نام_سایت</code>"); return
    C.dbq("DELETE FROM vault WHERE owner_id=? AND name=?", (owner, a[0].lower())); await say(ev, "🗑 حذف شد.")


# ---------------------------------------------------------------- یادآور و زمان‌بندی
_UN = {"s": 1, "sec": 1, "ثانیه": 1, "m": 60, "min": 60, "دقیقه": 60, "h": 3600, "ساعت": 3600, "d": 86400, "روز": 86400}


def _secs(a):
    """('30m'|'30 دقیقه') → (ثانیه، تعداد توکن مصرف‌شده)"""
    if not a: return None, 0
    m = re.match(r"^(\d+)([a-zآ-ی]+)$", dg(a[0]).lower())
    if m and m.group(2) in _UN: return int(m.group(1)) * _UN[m.group(2)], 1
    if len(a) > 1 and dg(a[0]).isdigit() and a[1].lower() in _UN: return int(dg(a[0])) * _UN[a[1].lower()], 2
    return None, 0


def _tehran(): return C._tehran_tz()


def _add_rem(owner, chat, text, ts, kind):
    C.dbq("INSERT INTO reminders (owner,chat,text,ts,kind) VALUES (?,?,?,?,?)", (owner, chat, text, ts, kind))
    return C.one("SELECT MAX(id) FROM reminders")[0]


@reg("یادآور", "remind")
async def c_remind(ev, owner, a):
    sec, n = _secs(a)
    if not sec: await say(ev, "ℹ️ <code>.یادآور 30m خرید نان</code> یا <code>.یادآور 2 ساعت جلسه</code> (s/m/h/d، ثانیه/دقیقه/ساعت/روز)"); return
    txt = " ".join(a[n:]) or "⏰ زمان یادآوری است"
    rid = _add_rem(owner, 0, f"⏰ <b>یادآوری</b>\n{esc(txt)}", time.time() + sec, "remind"); await say(ev, f"✅ یادآور #{rid} تنظیم شد: {fa(sec // 60) if sec >= 60 else fa(sec)} {'دقیقه' if sec >= 60 else 'ثانیه'} دیگر (در پیام‌های ذخیره‌شده).")


@reg("تایمر", "timer")
async def c_timer(ev, owner, a):
    sec, n = _secs(a)
    if not sec: await say(ev, "ℹ️ <code>.تایمر 5m</code>"); return
    rid = _add_rem(owner, ev.chat_id, "⏰ <b>تایمر تمام شد!</b>", time.time() + sec, "send"); await say(ev, f"⏱ تایمر #{rid} شروع شد.")


@reg("زمانبندی")
async def c_schedule(ev, owner, a):
    if len(a) < 2 or not re.match(r"^\d{1,2}[:٫]\d{2}$", dg(a[0])): await say(ev, "ℹ️ ارسال متن در ساعت مشخص (همین چت): <code>.زمانبندی 18:30 متن پیام</code>"); return
    h, m = map(int, re.split(r"[:٫]", dg(a[0]))); now = datetime.now(_tehran()); t = now.replace(hour=h % 24, minute=m % 60, second=0, microsecond=0)
    if t <= now: t += timedelta(days=1)
    rid = _add_rem(owner, ev.chat_id, " ".join(a[1:]), t.timestamp(), "send"); await say(ev, f"✅ پیام #{rid} در {t.strftime('%Y/%m/%d %H:%M')} (به وقت تهران) ارسال می‌شود.")


@reg("شمارش معکوس")
async def c_countdown(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.شمارش معکوس 2027/1/1</code>"); return
    y, m, d = map(int, re.split(r"[/\-.]", dg(a[0]))[:3])
    if y < 1700: y, m, d = j2g(y, m, d)
    diff = datetime(y, m, d, tzinfo=_tehran()) - datetime.now(_tehran()); s = int(diff.total_seconds())
    await say(ev, f"⏳ <b>{fa(abs(s) // 86400)}</b> روز و <b>{fa(abs(s) % 86400 // 3600)}</b> ساعت " + ("مانده است." if s > 0 else "گذشته است."))


@reg("لیست یادآورها")
async def c_remlist(ev, owner, a):
    rows = C.all_("SELECT id,ts,kind,text FROM reminders WHERE owner=? ORDER BY ts LIMIT 20", (owner,))
    await say(ev, "📋 <b>یادآورها و زمان‌بندی‌ها</b>\n" + ("\n".join(f"#{r[0]} — {datetime.fromtimestamp(r[1], _tehran()).strftime('%m/%d %H:%M')} — {esc(re.sub('<[^>]+>', '', r[3])[:40])}" for r in rows) if rows else "موردی نیست."))


@reg("حذف یادآور")
async def c_remdel(ev, owner, a):
    if not a or not dg(a[0]).isdigit(): await say(ev, "ℹ️ <code>.حذف یادآور 3</code>"); return
    C.dbq("DELETE FROM reminders WHERE owner=? AND id=?", (owner, int(dg(a[0])))); await say(ev, "🗑 حذف شد.")


# ---------------------------------------------------------------- تاریخ، واحد، محاسبات
def g2j(gy, gm, gd):
    gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600: jy = 979; gy -= 1600
    else: jy = 0; gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + gdm[gm - 1]
    jy += 33 * (days // 12053); days %= 12053; jy += 4 * (days // 1461); days %= 1461
    if days > 365: jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186: return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def j2g(jy, jm, jd):
    if jy > 979: gy = 1600; jy -= 979
    else: gy = 621
    days = 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + 78 + jd + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30 + 186))
    gy += 400 * (days // 146097); days %= 146097
    if days > 36524:
        days -= 1; gy += 100 * (days // 36524); days %= 36524
        if days >= 365: days += 1
    gy += 4 * (days // 1461); days %= 1461
    if days > 365: gy += (days - 1) // 365; days = (days - 1) % 365
    gd = days + 1; leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    sal = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]; gm = 0
    while gm < 13 and gd > sal[gm]: gd -= sal[gm]; gm += 1
    return gy, gm, gd


@reg("تبدیل تاریخ")
async def c_datecv(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.تبدیل تاریخ 1405/9/28</code> یا <code>.تبدیل تاریخ 2026/12/19</code>"); return
    y, m, d = map(int, re.split(r"[/\-.]", dg(a[0]))[:3])
    await say(ev, (f"📅 شمسی {y}/{m:02d}/{d:02d} = میلادی <b>{'%d/%02d/%02d' % j2g(y, m, d)}</b>" if y < 1700 else f"📅 میلادی {y}/{m:02d}/{d:02d} = شمسی <b>{'%d/%02d/%02d' % g2j(y, m, d)}</b>"))


@reg("سن")
async def c_age(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.سن 1375/5/12</code> (شمسی) یا <code>.سن 1996/8/3</code>"); return
    y, m, d = map(int, re.split(r"[/\-.]", dg(a[0]))[:3])
    gy, gm, gd = j2g(y, m, d) if y < 1700 else (y, m, d); b = datetime(gy, gm, gd); n = datetime.now()
    yrs = n.year - b.year - ((n.month, n.day) < (b.month, b.day)); days = (n - b).days
    nb = b.replace(year=n.year) if (b.month, b.day) >= (n.month, n.day) else b.replace(year=n.year + 1)
    await say(ev, f"🎂 <b>سن شما</b>\n{fa(yrs)} سال | {fa(days)} روز | {fa(days * 24)} ساعت\n🎉 تا تولد بعدی: {fa((nb - n).days)} روز")


@reg("درصد")
async def c_percent(ev, owner, a):
    n = [float(dg(x)) for x in a if re.match(r"^[\d.]+$", dg(x))]
    if len(n) < 2: await say(ev, "ℹ️ <code>.درصد 20 از 150</code> ← ۲۰٪ از ۱۵۰\n<code>.درصد 30 150</code> ← ۳۰ چند درصد ۱۵۰ است"); return
    if any(nz(x) == "از" for x in a): await say(ev, f"🧮 {n[0]:g}٪ از {n[1]:g} = <b>{n[0] * n[1] / 100:g}</b>")
    else: await say(ev, f"🧮 {n[0]:g} برابر <b>{n[0] / n[1] * 100:.2f}٪</b> از {n[1]:g} است")


_UNITS = {"m": ("l", 1), "km": ("l", 1000), "cm": ("l", .01), "mm": ("l", .001), "mi": ("l", 1609.344), "ft": ("l", .3048), "in": ("l", .0254), "yd": ("l", .9144),
          "kg": ("w", 1), "g": ("w", .001), "lb": ("w", .45359237), "oz": ("w", .0283495), "b": ("d", 1), "kb": ("d", 1024), "mb": ("d", 1024 ** 2), "gb": ("d", 1024 ** 3), "tb": ("d", 1024 ** 4),
          "s": ("t", 1), "min": ("t", 60), "h": ("t", 3600), "d": ("t", 86400), "c": ("T", 0), "f": ("T", 0), "k": ("T", 0)}


@reg("تبدیل واحد")
async def c_unit(ev, owner, a):
    if len(a) < 3: await say(ev, "ℹ️ <code>.تبدیل واحد 10 km mi</code>\nواحدها: m km cm mm mi ft in yd | kg g lb oz | b kb mb gb tb | s min h d | c f k"); return
    v = float(dg(a[0])); u1, u2 = a[1].lower(), a[2].lower()
    if u1 not in _UNITS or u2 not in _UNITS or _UNITS[u1][0] != _UNITS[u2][0]: await say(ev, "❌ واحد نامعتبر یا ناهمسان."); return
    if _UNITS[u1][0] == "T":
        k = v if u1 == "k" else (v + 273.15 if u1 == "c" else (v - 32) * 5 / 9 + 273.15); r = k if u2 == "k" else (k - 273.15 if u2 == "c" else (k - 273.15) * 9 / 5 + 32)
    else: r = v * _UNITS[u1][1] / _UNITS[u2][1]
    await say(ev, f"🔁 {v:g} {u1} = <b>{r:,.6g}</b> {u2}")


@reg("انتخاب")
async def c_choose(ev, owner, a):
    if len(a) < 2: await say(ev, "ℹ️ <code>.انتخاب پیتزا برگر ساندویچ</code>"); return
    await say(ev, f"🎯 انتخاب من: <b>{esc(random.choice(a))}</b>")


@reg("رندوم", "random")
async def c_rand(ev, owner, a):
    n = [int(dg(x)) for x in a if dg(x).lstrip("-").isdigit()]; lo, hi = (n + [1, 100])[:2] if len(n) >= 2 else (1, n[0] if n else 100)
    await say(ev, f"🎲 عدد تصادفی بین {lo} و {hi}: <b>{random.randint(min(lo, hi), max(lo, hi))}</b>")


async def _txt_arg(ev, a):
    if a: return " ".join(a)
    if ev.reply_to_msg_id: rp = await ev.get_reply_message(); return (rp.raw_text or "") if rp else ""
    return ""


@reg("استخراج لینک")
async def c_links(ev, owner, a):
    L = list(dict.fromkeys(_URL.findall(await _txt_arg(ev, a))))
    await say(ev, "🔗 <b>لینک‌ها</b>\n" + "\n".join(esc(x) for x in L[:30]) if L else "❌ لینکی پیدا نشد (روی یک پیام ریپلای کنید).")


@reg("شمارش کلمه")
async def c_wc(ev, owner, a):
    t = await _txt_arg(ev, a)
    if not t: await say(ev, "ℹ️ متن بدهید یا ریپلای کنید."); return
    await say(ev, f"🔢 کاراکتر: <b>{fa(len(t))}</b> | کلمه: <b>{fa(len(t.split()))}</b> | خط: <b>{fa(len(t.splitlines()))}</b>")


@reg("معکوس")
async def c_rev(ev, owner, a):
    t = await _txt_arg(ev, a); await say(ev, esc(t[::-1]) if t else "ℹ️ متن بدهید.")


@reg("بزرگ")
async def c_upper(ev, owner, a):
    t = await _txt_arg(ev, a); await say(ev, esc(t.upper()) if t else "ℹ️ متن بدهید.")


@reg("کوچک")
async def c_lower(ev, owner, a):
    t = await _txt_arg(ev, a); await say(ev, esc(t.lower()) if t else "ℹ️ متن بدهید.")


@reg("ip", "آی پی")
async def c_ip(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.ip 8.8.8.8</code>"); return
    j = (await http("GET", f"http://ip-api.com/json/{urllib.parse.quote(a[0])}", params={"lang": "fa"})).json()
    if j.get("status") != "success": await say(ev, "❌ آی‌پی/دامنه نامعتبر است."); return
    await say(ev, f"🌐 <b>{esc(j['query'])}</b>\n📍 {esc(j.get('country'))} — {esc(j.get('regionName'))} — {esc(j.get('city'))}\n🏢 {esc(j.get('isp'))}\n🕐 {esc(j.get('timezone'))}")


@reg("dns")
async def c_dns(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.dns example.com</code>"); return
    import socket
    loop = asyncio.get_running_loop(); r = await loop.run_in_executor(None, lambda: socket.getaddrinfo(a[0], None))
    await say(ev, f"🔎 <b>{esc(a[0])}</b>\n" + "\n".join(f"• <code>{esc(x)}</code>" for x in dict.fromkeys(i[4][0] for i in r)))


@reg("وضعیت سایت")
async def c_site(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.وضعیت سایت example.com</code>"); return
    u = a[0] if a[0].startswith("http") else "https://" + a[0]; t0 = time.time()
    try:
        async with _client() as cli: r = await cli.get(u, timeout=15)
        await say(ev, f"{'🟢' if r.status_code < 400 else '🟠'} <b>{esc(u)}</b>\nوضعیت: {r.status_code} | زمان پاسخ: {int((time.time() - t0) * 1000)}ms")
    except Exception as e: await say(ev, f"🔴 <b>{esc(u)}</b> در دسترس نیست\n<code>{esc(str(e)[:120])}</code>")


@reg("offline", "آفلاین")
async def c_offline(ev, owner, a):
    lo = C.last_out.get(owner, 0); m = C.get_int("assist_offline_min", 10); ago = int(time.time() - lo) if lo else None
    st = "آنلاین/فعال" if lo and ago < m * 60 else "آفلاین (دستیار آماده)"
    await say(ev, f"🔌 <b>تشخیص آفلاین</b>\nوضعیت فعلی: {st}\nآخرین فعالیت دستی شما: {('%d دقیقه پیش' % (ago // 60)) if ago is not None else 'ثبت نشده'}\nآستانه: {m} دقیقه | دستیار: {'🟢 روشن' if C.sw(owner, 'assistant', 0) else '🔴 خاموش'}")


# ---------------------------------------------------------------- چت و گروه
@reg("آمار چت")
async def c_chatstats(ev, owner, a):
    cnt = {}; media = 0; tot = 0
    async for m in ev.client.iter_messages(ev.chat_id, limit=1000):
        tot += 1; cnt[m.sender_id] = cnt.get(m.sender_id, 0) + 1; media += 1 if m.media else 0
    top = sorted(cnt.items(), key=lambda x: -x[1])[:5]; L = []
    for u, n in top:
        try: nm = (await ev.client.get_entity(u)).first_name
        except Exception: nm = str(u)
        L.append(f"• {esc(nm)}: {fa(n)}")
    await say(ev, f"📊 <b>آمار {fa(tot)} پیام آخر</b>\n🖼 رسانه: {fa(media)}\n🏆 فعال‌ترین‌ها:\n" + "\n".join(L))


@reg("فعال ترین ها", "فعال ترین")
async def c_topactive(ev, owner, a): await c_chatstats(ev, owner, a)


@reg("لیست ادمین ها")
async def c_admins(ev, owner, a):
    from telethon.tl.types import ChannelParticipantsAdmins
    L = []
    async for u in ev.client.iter_participants(ev.chat_id, filter=ChannelParticipantsAdmins):
        L.append(f"• {esc((u.first_name or '') + ' ' + (u.last_name or ''))}" + (f" (@{esc(u.username)})" if u.username else ""))
    await say(ev, f"👮 <b>ادمین‌ها ({fa(len(L))})</b>\n" + "\n".join(L[:50]))


@reg("قرعه کشی", "قرعه")
async def c_lottery(ev, owner, a):
    n = int(dg(a[0])) if a and dg(a[0]).isdigit() else 1; seen = {}
    async for m in ev.client.iter_messages(ev.chat_id, limit=400):
        if m.sender_id and not m.out: seen[m.sender_id] = m
    if not seen: await say(ev, "❌ شرکت‌کننده‌ای پیدا نشد (اعضای فعال ۴۰۰ پیام اخیر)."); return
    L = []
    for u in random.sample(list(seen), min(n, len(seen))):
        try: e = await ev.client.get_entity(u); L.append(f'🎉 <a href="tg://user?id={u}">{esc(e.first_name)}</a>')
        except Exception: L.append(f"🎉 {u}")
    await say(ev, f"🎁 <b>قرعه‌کشی</b> (از {fa(len(seen))} عضو فعال)\n" + "\n".join(L))


@reg("نظرسنجی", "poll")
async def c_poll(ev, owner, a):
    parts = [x.strip() for x in " ".join(a).split("|") if x.strip()]
    if len(parts) < 3: await say(ev, "ℹ️ <code>.نظرسنجی سوال | گزینه ۱ | گزینه ۲ | گزینه ۳</code>"); return
    from telethon.tl import types as tt
    try:
        tw = lambda x: tt.TextWithEntities(x, [])
        poll = tt.Poll(id=random.randrange(1 << 30), question=tw(parts[0]), answers=[tt.PollAnswer(tw(o), bytes([i])) for i, o in enumerate(parts[1:11])])
    except Exception: poll = tt.Poll(id=random.randrange(1 << 30), question=parts[0], answers=[tt.PollAnswer(o, bytes([i])) for i, o in enumerate(parts[1:11])])
    await ev.client.send_message(ev.chat_id, file=tt.InputMediaPoll(poll=poll)); await say(ev, "✅ نظرسنجی ارسال شد.")


async def _purge_kind(ev, flt, name):
    ids = []
    async for m in ev.client.iter_messages(ev.chat_id, limit=3000, filter=flt): ids.append(m.id)
    n = 0
    for i in range(0, len(ids), 100):
        try: await ev.client.delete_messages(ev.chat_id, ids[i:i + 100]); n += len(ids[i:i + 100])
        except Exception: pass
    await say(ev, f"🧹 {fa(n)} {name} پاک شد (از {fa(len(ids))} مورد).")


def _purge_reg():
    from telethon.tl import types as tt
    for nm, flt, lab in (("پاکسازی گیف ها", tt.InputMessagesFilterGif, "گیف"), ("پاکسازی ویدئو ها", tt.InputMessagesFilterVideo, "ویدیو"),
                         ("پاکسازی عکس ها", tt.InputMessagesFilterPhotos, "عکس"), ("پاکسازی ویس ها", tt.InputMessagesFilterVoice, "ویس"),
                         ("پاکسازی فایل ها", tt.InputMessagesFilterDocument, "فایل"), ("پاکسازی ویدئو نوت ها", tt.InputMessagesFilterRoundVideo, "ویدیو نوت")):
        def mk(flt=flt, lab=lab):
            async def f(ev, owner, a): await _purge_kind(ev, flt(), lab)
            return f
        CMDS[nz(nm)] = mk()
try: _purge_reg()
except Exception: pass


@reg("دریافت کامنت ها")
async def c_comments(ev, owner, a):
    if not ev.reply_to_msg_id: await say(ev, "ℹ️ روی یک پست کانال (در گروه بحث) ریپلای کنید."); return
    rp = await ev.get_reply_message(); L = []
    async for m in ev.client.iter_messages(ev.chat_id, reply_to=rp.id, limit=1000):
        L.append(f"[{m.date:%Y-%m-%d %H:%M}] {m.sender_id}: {m.raw_text or '(رسانه)'}")
    if not L: await say(ev, "❌ کامنتی پیدا نشد."); return
    f = io.BytesIO("\n".join(reversed(L)).encode()); f.name = "comments.txt"; await ev.client.send_file(ev.chat_id, f); await say(ev, f"✅ {fa(len(L))} کامنت استخراج شد.")


# ---------------------------------------------------------------- کانال زمان‌بندی
@reg("تنظیم کانال زمانبندی")
async def c_chan_set(ev, owner, a):
    if not a: await say(ev, "ℹ️ <code>.تنظیم کانال زمانبندی @channel</code>"); return
    e = await ev.client.get_entity(a[0]); C.set_setting(f"schan_{owner}", str(e.id)); await say(ev, f"✅ کانال «{esc(getattr(e, 'title', a[0]))}» ثبت شد.")


@reg("تنظیم فوتر کانال")
async def c_chan_footer(ev, owner, a):
    C.set_setting(f"sfoot_{owner}", " ".join(a)); await say(ev, "✅ فوتر ثبت شد." if a else "🗑 فوتر پاک شد.")


@reg("autofooter", "فوتر خودکار")
async def c_autofooter(ev, owner, a):
    on = bool(a) and nz(a[0]) in ("on", "روشن", "1"); C.set_setting(f"sfoot_on_{owner}", "1" if on else "0"); await say(ev, f"✅ فوتر خودکار {'روشن' if on else 'خاموش'} شد.")


@reg("زمانبندی کانال")
async def c_chan_sched(ev, owner, a):
    if not ev.reply_to_msg_id or not a or not re.match(r"^\d{1,2}:\d{2}$", dg(a[0])) : await say(ev, "ℹ️ روی پست ریپلای کنید: <code>.زمانبندی کانال 18:30</code>"); return
    ch = C.get_setting(f"schan_{owner}")
    if not ch: await say(ev, "❌ ابتدا کانال را ثبت کنید: <code>.تنظیم کانال زمانبندی @channel</code>"); return
    h, m = map(int, dg(a[0]).split(":")); now = datetime.now(_tehran()); t = now.replace(hour=h % 24, minute=m % 60, second=0, microsecond=0)
    if t <= now: t += timedelta(days=1)
    rid = _add_rem(owner, int(ch), json.dumps({"src": ev.chat_id, "id": ev.reply_to_msg_id}), t.timestamp(), "chan"); await say(ev, f"✅ پست #{rid} در {t.strftime('%m/%d %H:%M')} در کانال منتشر می‌شود.")


# ---------------------------------------------------------------- قفل عنوان / عکس / سنجاق گروه
def _locks(owner): return json.loads(C.get_setting(f"clocks_{owner}") or "{}")


async def _set_lock(ev, owner, key):
    L = _locks(owner); c = L.setdefault(str(ev.chat_id), {}); c[key] = not c.get(key, False)
    if c[key] and key == "title": c["title_val"] = getattr(await ev.get_chat(), "title", "")
    if c[key] and key == "photo":
        p = os.path.join(tempfile.gettempdir(), f"qoq_lock_{owner}_{abs(ev.chat_id)}.jpg"); r = await ev.client.download_profile_photo(ev.chat_id, file=p)
        c["photo_path"] = r or ""
    C.set_setting(f"clocks_{owner}", json.dumps(L)); return c[key]


@reg("قفل عنوان")
async def c_lock_title(ev, owner, a): on = await _set_lock(ev, owner, "title"); await say(ev, f"🔒 قفل عنوان {'<b>روشن</b> شد؛ هر تغییر نام برگردانده می‌شود.' if on else '<b>خاموش</b> شد.'}\n(سلف شما باید ادمین گروه باشد)")


@reg("قفل عکس چت")
async def c_lock_photo(ev, owner, a): on = await _set_lock(ev, owner, "photo"); await say(ev, f"🔒 قفل عکس گروه {'<b>روشن</b> شد.' if on else '<b>خاموش</b> شد.'}\n(سلف شما باید ادمین گروه باشد)")


@reg("قفل سنجاق")
async def c_lock_pin(ev, owner, a): on = await _set_lock(ev, owner, "pin"); await say(ev, f"🔒 قفل سنجاق {'<b>روشن</b> شد؛ هر سنجاق جدید برداشته می‌شود.' if on else '<b>خاموش</b> شد.'}\n(سلف شما باید ادمین گروه باشد)")


@reg("قفل ها")
async def c_locks(ev, owner, a):
    c = _locks(owner).get(str(ev.chat_id), {}); y = lambda k: "🔒 روشن" if c.get(k) else "🔓 خاموش"
    await say(ev, f"🛡 <b>قفل‌های این گروه</b>\nعنوان: {y('title')}\nعکس: {y('photo')}\nسنجاق: {y('pin')}")


async def chat_action_lock(event, owner):
    """هندلر ChatAction — فراخوانی از setup_self_handlers"""
    c = _locks(owner).get(str(event.chat_id))
    if not c: return
    me = await event.client.get_me()
    if getattr(event, "user_id", None) == me.id: return
    try:
        if c.get("title") and event.new_title and c.get("title_val") and event.new_title != c["title_val"]: await event.client(C.tlf.channels.EditTitleRequest(event.chat_id, c["title_val"]))
        elif c.get("pin") and getattr(event, "new_pin", False): await event.client.unpin_message(event.chat_id)
        elif c.get("photo") and getattr(event, "new_photo", False) and c.get("photo_path") and os.path.exists(c["photo_path"]):
            from telethon.tl import types as tt
            up = await event.client.upload_file(c["photo_path"]); await event.client(C.tlf.channels.EditPhotoRequest(event.chat_id, tt.InputChatUploadedPhoto(up)))
    except Exception as e: log.warning(f"chat lock: {e}")


# ---------------------------------------------------------------- گروه گزارشات و ضدحذف
@reg("گروه گزارشات", "ساخت گروه گزارشات")
async def c_report_group(ev, owner, a):
    gid, topics = C.report_group(owner)
    if gid and not (a and nz(a[0]) in ("جدید", "بازسازی")):
        await say(ev, f"📋 گروه گزارشات از قبل ساخته شده است ({len(topics)} تاپیک).\nبرای ساخت دوباره: <code>.گروه گزارشات جدید</code>\nمدیریت: <code>.گزارشات</code>"); return
    await say(ev, "⏳ در حال ساخت گروه گزارشات…")
    cl = ev.client; forum = True
    try: r = await cl(C.tlf.channels.CreateChannelRequest(title="📋 گزارشات ققنوس", about="گزارش‌های خودکار سلف ققنوس", megagroup=True, forum=True))
    except TypeError:
        forum = False; r = await cl(C.tlf.channels.CreateChannelRequest(title="📋 گزارشات ققنوس", about="گزارش‌های خودکار سلف ققنوس", megagroup=True))
    except Exception as e: await err(ev, esc(str(e)[:200])); return
    chat = r.chats[0]; cid = int("-100" + str(chat.id)); topics = {}
    if forum:
        for k, lab in C.REPORT_KINDS:
            try:
                rr = await cl(C.tlf.channels.CreateForumTopicRequest(channel=chat, title=lab, random_id=random.randrange(1 << 62)))
                for u in getattr(rr, "updates", []):
                    m = getattr(u, "message", None)
                    if m is not None and getattr(m, "id", None): topics[k] = m.id; break
                await asyncio.sleep(0.6)
            except Exception as e:
                C.log.warning(f"topic {k}: {e}"); break
    C.dbq("INSERT OR REPLACE INTO report_groups VALUES (?,?,?)", (owner, cid, json.dumps(topics)))
    note = "با تاپیک‌های جدا" if topics else "(تاپیک‌ها ساخته نشد؛ همه‌ی گزارش‌ها در یک گروه می‌آیند)"
    await say(ev, f"✅ گروه «📋 گزارشات ققنوس» ساخته شد {note}.\nگزارش‌ها از این پس خودکار ارسال می‌شود.\nروشن/خاموش‌کردن هر نوع: <code>.گزارشات</code> یا پنل ← سوئیچ قابلیت‌ها.")
    try: await cl.send_message(cid, "✅ <b>گروه گزارشات فعال شد.</b>", parse_mode="html", reply_to=topics.get("error"))
    except Exception: pass


@reg("گزارشات اینجا", "گروه گزارشات اینجا", "ثبت گزارشات", "گزارش اینجا")
async def c_report_here(ev, owner, a):
    """هر گروه/چت موجود را به‌عنوان مقصد گزارش‌ها ثبت می‌کند (بدون ساخت گروه جدید)"""
    if ev.is_private: await say(ev, "ℹ️ این دستور را داخل «گروه» بنویسید (نه پی‌وی)."); return
    cl = ev.client; cid = ev.chat_id; topics = {}
    try: chat = await ev.get_chat()
    except Exception: chat = None
    if chat is not None and getattr(chat, "forum", False) and not (a and nz(a[0]) in ("ساده", "بدون تاپیک")):
        for k, lab in C.REPORT_KINDS:
            try:
                rr = await cl(C.tlf.channels.CreateForumTopicRequest(channel=chat, title=lab, random_id=random.randrange(1 << 62)))
                for u in getattr(rr, "updates", []):
                    m = getattr(u, "message", None)
                    if m is not None and getattr(m, "id", None): topics[k] = m.id; break
                await asyncio.sleep(0.6)
            except Exception as e:
                C.log.warning(f"topic {k}: {e}"); break
    C.dbq("INSERT OR REPLACE INTO report_groups VALUES (?,?,?)", (owner, cid, json.dumps(topics)))
    note = f"با {len(topics)} تاپیک جدا" if topics else "(همه‌ی گزارش‌ها در همین گروه، بدون تاپیک)"
    await say(ev, f"✅ این گروه به‌عنوان <b>گروه گزارشات</b> ثبت شد {note}.\nمدیریت هر نوع گزارش: <code>.گزارشات</code>")
    try: await cl.send_message(cid, "✅ <b>گروه گزارشات فعال شد.</b>", parse_mode="html", reply_to=topics.get("error"))
    except Exception: pass


@reg("گزارشات", "گزارش")
async def c_reports(ev, owner, a):
    gid, topics = C.report_group(owner)
    if not gid: await say(ev, "ℹ️ هنوز گروه گزارشات ندارید: <code>.گروه گزارشات</code>"); return
    if len(a) >= 2:
        key = next((k for k, l in C.REPORT_KINDS if nz(a[0]) in (k, nz(l.split(' ', 1)[-1]))), None)
        if a[0] == "همه": key = "ALL"
        if key and nz(a[1]) in ("روشن", "خاموش", "on", "off"):
            on = nz(a[1]) in ("روشن", "on")
            for k in ([k for k, _ in C.REPORT_KINDS] if key == "ALL" else [key]): C.set_switch(owner, "rp_" + k, 1 if on else 0)
    L = [f"{'🟢' if C.sw(owner, 'rp_' + k, 0 if k in C.RP_DEFAULT_OFF else 1) else '🔴'} {l} <code>{k}</code>" for k, l in C.REPORT_KINDS]
    await say(ev, "📋 <b>گزارشات</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(L) + "\n\nمثال: <code>.گزارشات game خاموش</code> یا <code>.گزارشات همه روشن</code>")


@reg("ضدحذف", "ضد حذف", "ذخیره حذف شده")
async def c_antidel(ev, owner, a):
    if a and nz(a[0]) in ("روشن", "on", "خاموش", "off"): C.set_switch(owner, "save_deleted", 1 if nz(a[0]) in ("روشن", "on") else 0)
    on = C.sw(owner, "save_deleted", 0)
    await say(ev, f"🗑 <b>ضدحذف</b>: {'🟢 روشن' if on else '🔴 خاموش'}\nپیام‌های متنی که دیگران پاک می‌کنند در «پیام‌های ذخیره‌شده» می‌آید.\n<code>.ضدحذف روشن</code> / <code>.ضدحذف خاموش</code>\n(فقط پیام‌هایی که از زمان روشن‌بودن سلف دیده شده‌اند؛ محتوای رسانه ذخیره نمی‌شود.)")


# ============================================================================= لیگ و دوئل
@reg("چالش", "duel")
async def c_challenge(ev, owner, a):
    if not C.feat("feat_league"): await say(ev, "🚫 لیگ و دوئل توسط مدیر خاموش شده است."); return
    ui = sys.modules["ui"]; game = None; amt = None; tid = None
    rp = await ev.get_reply_message() if ev.reply_to_msg_id else None
    if rp is not None and rp.sender_id: tid = rp.sender_id
    for w in a:
        x = dg(w)
        if x.lstrip("-").isdigit():
            if amt is None and len(x) < 9: amt = int(x)
            elif tid is None: tid = int(x)
        elif nz(w) in ui._DNAMES: game = ui._DNAMES[nz(w)]
        elif w.startswith("@") and tid is None:
            try: tid = (await ev.client.get_entity(w)).id
            except Exception: pass
    if not (game and amt and tid):
        await say(ev, "⚔️ <b>چالش</b>\nروی پیام حریف ریپلای کن و بنویس:\n<code>.چالش دوز 100</code>\nبازی‌ها: دوز، سنگ، تاس، کارت، بمب\n(هر دو نفر باید سلف فعال داشته باشند)"); return
    lo, hi = C.get_int("duel_min", 10), C.get_int("duel_max", 10000)
    if tid == owner: await say(ev, "❌ با خودت نمی‌توانی دوئل کنی."); return
    if not lo <= amt <= hi: await say(ev, f"❌ مبلغ دوئل باید بین {lo} و {hi} سکه باشد."); return
    if not C.session_active(tid): await say(ev, "❌ حریف سلف فعال ندارد؛ دوئل فقط بین سلف‌دارها است."); return
    if C.get_credits(owner) < amt: await say(ev, f"❌ موجودی شما کافی نیست ({C.get_credits(owner)} سکه)."); return
    if C.get_credits(tid) < amt: await say(ev, "❌ موجودی حریف برای این مبلغ کافی نیست."); return
    ok, er = await sys.modules["selfcmds"].open_inline(ev, f"duel {game} {amt} {tid}")
    if not ok: await say(ev, "⚠️ چالش ارسال نشد.\n🔎 " + esc(er[:160]) + "\n✅ در @BotFather برای ربات /setinline را بزنید.")


@reg("لیگ", "league")
async def c_league(ev, owner, a): await say(ev, sys.modules["ui"].lg_text(owner))


@reg("ماموریت", "ماموریت ها", "missions")
async def c_missions(ev, owner, a): await say(ev, sys.modules["ui"].ms_text(owner))


@reg("جدول", "جدول هفته")
async def c_weekly(ev, owner, a):
    wk = C.lg_top("week_wins", 10)
    await say(ev, "🗓 <b>جدول این هفته</b> (برد دوئل)\n━━━━━━━━━━━━━━━\n" + ("\n".join(f"{i}. {esc((C.get_user(u) or (0, 0, '-'))[2] or '-')} — {v} برد" for i, (u, v) in enumerate(wk, 1)) or "هنوز کسی برد نداشته است."))


# ============================================================================= ایدی کامل / فراموشی
_ID_PTS = [(0, 2013.4), (2768409, 2013.6), (11538514, 2014.0), (46145305, 2014.9), (101260938, 2015.7), (173525155, 2016.8), (300000000, 2018.0),
           (500000000, 2019.0), (1000000000, 2020.3), (1500000000, 2020.9), (2000000000, 2021.3), (5000000000, 2021.8), (5500000000, 2022.2),
           (6000000000, 2022.9), (6500000000, 2023.3), (7000000000, 2024.0), (7500000000, 2024.7), (8000000000, 2025.5), (9000000000, 2026.5)]


def id_age(uid):
    y = _ID_PTS[-1][1]
    for (a, ya), (b, yb) in zip(_ID_PTS, _ID_PTS[1:]):
        if a <= uid <= b: y = ya + (yb - ya) * (uid - a) / (b - a); break
    now = time.localtime(); cur = now.tm_year + now.tm_yday / 366
    d = max(0, cur - y); yrs = int(d); mo = int((d - yrs) * 12)
    return f"حدود {fa(yrs)} سال و {fa(mo)} ماه (برآورد تقریبی)" if yrs else f"حدود {fa(max(mo, 1))} ماه (برآورد تقریبی)"


def shamsi_dt(dt):
    try:
        jy, jm, jd = g2j(dt.year, dt.month, dt.day)
        return fa(f"{jy}/{jm:02d}/{jd:02d}  {dt.hour:02d}:{dt.minute:02d}")
    except Exception: return dt.strftime("%Y/%m/%d  %H:%M")


def _seen(st):
    n = type(st).__name__
    if n == "UserStatusOnline": return "🟢 آنلاین"
    if n == "UserStatusOffline":
        try: return "🕐 " + shamsi_dt(st.was_online.astimezone(C.ZoneInfo("Asia/Tehran")))
        except Exception: return "🕐 آفلاین"
    return {"UserStatusRecently": "🟡 اخیراً", "UserStatusLastWeek": "🟠 هفته‌ی اخیر", "UserStatusLastMonth": "🔴 ماه اخیر"}.get(n, "🔒 مخفی")


def _yn(v): return "✅" if v else "❌"


@reg("id", "ایدی", "آیدی", "whois")
async def c_id(ev, owner, a):
    cl = ev.client; ent = None
    full_mode = any(x in ("کامل", "full") for x in a); a = [x for x in a if x not in ("کامل", "full", "ساده")]
    if ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); ent = await rp.get_sender() if rp else None
    elif a and a[0] != "من":
        x = dg(a[0]); ent = await cl.get_entity(int(x) if x.lstrip("-").isdigit() else x)
    elif a and a[0] == "من": ent = await cl.get_me()
    if ent is None: ent = await ev.get_chat()
    simple = False; cn = type(ent).__name__
    if cn == "User":
        nm = " ".join(x for x in (ent.first_name, ent.last_name) if x) or "-"
        un = [u.username for u in (getattr(ent, "usernames", None) or []) if getattr(u, "active", True)] or ([ent.username] if ent.username else [])
        if simple:
            await say(ev, f"🆔 <code>{ent.id}</code> | {esc(nm)} | " + (("@" + esc(un[0])) if un else "بدون یوزرنیم") + f" | {_seen(ent.status)}"); return
        full = await cl(C.GetFullUserRequest(ent)); fu = full.full_user; u = full.users[0]
        try: photos = (await cl.get_profile_photos(ent, limit=1)).total
        except Exception: photos = "?"
        if not full_mode:
            badges = [t for t, c in (("🏷 پریمیوم", getattr(u, "premium", False)), ("✅ تأییدشده", u.verified), ("🤝 مخاطب دوطرفه", u.mutual_contact), ("🤖 ربات", u.bot)) if c]
            rel = [t for t, c in (("دشمن ⚔️", "enemy"), ("دوست 💛", "friend"), ("رفیق 🤝", "rafigh"), ("سکوت 🔇", "silence")) if has_reply(owner, ent.id, c)]
            ru = get_user(ent.id)
            L = [f"🦅 <b>{esc(nm)}</b>", f"🆔 <code>{ent.id}</code>" + (" | " + " ".join("@" + esc(x) for x in un) if un else ""),
                 f"📝 {esc(fu.about)}" if getattr(fu, "about", None) else "📝 بیو: ندارد"]
            if badges: L.append(" | ".join(badges))
            L.append(f"📅 سن اکانت: {id_age(ent.id)}")
            L.append(f"🖼 تصاویر: {fa(photos)} | 👥 گروه مشترک: {fa(getattr(fu, 'common_chats_count', 0) or 0)}")
            L.append(f"🕐 آخرین بازدید: {_seen(u.status).lstrip('🕐 ')}")
            L.append("🦅 در ققنوس: " + ("، ".join(rel) if rel else "بدون رابطهٔ ثبت‌شده") + ("" if ru else " | عضو ربات نیست"))
            L.append("\nℹ️ برای اطلاعات کامل: <code>.ایدی کامل</code>")
            await say(ev, "\n".join(L)); return
        dc = getattr(getattr(u, "photo", None), "dc_id", None)
        bd = getattr(fu, "birthday", None)
        L = [f"🪪 <b>{esc(nm)}</b>", "━━━━━━━━━━━━",
             f"🆔 <code>{ent.id}</code>  |  " + ((" ".join("@" + esc(x) for x in un)) if un else "بدون یوزرنیم"),
             f"📞 شماره: {('+' + esc(u.phone)) if getattr(u, 'phone', None) else '🔒 مخفی'}"]
        L.append(f"📝 بیو: {esc(fu.about)}" if getattr(fu, "about", None) else "📝 بیو: —")
        if bd: L.append(f"🎂 تولد: {fa(bd.day)}/{fa(bd.month)}" + (f"/{fa(bd.year)}" if getattr(bd, 'year', None) else ""))
        L.append(f"📅 سن اکانت: {id_age(ent.id)}" + (f"  |  DC {dc}" if dc else ""))
        L.append(f"🏷 پریمیوم {_yn(getattr(u, 'premium', False))} · تأییدشده {_yn(u.verified)} · ربات {_yn(u.bot)} · اسکم/فیک {_yn(u.scam or u.fake)}")
        if u.restricted or u.deleted: L.append(f"⚠️ محدود {_yn(u.restricted)} · حذف‌شده {_yn(u.deleted)}")
        L.append(f"👁 آخرین بازدید: {_seen(u.status)}")
        L.append(f"🖼 عکس‌های پروفایل: {photos}")
        L.append(f"🤝 مخاطب {_yn(u.contact)} · دوطرفه {_yn(u.mutual_contact)} · بلاک {_yn(getattr(fu, 'blocked', False))}  |  گروه مشترک: {fa(getattr(fu, 'common_chats_count', 0) or 0)}")
        rel = [t for t, c in (("دشمن ⚔️", "enemy"), ("دوست 💛", "friend"), ("رفیق 🤝", "rafigh"), ("سکوت 🔇", "silence")) if has_reply(owner, ent.id, c)]
        ru = get_user(ent.id)
        L.append("🦅 ققنوس: " + ("، ".join(rel) if rel else "بدون رابطه") + (f"  |  {ru[3]} سکه" + (" | سلف فعال 👻" if session_active(ent.id) else "") if ru else "  |  عضو ربات نیست"))
        await say(ev, "\n".join(L)); return
    title = getattr(ent, "title", None) or "-"
    L = [f"👥 <b>{esc(title)}</b>", "━━━━━━━━━━━━", f"🆔 <code>{ent.id}</code>" + (f"  |  @{esc(ent.username)}" if getattr(ent, "username", None) else "")]
    try:
        if cn == "Channel":
            fc = (await cl(C.tlf.channels.GetFullChannelRequest(ent))).full_chat
            L.append(f"👤 اعضا: {fa(fc.participants_count or 0)} · ادمین: {fa(fc.admins_count or 0)}" + (f" · آنلاین: {fa(fc.online_count)}" if getattr(fc, 'online_count', None) else ""))
            if getattr(fc, "slowmode_seconds", None): L.append(f"🐢 اسلوموود: {fa(fc.slowmode_seconds)} ثانیه")
            L.append(f"📣 نوع: {'کانال' if ent.broadcast else 'سوپرگروه'}" + (" · تاپیک‌ها فعال" if getattr(ent, 'forum', False) else ""))
            if fc.about: L.append(f"📝 {esc(fc.about[:200])}")
        else:
            L.append(f"👤 اعضا: {fa(getattr(ent, 'participants_count', 0) or 0)}")
    except Exception as e: L.append(f"🔒 جزئیات بیشتر در دسترس نیست ({esc(type(e).__name__)})")
    await say(ev, "\n".join(L))


@reg("فراموش", "forget")
async def c_forget(ev, owner, a):
    n = (one("SELECT COUNT(*) FROM style_mem WHERE owner_id=?", (owner,)) or [0])[0]
    dbq("DELETE FROM style_mem WHERE owner_id=?", (owner,)); dbq("DELETE FROM assist_chats WHERE owner_id=?", (owner,))
    await say(ev, f"🧹 حافظه‌ی یادگیری پاک شد ({fa(n)} جمله) و وضعیت دستیار همه‌ی چت‌ها ریست شد.")


# ============================================================================= اجتماعی
@reg("q", "پاسخ سریع")
async def c_q(ev, owner, a):
    rows = all_("SELECT trigger,reply,enabled FROM quick_replies WHERE user_id=?", (owner,))
    await say(ev, "⚡ <b>پاسخ‌های سریع</b>\n" + ("\n".join(f"{'🟢' if e else '🔴'} <code>.{esc(t)}</code> — {esc(r[:40])}" for t, r, e in rows) or "هنوز موردی ثبت نشده (از پنل ← ⚡ پاسخ سریع).") +
              "\n\nبرای ارسال، فقط بنویسید: <code>.کلید</code>")


async def quick_fallback(ev, owner, parts):
    key = " ".join(parts).strip().lower()
    for t, r, e in all_("SELECT trigger,reply,enabled FROM quick_replies WHERE user_id=?", (owner,)):
        if e and t and t.strip().lower() == key:
            try: await ev.edit(r)
            except Exception: await ev.client.send_message(ev.chat_id, r)
            return True
    return False


@reg("reaction", "ری اکشن")
async def c_react(ev, owner, a):
    if not ev.reply_to_msg_id or not a: await say(ev, "ℹ️ روی پیام ریپلای کنید: <code>.ری اکشن ❤️</code>"); return
    await ev.client(tlf.messages.SendReactionRequest(peer=await ev.get_input_chat(), msg_id=ev.reply_to_msg_id, reaction=[tlt.ReactionEmoji(emoticon=a[0])]))
    try: await ev.delete()
    except Exception: pass


@reg("ری اکشن رگباری")
async def c_react_all(ev, owner, a):
    tid, ent = await target(ev, [x for x in a[1:]] if a and not ev.reply_to_msg_id else [])
    if a and a[0] in ("حذف", "خاموش", "off"):
        tid, ent = await target(ev, a[1:]); 
        if not tid: await say(ev, "⚠️ کاربر مشخص نیست."); return
        del_reply(owner, tid, "react"); await say(ev, f"🧹 ری‌اکشن رگباری برای {mention(tid, ent)} متوقف شد."); return
    tid, ent = await target(ev, a[1:] if a else [])
    if not tid or not a: await say(ev, "ℹ️ نمونه: ریپلای + <code>.ری اکشن رگباری ❤️</code>"); return
    del_reply(owner, tid, "react"); add_reply(owner, tid, "react", [a[0]])
    await say(ev, f"✅ ری‌اکشن رگباری {a[0]} برای {mention(tid, ent)} فعال شد.\nلغو: <code>.ری اکشن رگباری حذف</code>")


# ============================================================================= مدیریت
@reg("ضد فحش")
async def c_badw(ev, owner, a):
    w = a[0] if a else ""
    if w in ("روشن", "on"): set_switch(owner, "bad_words", 1); await say(ev, "🛡 <b>ضد فحش فعال شد.</b> پیام‌های دارای کلمه‌ی ممنوع حذف می‌شوند."); return
    if w in ("خاموش", "off"): set_switch(owner, "bad_words", 0); await say(ev, "🛡 ضد فحش غیرفعال شد."); return
    if w in ("افزودن", "add") and len(a) > 1:
        for x in a[1:]: add_bad_word(owner, x)
        await say(ev, f"✅ {len(a) - 1} کلمه به فهرست افزوده شد."); return
    if w in ("حذف", "del") and len(a) > 1:
        for x in a[1:]: dbq("DELETE FROM bad_words WHERE user_id=? AND word=?", (owner, x.lower()))
        await say(ev, "🧹 کلمه(ها) حذف شد."); return
    ws = get_bad_words(owner)
    await say(ev, f"🛡 <b>ضد فحش</b>: {'🟢 روشن' if sw(owner, 'bad_words', 1) else '🔴 خاموش'}\nکلمات ثبت‌شده ({len(ws)}): " + (esc("، ".join(ws[:60])) or "—") +
              "\n\n<code>.ضد فحش روشن|خاموش</code> | <code>.ضد فحش افزودن کلمه</code> | <code>.ضد فحش حذف کلمه</code>")


async def _wl(ev, owner, a, cat, label):
    tid, ent = await target(ev, a)
    if not tid: await say(ev, "⚠️ کاربر مشخص نیست؛ ریپلای کنید یا شناسه بدهید."); return
    if has_reply(owner, tid, cat): del_reply(owner, tid, cat); await say(ev, f"🧹 {mention(tid, ent)} از وایت‌لیست {label} حذف شد.")
    else: add_reply(owner, tid, cat, ["_"]); await say(ev, f"✅ {mention(tid, ent)} به وایت‌لیست {label} افزوده شد.")


reg("وایت لیست")(lambda ev, o, a: _wl(ev, o, a, "wl_bad", "ضد فحش"))
PVT = {"استیکر": "sticker", "گیف": "gif", "ویس": "voice", "موسیقی": "music", "ویدیومسیج": "video_note", "ویدیو": "video", "تصویر": "photo", "لینک": "link"}
for _fa, _col in PVT.items():
    reg(f"وایت لیست {_fa}")((lambda col, lab: (lambda ev, o, a: _wl(ev, o, a, f"wl_{col}", f"قفل {lab}")))(_col, _fa))


@reg("قفل پی وی", "قفل پیوی", "pvlock")
async def c_pvlock(ev, owner, a):
    cols = {r[1] for r in all_("PRAGMA table_info(pv_locks)")}
    if not one("SELECT 1 FROM pv_locks WHERE user_id=?", (owner,)): dbq("INSERT INTO pv_locks (user_id) VALUES (?)", (owner,))
    if a and a[0] in PVT and PVT[a[0]] in cols:
        v = 0 if (len(a) > 1 and a[1] in ("خاموش", "off")) else 1
        dbq(f"UPDATE pv_locks SET {PVT[a[0]]}=? WHERE user_id=?", (v, owner))
        await say(ev, f"{'🔒' if v else '🔓'} قفل <b>{esc(a[0])}</b> {'فعال' if v else 'غیرفعال'} شد."); return
    r = one("SELECT * FROM pv_locks WHERE user_id=?", (owner,)); names = [x[1] for x in all_("PRAGMA table_info(pv_locks)")]; d = dict(zip(names, r))
    await say(ev, "🔒 <b>قفل‌های پی‌وی</b>\n" + "\n".join(f"{'🔒' if d.get(c) else '🔓'} {f}" for f, c in PVT.items()) +
              "\n\nنمونه: <code>.قفل پیوی استیکر روشن</code> | <code>.قفل پیوی استیکر خاموش</code>")


async def pv_lock_check(event, owner, sender):
    """اگه پیام ورودی پی‌وی با قفل‌ها مطابقت داشت حذفش می‌کنه. True = حذف شد"""
    r = one("SELECT * FROM pv_locks WHERE user_id=?", (owner,))
    if not r: return False
    d = dict(zip([x[1] for x in all_("PRAGMA table_info(pv_locks)")], r)); m = event.message
    if d.get("exempt_contacts", 1) and getattr(sender, "contact", False): return False
    kinds = {"sticker": bool(m.sticker), "gif": bool(m.gif), "voice": bool(m.voice), "music": bool(m.audio and not m.voice),
             "video_note": bool(m.video_note), "video": bool(m.video and not m.gif and not m.video_note), "photo": bool(m.photo),
             "link": bool(re.search(r"https?://|t\.me/|www\.", m.raw_text or ""))}
    for col, hit in kinds.items():
        if hit and d.get(col) and not has_reply(owner, event.sender_id, f"wl_{col}"):
            try: await event.client.delete_messages(event.chat_id, [event.id], revoke=True)
            except Exception: pass
            return True
    return False


@reg("اتومنشن")
async def c_automention(ev, owner, a):
    if a: set_ar(owner, "reply_reply_text", " ".join(a)); set_switch(owner, "reply_to_reply", 1); await say(ev, "✅ پاسخ خودکار به منشن/ریپلای فعال و متن ذخیره شد."); return
    on = not sw(owner, "reply_to_reply", 0); set_switch(owner, "reply_to_reply", 1 if on else 0)
    await say(ev, f"{'🟢 پاسخ خودکار منشن فعال شد' if on else '🔴 پاسخ خودکار منشن غیرفعال شد'}\nمتن فعلی: {esc(get_ar_setting(owner)['reply_reply_text'])}")


@reg("اتوسین", "autoseen")
async def c_autoseen(ev, owner, a):
    kinds = {"پیوی": "auto_seen_pv", "گروه": "auto_seen_group", "کانال": "auto_seen_channel"}
    if a and a[0] in kinds:
        k = kinds[a[0]]; on = (a[1] in ("روشن", "on")) if len(a) > 1 else not sw(owner, k, 0)
        set_switch(owner, k, 1 if on else 0); await say(ev, f"👁 سین خودکار {esc(a[0])}: {'🟢 روشن' if on else '🔴 خاموش'}"); return
    await say(ev, "👁 <b>سین خودکار</b>\n" + "\n".join(f"{'🟢' if sw(owner, k, 0) else '🔴'} {n}" for n, k in kinds.items()) + "\n\nنمونه: <code>.اتوسین پیوی</code> | <code>.اتوسین گروه روشن</code>")


@reg("سین همه")
async def c_seenall(ev, owner, a):
    f = a[0] if a else "همه"; n = 0
    async for d in ev.client.iter_dialogs():
        if (f == "پیوی" and not d.is_user) or (f == "گروه" and not d.is_group) or (f == "کانال" and not d.is_channel) or d.is_channel and d.is_group and f == "کانال": continue
        if d.unread_count:
            try: await ev.client.send_read_acknowledge(d.entity); n += 1
            except Exception: pass
    await say(ev, f"👁 <b>{n}</b> چت سین شد.")


@reg("mutelist", "لیست سکوت")
async def c_mutelist(ev, owner, a):
    ts = list_targets(owner, "silence")
    await say(ev, f"🔇 <b>فهرست سکوت</b> ({len(ts)})\n" + ("\n".join(f"• <a href='tg://user?id={t}'>{t}</a>" for t in ts[:50]) or "خالی است"))


async def _need_group(ev):
    if ev.is_private: await say(ev, "⚠️ این دستور فقط در گروه کاربرد دارد."); return True
    return False


@reg("ban", "بن")
async def c_ban(ev, owner, a):
    if await _need_group(ev): return
    tid, ent = await target(ev, a)
    if not tid: await say(ev, "⚠️ کاربر مشخص نیست؛ ریپلای کنید یا شناسه بدهید."); return
    await ev.client.edit_permissions(ev.chat_id, tid, view_messages=False)
    await say(ev, fancy("banned", **uvars(tid, ent, getattr(await ev.get_chat(), "title", ""))))


@reg("unban", "حذف بن")
async def c_unban(ev, owner, a):
    if await _need_group(ev): return
    tid, ent = await target(ev, a)
    if not tid: await say(ev, "⚠️ کاربر مشخص نیست؛ ریپلای کنید یا شناسه بدهید."); return
    await ev.client.edit_permissions(ev.chat_id, tid, view_messages=True, send_messages=True, send_media=True, send_stickers=True, send_gifs=True, send_games=True, send_inline=True, embed_link_previews=True, send_polls=True)
    await say(ev, fancy("unbanned", **uvars(tid, ent, getattr(await ev.get_chat(), "title", ""))))


@reg("سکوت همگانی")
async def c_muteall(ev, owner, a):
    if await _need_group(ev): return
    await ev.client(tlf.messages.EditChatDefaultBannedRightsRequest(peer=await ev.get_input_chat(), banned_rights=tlt.ChatBannedRights(until_date=None, send_messages=True)))
    await say(ev, "🔇 <b>سکوت همگانی فعال شد.</b> فقط مدیران می‌توانند پیام بدهند.")


@reg("حذف سکوت همگانی")
async def c_unmuteall(ev, owner, a):
    if await _need_group(ev): return
    await ev.client(tlf.messages.EditChatDefaultBannedRightsRequest(peer=await ev.get_input_chat(), banned_rights=tlt.ChatBannedRights(until_date=None)))
    await say(ev, "🔊 <b>سکوت همگانی برداشته شد.</b>")


@reg("بکاپ", "backup")
async def c_backup(ev, owner, a):
    n = int(dg(a[0])) if a and dg(a[0]).isdigit() else 500; lines = []
    async for m in ev.client.iter_messages(ev.chat_id, limit=min(n, 5000)):
        lines.append(f"[{m.date.astimezone(ZoneInfo('Asia/Tehran')).strftime('%Y-%m-%d %H:%M')}] {m.sender_id}: {m.raw_text or ('<' + type(m.media).__name__ + '>' if m.media else '')}")
    bio = io.BytesIO("\n".join(reversed(lines)).encode("utf-8")); bio.name = f"backup_{ev.chat_id}.txt"
    await ev.client.send_file("me", bio, caption=f"🗄 بکاپ {len(lines)} پیام از چت {ev.chat_id}")
    await say(ev, f"✅ بکاپ <b>{len(lines)}</b> پیام در «پیام‌های ذخیره‌شده» ارسال شد.")


# ============================================================================= پاکسازی
PENDING = {}


async def _purge(ev, owner, a, flt, label, mine=False):
    n = int(dg(a[0])) if a and dg(a[0]).isdigit() else None
    sm = _sm(); sm.STOP[owner] = False; sm.RUNNING[owner] = "پاکسازی"; ids = []; done = 0
    try:
        kw = {"from_user": "me"} if mine else {}
        async for m in ev.client.iter_messages(ev.chat_id, filter=flt, limit=n, **kw):
            if m.id == ev.id: continue
            ids.append(m.id)
            if sm.STOP.get(owner): break
        for i in range(0, len(ids), 100):
            if sm.STOP.get(owner): break
            await ev.client.delete_messages(ev.chat_id, ids[i:i + 100], revoke=True); done += len(ids[i:i + 100]); await asyncio.sleep(0.6)
    finally: sm.RUNNING.pop(owner, None)
    await say(ev, f"🧹 <b>{done}</b> {label} حذف شد." + (" (متوقف شد)" if sm.STOP.get(owner) else ""))


for _nm, _f, _lb in (("گیف ها", "InputMessagesFilterGif", "گیف"), ("ویدیو ها", "InputMessagesFilterVideo", "ویدیو"), ("عکس ها", "InputMessagesFilterPhotos", "عکس"),
                     ("ویس ها", "InputMessagesFilterVoice", "ویس"), ("فایل ها", "InputMessagesFilterDocument", "فایل"), ("ویدیو نوت ها", "InputMessagesFilterRoundVideo", "ویدیو نوت")):
    reg(f"پاکسازی {_nm}")((lambda f, lb: (lambda ev, o, a: _purge(ev, o, a, getattr(tlt, f)(), lb)))(_f, _lb))


@reg("حذف پیام های ارسالی")
async def c_delsent(ev, owner, a):
    n = int(dg(a[0])) if a and dg(a[0]).isdigit() else None
    PENDING[owner] = ("sent", ev.chat_id, n, time.time())
    await say(ev, f"⚠️ <b>تأیید لازم است</b>\nپیام‌های ارسالی شما در این چت{f' (آخرین {n} مورد)' if n else ''} برای هر دو طرف حذف می‌شود.\nبرای ادامه: <code>.تایید</code> (۶۰ ثانیه اعتبار)")


@reg("تایید", "confirm")
async def c_confirm(ev, owner, a):
    p = PENDING.pop(owner, None)
    if not p or time.time() - p[3] > 60 or p[1] != ev.chat_id: await say(ev, "ℹ️ مورد منتظر تأییدی وجود ندارد."); return
    n = p[2]; sm = _sm(); sm.STOP[owner] = False; sm.RUNNING[owner] = "حذف"; ids = []
    try:
        async for m in ev.client.iter_messages(ev.chat_id, from_user="me", limit=n):
            if m.id != ev.id: ids.append(m.id)
        for i in range(0, len(ids), 100):
            if sm.STOP.get(owner): break
            await ev.client.delete_messages(ev.chat_id, ids[i:i + 100], revoke=True); await asyncio.sleep(0.6)
    finally: sm.RUNNING.pop(owner, None)
    await say(ev, f"🧹 <b>{len(ids)}</b> پیام ارسالی حذف شد.")


# ============================================================================= ولت
@reg("افزودن ولت")
async def w_add(ev, owner, a):
    if len(a) < 2: await say(ev, "ℹ️ نمونه: <code>.افزودن ولت trx TXxxxxxxxx</code>"); return
    dbq("DELETE FROM wallets WHERE user_id=? AND LOWER(kind)=?", (owner, a[0].lower()))
    dbq("INSERT INTO wallets (user_id,kind,address,created_at) VALUES (?,?,?,?)", (owner, a[0], a[1], time.time()))
    await say(ev, f"👛 ولت <b>{esc(a[0])}</b> ذخیره شد.")


@reg("ولت", "wallet")
async def w_get(ev, owner, a):
    if not a: return await w_list(ev, owner, a)
    r = one("SELECT address FROM wallets WHERE user_id=? AND LOWER(kind)=?", (owner, a[0].lower()))
    await say(ev, f"👛 <b>{esc(a[0])}</b>\n<code>{esc(r[0])}</code>" if r else "❌ ولتی با این نام ثبت نشده.")


@reg("ولت ها")
async def w_list(ev, owner, a):
    rows = all_("SELECT kind,address FROM wallets WHERE user_id=?", (owner,))
    await say(ev, "👛 <b>ولت‌های ذخیره‌شده</b>\n" + ("\n".join(f"• <b>{esc(k)}</b>: <code>{esc(ad)}</code>" for k, ad in rows) or "هنوز ولتی ثبت نشده."))


@reg("حذف ولت")
async def w_del(ev, owner, a):
    if not a: await say(ev, "ℹ️ نمونه: <code>.حذف ولت trx</code>"); return
    dbq("DELETE FROM wallets WHERE user_id=? AND LOWER(kind)=?", (owner, a[0].lower())); await say(ev, "🧹 ولت حذف شد.")


@reg("پنل ولت")
async def w_panel(ev, owner, a):
    await say(ev, "👛 مدیریت کامل ولت‌ها: <code>.پنل</code> ← «👛 ولت‌ها»")


# ============================================================================= دستورهای نسخهٔ جدید (امضا، کد، حساب، چت‌های مرده، یادداشت، لینک، خلاصه، تکرار)
@reg("امضا", "signature")
async def c_sig(ev, owner, a):
    k = f"sig_{owner}"
    if not a:
        cur = C.get_setting(k); on = C.sw(owner, "signature", 0)
        await say(ev, f"✍️ <b>امضای خودکار</b>\n • وضعیت: {'روشن' if on else 'خاموش'}\n • متن: {esc(cur) if cur else 'تنظیم نشده'}\n\n<code>.امضا متن شما</code> | <code>.امضا روشن</code> | <code>.امضا خاموش</code> | <code>.امضا حذف</code>"); return
    w = a[0]
    if w in ("روشن", "on"):
        if not C.get_setting(k): await say(ev, "⚠️ ابتدا متن امضا را تنظیم کنید: <code>.امضا متن شما</code>"); return
        C.set_switch(owner, "signature", True); await say(ev, "✅ امضای خودکار روشن شد."); return
    if w in ("خاموش", "off"): C.set_switch(owner, "signature", False); await say(ev, "✅ امضای خودکار خاموش شد."); return
    if w in ("حذف", "پاک"): C.set_setting(k, ""); C.set_switch(owner, "signature", False); await say(ev, "✅ امضا حذف شد."); return
    t = " ".join(a)[:120]; C.set_setting(k, t); C.set_switch(owner, "signature", True)
    await say(ev, f"✅ امضا تنظیم و روشن شد:\n{esc(t)}")


@reg("کد", "code")
async def c_code(ev, owner, a):
    t = " ".join(a)
    if not t and ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); t = (rp.raw_text or "") if rp else ""
    if not t: await say(ev, "ℹ️ <code>.کد متن</code> یا روی یک پیام ریپلای کنید."); return
    await say(ev, f"<pre>{esc(t[:3800])}</pre>")


import ast as _ast, operator as _op
_CALC_OPS = {_ast.Add: _op.add, _ast.Sub: _op.sub, _ast.Mult: _op.mul, _ast.Div: _op.truediv, _ast.FloorDiv: _op.floordiv, _ast.Mod: _op.mod, _ast.Pow: _op.pow}

def calc_eval(expr):
    """محاسبهٔ امن عبارت ریاضی؛ ValueError برای ورودی نامعتبر"""
    e = dg(expr).translate(str.maketrans({"×": "*", "✕": "*", "x": "*", "X": "*", "÷": "/", "٫": ".", "،": "", ",": "", "^": "^", "−": "-", "–": "-"}))
    e = e.replace("^", "**").replace(" ", "")
    if not e or len(e) > 120 or not re.match(r"^[0-9+\-*/().%]+$", e): raise ValueError("عبارت نامعتبر است")
    def ev_(n):
        if isinstance(n, _ast.Expression): return ev_(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool): return n.value
        if isinstance(n, _ast.UnaryOp) and isinstance(n.op, (_ast.USub, _ast.UAdd)):
            v = ev_(n.operand); return -v if isinstance(n.op, _ast.USub) else v
        if isinstance(n, _ast.BinOp) and type(n.op) in _CALC_OPS:
            l, r = ev_(n.left), ev_(n.right)
            if isinstance(n.op, _ast.Pow) and (abs(r) > 1000 or abs(l) > 1e12): raise ValueError("توان خیلی بزرگ است")
            if isinstance(n.op, (_ast.Div, _ast.FloorDiv, _ast.Mod)) and r == 0: raise ValueError("تقسیم بر صفر")
            return _CALC_OPS[type(n.op)](l, r)
        raise ValueError("عبارت نامعتبر است")
    try: tree = _ast.parse(e, mode="eval")
    except SyntaxError: raise ValueError("عبارت نامعتبر است")
    v = ev_(tree)
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")): raise ValueError("نتیجه نامعتبر است")
        v = round(v, 8); v = int(v) if v == int(v) and abs(v) < 1e15 else v
    return v

def fmt_num(v):
    if isinstance(v, int): return fa(f"{v:,}".replace(",", "٬"))
    ip, _, fp = f"{v:.8f}".rstrip("0").partition("."); return fa(f"{int(ip):,}".replace(",", "٬") + ("٫" + fp if fp else ""))

@reg("حساب", "calc", "محاسبه")
async def c_calc(ev, owner, a):
    ex = " ".join(a)
    if not ex and ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); ex = (rp.raw_text or "") if rp else ""
    if not ex.strip(): await say(ev, "ℹ️ مثال: <code>.حساب 15*30</code> | <code>.حساب (۱۲+۸)÷۴</code> | <code>.حساب 2^10</code>"); return
    try: v = calc_eval(ex)
    except ValueError as e: await say(ev, f"⚠️ {esc(e)}. مثال: <code>.حساب 15*30</code>"); return
    await say(ev, f"🧮 <code>{esc(ex.strip())}</code> = <b>{fmt_num(v)}</b>")


@reg("چت های مرده", "چت‌های مرده", "deadchats")
async def c_dead(ev, owner, a):
    days = int(dg(a[0])) if a and dg(a[0]).isdigit() else 30
    days = max(1, min(days, 3650)); cut = time.time() - days * 86400; rows = []
    async for d in ev.client.iter_dialogs(limit=400):
        if d.is_channel and not d.is_group: continue
        lm = d.date.timestamp() if d.date else 0
        if lm and lm < cut: rows.append((lm, d))
    rows.sort(key=lambda x: x[0])
    if not rows: await say(ev, f"✅ چتی که بیشتر از {fa(days)} روز بی‌فعالیت باشد پیدا نشد."); return
    L = [f"💤 <b>چت‌های بی‌فعالیت (بیش از {fa(days)} روز)</b>", f"تعداد: {fa(len(rows))}", ""]
    for lm, d in rows[:40]:
        L.append(f" • {esc((d.name or '—')[:30])} — {fa(int((time.time() - lm) // 86400))} روز پیش")
    if len(rows) > 40: L.append(f"… و {fa(len(rows) - 40)} مورد دیگر")
    await say(ev, "\n".join(L))


@reg("یادداشت", "note", "notes")
async def c_note(ev, owner, a):
    if not a or a[0] in ("لیست", "list"):
        rows = all_("SELECT id,title FROM notes WHERE user_id=? ORDER BY id DESC LIMIT 30", (owner,))
        await say(ev, "📓 <b>یادداشت‌ها</b>\n" + ("\n".join(f" • <b>{r[0]}</b> — {esc(r[1][:40])}" for r in rows) if rows else "یادداشتی ثبت نشده.") +
                  "\n\n<code>.یادداشت افزودن عنوان | متن</code>\n<code>.یادداشت نمایش شماره</code> | <code>.یادداشت حذف شماره</code>"); return
    w = a[0]; rest = " ".join(a[1:])
    if w in ("افزودن", "add", "جدید"):
        t, _, b = rest.partition("|"); t = t.strip(); b = b.strip() or t
        if not t: await say(ev, "⚠️ <code>.یادداشت افزودن عنوان | متن</code>"); return
        c = dbq("INSERT INTO notes (user_id,title,body,ts) VALUES (?,?,?,?)", (owner, t[:80], b[:3500], time.time()))
        await say(ev, f"✅ یادداشت شمارهٔ <b>{c.lastrowid}</b> ذخیره شد."); return
    if w in ("نمایش", "show", "بخوان", "حذف", "del"):
        n = dg(a[1]) if len(a) > 1 else ""
        r = one("SELECT id,title,body FROM notes WHERE id=? AND user_id=?", (int(n), owner)) if n.isdigit() else None
        if not r: await say(ev, "⚠️ یادداشت پیدا نشد؛ شماره را از <code>.یادداشت لیست</code> ببینید."); return
        if w in ("حذف", "del"): dbq("DELETE FROM notes WHERE id=? AND user_id=?", (r[0], owner)); await say(ev, "🗑 یادداشت حذف شد."); return
        await say(ev, f"📓 <b>{esc(r[1])}</b>\n\n{esc(r[2])}"); return
    t, _, b = " ".join(a).partition("|"); b = b.strip() or t.strip()
    c = dbq("INSERT INTO notes (user_id,title,body,ts) VALUES (?,?,?,?)", (owner, t.strip()[:80], b[:3500], time.time()))
    await say(ev, f"✅ یادداشت شمارهٔ <b>{c.lastrowid}</b> ذخیره شد.")


@reg("بررسی لینک", "linkcheck")
async def c_linkcheck(ev, owner, a):
    u = (a[0] if a else "").strip()
    if not u and ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); m = re.search(r"https?://\S+", (rp.raw_text or "") if rp else ""); u = m.group(0) if m else ""
    if not u: await say(ev, "ℹ️ <code>.بررسی لینک https://example.com</code>"); return
    if not re.match(r"^https?://", u): u = "http://" + u
    host = urllib.parse.urlparse(u).hostname or ""
    flags = []
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host): flags.append("آدرس به‌صورت IP است")
    if "xn--" in host: flags.append("دامنهٔ punycode (احتمال جعل شباهت حروف)")
    if host.count(".") >= 4: flags.append("زیردامنه‌های زیاد")
    if host.split(".")[-1] in ("tk", "ml", "ga", "cf", "gq", "zip", "mov"): flags.append("پسوند پرریسک")
    if host in ("bit.ly", "t.co", "tinyurl.com", "is.gd", "cutt.ly", "rebrand.ly", "goo.gl"): flags.append("لینک کوتاه‌شده")
    if u.startswith("http://"): flags.append("بدون HTTPS")
    final = u; code = "?"
    try:
        r = await http("GET", u); final = str(r.url); code = r.status_code
        if urllib.parse.urlparse(final).hostname != host: flags.append("به دامنهٔ دیگری هدایت می‌شود")
    except Exception as e: flags.append(f"باز نشد ({type(e).__name__})")
    risk = "🔴 پرریسک" if len(flags) >= 3 else ("🟡 محتاط باشید" if flags else "🟢 نشانهٔ مشکوکی دیده نشد")
    await say(ev, f"🔗 <b>بررسی لینک</b>\n • دامنه: <code>{esc(host)}</code>\n • وضعیت: {esc(code)}\n • مقصد نهایی: <code>{esc(final[:150])}</code>\n • نتیجه: {risk}" + ("\n\n⚠️ " + "\n⚠️ ".join(esc(f) for f in flags) if flags else "") + "\n\nℹ️ این بررسی فقط ظاهری است و جایگزین آنتی‌ویروس نیست.")


@reg("کوتاه", "shorten", "کوتاه کن")
async def c_short(ev, owner, a):
    u = (a[0] if a else "").strip()
    if not u: await say(ev, "ℹ️ <code>.کوتاه https://example.com/long</code>"); return
    if not re.match(r"^https?://", u): u = "https://" + u
    r = await http("GET", "https://is.gd/create.php", params={"format": "simple", "url": u})
    await say(ev, f"🔗 لینک کوتاه: {esc(r.text.strip())}")


@reg("خلاصه", "summary")
async def c_summary(ev, owner, a):
    n = int(dg(a[0])) if a and dg(a[0]).isdigit() else 50; n = max(10, min(n, 300)); lines = []
    async for m in ev.client.iter_messages(ev.chat_id, limit=n):
        if m.raw_text and not m.raw_text.startswith("."): lines.append(f"{m.sender_id}: {m.raw_text[:200]}")
    if len(lines) < 5: await say(ev, "ℹ️ پیام کافی برای خلاصه‌سازی وجود ندارد."); return
    txt = "\n".join(reversed(lines))[:6000]
    ans = await C.ai_ask("این گفتگو را در ۵ تا ۸ خط فارسی رسمی خلاصه کن و موضوعات اصلی را فهرست کن:\n" + txt, "تو دستیار خلاصه‌سازی گفتگو هستی. فقط خلاصه را بنویس.")
    if not ans or ans.startswith("⚠️"): await say(ev, "⚠️ سرویس هوش مصنوعی برای خلاصه‌سازی در دسترس نیست (کلید API را در پنل ادمین بررسی کنید)."); return
    await say(ev, f"📝 <b>خلاصهٔ {fa(len(lines))} پیام اخیر</b>\n\n{esc(ans[:3500])}")


@reg("یادآوری تکرار", "تکرار یادآور", "قبض")
async def c_repeat_rem(ev, owner, a):
    # .یادآوری تکرار 30 روز پرداخت قبض برق   |  .قبض 30 روز ...
    sec, n = _secs(a)
    if not sec or sec < 3600: await say(ev, "ℹ️ <code>.یادآوری تکرار 30 روز پرداخت قبض برق</code> (حداقل هر یک ساعت؛ واحدها: ساعت/روز)"); return
    txt = " ".join(a[n:]) or "⏰ یادآوری دوره‌ای"
    rid = _add_rem(owner, 0, f"🔁 <b>یادآوری دوره‌ای</b>\n{esc(txt)}", time.time() + sec, "remind")
    dbq("UPDATE reminders SET rep=? WHERE id=?", (int(sec), rid))
    await say(ev, f"✅ یادآور دوره‌ای #{rid} تنظیم شد؛ هر {fmt_dur(sec)} تکرار می‌شود. (حذف: <code>.حذف یادآور {rid}</code>)")


@reg("بهترین ساعت", "ساعت پست", "besthour")
async def c_besthour(ev, owner, a):
    ch = a[0] if a else ev.chat_id
    try: ch = int(dg(str(ch))) if str(dg(str(ch))).lstrip("-").isdigit() else ch
    except Exception: pass
    posts = []
    async for m in ev.client.iter_messages(ch, limit=200):
        if getattr(m, "views", None) and m.date: posts.append((m.date.astimezone(_tehran()).hour, m.views))
    if len(posts) < 10: await say(ev, "ℹ️ برای آمار دست‌کم ۱۰ پست دارای بازدید لازم است. مثال: <code>.بهترین ساعت @channel</code>"); return
    by = {}
    for h, v in posts: by.setdefault(h, []).append(v)
    avg = sorted(((sum(v) / len(v), h, len(v)) for h, v in by.items()), reverse=True)
    L = [f"📊 <b>بهترین ساعت انتشار (به وقت تهران)</b>", f"بر پایهٔ {fa(len(posts))} پست اخیر", ""]
    for i, (m_, h, n) in enumerate(avg[:3], 1): L.append(f" {['🥇','🥈','🥉'][i - 1]} ساعت {fa(f'{h:02d}')}:۰۰ — میانگین {fa(int(m_))} بازدید ({fa(n)} پست)")
    L.append(f"\n💡 پیشنهاد: پست‌های مهم را حدود ساعت {fa(f'{avg[0][1]:02d}')}:۰۰ منتشر کنید.")
    await say(ev, "\n".join(L))


@reg("تشخیص لحن", "tone")
async def c_tone_detect(ev, owner, a):
    t = " ".join(a)
    if not t and ev.reply_to_msg_id:
        rp = await ev.get_reply_message(); t = (rp.raw_text or "") if rp else ""
    if not t: await say(ev, "ℹ️ روی پیام ریپلای کنید یا بنویسید: <code>.تشخیص لحن متن</code>"); return
    await say(ev, f"🎭 <b>لحن پیام:</b> {tone_guess(t)}")


_TONE_W = {"😠 تند / عصبانی": ("لعنت", "مزخرف", "بی‌شعور", "احمق", "عصبانی", "ببند", "حرص", "اه ", "!!!", "کثافت"),
           "😢 غمگین": ("ناراحت", "غمگین", "گریه", "دلم گرفته", "افسرده", "تنهام", "متاسفم", "متأسفم", "😢", "😭"),
           "😄 شاد / دوستانه": ("ممنون", "عالی", "دمت گرم", "خوشحال", "😂", "😍", "❤️", "مرسی", "خوبه", "هورا", "😊", "😄"),
           "❓ پرسشی": ("؟", "?", "چرا", "چطور", "کجا", "کی ", "آیا"),
           "🎩 رسمی": ("با احترام", "محترم", "خواهشمند", "جناب", "سرکار", "ضمن تشکر")}

def tone_guess(t):
    sc = {k: sum(1 for w in ws if w in t) for k, ws in _TONE_W.items()}
    k = max(sc, key=sc.get)
    return k if sc[k] else "😐 خنثی"


#@@MODULE admin_panel
# -*- coding: utf-8 -*-
"""پنل ادمین کامل ققنوس v3 — کنترل کاربران، سلف، تنظیمات، پاسخ‌ها، کدها، تیکت‌ها، لاگ و بکاپ"""
import asyncio, csv, html, io, json, os, shutil, time
from datetime import datetime

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KM
import texts, ai_brain

C = None
H = "HTML"


def bind(core):
    global C
    C = core
    g = globals()
    for k, v in vars(core).items():
        if not k.startswith("__") and k not in g:
            g[k] = v


def esc(x): return html.escape(str(x if x is not None else "-"))
def dig(s): return (s or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
def tm(t): return datetime.fromtimestamp(t).strftime("%m/%d %H:%M") if t else "-"
def bk(cb="a:main"): return [[B("🔙 بازگشت", callback_data=cb)]]


# ---------------------------------------------------------------- تنظیمات قابل ویرایش
FEATURES = [
    ("feat_daily", "🎁 هدیه روزانه"), ("feat_referral", "🔗 رفرال"), ("feat_trial", "🧪 تست رایگان"),
    ("feat_bet", "🎰 شرطبندی"), ("feat_league", "🏆 لیگ، دوئل و ماموریت"), ("feat_games", "🎮 بازی‌ها"), ("feat_transfer", "🔁 انتقال سکه"),
    ("feat_gift", "🎟 کد هدیه"), ("feat_discount", "🏷 کد تخفیف"), ("feat_support", "📩 پشتیبانی"),
    ("feat_registration", "🚪 ثبت‌نام جدید"), ("feat_self_sale", "👻 فروش سلف"), ("feat_ai_brain", "🧠 مغز آفلاین AI"),
    ("ai_use_api", "🌐 AI آنلاین (API)"), ("use_12h_clock", "🕐 ساعت ۱۲ ساعته"), ("maintenance", "🛠 حالت تعمیرات"),
    ("force_channel_enabled", "📣 عضویت اجباری"),
]
NOTIFS = [("notify_new_user", "🆕 کاربر جدید"), ("notify_self", "👻 رویدادهای سلف"), ("notify_ticket", "📩 تیکت جدید"),
          ("notify_big_bet", "🎰 شرط بزرگ"), ("notify_error", "⚠️ خطاهای ربات")]
# (key, label, kind, min, max)  kind: price | setting
NUMS = {
    "pay": [("setting:pp_30", "📦 قیمت ۳۰ روزه (تومان)"), ("setting:pp_90", "📦 قیمت ۹۰ روزه (تومان)"), ("setting:pp_180", "📦 قیمت ۱۸۰ روزه (تومان)"),
            ("setting:pay_min", "📏 حداقل شارژ (تومان)"), ("setting:pay_max", "📏 حداکثر شارژ (تومان)")],
    "payref": [("setting:ref_paid_days", "🎁 روز سلف هدیه به دعوت‌کننده (بعد از خرید دعوت‌شده)")],
    "card": [("setting:card_name", "👤 نام صاحب کارت"), ("setting:card_number", "💳 شمارهٔ کارت")],
    "gw": [("setting:gw_merchant", "🔑 کد مرچنت زرین‌پال"), ("setting:gw_callback", "🔗 آدرس بازگشت درگاه")],
    "comp": [("setting:team_create_fee", "🛡 هزینهٔ ساخت تیم"), ("setting:team_max_members", "👥 حداکثر اعضای تیم"), ("setting:prize_team_1", "🥇 جایزهٔ هر عضو تیم اول هفته"),
             ("setting:prize_team_2", "🥈 جایزهٔ هر عضو تیم دوم"), ("setting:prize_team_3", "🥉 جایزهٔ هر عضو تیم سوم"), ("setting:bazaar_fee_pct", "🛒 کارمزد بازارچه (٪)"),
             ("setting:bazaar_min_price", "🛒 حداقل قیمت آگهی"), ("setting:bazaar_max_price", "🛒 حداکثر قیمت آگهی"), ("setting:gbomb_fee", "💣 ورودیه بمب گروهی"),
             ("setting:gbomb_fee_pct", "💣 کارمزد جایزه (٪)"), ("setting:gbomb_lobby_sec", "💣 ثانیهٔ ثبت‌نام"), ("setting:gbomb_prize", "💣 جایزه وقتی ورودیه ۰ است")],
    "chan": [("setting:league_channel", "📣 آیدی کانال (@یوزرنیم یا -100…)"), ("setting:chan_duel_min", "⚔️ حداقل مبلغ دوئل برای پست زنده در کانال"), ("setting:chan_week_post", "🗓 ارسال نتایج هفتگی به کانال (۱=بله ۰=نه)"),
             ("setting:chan_duel_post", "📡 پست زندهٔ دوئل‌های بزرگ (۱=بله ۰=نه)")],
    "league": [("setting:duel_fee_pct", "💸 کارمزد دوئل (٪)"), ("setting:trophy_win", "🏅 جام هر برد"), ("setting:trophy_loss", "📉 جام هر باخت"),
               ("setting:duel_min", "🔽 حداقل مبلغ دوئل"), ("setting:duel_max", "🔼 حداکثر مبلغ دوئل")],
    "prize": [("setting:prize_season_1", "🥇 فصل: روز سلف نفر اول"), ("setting:prize_season_2", "🥈 فصل: روز سلف نفر دوم"), ("setting:prize_season_3", "🥉 فصل: روز سلف نفر سوم"),
              ("setting:prize_week_1", "🥇 هفته: سکه‌ی نفر اول"), ("setting:prize_week_2", "🥈 هفته: سکه‌ی نفر دوم"), ("setting:prize_week_3", "🥉 هفته: سکه‌ی نفر سوم")],
    "mission": [("setting:mission_bet_target", "🎰 تعداد شرط برای ماموریت"), ("setting:mission_bet_reward", "🎰 پاداش ماموریت شرط"),
                ("setting:mission_duel_target", "⚔️ تعداد دوئل"), ("setting:mission_duel_reward", "⚔️ پاداش دوئل"),
                ("setting:mission_dwin_target", "🏆 تعداد برد دوئل"), ("setting:mission_dwin_reward", "🏆 پاداش برد دوئل")],
    "assist": [("setting:assist_offline_min", "⏱ آفلاین حساب‌شدن بعد از (دقیقه)"), ("setting:assist_pause_min", "🤫 مکث دستیار بعد از جواب خودم (دقیقه)"),
               ("setting:learn_max", "🧠 سقف جمله‌ی یادگیری هر کاربر (ادمین نامحدود)"), ("setting:ai_timeout", "⚡ حداکثر انتظار AI (ثانیه)"),
               ("setting:ai_max_tokens", "✂️ حداکثر طول جواب AI")],
    "eco": [("price:new_user", "🎉 سکه‌ی عضو جدید"), ("price:daily", "🎁 هدیه روزانه (پایه)"), ("price:referral_bonus", "🔗 پاداش رفرال"),
            ("setting:trial_bonus_coins", "🧪 سکه تست رایگان"), ("setting:daily_streak_bonus", "🔥 پاداش روز پیاپی (هر روز)"),
            ("setting:daily_max_bonus", "🔥 سقف پاداش پیاپی"), ("setting:daily_cooldown_h", "⏱ فاصله‌ی هدیه (ساعت)"),
            ("setting:transfer_fee_pct", "💸 کارمزد انتقال (٪)"), ("setting:transfer_min", "🔁 حداقل انتقال")],
    "self": [("price:self_activate", "🔓 هزینه فعال‌سازی سلف"), ("price:self_per_day", "📆 هزینه هر روز تمدید"),
             ("setting:self_default_minutes", "⏳ مدت پیش‌فرض سلف (دقیقه)")],
    "bet": [("setting:bet_min", "⬇️ حداقل شرط"), ("setting:bet_max", "⬆️ حداکثر شرط"), ("setting:bet_win_pct", "🏆 شانس برد (٪)"),
            ("setting:bet_lose_pct", "💀 شانس باخت (٪)"), ("setting:bet_tie_pct", "🤝 شانس مساوی (٪) — خودکار"),
            ("setting:big_bet_threshold", "🔔 حد اعلان شرط بزرگ")],
    "reply": [("setting:cd_enemy", "⚔️ فاصله‌ی پاسخ به دشمن (ثانیه؛ ۰ = هر پیام)"), ("setting:cd_friend", "💛 فاصله‌ی پاسخ به دوست (ثانیه)"),
              ("setting:cd_rafigh", "🤝 فاصله‌ی پاسخ به رفیق (ثانیه)"), ("setting:reply_delay_min", "⏳ حداقل تأخیر پاسخ (ثانیه)"), ("setting:reply_delay_max", "⏳ حداکثر تأخیر پاسخ (ثانیه)")],
    "sys": [("setting:ai_system", "📝 پرامپت سیستمی هوش مصنوعی"), ("setting:rate_limit_per_minute", "🚦 حد پیام در دقیقه"), ("setting:force_channel", "📣 کانال عضویت (@یوزرنیم)"),
            ("setting:ai_api_key", "🔑 کلید API هوش مصنوعی"), ("setting:ai_base_url", "🌐 آدرس API"), ("setting:ai_model", "🧬 نام مدل")],
}
LABEL = {k: l for v in NUMS.values() for k, l in v}
LABEL.update({k: l for k, l in FEATURES}); LABEL.update({k: l for k, l in NOTIFS})
EMO = {"enemy": "⚔️ دشمن", "friend": "💛 دوست", "rafigh": "🤝 رفیق"}


def val(kind, k):
    return get_price(k) if kind == "price" else get_setting(k)


def mask(k, v):
    return (v[:4] + "•••" + v[-3:]) if k.endswith(("api_key", "gw_merchant")) and len(v) > 8 else (v or "—")


# ---------------------------------------------------------------- نما
async def show(update, text, kb):
    q = update.callback_query
    try:
        await q.edit_message_text(text[:4000], reply_markup=KM(wrap(kb)), parse_mode=H, disable_web_page_preview=True)
    except Exception as e:
        if "not modified" not in str(e).lower(): log.warning(f"adm edit: {e}")


def wrap(kb):
    import ui
    return ui.wrap_kb(kb, ui._INLINE.get())


async def say(update, text, kb=None):
    return await update.effective_message.reply_text(text[:4000], reply_markup=KM(kb) if kb else None, parse_mode=H, disable_web_page_preview=True)


def ask(ctx, key, **payload):
    ctx.user_data["await"] = f"adm:{key}"; ctx.user_data["adm"] = payload


def stats_text():
    now = time.time(); day = now - 86400
    n = lambda q, p=(): one(q, p)[0] or 0
    total = n("SELECT COUNT(*) FROM users"); new24 = n("SELECT COUNT(*) FROM users WHERE created_at>?", (day,))
    act24 = n("SELECT COUNT(*) FROM users WHERE last_seen>?", (day,)); banned = n("SELECT COUNT(*) FROM users WHERE banned=1")
    coins = n("SELECT COALESCE(SUM(credits),0) FROM users WHERE is_admin=0")
    selfs = n("SELECT COUNT(*) FROM self_sessions WHERE active=1 AND (expires_at IS NULL OR expires_at>?)", (now,))
    tick = n("SELECT COUNT(*) FROM tickets WHERE status='open'")
    bets = n("SELECT COUNT(*) FROM events WHERE kind='bet' AND created_at>?", (day,))
    # سود/زیان خانه از شرط‌ها (۲۴ ساعت)
    house = -n("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind LIKE 'bet_%' AND created_at>?", (day,))
    return (f"🛡 <b>پنل ادمین ققنوس {VERSION}</b>\n━━━━━━━━━━━━━━━\n"
            f"👥 کاربران: <b>{total}</b> | 🆕 ۲۴ساعت: <b>{new24}</b> | 🟢 فعال ۲۴ساعت: <b>{act24}</b>\n"
            f"🚫 مسدود: <b>{banned}</b> | 💰 سکه‌ی در گردش: <b>{coins}</b>\n"
            f"👻 سلف فعال: <b>{selfs}</b> | 🔌 متصل: <b>{len(self_clients)}</b>\n"
            f"📩 تیکت باز: <b>{tick}</b> | 🎰 شرط ۲۴ساعت: <b>{bets}</b> (سود ربات: {house:+d})\n"
            f"⏱ آپتایم: {fmt_dur(time.time() - STARTED_AT)} | 🧠 مغز: {ai_brain.count_triggers()}\n"
            f"{'🛠 <b>حالت تعمیرات روشنه!</b>' if feat('maintenance') else '🟢 ربات عادی کار می‌کنه'}")


ADMIN_CATS = {
    "dash": ("📊 داشبورد", [("📊 آمار و لیدربورد", "a:stats"), ("🪵 لاگ‌ها", "a:logs"), ("📡 وضعیت سرور", "a:server"), ("🔔 اعلان‌های من", "a:notif")]),
    "users": ("👥 کاربران", [("👥 لیست کاربران", "a:users:0"), ("🔎 جستجوی کاربر", "a:find"), ("🧰 عملیات گروهی (همه)", "a:bulk"), ("📩 تیکت‌ها", "a:tickets")]),
    "selfs": ("👻 سلف‌ها", [("👻 مدیریت سلف‌ها", "a:selfs:0"), ("➕ سلف برای دیگران", "a:grant"), ("💲 قیمت سلف", "a:nums:self"),
                            ("💬 پیام‌های سلف", "a:sm:0"), ("⏱ رفتار پاسخ‌ها", "a:nums:reply")]),
    "eco": ("💰 اقتصاد", [("💰 اقتصاد و قیمت‌ها", "a:nums:eco"), ("🎟 کدهای هدیه", "a:codes:gift"), ("🏷 کدهای تخفیف", "a:codes:disc")]),
    "games": ("🎮 بازی‌ها", [("🎰 تنظیمات شرطبندی", "a:nums:bet"), ("🏆 لیگ و دوئل", "a:nums:league"), ("🎁 جوایز هفته و فصل", "a:nums:prize"), ("🎯 ماموریت‌های روزانه", "a:nums:mission"), ("📣 کانال نتایج/دوئل زنده", "a:nums:chan"), ("🏟 تورنمنت", "a:trn"), ("⚙️ تیم، بازارچه و بمب", "a:nums:comp")]),
    "texts": ("💬 پیام‌ها و پاسخ‌ها", [("📝 متن پیام‌های ربات", "a:texts"), ("🎭 لحن ربات", "a:tone"), ("⚔️ پاسخ‌های دشمن", "a:words:enemy"), ("💛 پاسخ‌های دوست", "a:words:friend"),
                                     ("🤝 پاسخ‌های رفیق", "a:words:rafigh"), ("😀 واکنش‌ها", "a:react")]),
    "comm": ("📣 ارتباط", [("📣 ارسال همگانی", "a:bc"), ("⏰ پیام زمان‌بندی‌شده", "a:sbc"), ("📩 تیکت‌ها", "a:tickets")]),
    "ai": ("🧠 هوش مصنوعی", [("🧠 تنظیمات هوش مصنوعی", "a:ai"), ("🤖 دستیار و یادگیری", "a:nums:assist")]),
    "sys": ("⚙️ سیستم", [("💳 حالت ربات (رایگان/پولی)", "a:pmode"), ("⚙️ ویژگی‌ها (روشن/خاموش)", "a:feat"), ("🔧 تنظیمات سیستم", "a:nums:sys"), ("💾 بکاپ و خروجی", "a:backup"), ("📡 وضعیت سرور", "a:server")]),
}


def kb_main():
    off = get_setting("maintenance") == "1"
    kb = [[B("🔴 ربات خاموش است — روشن کن" if off else "🟢 ربات روشن است — خاموش کن", callback_data="a:pwr")]]
    cats = admin_cats(); keys = list(cats)
    for k in range(0, len(keys), 2): kb.append([B(cats[x][0], callback_data=f"a:cat:{x}") for x in keys[k:k + 2]])
    kb.append([B("🔙 پنل کاربری", callback_data="m:main")])
    return kb


def kb_cat(key):
    title, items = admin_cats().get(key) or ("⚠️ این بخش در این حالت فعال نیست", []); kb, row = [], []
    for t, cb in items:
        row.append(B(t, callback_data=cb))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    return title, kb + bk()


BULK_ACTS = {"coin": "💰 افزودن سکه", "self": "👻 اعطای سلف", "msg": "✉️ ارسال پیام"}
BULK_FLT = {"all": "👥 همه‌ی کاربران", "selfers": "👻 فقط سلف‌دارها", "noself": "🚫 بدون سلف", "act7": "🔥 فعال در ۷ روز اخیر"}


def bulk_ids(flt):
    now = time.time(); base = "SELECT user_id FROM users WHERE banned=0"
    act = "SELECT user_id FROM self_sessions WHERE active=1 AND (expires_at IS NULL OR expires_at>?)"
    if flt == "selfers": rows = all_(f"{base} AND user_id IN ({act})", (now,))
    elif flt == "noself": rows = all_(f"{base} AND user_id NOT IN ({act})", (now,))
    elif flt == "act7": rows = all_(f"{base} AND last_seen>?", (now - 7 * 86400,))
    else: rows = all_(base)
    return [r[0] for r in rows]


# ---------------------------------------------------------------- کاربر
def user_card(uid):
    u = get_user(uid)
    if not u: return None
    s = get_session(uid); st = one("SELECT wins,losses,total_bet FROM user_stats WHERE user_id=?", (uid,)) or (0, 0, 0)
    rc = one("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,))[0]; note = one("SELECT note FROM user_notes WHERE user_id=?", (uid,))
    ref = f" | دعوت‌کننده <code>{u[8]}</code>" if u[8] else ""
    sl = (f"🟢 فعال ({fmt_dur(s[4] - time.time())})" if session_active(uid) else "⚪ غیرفعال")
    g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
    money = f"💵 کیف پول: <b>{fmt_toman(tw_get(uid))}</b>" if paid_mode() else f"💰 سکه: <b>{u[3]}</b> | 🏷 {get_title(u[3])}"
    return (f"👤 <b>{esc(u[2])}</b> @{esc(u[1])}\n🆔 <code>{uid}</code>\n━━━━━━━━━━━━━━━\n{money}\n"
            f"👑 ادمین: {'✅' if u[4] else '❌'} | 🚫 مسدود: {'✅' if u[5] else '❌'}\n👻 سلف: {sl}" + (f" | 🎁 هدیه‌ی در انتظار: {fmt_dur(g[0] * 60)}" if g else "") +
            f"\n🎮 برد/باخت: {st[0]}/{st[1]} | 🎲 کل شرط: {st[2]}\n🔥 پیاپی: {u[7] or 0} | 👥 دعوت: {rc}{ref}\n"
            f"💬 پیام‌ها: {one('SELECT COALESCE(msg_count,0) FROM users WHERE user_id=?', (uid,))[0]}\n📅 عضویت: {tm(u[9])} | 👁 آخرین فعالیت: {tm(one('SELECT last_seen FROM users WHERE user_id=?', (uid,))[0])}"
            + (f"\n📝 یادداشت: {esc(note[0])}" if note and note[0] else ""))


def kb_user(uid):
    u = get_user(uid)
    coin_row = [B("💵 کیف پول تومانی", callback_data=f"a:tw:{uid}"), B("➖ کاهش مدت سلف", callback_data=f"a:sred:{uid}")] if paid_mode() else \
               [B("➕ سکه", callback_data=f"a:coin:{uid}:+"), B("➖ سکه", callback_data=f"a:coin:{uid}:-"), B("🎯 تنظیم", callback_data=f"a:coin:{uid}:=")]
    return [coin_row,
            [B("✅ آزاد" if u[5] else "🚫 مسدود", callback_data=f"a:ban:{uid}"), B("👑 ادمین" if not u[4] else "👤 حذف ادمین", callback_data=f"a:adm:{uid}")],
            [B("👻 اعطای سلف", callback_data=f"a:grantu:{uid}"), B("⛔ لغو سلف", callback_data=f"a:revoke:{uid}")] + ([] if paid_mode() else [B("➖ کاهش مدت سلف", callback_data=f"a:sred:{uid}")]),
            [B("✉️ پیام به کاربر", callback_data=f"a:dm:{uid}"), B("📝 یادداشت", callback_data=f"a:note:{uid}")],
            [B("🧾 تراکنش‌ها", callback_data=f"a:utx:{uid}"), B("🪵 رویدادها", callback_data=f"a:uev:{uid}")],
            [B("🔄 ریست هدیه روزانه", callback_data=f"a:rstd:{uid}"), B("🗑 ریست سلف‌ها (لیست‌ها)", callback_data=f"a:rstl:{uid}")],
            [B("🔙 لیست کاربران", callback_data="a:users:0")]]


# ---------------------------------------------------------------- حالت پولی (ادمین)
PAID_A = {"pmode", "pmodeset", "rcs", "rcv", "rcok", "rcno", "rcamt", "tw", "twop", "twh", "sales", "sred", "payset", "ptog"}

PAY_CAT = ("💳 مالی و فروش", [("📥 رسیدهای در انتظار", "a:rcs"), ("📈 گزارش فروش", "a:sales"), ("💵 قیمت اشتراک‌ها", "a:nums:pay"), ("💳 تنظیمات پرداخت", "a:payset"),
                              ("🏷 کدهای تخفیف", "a:codes:disc"), ("🎁 رفرال (روز هدیه)", "a:nums:payref")])


def admin_cats():
    c = dict(ADMIN_CATS)
    if not paid_mode(): return c
    for k in ("eco", "games"): c.pop(k, None)
    t, items = c["selfs"]; c["selfs"] = (t, [i for i in items if i[1] != "a:nums:self"])
    out = {}
    for k, v in c.items():
        out[k] = v
        if k == "selfs": out["pay"] = PAY_CAT
    return out


async def edit_any(q, text, kb=None):
    """ویرایش پیام متنی یا کپشن پیام عکس‌دار"""
    mk = KM(wrap(kb)) if kb else None
    try: await q.edit_message_text(text[:4000], reply_markup=mk, parse_mode=H, disable_web_page_preview=True); return
    except Exception as e:
        if "not modified" in str(e).lower(): return
    try: await q.edit_message_caption(caption=text[:1000], reply_markup=mk, parse_mode=H)
    except Exception as e:
        if "not modified" not in str(e).lower(): log.warning(f"edit_any: {e}")


def receipt_card(r):
    st = {"pending": "⏳ در انتظار", "approved": "✅ تأیید شده", "rejected": "❌ رد شده"}.get(r[5], r[5])
    return (f"🧾 <b>رسید #{r[0]}</b> ({'کارت به کارت' if r[3] == 'card' else 'آنلاین'})\n👤 {user_label(r[1])}\n💵 مبلغ: <b>{fmt_toman(r[2])}</b>\n📌 وضعیت: {st}\n🕐 {datetime.fromtimestamp(r[6] or 0).strftime('%Y/%m/%d %H:%M')}"
            + (f"\n📝 توضیح: {esc(r[8])}" if r[8] else ""))


async def notify_receipt_ok(ctx, uid, amt):
    try: await ctx.bot.send_message(uid, texts.render("pay_rcpt_ok", amount=fmt_toman(amt), bal=fmt_toman(tw_get(uid))), parse_mode=H)
    except Exception: pass


async def paid_admin(update, ctx, a, p, me):
    q = update.callback_query
    if a == "pmode":
        on = paid_mode()
        await show(update, f"💳 <b>حالت ربات</b>\n━━━━━━━━━━━━━━━\nحالت فعلی: <b>{'پولی (اشتراکی)' if on else 'رایگان (سکه‌ای)'}</b>\n\n"
                           "• رایگان: سکه، بازی، لیگ، ماموریت و… فعال است.\n• پولی: بدون سکه و بازی؛ کاربران با کیف پول تومانی اشتراک سلف می‌خرند و پنل ادمین بخش مالی دارد.\n\n"
                           "ℹ️ با تغییر حالت هیچ داده‌ای پاک نمی‌شود و هر زمان می‌توانید برگردید.",
                   [[B("🔁 تغییر به حالت " + ("رایگان" if on else "پولی"), callback_data=f"a:pmodeset:{0 if on else 1}")]] + bk("a:cat:sys")); return True
    if a == "pmodeset":
        set_setting("paid_mode", "1" if p[2] == "1" else "0"); log_admin(me, "paid_mode", p[2])
        await show(update, f"✅ حالت ربات روی <b>{'پولی' if p[2] == '1' else 'رایگان'}</b> تنظیم شد.", [[B("🛡 پنل ادمین", callback_data="a:main")]]); return True
    if a == "payset":
        tg = lambda k, d="0": get_setting(k) == "1" if d == "0" else get_setting(k) != "0"
        gw = tg("gw_enabled"); sb = tg("gw_sandbox"); cd = tg("card_enabled", "1")
        await show(update, f"💳 <b>تنظیمات پرداخت</b>\n━━━━━━━━━━━━━━━\n💳 کارت به کارت: <b>{'روشن' if cd else 'خاموش'}</b>\n • نام: {esc(get_setting('card_name'))}\n • شماره: <code>{esc(get_setting('card_number'))}</code>\n\n"
                           f"🌐 درگاه آنلاین (زرین‌پال): <b>{'روشن' if gw else 'خاموش'}</b>{' (حالت تست)' if sb else ''}\n • مرچنت: <code>{esc(mask('gw_merchant', get_setting('gw_merchant')))}</code>\n • آدرس بازگشت: {esc(get_setting('gw_callback') or 'پیش‌فرض (لینک ربات)')}\n\n"
                           f"📏 حداقل شارژ: {fmt_toman(pay_min())} | حداکثر: {fmt_toman(pay_max())}",
                   [[B(f"{'🟢' if cd else '🔴'} کارت به کارت", callback_data="a:ptog:card_enabled"), B(f"{'🟢' if gw else '🔴'} درگاه آنلاین", callback_data="a:ptog:gw_enabled")],
                    [B(f"{'🟢' if sb else '🔴'} حالت تست درگاه", callback_data="a:ptog:gw_sandbox")],
                    [B("✏️ نام صاحب کارت", callback_data="a:num:card:setting:card_name"), B("✏️ شمارهٔ کارت", callback_data="a:num:card:setting:card_number")],
                    [B("🔑 کد مرچنت", callback_data="a:num:gw:setting:gw_merchant"), B("🔗 آدرس بازگشت", callback_data="a:num:gw:setting:gw_callback")],
                    [B("📏 حداقل شارژ", callback_data="a:num:pay:setting:pay_min"), B("📏 حداکثر شارژ", callback_data="a:num:pay:setting:pay_max")]] + bk("a:cat:pay")); return True
    if a == "ptog":
        k = p[2]
        if k not in ("card_enabled", "gw_enabled", "gw_sandbox"): return True
        cur = get_setting(k) != "0" if k == "card_enabled" else get_setting(k) == "1"
        set_setting(k, "0" if cur else "1"); await paid_admin(update, ctx, "payset", p, me); return True
    if a == "rcs":
        rows = all_("SELECT id,user_id,amount,kind,status FROM receipts WHERE status='pending' ORDER BY id LIMIT 20")
        rec = all_("SELECT id,user_id,amount,kind,status FROM receipts WHERE status!='pending' ORDER BY id DESC LIMIT 8")
        kb = [[B(f"⏳ #{r[0]} | {r[1]} | {fmt_toman(r[2])}", callback_data=f"a:rcv:{r[0]}")] for r in rows]
        kb += [[B(f"{'✅' if r[4] == 'approved' else '❌'} #{r[0]} | {r[1]} | {fmt_toman(r[2])}", callback_data=f"a:rcv:{r[0]}")] for r in rec]
        await show(update, f"📥 <b>رسیدها</b>\n━━━━━━━━━━━━━━━\nدر انتظار: <b>{len(rows)}</b>" + ("" if rows or rec else "\nرسیدی ثبت نشده."), kb + bk("a:cat:pay")); return True
    if a == "rcv":
        r = receipt_get(int(p[2]))
        if not r: await q.answer("پیدا نشد", show_alert=True); return True
        kb = KM([[B("✅ تأیید", callback_data=f"a:rcok:{r[0]}"), B("❌ رد", callback_data=f"a:rcno:{r[0]}")], [B("✏️ تغییر مبلغ و تأیید", callback_data=f"a:rcamt:{r[0]}")]]) if r[5] == "pending" else None
        try:
            if r[4] and r[3] == "card": await ctx.bot.send_photo(me, r[4], caption=receipt_card(r), parse_mode=H, reply_markup=kb)
            else: await ctx.bot.send_message(me, receipt_card(r), parse_mode=H, reply_markup=kb)
        except Exception:
            try: await ctx.bot.send_document(me, r[4], caption=receipt_card(r), parse_mode=H, reply_markup=kb)
            except Exception as e: await ctx.bot.send_message(me, receipt_card(r) + f"\n⚠️ فایل رسید قابل ارسال نبود: {esc(e)}", parse_mode=H, reply_markup=kb)
        return True
    if a == "rcok":
        rid = int(p[2]); ok_, uid, amt = receipt_approve(rid, me)
        if not ok_: await q.answer("⚠️ این رسید قبلاً بررسی شده است.", show_alert=True); return True
        log_admin(me, "receipt_ok", str(rid), {"amt": amt}); await notify_receipt_ok(ctx, uid, amt)
        await edit_any(q, receipt_card(receipt_get(rid)), [[B("👤 کاربر", callback_data=f"a:u:{uid}")]]); return True
    if a == "rcno":
        rid = int(p[2]); r = receipt_get(rid)
        if not r or r[5] != "pending": await q.answer("⚠️ این رسید قبلاً بررسی شده است.", show_alert=True); return True
        ask(ctx, "rcno", rid=rid); await ctx.bot.send_message(me, f"❌ دلیل رد رسید #{rid} را بنویسید (برای متن پیش‌فرض «-» بفرستید):"); return True
    if a == "rcamt":
        rid = int(p[2]); r = receipt_get(rid)
        if not r or r[5] != "pending": await q.answer("⚠️ این رسید قبلاً بررسی شده است.", show_alert=True); return True
        ask(ctx, "rcamt", rid=rid); await ctx.bot.send_message(me, f"✏️ مبلغ تأییدی رسید #{rid} را به تومان بفرستید (مبلغ اعلامی: {fmt_toman(r[2])}):"); return True
    if a == "tw":
        uid = int(p[2]); u = get_user(uid)
        if not u: await q.answer("کاربر نیست", show_alert=True); return True
        await show(update, f"💵 <b>کیف پول تومانی</b>\n👤 {user_label(uid)}\n💰 موجودی: <b>{fmt_toman(tw_get(uid))}</b>",
                   [[B("➕ افزایش", callback_data=f"a:twop:{uid}:+"), B("➖ کاهش", callback_data=f"a:twop:{uid}:-"), B("🎯 تنظیم", callback_data=f"a:twop:{uid}:=")],
                    [B("📜 تاریخچه", callback_data=f"a:twh:{uid}")]] + bk(f"a:u:{uid}")); return True
    if a == "twop":
        ask(ctx, "twop", uid=int(p[2]), op=p[3]); verb = {"+": "افزودن", "-": "کسر", "=": "تنظیم موجودی روی"}[p[3]]
        await show(update, f"💵 مبلغ {verb} (تومان) را بفرستید:", bk(f"a:tw:{p[2]}")); return True
    if a == "twh":
        rows = all_("SELECT kind,amount,created_at FROM wtx WHERE user_id=? ORDER BY id DESC LIMIT 20", (int(p[2]),))
        await show(update, "📜 <b>تاریخچهٔ کیف پول</b>\n\n" + ("\n".join(f"{'🟢' if r[1] > 0 else '🔴'} {esc(r[0])}: {fmt_toman(abs(r[1]))} — {datetime.fromtimestamp(r[2] or 0).strftime('%m/%d %H:%M')}" for r in rows) or "—"), bk(f"a:tw:{p[2]}")); return True
    if a == "sales":
        r = sales_report(); last = all_("SELECT user_id,days,price,created_at FROM orders ORDER BY id DESC LIMIT 10")
        await show(update, "📈 <b>گزارش فروش</b>\n━━━━━━━━━━━━━━━\n"
                   f"📅 امروز: {fa(r['today'][0])} سفارش | {fmt_toman(r['today'][1])}\n🗓 ۷ روز: {fa(r['week'][0])} سفارش | {fmt_toman(r['week'][1])}\n📆 ۳۰ روز: {fa(r['month'][0])} سفارش | {fmt_toman(r['month'][1])}\n🧮 کل: {fa(r['all'][0])} سفارش | {fmt_toman(r['all'][1])}\n\n"
                   f"💰 کل شارژهای تأییدشده: {fa(r['charges'][0])} بار | {fmt_toman(r['charges'][1])}\n👛 مجموع موجودی کیف‌پول‌ها: {fmt_toman(r['wallets'])}\n\n🧾 <b>آخرین فروش‌ها</b>\n" +
                   ("\n".join(f" • {x[0]} | {fa(x[1])} روز | {fmt_toman(x[2])} | {datetime.fromtimestamp(x[3] or 0).strftime('%m/%d %H:%M')}" for x in last) or " —"), bk("a:cat:pay")); return True
    if a == "sred":
        ask(ctx, "sred", uid=int(p[2])); await show(update, "➖ <b>کاهش مدت سلف</b>\nمقدار کاهش را بفرستید (مثال: <code>2 روز</code> یا <code>5 ساعت</code>):", bk(f"a:u:{p[2]}")); return True
    return False


async def paid_admin_text(update, ctx, key, pl, text, me):
    ok = lambda t, kb=None: say(update, t, kb or bk())
    if key == "rcno":
        note = "" if text.strip() == "-" else text.strip()[:200]
        r_ok, uid = receipt_reject(pl["rid"], me, note or "مغایرت یا ناخوانا بودن رسید")
        if not r_ok: await ok("⚠️ این رسید قبلاً بررسی شده است."); return True
        log_admin(me, "receipt_no", str(pl["rid"]))
        try: await ctx.bot.send_message(uid, texts.render("pay_rcpt_no", id=pl["rid"], note=esc(note or "مغایرت یا ناخوانا بودن رسید")), parse_mode=H)
        except Exception: pass
        await ok(f"✅ رسید #{pl['rid']} رد شد و به کاربر اطلاع داده شد.", bk("a:rcs")); return True
    if key == "rcamt":
        amt = parse_amount(text)
        if not amt: await ok("❌ مبلغ نامعتبر."); return True
        r_ok, uid, amt = receipt_approve(pl["rid"], me, amt)
        if not r_ok: await ok("⚠️ این رسید قبلاً بررسی شده است."); return True
        log_admin(me, "receipt_amt", str(pl["rid"]), {"amt": amt}); await notify_receipt_ok(ctx, uid, amt)
        await ok(f"✅ رسید #{pl['rid']} با مبلغ {fmt_toman(amt)} تأیید شد.", bk("a:rcs")); return True
    if key == "twop":
        v = parse_amount(text)
        if v is None: await ok("❌ عدد معتبر بفرست."); return True
        uid, op = pl["uid"], pl["op"]
        if op == "+": tw_add(uid, v, "admin_adjust", {"by": me})
        elif op == "-": tw_add(uid, -min(v, tw_get(uid)), "admin_adjust", {"by": me})
        else: tw_set(uid, v, me)
        log_admin(me, "twallet", str(uid), {"op": op, "v": v})
        try: await ctx.bot.send_message(uid, f"💰 موجودی کیف پول شما توسط ادمین تغییر کرد.\n • موجودی جدید: <b>{fmt_toman(tw_get(uid))}</b>", parse_mode=H)
        except Exception: pass
        await ok(f"✅ انجام شد. موجودی: <b>{fmt_toman(tw_get(uid))}</b>", bk(f"a:tw:{uid}")); return True
    if key == "sred":
        mins = parse_duration(text); uid = pl["uid"]
        if not mins: await ok("❌ مدت نامعتبر."); return True
        s = get_session(uid)
        if not (s and s[2] and s[4] and s[4] > time.time()): await ok("⚠️ این کاربر سلف فعال ندارد."); return True
        new = s[4] - mins * 60; dbq("UPDATE self_sessions SET expires_at=? WHERE user_id=?", (new, uid)); log_admin(me, "self_reduce", str(uid), {"min": mins})
        await ok(f"✅ {fmt_dur(mins * 60)} از مدت سلف کم شد. " + ("(اشتراک به پایان رسید و در بررسی بعدی غیرفعال می‌شود)" if new <= time.time() else f"باقی‌مانده: {fmt_dur(new - time.time())}"), bk(f"a:u:{uid}")); return True
    return False


# ---------------------------------------------------------------- رقابت و پیام زمان‌بندی‌شده (ادمین)
COMP_A = {"glog", "trn", "trnnew", "trnstart", "trncancel", "sbc", "sbcl", "sbcdel", "bcoff"}


def official_wrap(text):
    if get_setting("bc_official") == "0": return text
    return f"🦅 <b>اطلاعیه رسمی | ققنوس</b>\n\n{text}\n\n— تیم ققنوس"


async def comp_admin(update, ctx, a, p, me):
    q = update.callback_query
    if a == "glog":
        rows = all_("SELECT ts,chat_id,user_id,text FROM grp_log ORDER BY id DESC LIMIT 15")
        await show(update, "💬 <b>آخرین پیام‌هایی که ربات از گروه‌ها دریافت کرده</b>\n(اگر خالی است: حالت Privacy ربات را در BotFather غیرفعال کنید و ربات را ادمین گروه کنید)\n\n" +
                   ("\n".join(f"• {datetime.fromtimestamp(r[0], _tehran_tz()).strftime('%H:%M:%S')} | {r[1]} | {r[2]} | {esc(r[3][:40])}" for r in rows) or "هنوز پیامی دریافت نشده."), bk("a:backup")); return True
    if a == "bcoff":
        set_setting("bc_official", "1" if get_setting("bc_official") == "0" else "0"); a = "sbc"
    if a == "trn":
        t = tn_current()
        if not t:
            await show(update, "🏟 <b>تورنمنت</b>\n━━━━━━━━━━━━━━━\nتورنمنت فعالی نیست.", [[B("➕ ساخت تورنمنت", callback_data="a:trnnew")]] + bk("a:cat:games")); return True
        pl = tn_players(t[0])
        await show(update, f"🏟 <b>تورنمنت #{t[0]}</b>\n━━━━━━━━━━━━━━━\nوضعیت: {t[1]}\nشرکت‌کنندگان: {len(pl)}/{t[4]}\nورودیه: {t[2]} | جایزه: {t[3]}\n" +
                   (f"شروع: {datetime.fromtimestamp(t[6], _tehran_tz()).strftime('%Y/%m/%d %H:%M')}" if t[6] else "شروع: با تکمیل ظرفیت یا دستی"),
                   ([[B("▶️ شروع همین الان", callback_data=f"a:trnstart:{t[0]}")]] if t[1] == "reg" else []) + [[B("🛑 لغو و برگشت ورودیه", callback_data=f"a:trncancel:{t[0]}")]] + bk("a:cat:games")); return True
    if a == "trnnew":
        if tn_current(): await q.answer("یک تورنمنت فعال است.", show_alert=True); return True
        ask(ctx, "trnnew"); await show(update, "🏟 <b>ساخت تورنمنت</b>\nبفرستید: <code>ورودیه جایزه ظرفیت [شروع]</code>\nمثال: <code>100 500 8</code> یا با زمان شروع: <code>100 500 8 2 ساعت</code>\nظرفیت: ۴، ۸، ۱۶ یا ۳۲", bk("a:trn")); return True
    if a == "trnstart":
        await q.answer("⏳ در حال برگزاری…"); asyncio.create_task(tn_run(ctx.bot, int(p[2]))); await show(update, "▶️ تورنمنت شروع شد؛ نتایج به بازیکنان و کانال ارسال می‌شود.", bk("a:trn")); return True
    if a == "trncancel":
        await q.answer("لغو شد" if tn_cancel(int(p[2])) else "امکان لغو نیست", show_alert=True); await show(update, "🏟 تورنمنت لغو شد.", bk("a:cat:games")); return True
    if a == "sbc":
        rows = all_("SELECT id,text,send_at FROM sched_msgs WHERE done=0 ORDER BY send_at LIMIT 10")
        await show(update, "⏰ <b>پیام زمان‌بندی‌شده</b>\n━━━━━━━━━━━━━━━\nارسال همگانی به همهٔ کاربران در زمان مشخص.\n" + f"قالب رسمی «تیم ققنوس»: <b>{'روشن' if get_setting('bc_official') != '0' else 'خاموش'}</b>\n\n" +
                   ("\n".join(f"#{r[0]} | {datetime.fromtimestamp(r[2], _tehran_tz()).strftime('%m/%d %H:%M')} | {esc(r[1][:30])}" for r in rows) or "موردی در صف نیست."),
                   [[B("➕ زمان‌بندی پیام جدید", callback_data="a:sbcl")], [B("🔁 قالب رسمی روشن/خاموش", callback_data="a:bcoff")]] + [[B(f"🗑 حذف #{r[0]}", callback_data=f"a:sbcdel:{r[0]}")] for r in rows] + bk("a:cat:comm")); return True
    if a == "sbcl": ask(ctx, "sbc_text"); await show(update, "✍️ متن پیام را بفرستید:", bk("a:sbc")); return True
    if a == "sbcdel": dbq("DELETE FROM sched_msgs WHERE id=?", (int(p[2]),)); await show(update, "🗑 حذف شد.", bk("a:sbc")); return True
    return False


async def comp_admin_text(update, ctx, key, pl, text, me):
    ok = lambda t, kb=None: say(update, t, kb or bk())
    if key == "trnnew":
        parts = dig(text).split()
        try: fee, prize, size = int(parts[0]), int(parts[1]), int(parts[2])
        except Exception: await ok("❌ قالب نادرست. مثال: <code>100 500 8</code>"); return True
        st = 0
        if len(parts) > 3:
            mins = parse_duration(" ".join(parts[3:]))
            if not mins: await ok("❌ زمان شروع نامعتبر."); return True
            st = time.time() + mins * 60
        tid = tn_create(fee, prize, size, st)
        await ok(f"✅ تورنمنت #{tid} ساخته شد." if tid else "⚠️ یک تورنمنت فعال وجود دارد.", bk("a:trn")); return True
    if key == "sbc_text":
        ask(ctx, "sbc_time", t=text); await ok("⏰ زمان ارسال را بفرستید: ساعت تهران مثل <code>21:30</code> (امروز/فردا) یا فاصله مثل <code>2 ساعت</code>:", bk("a:sbc")); return True
    if key == "sbc_time":
        t = dig(text).strip(); m = re.match(r"^(\d{1,2}):(\d{2})$", t); now = datetime.now(_tehran_tz())
        if m:
            at = now.replace(hour=int(m.group(1)) % 24, minute=int(m.group(2)) % 60, second=0, microsecond=0)
            if at <= now: at += _td(days=1)
            ts = at.timestamp()
        else:
            mins = parse_duration(t)
            if not mins: await ok("❌ زمان نامعتبر."); return True
            ts = time.time() + mins * 60
        c = dbq("INSERT INTO sched_msgs (text,send_at,done) VALUES (?,?,0)", (pl["t"], ts))
        await ok(f"✅ پیام #{c.lastrowid} برای {datetime.fromtimestamp(ts, _tehran_tz()).strftime('%Y/%m/%d %H:%M')} زمان‌بندی شد.", bk("a:sbc")); return True
    return False


# ---------------------------------------------------------------- روتر کالبک
async def handle(update, ctx, d):
    q = update.callback_query; me = update.effective_user.id; p = d.split(":"); a = p[1]
    ctx.user_data["await"] = None
    if a in PAID_A and await paid_admin(update, ctx, a, p, me): return
    if a in COMP_A and await comp_admin(update, ctx, a, p, me): return

    if a == "main": await show(update, stats_text(), kb_main()); return
    if a == "cat":
        t, kb = kb_cat(p[2]); await show(update, f"{t}\n━━━━━━━━━━━━━━━\nیک گزینه را انتخاب کنید:", kb); return
    if a == "pwr":
        set_setting("maintenance", "0" if get_setting("maintenance") == "1" else "1"); log_admin(me, "power", get_setting("maintenance"))
        await show(update, stats_text(), kb_main()); return
    if a == "bulk":
        await show(update, "🧰 <b>عملیات گروهی</b>\n━━━━━━━━━━━━━━━\nکدام عملیات را می‌خواهید انجام دهید؟",
                   [[B(t, callback_data=f"a:bulkt:{k}")] for k, t in BULK_ACTS.items()] + bk("a:cat:users")); return
    if a == "bulkt":
        await show(update, f"{BULK_ACTS[p[2]]}\n━━━━━━━━━━━━━━━\nبرای چه کسی؟",
                   [[B("👤 یک کاربر", callback_data="a:find")]] + [[B(t, callback_data=f"a:bulkf:{p[2]}:{k}")] for k, t in BULK_FLT.items()] + bk("a:bulk")); return
    if a == "bulkf":
        act, flt = p[2], p[3]; n = len(bulk_ids(flt))
        hint = {"coin": "مقدار سکه برای هر نفر را بفرستید (مثلاً 50؛ منفی هم می‌شود):", "self": "مدت سلف را بفرستید (مثلاً «5 ساعت» یا «7 روز»):", "msg": "متن پیام را بفرستید:"}[act]
        ask(ctx, "bulkval", act=act, flt=flt); await show(update, f"{BULK_ACTS[act]} — {BULK_FLT[flt]} (<b>{n}</b> نفر)\n\n{hint}", bk("a:bulk")); return
    if a == "bulkgo":
        b = ctx.user_data.pop("bulk", None)
        if not b: await q.answer("⌛ منقضی شد؛ دوباره شروع کنید.", show_alert=True); return
        ids = bulk_ids(b["flt"]); ok_n = fail = 0; await q.answer("⏳ در حال اجرا…")
        for uid_ in ids:
            try:
                if b["act"] == "coin": add_credits(uid_, b["val"]); log_tx(uid_, "admin_bulk", b["val"], {"by": me})
                elif b["act"] == "self": await grant_self(uid_, b["val"], by=me)
                else: await ctx.bot.send_message(uid_, b["val"], parse_mode=H); await asyncio.sleep(0.05)
                ok_n += 1
            except Exception: fail += 1
        log_admin(me, "bulk", b["act"], {"flt": b["flt"], "n": ok_n})
        await show(update, f"✅ <b>انجام شد</b>\n━━━━━━━━━━━━━━━\nموفق: <b>{ok_n}</b> | ناموفق: <b>{fail}</b>", bk("a:bulk")); return
    if a == "bulkno": ctx.user_data.pop("bulk", None); await show(update, stats_text(), kb_main()); return
    if a == "stats":
        rows = all_("SELECT user_id,username,credits FROM users WHERE is_admin=0 ORDER BY credits DESC LIMIT 10")
        top = "\n".join(f"{i}. <code>{u}</code> @{esc(n)} — {c}" for i, (u, n, c) in enumerate(rows, 1)) or "—"
        ev = all_("SELECT kind,COUNT(*) FROM events WHERE created_at>? GROUP BY kind ORDER BY 2 DESC", (time.time() - 86400,))
        bt = one("SELECT COALESCE(SUM(CASE WHEN kind='bet_win' THEN 1 END),0),COALESCE(SUM(CASE WHEN kind='bet_lose' THEN 1 END),0),COALESCE(SUM(CASE WHEN kind='bet_tie' THEN 1 END),0) FROM transactions")
        await show(update, stats_text() + f"\n\n🏆 <b>ثروتمندان:</b>\n{top}\n\n📈 <b>رویدادهای ۲۴ساعت:</b>\n" + ("\n".join(f"• {esc(k)}: {c}" for k, c in ev) or "—") +
                   f"\n\n🎰 کل شرط‌ها — برد {bt[0]} | باخت {bt[1]} | مساوی {bt[2]}", bk()); return
    if a == "server":
        try:
            import resource; mem = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
        except Exception: mem = "?"
        sz = os.path.getsize(DB_PATH) // 1024 if os.path.exists(DB_PATH) else 0
        await show(update, f"📡 <b>وضعیت سرور</b>\n━━━━━━━━━━━━━━━\n⏱ آپتایم: {fmt_dur(time.time() - STARTED_AT)}\n🧠 رم پیک: {mem}MB\n🗄 دیتابیس: {sz}KB\n"
                           f"🔌 کلاینت‌های سلف: {len(self_clients)} | ⏸ متوقف: {len(self_paused)}\n📬 صف اعلان: {len(NOTIFY_Q)}\n🌐 هاست: {'✅' if HOSTED else '❌'} | ری‌استارت خودکار: {'✅' if AUTO_RESTART else '❌'} | پروکسی: {'✅' if (PROXY_URL or MTPROTO_PROXY) else '❌'}\n🤖 @{BOT_USERNAME}\n🧠 مغز: {ai_brain.count_triggers()} جمله",
                   [[B("🔄 تازه‌سازی", callback_data="a:server")]] + bk()); return

    # ---------- کاربران
    if a == "users":
        pg = int(p[2]); per = 8; tot = one("SELECT COUNT(*) FROM users")[0]
        rows = all_("SELECT user_id,first_name,username,credits,banned FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?", (per, pg * per))
        kb = [[B(f"{'🚫' if b else '👤'} {(n or '-')[:14]} | {c}💰", callback_data=f"a:u:{u}")] for u, n, un, c, b in rows]
        nav = []
        if pg > 0: nav.append(B("⬅️", callback_data=f"a:users:{pg - 1}"))
        nav.append(B(f"{pg + 1}/{max(1, (tot + per - 1) // per)}", callback_data="nop"))
        if (pg + 1) * per < tot: nav.append(B("➡️", callback_data=f"a:users:{pg + 1}"))
        kb += [nav, [B("🔎 جستجو", callback_data="a:find"), B("🚫 مسدودها", callback_data="a:banned")]] + bk()
        await show(update, f"👥 <b>کاربران</b> ({tot}) — جدیدترین‌ها", kb); return
    if a == "banned":
        rows = all_("SELECT user_id,first_name FROM users WHERE banned=1 LIMIT 30")
        await show(update, f"🚫 <b>مسدودها</b> ({len(rows)})", [[B(f"✅ {n or '-'} {u}", callback_data=f"a:u:{u}")] for u, n in rows] + bk("a:users:0")); return
    if a == "find": ask(ctx, "find"); await show(update, "🔎 آیدی عددی، یوزرنیم یا بخشی از اسم رو بفرست:", bk("a:users:0")); return
    if a == "u":
        uid = int(p[2]); t = user_card(uid)
        await show(update, t or "❌ پیدا نشد", kb_user(uid) if t else bk("a:users:0")); return
    if a == "coin":
        ask(ctx, "coin", uid=int(p[2]), op=p[3]); verb = {"+": "افزودن", "-": "کسر", "=": "تنظیم موجودی روی"}[p[3]]
        await show(update, f"💰 مقدار سکه‌ی {verb} را بفرست (کاربر <code>{p[2]}</code>):", bk(f"a:u:{p[2]}")); return
    if a == "ban":
        uid = int(p[2])
        if uid == ADMIN_ID: await q.answer("⛔ ادمین اصلی قابل مسدود نیست", show_alert=True); return
        u = get_user(uid); dbq("UPDATE users SET banned=? WHERE user_id=?", (0 if u[5] else 1, uid)); log_admin(me, "unban" if u[5] else "ban", str(uid))
        if not u[5]:
            await disconnect_self(uid); deactivate_self(uid)
        await show(update, user_card(uid), kb_user(uid)); return
    if a == "adm":
        uid = int(p[2])
        if uid == ADMIN_ID: await q.answer("⛔ ادمین اصلی ثابته", show_alert=True); return
        if me != ADMIN_ID: await q.answer("فقط ادمین اصلی", show_alert=True); return
        u = get_user(uid); dbq("UPDATE users SET is_admin=? WHERE user_id=?", (0 if u[4] else 1, uid)); log_admin(me, "toggle_admin", str(uid))
        await show(update, user_card(uid), kb_user(uid)); return
    if a == "dm": ask(ctx, "dm", uid=int(p[2])); await show(update, "✉️ متن پیام برای کاربر رو بفرست:", bk(f"a:u:{p[2]}")); return
    if a == "note": ask(ctx, "note", uid=int(p[2])); await show(update, "📝 یادداشت داخلی (فقط ادمین می‌بینه؛ «-» = پاک):", bk(f"a:u:{p[2]}")); return
    if a == "utx":
        rows = all_("SELECT kind,amount,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 25", (int(p[2]),))
        await show(update, f"🧾 <b>تراکنش‌های {p[2]}</b>\n" + ("\n".join(f"{'🟢' if x > 0 else ('🔴' if x < 0 else '⚪')} {esc(k)} {x:+d} — {tm(t)}" for k, x, t in rows) or "—"), bk(f"a:u:{p[2]}")); return
    if a == "uev":
        rows = all_("SELECT kind,meta,created_at FROM events WHERE user_id=? ORDER BY id DESC LIMIT 20", (int(p[2]),))
        await show(update, f"🪵 <b>رویدادهای {p[2]}</b>\n" + ("\n".join(f"• {esc(k)} {esc(m[:60])} — {tm(t)}" for k, m, t in rows) or "—"), bk(f"a:u:{p[2]}")); return
    if a == "rstd": dbq("UPDATE users SET last_daily=0, daily_streak=0 WHERE user_id=?", (int(p[2]),)); await q.answer("✅ ریست شد"); return
    if a == "rstl":
        dbq("DELETE FROM auto_replies WHERE owner_id=?", (int(p[2]),)); await q.answer("🗑 لیست‌های دشمن/دوست/رفیق/سکوت پاک شد", show_alert=True); return

    # ---------- سلف‌ها
    if a == "selfs":
        pg = int(p[2]); rows = list_active_sessions(); per = 8; sl = rows[pg * per:(pg + 1) * per]
        gr = one("SELECT COUNT(*) FROM self_grants")[0]
        kb = [[B(f"{'🔌' if uid in self_clients else '💤'} {uid} | {phone} | {fmt_dur(exp - time.time()) if exp else '∞'}", callback_data=f"a:s:{uid}")] for uid, phone, st, exp in sl]
        nav = []
        if pg > 0: nav.append(B("⬅️", callback_data=f"a:selfs:{pg - 1}"))
        if (pg + 1) * per < len(rows): nav.append(B("➡️", callback_data=f"a:selfs:{pg + 1}"))
        kb += ([nav] if nav else []) + [[B("➕ سلف برای دیگران", callback_data="a:grant")]] + bk()
        await show(update, f"👻 <b>سلف‌های فعال</b> ({len(rows)})\n🎁 هدیه‌های در انتظار ورود: {gr}\n🔌 = متصل | 💤 = قطع", kb); return
    if a == "s":
        uid = int(p[2]); s = get_session(uid)
        await show(update, f"👻 سلف {user_label(uid)}\n📱 {esc(s[1] if s else '-')}\n⏳ {fmt_dur(s[4] - time.time()) if s and s[4] else '-'}\n🔌 {'متصل' if uid in self_clients else 'قطع'} | {'⏸ متوقف' if uid in self_paused else '▶️ روشن'}",
                   [[B("⏱ تمدید", callback_data=f"a:grantu:{uid}"), B("⛔ لغو", callback_data=f"a:revoke:{uid}")],
                    [B("⏸/▶️ توقف/ادامه", callback_data=f"a:spause:{uid}"), B("🔌 اتصال مجدد", callback_data=f"a:sreco:{uid}")],
                    [B("👤 پروفایل کاربر", callback_data=f"a:u:{uid}")]] + bk("a:selfs:0")); return
    if a == "spause":
        uid = int(p[2]); (self_paused.discard if uid in self_paused else self_paused.add)(uid); await q.answer("انجام شد"); return
    if a == "sreco":
        ok = await ensure_connected(uid := int(p[2])); await q.answer("🟢 متصل شد" if ok else "🔴 اتصال ناموفق", show_alert=True); return
    if a == "revoke":
        uid = int(p[2]); await disconnect_self(uid); deactivate_self(uid); dbq("DELETE FROM self_grants WHERE user_id=?", (uid,)); log_admin(me, "revoke_self", str(uid))
        try: await ctx.bot.send_message(uid, "⛔ سلف شما توسط ادمین غیرفعال شد.")
        except Exception: pass
        await q.answer("⛔ لغو شد", show_alert=True); await show(update, stats_text(), kb_main()); return
    if a == "grant": ask(ctx, "grant_id"); await show(update, "➕ <b>سلف برای دیگران</b>\nآیدی عددی یا یوزرنیم کاربر رو بفرست (کاربر باید قبلاً ربات رو استارت کرده باشه):", bk()); return
    if a == "grantu": ask(ctx, "grant_time", uid=int(p[2])); await show(update, f"⏱ <b>سلف چقدر فعال بمونه؟</b> (کاربر <code>{p[2]}</code>)\nمثال: <code>30 دقیقه</code> | <code>5 ساعت</code> | <code>7 روز</code> | <code>2 ماه</code> | <code>1 سال</code>", bk(f"a:u:{p[2]}")); return

    # ---------- ویژگی‌ها
    if a == "feat":
        if len(p) > 2:
            k = p[2]
            if k in dict(FEATURES): set_setting(k, "0" if get_setting(k) == "1" else "1"); log_admin(me, "toggle", k, {"v": get_setting(k)})
        rows, r = [], []
        for k, l in FEATURES:
            r.append(B(f"{'🟢' if get_setting(k) == '1' else '🔴'} {l}", callback_data=f"a:feat:{k}"))
            if len(r) == 2: rows.append(r); r = []
        if r: rows.append(r)
        await show(update, "⚙️ <b>ویژگی‌های ربات</b>\nروی هر مورد بزن تا روشن/خاموش بشه.\n🟢 روشن | 🔴 خاموش", rows + bk()); return
    if a == "notif":
        if len(p) > 2 and p[2] in dict(NOTIFS): set_setting(p[2], "0" if get_setting(p[2]) == "1" else "1")
        await show(update, "🔔 <b>اعلان‌هایی که برای ادمین‌ها ارسال می‌شه</b>", [[B(f"{'🟢' if get_setting(k) == '1' else '🔴'} {l}", callback_data=f"a:notif:{k}")] for k, l in NOTIFS] + bk()); return
    if a == "nums":
        grp = p[2]; lines = []; kb = []
        for k, l in NUMS[grp]:
            kind, key = k.split(":"); v = val(kind, key); lines.append(f"{l}: <b>{esc(mask(key, str(v)))}</b>")
            kb.append([B(f"✏️ {l}", callback_data=f"a:num:{grp}:{k}")])
        t = {"eco": "💰 اقتصاد", "self": "👻 قیمت سلف", "bet": "🎰 شرطبندی", "sys": "🔧 سیستم", "reply": "⏱ رفتار پاسخ‌ها", "league": "🏆 لیگ و دوئل", "prize": "🎁 جوایز هفته و فصل", "mission": "🎯 ماموریت‌های روزانه", "assist": "🤖 دستیار و یادگیری"}.get(grp, "⚙️ تنظیمات")
        extra = f"\n\n🎯 مجموع شانس‌ها: برد {get_int('bet_win_pct')} + باخت {get_int('bet_lose_pct')} + مساوی {100 - get_int('bet_win_pct') - get_int('bet_lose_pct')} = 100" if grp == "bet" else ""
        await show(update, f"<b>{t}</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(lines) + extra, kb + bk()); return
    if a == "num":
        grp, k = p[2], ":".join(p[3:]); ask(ctx, "num", grp=grp, k=k)
        await show(update, f"✏️ <b>{LABEL.get(k, k)}</b>\nمقدار فعلی: <code>{esc(mask(k.split(':')[1], str(val(*k.split(':')))))}</code>\nمقدار جدید رو بفرست" + (" («-» برای خالی کردن):" if k.startswith("setting:") else ":"), bk(f"a:nums:{grp}")); return

    # ---------- پاسخ‌های دشمن/دوست/رفیق
    if a == "words":
        cat = p[2]; ws = [w for w in get_setting(f"{cat}_default_words").split("\n") if w.strip()]
        if len(p) > 3 and p[3] == "del":
            i = int(p[4]);
            if 0 <= i < len(ws): ws.pop(i); set_setting(f"{cat}_default_words", "\n".join(ws)); log_admin(me, "word_del", cat)
        if len(p) > 3 and p[3] == "clear": ws = []; set_setting(f"{cat}_default_words", "")
        if len(p) > 3 and p[3] == "reset":
            ws = [w for w in DEFAULT_SETTINGS[f"{cat}_default_words"].split("\n")]; set_setting(f"{cat}_default_words", "\n".join(ws))
        PG = 20; pg = 0
        if len(p) > 3 and p[3] == "pg": pg = int(p[4])
        pg = max(0, min(pg, max(0, (len(ws) - 1) // PG)))
        lo_, hi_ = pg * PG, min(len(ws), pg * PG + PG)
        lines = [f"{i + 1}. {esc(w[:60])}" for i, w in enumerate(ws[lo_:hi_], start=lo_)] or ["(خالی)"]
        kb = [[B(f"🗑 {i + 1}", callback_data=f"a:words:{cat}:del:{i}") for i in range(j, min(j + 5, hi_))] for j in range(lo_, hi_, 5)]
        if len(ws) > PG:
            nav = []
            if pg > 0: nav.append(B("⬅️ قبلی", callback_data=f"a:words:{cat}:pg:{pg - 1}"))
            nav.append(B(f"{pg + 1}/{(len(ws) - 1) // PG + 1}", callback_data=f"a:words:{cat}:pg:{pg}"))
            if hi_ < len(ws): nav.append(B("بعدی ➡️", callback_data=f"a:words:{cat}:pg:{pg + 1}"))
            kb.append(nav)
        kb += [[B("➕ افزودن پاسخ", callback_data=f"a:wadd:{cat}"), B("✏️ جایگزینی همه", callback_data=f"a:wset:{cat}")],
               [B("🧹 پاک‌کردن همه", callback_data=f"a:words:{cat}:clear"), B("♻️ بازنشانی پیش‌فرض", callback_data=f"a:words:{cat}:reset")]] + bk()
        await show(update, f"{EMO[cat]} <b>پاسخ‌های سلف برای «{EMO[cat].split()[1]}»</b> ({len(ws)} پاسخ، بدون محدودیت)\n━━━━━━━━━━━━━━━\nاین پاسخ‌ها <b>به‌صورت زنده</b> برای همه‌ی سلف‌ها (قدیمی و جدید) استفاده می‌شن؛ یکی‌شون تصادفی انتخاب می‌شه.\n\n" + "\n".join(lines), kb); return
    if a == "wadd": ask(ctx, "wadd", cat=p[2]); await show(update, "➕ پاسخ(ها) رو بفرست؛ هر خط یک پاسخ:", bk(f"a:words:{p[2]}")); return
    if a == "wset": ask(ctx, "wset", cat=p[2]); await show(update, "✏️ همه‌ی پاسخ‌های جدید رو بفرست (هر خط یکی). لیست فعلی کامل جایگزین می‌شه:", bk(f"a:words:{p[2]}")); return
    if a == "react":
        kb = []; lines = []
        for c in ("enemy", "friend", "rafigh"):
            lines.append(f"{EMO[c]}: {esc(get_setting(f'react_{c}_emojis'))}"); kb.append([B(f"✏️ ایموجی‌های {EMO[c]}", callback_data=f"a:radd:{c}")])
        await show(update, "😀 <b>واکنش‌های خودکار (ریاکشن)</b>\nبا کاما جدا کن؛ یکی تصادفی انتخاب می‌شه.\n━━━━━━━━━━━━━━━\n" + "\n".join(lines), kb + bk()); return
    if a == "radd": ask(ctx, "radd", cat=p[2]); await show(update, "ایموجی‌ها رو با کاما بفرست: <code>😡,🤬,👎</code>", bk("a:react")); return

    # ---------- متن پیام‌ها
    if a == "tone":
        cur = get_setting("bot_tone") or "formal"
        await show(update, f"🎭 <b>لحن پیام‌های ربات</b>\nلحن فعلی: <b>{texts.TONE_NAMES.get(cur)}</b>\n━━━━━━━━━━━━━━━\nبا تغییر لحن، همه‌ی پیام‌های پیش‌فرض ربات عوض می‌شوند.\n✏️ پیام‌هایی که خودتان ویرایش کرده‌اید با تغییر لحن دست‌نخورده می‌مانند.\n(برای هر پیام می‌توانید در «📝 متن پیام‌های ربات» لحن جداگانه انتخاب کنید.)",
                   [[B(("✅ " if cur == t else "") + n, callback_data=f"a:tonepick:{t}")] for t, n in texts.TONE_NAMES.items()] + [[B("📝 ویرایش تک‌تک پیام‌ها", callback_data="a:texts")]] + bk()); return
    if a == "tonepick":
        if p[2] in texts.TONE_NAMES: set_setting("bot_tone", p[2]); await q.answer("✅ لحن عوض شد")
        p = ["a", "tone"]; a = "tone"
        cur = get_setting("bot_tone") or "formal"
        await show(update, f"🎭 <b>لحن پیام‌های ربات</b>\nلحن فعلی: <b>{texts.TONE_NAMES.get(cur)}</b>",
                   [[B(("✅ " if cur == t else "") + n, callback_data=f"a:tonepick:{t}")] for t, n in texts.TONE_NAMES.items()] + [[B("📝 ویرایش تک‌تک پیام‌ها", callback_data="a:texts")]] + bk()); return
    if a == "tmo":
        k, t = p[2], p[3]
        if t == "x": set_setting(f"tmo_{k}", "")
        elif t in texts.TONE_NAMES: set_setting(f"tmo_{k}", t)
        set_setting(f"txt_{k}", "") if len(p) > 4 and p[4] == "reset" else None
        await q.answer("✅ انجام شد")
        a = "text"; p = ["a", "text", k]
    if a == "texts":
        await show(update, "📝 <b>متن پیام‌های ربات</b>\nهر کدوم رو انتخاب کن تا ویرایش یا بازنشانی بشه.\nمتغیرها: <code>{name} {id} {coins} {title} {role} {self_state} {price_activate} {price_day} {daily} {ref} {trial}</code>",
                   [[B(("✏️ " if get_setting(f"txt_{k}") else "📄 ") + l, callback_data=f"a:text:{k}")] for k, l in texts.LABELS.items()] + bk()); return
    if a == "text":
        k = p[2]
        if len(p) > 3 and p[3] == "reset": set_setting(f"txt_{k}", ""); await q.answer("♻️ بازنشانی شد")
        otone = get_setting(f"tmo_{k}"); vs = texts.VARS.get(k, "{name} {id} {coins} {title} {role} {self_state}")
        await show(update, f"📝 <b>{texts.LABELS[k]}</b> {'(سفارشی)' if get_setting(f'txt_{k}') else '(پیش‌فرض لحن ' + texts.TONE_NAMES.get(texts.tone_of(k), '') + ')'}\n🔤 متغیرها: <code>{esc(vs)}</code>\n━━━━━━━━━━━━━━━\n{esc(texts.get(k))[:2600]}",
                   [[B("✏️ ویرایش", callback_data=f"a:tedit:{k}"), B("♻️ بازگشت به پیش‌فرض لحن", callback_data=f"a:text:{k}:reset")],
                    [B(("✅ " if otone == t else "") + n, callback_data=f"a:tmo:{k}:{t}") for t, n in texts.TONE_NAMES.items()],
                    [B("↩️ پیروی از لحن کلی" + (" ✅" if not otone else ""), callback_data=f"a:tmo:{k}:x")]] + bk("a:texts")); return
    if a == "tedit": ask(ctx, "tedit", k=p[2]); await show(update, "✏️ متن جدید رو بفرست. می‌تونی از تگ‌های HTML تلگرام (<code>&lt;b&gt;</code>, <code>&lt;i&gt;</code>, <code>&lt;code&gt;</code>) و متغیرها استفاده کنی:", bk(f"a:text:{p[2]}")); return

    # ---------- ارسال همگانی
    if a == "bc":
        tot = one("SELECT COUNT(*) FROM users WHERE banned=0")[0]; sl = len(list_active_sessions())
        await show(update, f"📣 <b>ارسال همگانی</b>\nگیرندگان را انتخاب کن:",
                   [[B(f"👥 همه ({tot})", callback_data="a:bcs:all"), B(f"👻 سلف‌دارها ({sl})", callback_data="a:bcs:self")],
                    [B("🟢 فعال ۷ روز اخیر", callback_data="a:bcs:active"), B("💤 غیرفعال‌ها", callback_data="a:bcs:inactive")]] + bk()); return
    if a == "bcs": ask(ctx, "bc", who=p[2]); await show(update, "✍️ متن پیام رو بفرست (HTML پشتیبانی می‌شه):", bk("a:bc")); return

    # ---------- کدها
    if a == "codes":
        kind = p[2]; tbl = "gift_codes" if kind == "gift" else "discount_codes"; col = "amount" if kind == "gift" else "percent"
        if len(p) > 3 and p[3] == "del": dbq(f"DELETE FROM {tbl} WHERE code=?", (p[4],))
        rows = all_(f"SELECT code,{col},max_uses,uses,expires_at FROM {tbl} ORDER BY created_at DESC LIMIT 20")
        lines = [f"• <code>{esc(c)}</code> — {'💰' if kind == 'gift' else '🏷'} {v}{'' if kind == 'gift' else '٪'} | {u}/{m} | {('تا ' + tm(e)) if e else '∞'}" for c, v, m, u, e in rows] or ["(خالی)"]
        kb = [[B(f"🗑 {c}", callback_data=f"a:codes:{kind}:del:{c}")] for c, *_ in rows[:10]] + [[B("➕ ساخت کد جدید", callback_data=f"a:cnew:{kind}")]] + bk()
        await show(update, f"{'🎟 کدهای هدیه' if kind == 'gift' else '🏷 کدهای تخفیف'}\n━━━━━━━━━━━━━━━\n" + "\n".join(lines), kb); return
    if a == "cnew":
        ask(ctx, "cnew", kind=p[2])
        await show(update, ("🎟 فرمت: <code>کد مقدار_سکه تعداد_استفاده [مدت]</code>\nمثال: <code>EID 100 50 7روز</code>" if p[2] == "gift" else
                            "🏷 فرمت: <code>کد درصد تعداد_استفاده [مدت]</code>\nمثال: <code>OFF30 30 20 3روز</code>") + "\n(کد خالی = <code>-</code> تا خودکار ساخته بشه)", bk(f"a:codes:{p[2]}")); return

    # ---------- تیکت‌ها
    if a == "tickets":
        rows = all_("SELECT id,user_id,text,status FROM tickets ORDER BY (status='open') DESC, id DESC LIMIT 15")
        await show(update, f"📩 <b>تیکت‌ها</b>", [[B(f"{'🟢' if s == 'open' else '⚪'} #{i} | {u} | {t[:18]}", callback_data=f"a:tk:{i}")] for i, u, t, s in rows] + bk()); return
    if a == "tk":
        i = int(p[2]); r = one("SELECT user_id,text,status,created_at FROM tickets WHERE id=?", (i,))
        if not r: await q.answer("پیدا نشد"); return
        await show(update, f"📩 <b>تیکت #{i}</b> {'🟢 باز' if r[2] == 'open' else '⚪ بسته'}\n{user_label(r[0])}\n🕐 {tm(r[3])}\n━━━━━━━━━━━━━━━\n{esc(r[1])}",
                   [[B("↩️ پاسخ", callback_data=f"a:tr:{i}"), B("✅ بستن", callback_data=f"a:tc:{i}")], [B("👤 کاربر", callback_data=f"a:u:{r[0]}")]] + bk("a:tickets")); return
    if a == "tr": ask(ctx, "tr", i=int(p[2])); await show(update, "↩️ متن پاسخ رو بفرست:", bk(f"a:tk:{p[2]}")); return
    if a == "tc": dbq("UPDATE tickets SET status='closed' WHERE id=?", (int(p[2]),)); await q.answer("✅ بسته شد"); await handle_set(update, ctx, "a:tickets"); return

    # ---------- لاگ‌ها
    if a == "logs":
        kind = p[2] if len(p) > 2 else "ev"
        if kind == "adm":
            rows = all_("SELECT admin_id,action,target,created_at FROM admin_logs ORDER BY id DESC LIMIT 25")
            body = "\n".join(f"• {tm(t)} | <code>{a_}</code> {esc(ac)} {esc(tg)}" for a_, ac, tg, t in rows)
        else:
            rows = all_("SELECT user_id,kind,meta,created_at FROM events ORDER BY id DESC LIMIT 25")
            body = "\n".join(f"• {tm(t)} | <code>{u}</code> {esc(k)} {esc((m or '')[:50])}" for u, k, m, t in rows)
        await show(update, f"🪵 <b>{'لاگ ادمین' if kind == 'adm' else 'رویدادهای زنده'}</b>\n━━━━━━━━━━━━━━━\n{body or '—'}",
                   [[B("👁 رویدادها", callback_data="a:logs:ev"), B("🛡 لاگ ادمین", callback_data="a:logs:adm")], [B("🔄", callback_data=f"a:logs:{kind}")]] + bk()); return

    # ---------- هوش مصنوعی
    if a == "ai":
        cats = ai_brain.categories(); key = bool((get_setting("ai_api_key") or AI_API_KEY))
        await show(update, f"🧠 <b>هوش مصنوعی</b>\n━━━━━━━━━━━━━━━\n🧠 مغز آفلاین: {'🟢' if feat('feat_ai_brain') else '🔴'} — <b>{ai_brain.count_triggers()}</b> جمله\n🌐 API: {'🟢' if feat('ai_use_api') else '🔴'} (کلید: {'✅' if key else '❌'})\n"
                           f"📚 موضوعات دانشی: {cats.get('topic', 0)}\n\n🧪 تست: یک جمله بفرست تا پاسخ مغز رو ببینی.",
                   [[B(f"{'🟢' if feat('feat_ai_brain') else '🔴'} مغز آفلاین", callback_data="a:feat:feat_ai_brain"), B(f"{'🟢' if feat('ai_use_api') else '🔴'} API", callback_data="a:feat:ai_use_api")],
                    [B("🔑 کلید API", callback_data="a:num:sys:setting:ai_api_key"), B("🧪 تست مغز", callback_data="a:aitest")]] + bk()); return
    if a == "aitest": ask(ctx, "aitest"); await show(update, "🧪 یک جمله بفرست:", bk("a:ai")); return

    # ---------- بکاپ
    if a == "backup":
        ab = get_setting("auto_backup") != "0"
        await show(update, f"💾 <b>بکاپ و بازگردانی</b>\n\n📁 پوشهٔ دیتا: <code>{esc(DATA_DIR)}</code>\n🔁 بکاپ خودکار: <b>{'روشن' if ab else 'خاموش'}</b> (هر {get_int('backup_hours', 24)} ساعت)\n\nبکاپ شامل دیتابیس (کاربران، سکه، تنظیمات پنل) و سشن‌های سلف است؛ فقط برای ادمین ارسال می‌شود.",
                   [[B("🗄 بکاپ کامل (zip)", callback_data="a:bkdb"), B("📥 بازگردانی از بکاپ", callback_data="a:restore")],
                    [B(f"{'🟢' if ab else '🔴'} بکاپ خودکار", callback_data="a:abk"), B("⏱ فاصلهٔ بکاپ (ساعت)", callback_data="a:num:sys:setting:backup_hours")],
                    [B("👥 خروجی کاربران CSV", callback_data="a:csvu"), B("🧾 خروجی تراکنش‌ها CSV", callback_data="a:csvt")],
                    [B("🪲 خطاهای ثبت‌شده", callback_data="a:errs"), B("💬 لاگ پیام گروه‌ها", callback_data="a:glog")]] + bk()); return
    if a == "abk":
        set_setting("auto_backup", "0" if get_setting("auto_backup") != "0" else "1"); await handle(update, ctx, "a:backup"); return
    if a == "restore":
        ask(ctx, "restore")
        await show(update, "📥 <b>بازگردانی از بکاپ</b>\n\nفایل بکاپ را همین‌جا بفرستید:\n• فایل <code>.db</code> قدیمی (بکاپ نسخه‌های قبل)\n• یا فایل <code>.zip</code> بکاپ جدید (دیتابیس + سشن‌ها)\n\n⚠️ قبل از بازگردانی خودکار یک بکاپ ایمنی ساخته می‌شود و کاربران/سکه/تنظیمات فعلی با محتوای فایل جایگزین می‌شوند.", bk("a:backup")); return
    if a == "errs":
        rows = all_("SELECT ts,place,msg FROM err_log ORDER BY id DESC LIMIT 15")
        t = "🪲 <b>آخرین خطاها</b>\n\n" + ("\n".join(f"• {datetime.fromtimestamp(r[0]).strftime('%m/%d %H:%M')} [{esc(r[1])}] {esc(r[2][:120])}" for r in rows) if rows else "خطایی ثبت نشده 🎉")
        await show(update, t, [[B("🧹 پاک کردن", callback_data="a:errclr")]] + bk("a:backup")); return
    if a == "errclr": dbq("DELETE FROM err_log"); await q.answer("پاک شد"); await show(update, "🪲 لیست خطاها پاک شد.", bk("a:backup")); return
    if a == "bkdb":
        try:
            await q.answer("⏳ در حال ساخت بکاپ…"); await send_backup(ctx.bot)
        except Exception as e: await q.answer(f"خطا: {e}"[:190], show_alert=True)
        return
    if a in ("csvu", "csvt"):
        buf = io.StringIO(); w = csv.writer(buf)
        if a == "csvu":
            w.writerow(["id", "username", "name", "credits", "admin", "banned", "referred_by", "created", "last_seen"])
            for r in all_("SELECT user_id,username,first_name,credits,is_admin,banned,referred_by,created_at,last_seen FROM users"): w.writerow(r)
        else:
            w.writerow(["id", "user", "kind", "amount", "time"])
            for r in all_("SELECT id,user_id,kind,amount,created_at FROM transactions ORDER BY id DESC LIMIT 20000"): w.writerow(r)
        bio = io.BytesIO(("﻿" + buf.getvalue()).encode("utf-8")); bio.name = "users.csv" if a == "csvu" else "transactions.csv"
        await ctx.bot.send_document(me, bio); return

    # ---------- پیام‌های سلف (قابل‌ویرایش)
    if a == "sm":
        pg = int(p[2]); keys = list(SMSG); per = 8
        kb = [[B(("✏️ " if get_setting(f"smsg_{k}") else "📄 ") + SMSG[k][0], callback_data=f"a:smk:{k}")] for k in keys[pg * per:(pg + 1) * per]]
        nav = []
        if pg > 0: nav.append(B("⬅️", callback_data=f"a:sm:{pg - 1}"))
        nav.append(B(f"{pg + 1}/{(len(keys) + per - 1) // per}", callback_data="nop"))
        if (pg + 1) * per < len(keys): nav.append(B("➡️", callback_data=f"a:sm:{pg + 1}"))
        await show(update, "💬 <b>پیام‌های سلف</b>\n━━━━━━━━━━━━━━━\nمتنی که سلف بعد از هر دستور (سکوت، دشمن، دوست، بن و ...) در چت نمایش می‌دهد؛ برای هر مورد می‌توانی متن دلخواه با تگ و متغیر بنویسی.\n✏️ = سفارشی | 📄 = پیش‌فرض", kb + [nav] + bk()); return
    if a == "smk":
        k = p[2]; lab, vs, dfl = SMSG[k]; cur = get_setting(f"smsg_{k}") or "\n===\n".join(dfl)
        vlist = " ".join(f"<code>{{{v}}}</code>" for v in vs.split()) or "ندارد"
        await show(update, f"💬 <b>{lab}</b> {'(سفارشی)' if get_setting(f'smsg_{k}') else '(پیش‌فرض)'}\n━━━━━━━━━━━━━━━\n🧩 متغیرها: {vlist}\n\n<b>متن فعلی:</b>\n<pre>{esc(cur)[:2500]}</pre>",
                   [[B("✏️ ویرایش", callback_data=f"a:smedit:{k}"), B("👁 پیش‌نمایش", callback_data=f"a:smprev:{k}")], [B("♻️ بازنشانی", callback_data=f"a:smreset:{k}")]] + bk("a:sm:0")); return
    if a == "smedit":
        k = p[2]; ask(ctx, "smedit", k=k)
        vs = " ".join(f"<code>{{{v}}}</code>" for v in SMSG[k][1].split()) or "ندارد"
        await show(update, f"✏️ <b>{SMSG[k][0]}</b>\nمتن جدید را بفرست.\n\n🧩 متغیرها: {vs}\n"
                           "• <code>{user}</code> = لینک (تگ) کاربر؛ <code>{name}</code> نام؛ <code>{id}</code> شناسه؛ <code>{username}</code> یوزرنیم\n"
                           "• تگ‌ها: <code>&lt;b&gt;</code> بولد، <code>&lt;i&gt;</code> ایتالیک، <code>&lt;code&gt;</code>، <code>&lt;blockquote&gt;</code>\n"
                           "• چند متن مختلف (تصادفی)؟ بین‌شان یک خط فقط با <code>===</code> بگذار.", bk(f"a:smk:{k}")); return
    if a == "smreset": set_setting(f"smsg_{p[2]}", ""); await q.answer("♻️ بازنشانی شد"); await handle(update, ctx, f"a:smk:{p[2]}"); return
    if a == "smprev":
        k = p[2]; me_ = update.effective_user.id
        sample = dict(user=f'<a href="tg://user?id={me_}">نمونه</a>', name="نمونه", id=me_, username="@sample", chat="گروه نمونه", e="🔥", cost=2)
        try: await ctx.bot.send_message(me_, "👁 <b>پیش‌نمایش:</b>\n\n" + str(fancy(k, **sample)), parse_mode=H)
        except Exception as e: await q.answer(f"خطا در HTML: {e}"[:190], show_alert=True)
        return
    await q.answer("؟")


async def handle_set(update, ctx, d): await handle(update, ctx, d)


# ---------------------------------------------------------------- ورودی متنی ادمین
async def handle_text(update, ctx, aw, text):
    me = update.effective_user.id; key = aw[4:]; pl = ctx.user_data.get("adm", {}) or {}
    ctx.user_data["await"] = None
    ok = lambda t, kb=None: say(update, t, kb or bk())
    if key in ("rcno", "rcamt", "twop", "sred") and await paid_admin_text(update, ctx, key, pl, text, me): return True
    if key in ("trnnew", "sbc_text", "sbc_time") and await comp_admin_text(update, ctx, key, pl, text, me): return True

    if key == "find":
        t = dig(text.strip().lstrip("@"))
        rows = all_("SELECT user_id FROM users WHERE user_id=? OR username LIKE ? OR first_name LIKE ? LIMIT 8", (int(t) if t.isdigit() else -1, f"%{t}%", f"%{t}%"))
        if not rows: await ok("❌ کاربری پیدا نشد.", bk("a:users:0")); return True
        if len(rows) == 1: await say(update, user_card(rows[0][0]), kb_user(rows[0][0])); return True
        await say(update, f"🔎 {len(rows)} نتیجه:", [[B(f"{(get_user(r[0])[2] or '-')[:16]} | {r[0]}", callback_data=f"a:u:{r[0]}")] for r in rows] + bk()); return True

    if key == "bulkval":
        act, flt = pl["act"], pl["flt"]; n = len(bulk_ids(flt))
        if act == "coin":
            try: val = int(dig(text.strip()))
            except Exception: await ok("❌ عدد معتبر بفرست.", bk("a:bulk")); return True
            desc = f"افزودن <b>{val}</b> سکه به هر نفر (جمع کل {val * n})"
        elif act == "self":
            val = parse_duration(text)
            if not val: await ok("❌ مدت نامعتبر. مثال: «5 ساعت» یا «7 روز».", bk("a:bulk")); return True
            desc = f"اعطای سلف به مدت <b>{fmt_dur(val * 60)}</b> به هر نفر"
        else: val = text; desc = "ارسال پیام زیر:\n" + esc(text[:200])
        ctx.user_data["bulk"] = {"act": act, "flt": flt, "val": val}
        await say(update, f"⚠️ <b>تأیید عملیات گروهی</b>\n━━━━━━━━━━━━━━━\n{desc}\nگروه هدف: {BULK_FLT[flt]} — <b>{n}</b> نفر\n\nاین عملیات برگشت‌پذیر نیست. ادامه می‌دهید؟",
                  [[B("✅ تأیید و اجرا", callback_data="a:bulkgo"), B("❌ انصراف", callback_data="a:bulkno")]]); return True

    if key == "coin":
        try: n = int(dig(text.strip()))
        except Exception: await ok("❌ عدد معتبر بفرست."); return True
        uid, op = pl["uid"], pl["op"]; cur = get_credits(uid)
        delta = n if op == "+" else (-n if op == "-" else n - cur)
        add_credits(uid, delta); log_tx(uid, "admin_adjust", delta, {"by": me}); log_admin(me, "coin", str(uid), {"delta": delta})
        try: await ctx.bot.send_message(uid, f"💰 موجودی شما توسط ادمین {'افزایش' if delta >= 0 else 'کاهش'} یافت: <b>{delta:+d}</b>\nموجودی جدید: <b>{get_credits(uid)}</b>", parse_mode=H)
        except Exception: pass
        await say(update, user_card(uid), kb_user(uid)); return True

    if key == "dm":
        try: await ctx.bot.send_message(pl["uid"], f"📩 <b>پیام از ادمین:</b>\n\n{text}", parse_mode=H); await ok("✅ ارسال شد.", bk(f"a:u:{pl['uid']}"))
        except Exception as e: await ok(f"❌ ناموفق: {esc(e)}")
        return True

    if key == "note":
        dbq("INSERT OR REPLACE INTO user_notes (user_id,note,updated_at) VALUES (?,?,?)", (pl["uid"], "" if text.strip() == "-" else text, time.time()))
        await say(update, user_card(pl["uid"]), kb_user(pl["uid"])); return True

    if key == "grant_id":
        t = dig(text.strip().lstrip("@"))
        r = one("SELECT user_id FROM users WHERE user_id=? OR LOWER(username)=?", (int(t) if t.isdigit() else -1, t.lower()))
        if not r: await ok("❌ این کاربر ربات رو استارت نکرده؛ ازش بخواه /start بزنه."); return True
        ask(ctx, "grant_time", uid=r[0])
        await say(update, f"👤 {user_label(r[0])}\n\n⏱ <b>سلف چقدر فعال بمونه؟</b>\nمثال: <code>30 دقیقه</code> | <code>5 ساعت</code> | <code>7 روز</code> | <code>2 ماه</code> | <code>1 سال</code>", bk()); return True

    if key == "grant_time":
        mins = parse_duration(text)
        if not mins: ask(ctx, "grant_time", **pl); await ok("❌ فرمت نامعتبر. مثل «5 ساعت» یا «7 روز» بنویس."); return True
        uid = pl["uid"]; mode = await grant_self(uid, mins, me); log_admin(me, "grant_self", str(uid), {"min": mins, "mode": mode})
        note = {"extended": "⏱ به سلف فعال کاربر اضافه شد.", "activated": "🟢 نشست قبلی دوباره فعال شد.",
                "pending": "🎁 ثبت شد؛ کاربر با «👻 سلف من ← فعال‌سازی» وارد می‌شه و <b>سکه‌ای کم نمی‌شه</b>."}[mode]
        await ok(f"✅ <b>{fmt_dur(mins * 60)}</b> سلف برای {user_label(uid)}\n{note}", bk(f"a:u:{uid}"))
        try: await ctx.bot.send_message(uid, f"🎁 ادمین <b>{fmt_dur(mins * 60)}</b> سلف برات هدیه کرد!\n" + ("به «👻 سلف من» برو و وارد شو." if mode == "pending" else "فعاله ✅"), parse_mode=H)
        except Exception: pass
        return True

    if key == "num":
        grp, k = pl["grp"], pl["k"]; kind, name = k.split(":"); v = text.strip()
        if name == "bet_tie_pct": await ok("ℹ️ شانس مساوی خودکار = ۱۰۰ − (برد + باخت)."); return True
        if kind == "setting" and name in ("force_channel", "ai_api_key", "ai_base_url", "ai_model", "card_name", "card_number", "gw_merchant", "gw_callback", "league_channel", "ai_system"):
            v = "" if v == "-" else (dig(v).replace(" ", "") if name == "card_number" else v)
        else:
            try: v = int(dig(v))
            except Exception: await ok("❌ عدد معتبر بفرست."); return True
            if v < 0: await ok("❌ منفی نمی‌شه."); return True
            if name in ("bet_win_pct", "bet_lose_pct"):
                other = get_int("bet_lose_pct") if name == "bet_win_pct" else get_int("bet_win_pct")
                if v + other > 100: await ok(f"❌ جمع برد+باخت از ۱۰۰ بیشتر می‌شه (دیگری: {other})."); return True
        (set_price if kind == "price" else set_setting)(name, v)
        if name in ("bet_win_pct", "bet_lose_pct"): set_setting("bet_tie_pct", 100 - get_int("bet_win_pct") - get_int("bet_lose_pct"))
        if name == "force_channel" and v: set_setting("force_channel_enabled", "1")
        log_admin(me, "set", name, {"v": str(v)[:30] if "key" not in name else "***"})
        await ok(f"✅ <b>{LABEL.get(k, name)}</b> ← <code>{esc(mask(name, str(v)))}</code>", bk(f"a:nums:{grp}")); return True

    if key in ("wadd", "wset"):
        cat = pl["cat"]; new = [w.strip() for w in text.split("\n") if w.strip()]
        old = [w for w in get_setting(f"{cat}_default_words").split("\n") if w.strip()]
        set_setting(f"{cat}_default_words", "\n".join(old + new if key == "wadd" else new)); log_admin(me, key, cat)
        await ok(f"✅ {len(new)} پاسخ {'اضافه' if key == 'wadd' else 'جایگزین'} شد (برای همه‌ی سلف‌ها زنده اعمال می‌شه).", bk(f"a:words:{cat}")); return True

    if key == "radd":
        ems = ",".join(e.strip() for e in text.replace("،", ",").split(",") if e.strip()); set_setting(f"react_{pl['cat']}_emojis", ems)
        await ok(f"✅ ثبت شد: {esc(ems)}", bk("a:react")); return True

    if key == "tedit":
        set_setting(f"txt_{pl['k']}", text); log_admin(me, "text_edit", pl["k"])
        try: await say(update, texts.render(pl["k"], **{"name": "نمونه", "id": me, "coins": 100, "title": "🌱", "role": "👑", "self_state": "🟢", **ctx_prices()}))
        except Exception as e: await ok(f"⚠️ ذخیره شد ولی پیش‌نمایش خطا داد (تگ HTML ناقص؟): {esc(e)}")
        await ok("✅ ذخیره شد؛ پیش‌نمایش بالاست.", bk(f"a:text:{pl['k']}")); return True

    if key == "bc":
        who = pl["who"]; now = time.time()
        q = {"all": "SELECT user_id FROM users WHERE banned=0", "self": "SELECT user_id FROM self_sessions WHERE active=1",
             "active": f"SELECT user_id FROM users WHERE banned=0 AND last_seen>{now - 7 * 86400}", "inactive": f"SELECT user_id FROM users WHERE banned=0 AND COALESCE(last_seen,0)<={now - 7 * 86400}"}[who]
        ids = [r[0] for r in all_(q)]; m = await say(update, f"⏳ در حال ارسال به {len(ids)} نفر...")
        okc = fail = 0
        for i, uid in enumerate(ids):
            try: await ctx.bot.send_message(uid, official_wrap(text), parse_mode=H); okc += 1
            except Exception: fail += 1
            if i % 20 == 19: await asyncio.sleep(1)
        log_admin(me, "broadcast", who, {"ok": okc, "fail": fail})
        await ok(f"📣 <b>پایان ارسال</b>\n✅ موفق: {okc}\n❌ ناموفق: {fail}"); return True

    if key == "cnew":
        kind = pl["kind"]; p = text.split()
        try:
            code = (p[0] if p[0] != "-" else "").upper() or "Q" + os.urandom(3).hex().upper()
            amt, uses = int(dig(p[1])), int(dig(p[2])); exp = 0
            if len(p) > 3:
                mn = parse_duration(" ".join(p[3:]).replace("روز", " روز").replace("ساعت", " ساعت").replace("ماه", " ماه").strip().replace(" ", "", 1) if False else p[3])
                if mn: exp = time.time() + mn * 60
        except Exception: await ok("❌ فرمت نادرست؛ مثال: <code>EID 100 50 7روز</code>"); return True
        if kind == "gift": dbq("INSERT OR REPLACE INTO gift_codes (code,amount,max_uses,uses,expires_at,created_at) VALUES (?,?,?,0,?,?)", (code, amt, uses, exp, time.time()))
        else: dbq("INSERT OR REPLACE INTO discount_codes (code,percent,max_uses,uses,expires_at,created_at) VALUES (?,?,?,0,?,?)", (code, min(amt, 100), uses, exp, time.time()))
        log_admin(me, "code_new", code); await ok(f"✅ کد ساخته شد: <code>{code}</code>\nکاربر: <code>{'/gift' if kind == 'gift' else '/discount'} {code}</code>", bk(f"a:codes:{kind}")); return True

    if key == "smedit":
        k = pl["k"]; parts_ = [x.strip() for x in re.split(r"\n\s*===\s*\n", text.replace("\r", "")) if x.strip()]
        sample = dict(user=f'<a href="tg://user?id={me}">نمونه</a>', name="نمونه", id=me, username="@sample", chat="گروه نمونه", e="🔥", cost=2)
        try:
            for x in parts_: await ctx.bot.send_message(me, "👁 <b>پیش‌نمایش:</b>\n\n" + re.sub(r"\{(\w+)\}", lambda m: str(sample.get(m.group(1), m.group(0))), x), parse_mode=H)
        except Exception as e:
            ask(ctx, "smedit", k=k); await ok(f"❌ HTML نامعتبر است؛ ذخیره نشد:\n<code>{esc(e)}</code>\nدوباره بفرست (تگ‌ها باید بسته شوند)."); return True
        set_setting(f"smsg_{k}", "\n===\n".join(parts_)); log_admin(me, "smsg_edit", k)
        await ok(f"✅ پیام «{SMSG[k][0]}» ذخیره شد ({len(parts_)} متن). پیش‌نمایش بالاست.", bk(f"a:smk:{k}")); return True

    if key == "tr":
        r = one("SELECT user_id FROM tickets WHERE id=?", (pl["i"],))
        if r:
            try: await ctx.bot.send_message(r[0], f"📩 <b>پاسخ پشتیبانی (تیکت #{pl['i']}):</b>\n\n{text}", parse_mode=H)
            except Exception as e: await ok(f"❌ ارسال نشد: {esc(e)}"); return True
            dbq("UPDATE tickets SET status='closed' WHERE id=?", (pl["i"],))
        await ok("✅ پاسخ ارسال و تیکت بسته شد.", bk("a:tickets")); return True

    if key == "aitest":
        r, sc = ai_brain.reply(text)
        await ok(f"🧪 اطمینان: <b>{sc}</b>\n{esc(r) if r else '— (مغز جوابی نداره؛ API/fallback استفاده می‌شه)'}", bk("a:ai")); return True

    return False


#@@MODULE ui
# -*- coding: utf-8 -*-
"""رابط کاربری ربات: منوها، پنل شیشه‌ای، ورود به سلف با کیبورد عددی، پیام‌ها و دستورها"""
import asyncio, contextvars, html, json, os, random, time
from datetime import datetime
from zoneinfo import ZoneInfo as _ZI
from datetime import timezone as _tz, timedelta as _td
def ZoneInfo(key):
    """اگه دیتابیس منطقه‌ی زمانی روی گوشی/سرور نصب نبود (مثل پایدروید)، تهران رو با ساعت ثابت +۰۳:۳۰ می‌سازه"""
    try: return _ZI(key)
    except Exception:
        if key == "Asia/Tehran": return _tz(_td(hours=3, minutes=30), "Asia/Tehran")
        raise

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup as KM,
                      InlineQueryResultArticle, InputTextMessageContent)
import texts, ai_brain, selfcmds, admin_panel

C = None
_INLINE = contextvars.ContextVar("inline_owner", default=None)
_CTX = contextvars.ContextVar("cur_ctx", default=None)
H = "HTML"


def bind(core):
    global C
    C = core
    g = globals()
    for k, v in vars(core).items():
        if not k.startswith("__") and k not in g:
            g[k] = v


def esc(x): return html.escape(str(x if x is not None else "-"))


# ============================================================ ابزار کیبورد و ویرایش
def wrap_kb(kb, owner):
    """وقتی پنل inline هست، همه‌ی دکمه‌ها قفل صاحب پنل می‌شن"""
    if not owner or not kb: return kb
    out = []
    for row in kb:
        out.append([B(b.text, callback_data=f"o{owner}|{b.callback_data}"[:64]) if b.callback_data is not None else b for b in row])
    return out


def back(cb="m:main"):
    if cb == "m:main" and _INLINE.get(): cb = "sp:root"          # پنل inline (سلف): بازگشت به پنل سلف
    return [[B("🔙 بازگشت", callback_data=cb)]]


async def edit_q(q, text, kb=None, pm=H):
    owner = _INLINE.get()
    ctx = _CTX.get()
    if owner and ctx is not None and ctx.user_data.get("await"):
        text += "\n\n📩 <i>این مرحله رو توی <b>پیوی ربات</b> بفرست (توی چت‌ها کار نمی‌کنه).</i>"
    try:
        await q.edit_message_text(text[:4000], reply_markup=KM(wrap_kb(kb, owner)) if kb else None, parse_mode=pm, disable_web_page_preview=True)
    except Exception as e:
        if "not modified" not in str(e).lower(): log.warning(f"edit: {e}")


async def reply(update, text, kb=None, pm=H):
    return await update.effective_message.reply_text(text[:4000], reply_markup=KM(kb) if kb else None, parse_mode=pm, disable_web_page_preview=True)


def tvars(uid, name=""):
    u = get_user(uid); coins = u[3] if u else 0
    sd = session_active(uid)
    s = get_session(uid)
    v = {"name": esc(name or (u[2] if u else "") or "دوست"), "id": uid, "coins": coins, "title": get_title(coins),
         "role": "👑 ادمین" if is_admin(uid) else "🙋 کاربر", "bot": C.BOT_USERNAME,
         "self_state": f"🟢 فعال ({fmt_dur(s[4] - time.time())})" if sd else "⚪ غیرفعال"}
    v.update(ctx_prices())
    return v


# ============================================================ کیبوردها
def kb_start(uid=None):
    return ([[B("🛡 پنل ادمین", callback_data="a:main")]] if uid and is_admin(uid) else []) + [
        [B("🛒 خرید اشتراک سلف", callback_data="st:buy")],
        [B("💼 کیف پول", callback_data="st:wallet"), B("🎁 رفرال", callback_data="st:ref")],
        [B("💬 ثبت رضایت", callback_data="st:feedback"), B("📩 پشتیبانی", callback_data="st:support")],
        [B("📢 کانال ما", callback_data="st:channel"), B("👻 سلف من", callback_data="m:self")],
        [B("❓ سلف چیست؟", callback_data="st:selfinfo"), B("📜 قوانین", callback_data="st:rules")],
    ]


def kb_main(uid):
    if paid_mode():
        kb = [[B("💼 کیف پول", callback_data="st:wallet"), B("🛒 خرید اشتراک", callback_data="st:buy")],
              [B("👻 سلف من", callback_data="m:hub:self"), B("👥 روابط و امنیت", callback_data="m:hub:rel")],
              [B("🛠 ابزارها", callback_data="m:tools"), B("📜 دستورها", callback_data="m:commands")],
              [B("🤖 هوش مصنوعی", callback_data="ai:start"), B("🎁 دعوت دوستان", callback_data="st:ref")],
              [B("📩 پشتیبانی", callback_data="st:support"), B("📢 کانال", callback_data="st:channel")],
              [B("⚙️ تنظیمات", callback_data="m:settings"), B("❌ بستن", callback_data="m:close")]]
        if is_admin(uid): kb.insert(0, [B("🛡 پنل ادمین", callback_data="a:main")])
        return kb
    kb = [
        [B("👤 حساب من", callback_data="m:hub:acct"), B("👻 سلف من", callback_data="m:hub:self")],
        [B("👥 روابط و امنیت", callback_data="m:hub:rel"), B("🎮 بازی‌ها", callback_data="m:games")],
        [B("🛠 ابزارها", callback_data="m:tools"), B("📜 دستورها", callback_data="m:commands")],
        [B("🤖 هوش مصنوعی", callback_data="ai:start"), B("👛 ولت‌ها", callback_data="m:wallets")],
        [B("📩 پشتیبانی", callback_data="st:support"), B("📢 کانال", callback_data="st:channel")],
        [B("⚙️ تنظیمات", callback_data="m:settings"), B("❌ بستن", callback_data="m:close")],
    ]
    if is_admin(uid): kb.insert(0, [B("🛡 پنل ادمین", callback_data="a:main")])
    return kb


HUBS = {
    "acct": ("👤 <b>حساب من</b>", [("📊 آمار من", "m:stats"), ("🏆 لیدربورد", "m:lb"), ("💼 کیف پول", "st:wallet"), ("🎁 هدیه روزانه", "w:daily"),
                                  ("🎟 کد هدیه", "w:gift"), ("🔗 رفرال", "st:ref")]),
    "self": ("👻 <b>سلف من</b>", [("👻 وضعیت و تمدید سلف", "m:self"), ("🔀 سوئیچ قابلیت‌ها", "m:switches"), ("🎨 تنظیم فونت", "m:font"),
                                 ("💬 پاسخ خودکار", "m:autoreply"), ("⚡ پاسخ سریع", "m:quickreply"), ("📋 مدیریت تسک", "m:tasks")]),
    "rel": ("👥 <b>روابط و امنیت</b>", [("🔇 مدیریت سکوت", "m:silence"), ("🔒 قفل‌های پی‌وی", "m:pvlock"), ("⚔️ دشمن‌ها", "m:enemies"),
                                       ("🤝 رفیق‌ها", "m:rafighs"), ("💛 دوست‌ها", "m:friends")]),
}


def kb_hub(key):
    title, items = HUBS[key]; kb, row = [], []
    if paid_mode() and key == "acct":
        items = [("💼 کیف پول", "st:wallet"), ("🛒 خرید اشتراک", "st:buy"), ("🎁 دعوت دوستان", "st:ref"), ("👻 وضعیت سلف", "m:self")]
    for t, cb in items:
        row.append(B(t, callback_data=cb))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    return title, kb + back("m:main")


_RKL = [("silence", "🔇 سکوت"), ("relation", "⚔️ دشمن/دوست/رفیق"), ("deleted", "🗑 پیام حذف‌شده"), ("pvlock", "🔒 قفل پی‌وی"), ("badword", "🚫 کلمه‌ی نامناسب"), ("assistant", "🤖 دستیار"), ("newpv", "💬 پی‌وی جدید"), ("game", "🎰 شرط/انتقال/دوئل"), ("expiry", "⏰ انقضای سلف"), ("error", "⚠️ خطاها"), ("lock", "🛡 قفل گروه"), ("remind", "🔔 یادآور و زمان‌بندی"), ("edited", "✏️ ویرایش پیام‌ها"), ("mention", "📌 منشن‌ها و ریپلای‌ها"), ("member", "👥 ورود/خروج اعضا"), ("cmdlog", "🧾 دستورهای اجراشده"), ("newpost", "📣 پست جدید کانال‌ها")]
_RP_OFF = {"edited", "mention", "member", "cmdlog", "newpost"}
SWITCHES = [
    ("clock_name", "🕒 ساعت در نام"), ("self_on", "👻 سلف"), ("always_online", "📶 همیشه آنلاین"),
    ("clock_bio", "🕒 ساعت در بیو"), ("auto_seen_pv", "👁 سین خودکار پیوی"), 
    ("auto_seen_channel", "👁 سین خودکار کانال"), ("auto_seen_group", "👁 سین خودکار گروه"),
    ("auto_reply_offline", "💬 جواب خودکار آفلاین"), ("auto_reply_manual", "⚡ جواب خودکار دستی"),
    ("auto_reply_smart", "🤖 جواب خودکار هوشمند"), ("reply_to_reply", "↩️ پاسخ به تگ و ریپلای"),
    ("save_deleted", "🗑 ذخیره پیام پاک‌شده"), 
    
    ("bad_words", "🚫 ضد فحش"), ("react_enemy", "😠 واکنش به دشمنان"), ("react_friend", "😊 واکنش به دوستان"),
    ("reply_friend", "💛 جواب به دوستان"), ("react_rafigh", "😎 واکنش به رفیق‌ها"), ("reply_rafigh", "🤝 جواب به رفیق‌ها"),
    ("reply_enemy", "⚔️ جواب به دشمنان"), 
    ("assistant", "🤖 دستیار پی‌وی (وقتی آنلاین نیستم)"), ("learn", "🧠 یادگیری سبک نوشتن من"),
    ("signature", "✍️ امضای خودکار"), ("tone_detect", "🎭 تشخیص لحن پیام‌ها"),
] + [("rp_" + _k, "📋 گزارش: " + _l) for _k, _l in _RKL]
SW_READY = {"clock_name", "self_on", "always_online", "clock_bio", "auto_seen_pv", "auto_seen_channel", "auto_seen_group",
            "auto_reply_offline", "auto_reply_manual", "auto_reply_smart", "reply_to_reply", "bad_words", "react_enemy",
            "react_friend", "react_rafigh", "reply_friend", "reply_rafigh", "reply_enemy", "assistant", "learn", "save_deleted", "signature", "tone_detect"} | {"rp_" + _k for _k, _ in _RKL}
SW_DEFAULT_ON = {"bad_words", "auto_reply_manual", "reply_enemy", "reply_friend", "reply_rafigh"} | {"rp_" + _k for _k, _ in _RKL if _k not in _RP_OFF}


def sw_state(uid, k): return sw(uid, k, 1 if k in SW_DEFAULT_ON else 0)


def kb_switches(uid):
    kb, row = [], []
    for k, l in SWITCHES:
        m = ("✅" if sw_state(uid, k) else "❌") if k in SW_READY else "🚧"
        row.append(B(f"{m} {l}", callback_data=f"sw:{k}"))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    kb.append([B("🔄 تازه‌سازی", callback_data="m:switches"), B("🔙 برگشت", callback_data="m:main")])
    return kb


FONT_ROWS = [("name", "📛 فونت نام"), ("bio", "📝 فونت بیو"), ("msg", "✍️ فونت نوشتن (پیام‌ها)"), ("clock", "🕒 فونت ساعت")]


def font_text(uid):
    p = get_prefs(uid)
    lines = ["🎨 <b>تنظیم فونت</b>", "━━━━━━━━━━━━━━━"]
    for w, l in FONT_ROWS:
        f = p[f"{w}_font"]
        lines.append(f"{l}: <b>{_FN_FA.get(f, f)}</b> {'🟢' if f != 'normal' else '⚪'}")
    lines += ["━━━━━━━━━━━━━━━", "• «فونت نوشتن» روی حروف انگلیسی پیام‌های ارسالیت اعمال می‌شه.",
              "• «فونت ساعت» روی رقم‌های ساعت نام/بیو.", "• هر کدوم رو با دکمه‌ی ⛔/🟢 خاموش و روشن کن."]
    return "\n".join(lines)


def kb_font_menu(uid):
    p = get_prefs(uid); kb = []
    for w, l in FONT_ROWS:
        on = p[f"{w}_font"] != "normal"
        kb.append([B(l.split(" ", 1)[1] + " ← تغییر", callback_data=f"fnt:{w}"), B("🟢 روشن" if on else "⛔ خاموش", callback_data=f"fnt:t:{w}")])
    kb.append([B("🔄 ریست همه", callback_data="fnt:reset_all")]); kb += back()
    return kb


def kb_font(which, uid, page=0):
    cur = get_prefs(uid)[f"{which}_font"]
    ss = ["normal"] + list_fonts(); per = 12; items = ss[page * per:(page + 1) * per]; kb, row = [], []
    for st in items:
        row.append(B(("✅ " if st == cur else "") + _FN_FA.get(st, st), callback_data=f"fnts:{which}:{st}:{page}"))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    nav = []
    if page > 0: nav.append(B("⬅️", callback_data=f"fnt:{which}:p{page - 1}"))
    nav.append(B(f"{page + 1}/{(len(ss) + per - 1) // per}", callback_data="nop"))
    if (page + 1) * per < len(ss): nav.append(B("➡️", callback_data=f"fnt:{which}:p{page + 1}"))
    kb.append(nav); kb += back("m:font")
    return kb


def kb_pvlock(uid):
    items = [("gif", "🎬 گیف"), ("sticker", "🖼 استیکر"), ("music", "🎵 موسیقی"), ("voice", "🎤 ویس"), ("video", "🎞 ویدیو"),
             ("video_note", "⭕️ ویدیومسیج"), ("link", "🔗 لینک"), ("photo", "📷 عکس"), ("channel", "📺 فوروارد کانال")]
    r = one("SELECT * FROM pv_locks WHERE user_id=?", (uid,)); cols = [x[1] for x in db_cols("pv_locks")]
    d = dict(zip(cols, r)) if r else {}
    kb, row = [], []
    for k, l in items:
        row.append(B(f"{'🔒' if d.get(k) else '🔓'} {l}", callback_data=f"pvl:{k}"))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    kb.append([B(f"{'✅' if d.get('exempt_contacts', 1) else '❌'} معافیت مخاطبین", callback_data="pvl:exempt_contacts")])
    kb += back()
    return kb


def db_cols(table): return all_(f"PRAGMA table_info({table})")


def kb_keypad():
    def k(d): return B(str(d), callback_data=f"kp:d:{d}")
    return [[k(1), k(2), k(3)], [k(4), k(5), k(6)], [k(7), k(8), k(9)],
            [B("⌫ حذف", callback_data="kp:del"), k(0), B("✅ تایید", callback_data="kp:ok")],
            [B("📩 ارسال مجدد کد", callback_data="kp:resend"), B("🧹 پاک‌کردن", callback_data="kp:clr")],
            [B("❌ لغو", callback_data="kp:cancel")]]


def keypad_text(buf, n, phone=""):
    slots = " ".join(list(buf) + ["▫️"] * max(0, n - len(buf)))
    return (f"🔐 <b>ورود به اکانت</b>\n━━━━━━━━━━━━━━━\n📱 شماره: <code>{esc(phone)}</code>\n\n"
            f"📩 کد تلگرام به اکانتت اومد.\n⚠️ کد رو <b>تایپ نکن!</b> تلگرام کدی رو که توی چت نوشته بشه باطل می‌کنه؛ "
            f"فقط با دکمه‌های زیر وارد کن.\n\n🔢 <b>{slots}</b>\n\n⏱ کد چند دقیقه اعتبار داره.")


# ============================================================ بررسی دسترسی
async def is_joined(bot, uid):
    if get_setting("force_channel_enabled") != "1": return True
    ch = get_setting("force_channel")
    if not ch or is_admin(uid): return True
    try:
        m = await bot.get_chat_member(ch, uid)
        return m.status not in ("left", "kicked")
    except Exception: return True


async def join_gate(target, ch):
    link = ch if ch.startswith("http") else f"https://t.me/{ch.lstrip('@')}"
    kb = KM([[B("📣 عضویت در کانال", url=link)], [B("✅ عضو شدم، بررسی کن", callback_data="joincheck")]])
    text = "🔐 <b>عضویت اجباری</b>\nبرای استفاده از ربات اول عضو کانال ما شو، بعد «بررسی» رو بزن 👇"
    if hasattr(target, "edit_message_text"): await target.edit_message_text(text, reply_markup=kb, parse_mode=H)
    else: await target.reply_text(text, reply_markup=kb, parse_mode=H)


async def gate(update, ctx):
    """True = ادامه بده"""
    u = update.effective_user; uid = u.id
    ensure_user(uid, u.username, u.first_name)
    if is_admin(uid): return True
    tgt = update.callback_query or update.effective_message
    async def say(t):
        if update.callback_query: await update.callback_query.answer(t.replace("<b>", "").replace("</b>", "")[:190], show_alert=True)
        else: await update.effective_message.reply_text(t, parse_mode=H)
    if is_banned(uid): await say(texts.render("banned")); return False
    if feat_off("maintenance", inverse=True): await say(texts.render("maintenance")); return False
    if not await is_joined(ctx.bot, uid):
        await join_gate(update.callback_query or update.effective_message, get_setting("force_channel")); return False
    return True


def feat_off(k, inverse=False):
    v = get_setting(k) == "1"
    return v if inverse else not v


# ============================================================ دستورهای ربات
async def cmd_start(update, ctx):
    uid = update.effective_user.id; texts.cur_uid.set(uid)
    p = (update.message.text or "").split(); ref = 0
    if len(p) > 1 and p[1].startswith("ref_"):
        try: ref = int(p[1][4:])
        except Exception: pass
    if not one("SELECT 1 FROM users WHERE user_id=?", (uid,)) and not feat("feat_registration") and not is_admin(uid):
        await reply(update, "🚪 ثبت‌نام کاربران جدید در حال حاضر بسته است."); return
    existed = bool(one("SELECT 1 FROM users WHERE user_id=?", (uid,)))
    ensure_user(uid, update.effective_user.username, update.effective_user.first_name, ref)
    if ref and existed:      # کاربری که چند دقیقه‌ی اخیر ساخته شده (مثلاً قبلاً بی‌پارامتر استارت زده) هنوز واجد رفرال است
        cr = one("SELECT created_at FROM users WHERE user_id=?", (uid,))
        if cr and time.time() - (cr[0] or 0) < 900: apply_referral(uid, ref)
    if not await gate(update, ctx): return
    await reply(update, start_text(uid, update.effective_user.first_name), kb_start(uid))


def start_text(uid, name=""):
    if paid_mode(): return texts.render("pay_start", name=esc(name or "کاربر"), **pay_vars(uid))
    return texts.render("start", **tvars(uid, name))


async def render_main(update, ctx):
    uid = update.effective_user.id
    text = start_text(uid, update.effective_user.first_name) if paid_mode() else texts.render("main", **tvars(uid, update.effective_user.first_name))
    if update.callback_query: await edit_q(update.callback_query, text, kb_main(uid))
    else: await reply(update, text, kb_main(uid))


async def do_daily(uid):
    if not feat("feat_daily"): return "🚫 هدیه‌ی روزانه در حال حاضر غیرفعال است."
    u = get_user(uid); now = time.time(); cd = get_int("daily_cooldown_h", 24) * 3600
    if now - u[6] < cd:
        return f"⏳ هدیه‌ی امروز شما قبلاً دریافت شده است.\n🕐 زمان دریافت هدیه‌ی بعدی: <b>{fmt_dur(cd - (now - u[6]))}</b> دیگر"
    streak = (u[7] or 0); streak = streak + 1 if (u[6] > 0 and now - u[6] < cd * 2) else 1
    base = get_price("daily"); bonus = min((streak - 1) * get_int("daily_streak_bonus", 2), get_int("daily_max_bonus", 30))
    total = base + bonus
    add_credits(uid, total); log_tx(uid, "daily", total, {"streak": streak}); log_event(uid, "daily", {"streak": streak, "amt": total})
    dbq("UPDATE users SET last_daily=?, daily_streak=? WHERE user_id=?", (now, streak, uid))
    return (f"🎁 <b>هدیه‌ی روزانه</b>\n━━━━━━━━━━━━━━━\n💰 پایه: {base}\n🔥 پاداش پیاپی ({streak} روز): +{bonus}\n"
            f"✨ مجموع: <b>+{total} سکه</b>\n💼 موجودی: <b>{get_credits(uid)}</b>")


def transfer_core(uid, tid, amt):
    ok, msg = _transfer_core(uid, tid, amt)
    if ok:
        report_sync(uid, "game", f"📤 انتقال {amt} سکه به <code>{tid}</code>"); report_sync(tid, "game", f"📥 دریافت {amt} سکه از <code>{uid}</code>")
    return ok, msg


def _transfer_core(uid, tid, amt):
    """انتقال سکه. خروجی: (موفق؟, متن وضعیت HTML)"""
    if not feat("feat_transfer"): return False, "🚫 <b>انتقال سکه در حال حاضر توسط مدیر غیرفعال شده است.</b>"
    lo = get_int("transfer_min", 1)
    if amt < lo: return False, f"❌ <b>انتقال انجام نشد</b>\nحداقل مبلغ انتقال {lo} سکه‌ست."
    if uid == tid: return False, "❌ <b>انتقال انجام نشد</b>\nنمی‌تونی به خودت سکه بدی."
    if not get_user(tid): return False, "❌ <b>انتقال انجام نشد</b>\nگیرنده هنوز ربات رو استارت نکرده."
    if is_banned(tid): return False, "❌ <b>انتقال انجام نشد</b>\nحساب گیرنده مسدوده."
    fee = amt * get_int("transfer_fee_pct", 0) // 100
    if get_credits(uid) < amt + fee:
        return False, texts.render("transfer_low", need=amt + fee, bal=get_credits(uid))
    if not spend_credits(uid, amt + fee): return False, "❌ <b>انتقال انجام نشد</b>\nخطا در کسر موجودی؛ دوباره امتحان کن."
    add_credits(tid, amt); log_tx(uid, "trans_out", -(amt + fee), {"to": tid}); log_tx(tid, "trans_in", amt, {"from": uid})
    log_event(uid, "transfer", {"to": tid, "amt": amt, "fee": fee})
    if amt >= get_int("big_bet_threshold", 5000): notify_admin(f"🔁 انتقال بزرگ: {user_label(uid)} ← {amt} ← {user_label(tid)}")
    return True, (f"✅ <b>انتقال با موفقیت انجام شد</b>\n━━━━━━━━━━━━━━━\n📤 از: {user_label(uid)}\n📥 به: {user_label(tid)}\n"
                  f"💰 مبلغ: <b>{amt}</b> سکه" + (f"\n💸 کارمزد: <b>{fee}</b>" if fee else "") + f"\n💼 موجودی تو: <b>{get_credits(uid)}</b>")


async def do_transfer(uid, args):
    try: tid, amt = int(digits(args[0])), int(digits(args[1]))
    except Exception: return "فرمت: <code>/transfer آیدی_عددی مبلغ</code>"
    return transfer_core(uid, tid, amt)[1]


# ============================================================ حالت گروه: ربات فقط «شرطبندی» و «انتقال» رو انجام می‌ده
_GROUP_CD = {}


def is_group(update):
    c = update.effective_chat
    return bool(c and c.type in ("group", "supergroup"))


def mention(u): return f'<a href="tg://user?id={u.id}">{esc(u.first_name or "کاربر")}</a>'


async def group_handle(update, ctx, text):
    """توی گروه ربات فقط به پیام‌هایی که با «ققنوس» شروع بشن جواب می‌ده (با ریپلای یا بدون ریپلای) و فقط متن ساده می‌فرسته"""
    m = update.effective_message; u = update.effective_user; uid = u.id
    if paid_mode(): return                           # در حالت اشتراکی بازی/سکه نداریم
    parts = text.strip().split()
    if len(parts) < 1: return
    if parts[0].strip("،,:!؟?").replace("ٔ", "") not in ("ققنوس", "ققنوس‌", "qoqnoos", "Qoqnoos"): return
    if session_active(uid): return                  # دارنده‌ی سلف فعال: همه‌چیز رو خودش از اکانتش با «.» انجام می‌ده
    if len(parts) < 2:
        await m.reply_text("🦅 ققنوس در خدمت شماست.\nدستورها: «ققنوس شرطبندی 100» ، «ققنوس موجودی» ، «ققنوس انتقال 50» (با ریپلای)."); return
    head = parts[1].lower(); args = parts[2:]
    if head in ("بمب", "پاس"):
        if now_ok := (get_user(uid) or head == "بمب"):
            tgt = m.reply_to_message.from_user.id if (m.reply_to_message and m.reply_to_message.from_user) else None
            r = await group_bomb_cmd(ctx.bot, m, u, update.effective_chat.id, head, tgt)
            if r: await m.reply_text(r, parse_mode=H)
        return
    if head in ("bet", "شرطبندی", "شرط"): kind = "bet"
    elif head in ("transfer", "انتقال"): kind = "transfer"
    elif head in ("موجودی", "balance", "سکه"): kind = "balance"
    else: return                                                         # هیچ جواب دیگه‌ای توی گروه نمی‌ده
    if not is_admin(uid) and (is_banned(uid) or get_setting("maintenance") == "1"): return
    if not get_user(uid):
        await m.reply_text(f"⚠️ برای داشتن حساب و سکه، ابتدا ربات را در پیوی استارت کنید: @{C.BOT_USERNAME}"); return
    ensure_user(uid, u.username, u.first_name)
    now = time.time()
    if now - _GROUP_CD.get(uid, 0) < 3: return                           # ضد اسپم: هر ۳ ثانیه یک‌بار
    _GROUP_CD[uid] = now

    if kind == "balance":
        c = get_credits(uid); await m.reply_text(f"💰 {mention(u)}\nموجودی شما: <b>{c}</b> سکه\n🏷 {get_title(c)}", parse_mode=H); return

    if kind == "bet":
        try: amt = int(digits(args[0]))
        except Exception:
            await m.reply_text(f"🎰 {mention(u)}\nمبلغ را وارد کنید. مثال: <code>ققنوس شرطبندی 100</code>\n"
                               f"💼 موجودی: <b>{get_credits(uid)}</b> سکه | حداقل {get_int('bet_min', 10)} و حداکثر {get_int('bet_max', 10000)}", parse_mode=H); return
        err = check_bet_amount(uid, amt)
        if err: await m.reply_text(f"{mention(u)}\n{err}", parse_mode=H); return
        res = play_bet(uid, amt)
        await m.reply_text(f"👤 {mention(u)}\n" + bet_text(res, amt), parse_mode=H); return

    # انتقال: ریپلای روی پیام شخص + «انتقال 100»   یا   «انتقال آیدی_عددی 100»
    tid = None; amt = None
    rp = m.reply_to_message
    try:
        if rp and rp.from_user and not rp.from_user.is_bot: tid = rp.from_user.id; amt = int(digits(args[0]))
        elif len(args) >= 2: tid, amt = int(digits(args[0])), int(digits(args[1]))
    except Exception: tid = amt = None
    if tid is None or amt is None:
        await m.reply_text("🔁 روی پیام شخص <b>ریپلای</b> کنید و بنویسید: <code>ققنوس انتقال 100</code>\nیا: <code>ققنوس انتقال آیدی_عددی 100</code>", parse_mode=H); return
    if not get_user(tid):                       # گیرنده هنوز حساب نداره: بدون سکه‌ی هدیه ساخته می‌شه تا انتقال انجام بشه
        try:
            tu = rp.from_user if (rp and rp.from_user and rp.from_user.id == tid) else None
            ensure_user(tid, getattr(tu, "username", None), getattr(tu, "first_name", None)); dbq("UPDATE users SET credits=0 WHERE user_id=?", (tid,))
        except Exception: pass
    ok, t = transfer_core(uid, tid, amt)
    if ok:
        rn = mention(rp.from_user) if (rp and rp.from_user and rp.from_user.id == tid) else user_label(tid)
        t = (f"✅ <b>انتقال سکه انجام شد</b>\n━━━━━━━━━━━━━━━\n👤 {rn} توسط {mention(u)} مقدار <b>{amt}</b> سکه دریافت کرد.\n"
             f"💼 موجودی {esc(u.first_name or 'فرستنده')}: <b>{get_credits(uid)}</b>")
    await m.reply_text(t, parse_mode=H)
    if ok:
        try: await ctx.bot.send_message(tid, f"📥 <b>{amt}</b> سکه از طرف {user_label(uid)} به حسابت منتقل شد.\n💼 موجودی: <b>{get_credits(tid)}</b>", parse_mode=H)
        except Exception: pass


def digits(s): return selfcmds.digits(s)


async def do_gift(uid, code):
    if not feat("feat_gift"): return "🚫 کد هدیه در حال حاضر غیرفعال است."
    r = one("SELECT amount,max_uses,uses,expires_at FROM gift_codes WHERE code=?", (code,))
    if not r: return "❌ کد واردشده نامعتبر است."
    if r[2] >= r[1]: return "⛔ ظرفیت استفاده از این کد به پایان رسیده است."
    if r[3] and r[3] < time.time(): return "⌛ مدت اعتبار این کد به پایان رسیده است."
    if one("SELECT 1 FROM settings WHERE key=?", (f"gift_{code}_{uid}",)): return "⚠️ شما قبلاً از این کد استفاده کرده‌اید."
    dbq("UPDATE gift_codes SET uses=uses+1 WHERE code=?", (code,)); set_setting(f"gift_{code}_{uid}", "1")
    add_credits(uid, r[0]); log_tx(uid, "gift", r[0], {"code": code}); log_event(uid, "gift", {"code": code, "amt": r[0]})
    return f"🎉 کد هدیه با موفقیت ثبت شد. <b>+{r[0]} سکه</b>\n💼 موجودی: <b>{get_credits(uid)}</b>"


async def do_bet(update, uid, amt, edit=None):
    err = check_bet_amount(uid, amt)
    if err:
        if edit: await edit(err, bet_kb());
        else: await reply(update, err)
        return
    res = play_bet(uid, amt); txt = bet_text(res, amt)
    if edit: await edit(txt, bet_kb(amt))
    else: await reply(update, txt, bet_kb(amt))


def bet_kb(last=None):
    rows = [[B(str(a), callback_data=f"bet:{a}") for a in (10, 50, 100, 500)], [B(str(a), callback_data=f"bet:{a}") for a in (1000, 2500, 5000)]]
    if last: rows.insert(0, [B(f"🔁 دوباره {last}", callback_data=f"bet:{last}")])
    rows.append([B("✏️ مبلغ دلخواه", callback_data="bet:custom"), B("🔙 بازگشت", callback_data="m:games")])
    return rows


async def handle_cmd(update, ctx, text):
    uid = update.effective_user.id; p = text[1:].split(); cmd = p[0].lower().split("@")[0] if p else ""
    if cmd == "start": await cmd_start(update, ctx); return
    if not await gate(update, ctx): return
    a = p[1:]
    if cmd == "menu": await render_main(update, ctx)
    elif cmd in ("admin", "panel", "ادمین"):
        if is_admin(uid): await reply(update, admin_panel.stats_text(), admin_panel.kb_main())
        else: await reply(update, "⛔ این دستور فقط برای ادمینه.")
    elif cmd == "myid": await reply(update, f"🆔 آیدی تو: <code>{uid}</code>")
    elif cmd == "balance":
        c = get_credits(uid); await reply(update, f"💼 <b>کیف پول</b>\n💰 موجودی: <b>{c}</b> سکه\n🏷 رتبه: {get_title(c)}")
    elif cmd == "daily": await reply(update, await do_daily(uid))
    elif cmd == "bet":
        if not a: await reply(update, f"🎰 <code>/bet مبلغ</code>\n💰 بین {get_int('bet_min', 10)} تا {get_int('bet_max', 10000)}", bet_kb()); return
        try: amt = int(digits(a[0]))
        except Exception: await reply(update, "عدد بفرست."); return
        await do_bet(update, uid, amt)
    elif cmd == "calc" and a:
        try: await reply(update, f"🧮 = <code>{safe_calc(' '.join(a))}</code>")
        except Exception as e: await reply(update, f"❌ {esc(e)}")
    elif cmd == "clock" and a:
        k = " ".join(a).lower(); tz = WORLD_CLOCK.get(k)
        if tz: await reply(update, f"🕒 <b>{esc(k)}</b>: <code>{datetime.now(ZoneInfo(tz)).strftime('%H:%M:%S')}</code>")
        else: await reply(update, "ناشناخته.")
    elif cmd == "font" and a:
        await reply(update, "\n".join(f"• {_FN_FA.get(n, n)}: {style_text(' '.join(a), n)}" for n in list_fonts()))
    elif cmd == "encrypt" and a: await reply(update, f"🔒 <code>{encrypt(' '.join(a))}</code>")
    elif cmd == "decrypt" and a:
        try: await reply(update, f"🔓 {esc(decrypt(' '.join(a)))}")
        except Exception as e: await reply(update, f"❌ {esc(e)}")
    elif cmd == "transfer": await reply(update, await do_transfer(uid, a))
    elif cmd in ("gift", "redeem"):
        await reply(update, await do_gift(uid, a[0]) if a else "فرمت: <code>/gift کد</code>")
    elif cmd == "discount":
        if not feat("feat_discount"): await reply(update, "🚫 کد تخفیف در حال حاضر غیرفعال است."); return
        if not a: await reply(update, "فرمت: <code>/discount کد</code>"); return
        r = one("SELECT percent,max_uses,uses,expires_at FROM discount_codes WHERE code=?", (a[0],))
        if not r or r[2] >= r[1] or (r[3] and r[3] < time.time()): await reply(update, "❌ کد نامعتبر یا تموم‌شده‌ست.")
        else: set_setting(f"disc_{uid}", a[0]); await reply(update, f"🎟 کد تخفیف <b>{r[0]}٪</b> ثبت شد؛ موقع فعال‌سازی سلف اعمال می‌شه.")
    elif cmd == "ai":
        if not a: await reply(update, "فرمت: <code>/ai سوالت</code>"); return
        await reply(update, esc(await ai_ask(" ".join(a), "پاسخ فارسی کوتاه بده")))
    elif cmd == "rules": await reply(update, texts.render("rules"))
    elif cmd == "top": await cb_lb_text(update)
    elif cmd == "help":
        await reply(update, "📜 <b>دستورهای ربات</b>\n━━━━━━━━━━━━━━━\n/start /menu /myid /balance /daily\n/bet مبلغ  |  شرطبندی مبلغ\n"
                            "/transfer آیدی مبلغ\n/gift کد  |  /discount کد\n/calc عبارت  |  /clock شهر  |  /font متن\n/encrypt متن  |  /decrypt متن\n/ai سوال  |  /top  |  /rules\n\n"
                            "👻 دستورهای سلف رو توی چت‌های خودت با «.» بزن؛ لیست کامل: «.help»")
    else: await reply(update, "❓ دستور نامعتبر است. برای راهنما /help را ارسال نمایید.")


async def cb_lb_text(update):
    rows = all_("SELECT user_id,username,credits FROM users WHERE banned=0 AND is_admin=0 ORDER BY credits DESC LIMIT 10")
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 <b>لیدربورد ثروتمندان</b>", "━━━━━━━━━━━━━━━"] + [
        f"{medals[i] if i < 3 else str(i + 1) + '.'} <code>{u}</code> @{esc(un or '-')} — 💰 <b>{c}</b> {get_title(c).split(' ')[0]}" for i, (u, un, c) in enumerate(rows)]
    await reply(update, "\n".join(lines))


# ============================================================ بازی دوز (با شخص یا ربات)
DOOZ = {}
_DL = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
_DS = {"": "⬜", "X": "❌", "O": "⭕"}


def dz_win(b):
    for x, y, z in _DL:
        if b[x] and b[x] == b[y] == b[z]: return b[x]
    return None


def _dz_mm(b, bot_turn):
    w = dz_win(b)
    if w: return 1 if w == "O" else -1
    em = [i for i, v in enumerate(b) if not v]
    if not em: return 0
    sc = []
    for i in em:
        b[i] = "O" if bot_turn else "X"; sc.append(_dz_mm(b, not bot_turn)); b[i] = ""
    return max(sc) if bot_turn else min(sc)


def dz_bot_move(b, level):
    em = [i for i, v in enumerate(b) if not v]
    if level == "easy" and random.random() < 0.55: return random.choice(em)
    random.shuffle(em); best, bs = em[0], -2
    for i in em:
        b[i] = "O"; sc = _dz_mm(b, False); b[i] = ""
        if sc > bs: bs, best = sc, i
    return best


def dz_new(owner, name):
    for k in [k for k, g in DOOZ.items() if time.time() - g["t"] > 6 * 3600]: DOOZ.pop(k, None)
    gid = "%06x" % random.randrange(16 ** 6)
    DOOZ[gid] = {"owner": owner, "oname": name or "بازیکن ۱", "mode": None, "level": "hard", "opp": None, "pname": "", "b": [""] * 9,
                 "turn": "X", "over": False, "t": time.time()}
    return gid


def _dm(uid, name): return f'<a href="tg://user?id={uid}">{esc(name or "کاربر")}</a>'


def dz_view(gid):
    g = DOOZ[gid]; o = _dm(g["owner"], g["oname"])
    if g["mode"] is None:
        return (f"❌⭕ <b>بازی دوز</b>\n━━━━━━━━━━━━━━━\n{o} عزیز، می‌خوای با چه کسی بازی کنی؟",
                [[B("👤 با یک نفر", callback_data=f"dz:{gid}:m:pvp"), B("🤖 با ربات", callback_data=f"dz:{gid}:m:bot")]])
    if g["mode"] == "bot" and not g.get("started"):
        return (f"🤖 <b>دوز با ربات</b>\n{o}، سطح بازی رو انتخاب کن:",
                [[B("🙂 آسان", callback_data=f"dz:{gid}:l:easy"), B("😈 سخت", callback_data=f"dz:{gid}:l:hard")]])
    b = g["b"]; w = dz_win(b); full = all(b)
    rows = [[B(_DS[b[r * 3 + c]], callback_data=f"dz:{gid}:c:{r * 3 + c}") for c in range(3)] for r in range(3)]
    if g["mode"] == "bot": other = "🤖 ربات"
    else: other = _dm(g["opp"], g["pname"]) if g["opp"] else "⏳ منتظر حریف"
    head = f"❌⭕ <b>دوز</b>\n━━━━━━━━━━━━━━━\n❌ {o}\n⭕ {other}\n"
    if w or full:
        g["over"] = True
        if w: res = f"🏆 برنده: {o if w == 'X' else other} {_DS[w]}"
        else: res = "🤝 مساوی شد!"
        if g.get("duel") and g["duel"] in DUEL:
            if not g.get("settled"):
                g["settled"] = True; dd = DUEL[g["duel"]]
                g["final"] = du_finish(g["duel"], (dd["a"] if w == "X" else dd["b"]) if w else None)
            return head + "\n" + res + "\n\n" + g["final"], rows[:3] and []
        rows.append([B("🔁 بازی دوباره", callback_data=f"dz:{gid}:r")])
        return head + "\n" + res, rows
    turn = o if g["turn"] == "X" else other
    note = "" if (g["mode"] == "bot" or g["opp"]) else "\n💡 اول صاحب بازی حرکت می‌کنه؛ بعدش <b>اولین نفری</b> که یه خونه رو بزنه حریف می‌شه و فقط همین دو نفر می‌تونن ادامه بدن."
    return head + f"\n🎯 نوبت: {turn} {_DS[g['turn']]}{note}", rows


async def dz_cb(q, d):
    uid = q.from_user.id
    if d == "dz:new":
        gid = dz_new(uid, q.from_user.first_name); DOOZ[gid]["mode"] = "bot"
        t, kb = dz_view(gid); await q.answer(); await q.edit_message_text(t, reply_markup=KM(kb), parse_mode=H); return
    try: _, gid, act, *rest = d.split(":")
    except Exception: await q.answer(); return
    g = DOOZ.get(gid)
    if not g: await q.answer("⌛ این بازی منقضی شده؛ دوباره بزن .دوز", show_alert=True); return
    g["t"] = time.time(); arg = rest[0] if rest else ""
    if act in ("m", "l", "r") and uid not in (g["owner"], g.get("opp")): await q.answer("⛔ این بازی مال شما نیست.", show_alert=True); return
    if act == "m":
        if uid != g["owner"]: await q.answer("⛔ فقط صاحب بازی انتخاب می‌کنه.", show_alert=True); return
        g["mode"] = arg
    elif act == "l":
        if uid != g["owner"]: await q.answer(); return
        g["level"] = arg; g["started"] = True
    elif act == "r":
        if not g["over"]: await q.answer("بازی هنوز تموم نشده."); return
        g["b"] = [""] * 9; g["turn"] = "X"; g["over"] = False
    elif act == "c":
        i = int(arg)
        if g["mode"] is None or (g["mode"] == "bot" and not g.get("started")): await q.answer("اول نوع بازی رو انتخاب کنید.", show_alert=True); return
        if g["over"]: await q.answer("بازی تموم شده؛ «بازی دوباره» رو بزنید."); return
        if g["mode"] == "bot":
            if uid != g["owner"]: await q.answer("⛔ این بازی با ربات مال صاحبشه.", show_alert=True); return
            if g["b"][i]: await q.answer("این خونه پره!"); return
            g["b"][i] = "X"
            if not dz_win(g["b"]) and not all(g["b"]): g["b"][dz_bot_move(g["b"], g["level"])] = "O"
            g["turn"] = "X"
        else:
            if not g["opp"]:
                if uid == g["owner"]:
                    if g["turn"] != "X" or g["b"][i]: await q.answer("منتظر حریف باش ⏳"); return
                    g["b"][i] = "X"; g["turn"] = "O"; await q.answer("حرکتت ثبت شد؛ منتظر حریف…")
                    t, kb = dz_view(gid); await q.edit_message_text(t, reply_markup=KM(kb), parse_mode=H); return
                if g["turn"] != "O": await q.answer("اول صاحب بازی باید حرکت کنه ⏳", show_alert=True); return
                g["opp"] = uid; g["pname"] = q.from_user.first_name or "حریف"
            if uid not in (g["owner"], g["opp"]): await q.answer("⛔ این بازی بین دو نفر دیگه‌ست.", show_alert=True); return
            mark = "X" if uid == g["owner"] else "O"
            if g["turn"] != mark: await q.answer("نوبت شما نیست ⏳"); return
            if g["b"][i]: await q.answer("این خونه پره!"); return
            g["b"][i] = mark; g["turn"] = "O" if mark == "X" else "X"
    await q.answer()
    t, kb = dz_view(gid)
    try: await q.edit_message_text(t, reply_markup=KM(kb), parse_mode=H)
    except Exception as e: log.debug(f"dooz edit: {e}")


# ============================================================ دوئل سلف‌داران (جایزه‌دار)
DUEL = {}
_DG = {"rps": "✊ سنگ‌کاغذ‌قیچی", "dice": "🎲 تاس", "cards": "🃏 کارت", "bomb": "💣 بمب", "dooz": "❌⭕ دوز"}
_DNAMES = {"دوز": "dooz", "dooz": "dooz", "سنگ": "rps", "سنگ_کاغذ_قیچی": "rps", "قیچی": "rps", "rps": "rps", "تاس": "dice", "dice": "dice",
           "کارت": "cards", "cards": "cards", "بمب": "bomb", "bomb": "bomb"}
_RPS = {"r": "✊", "p": "📄", "s": "✂️"}
_CARD = {11: "J", 12: "Q", 13: "K", 14: "A"}


def du_new(game, a, aname, b, bname, amt):
    for k in [k for k, g in DUEL.items() if time.time() - g["t"] > 3 * 3600]: DUEL.pop(k, None)
    gid = "%06x" % random.randrange(16 ** 6)
    DUEL[gid] = {"game": game, "a": a, "an": aname or "بازیکن ۱", "b": b, "bn": bname or "بازیکن ۲", "amt": amt, "st": "ask", "t": time.time(), "round": 1,
                 "pick": {}, "roll": {}, "open": [], "turn": a, "bomb": random.randrange(9), "done": False, "dz": None}
    return gid


def du_head(d):
    pot = d["amt"] * 2; fee = pot * max(0, min(50, get_int("duel_fee_pct", 5))) // 100
    return (f"⚔️ <b>دوئل {_DG[d['game']]}</b>\n━━━━━━━━━━━━━━━\n👤 {_dm(d['a'], d['an'])}  ⚔️  👤 {_dm(d['b'], d['bn'])}\n"
            f"💰 مبلغ هر نفر: <b>{d['amt']}</b> | جایزه‌ی برنده: <b>{pot - fee}</b> سکه")


def du_finish(gid, winner, why=""):
    d = DUEL[gid]; d["done"] = True; d["st"] = "done"
    fee, tw, tl = duel_escrow_close(gid, winner)
    try:
        if winner is not None and get_setting("chan_duel_post") != "0" and d["amt"] >= get_int("chan_duel_min", 1000):
            wn = d["an"] if winner == d["a"] else d["bn"]; ln = d["bn"] if winner == d["a"] else d["an"]
            chan_post(f"⚔️ <b>دوئل زنده | ققنوس</b>\n\n • برنده: {html.escape(str(wn))}\n • بازنده: {html.escape(str(ln))}\n • مبلغ: {fa(d['amt'])} سکه")
    except Exception as e: log.debug(f"duel chan: {e}")
    if winner is None: res = "🤝 <b>مساوی شد؛ مبلغ به هر دو نفر برگشت.</b>"
    else:
        wn = d["an"] if winner == d["a"] else d["bn"]; ln = d["bn"] if winner == d["a"] else d["an"]
        res = (f"🏆 <b>برنده: {_dm(winner, wn)}</b> — {d['amt'] * 2 - fee} سکه\n🏅 {_dm(winner, wn)} +{tw} جام | {esc(ln)} −{tl} جام"
               f"{(chr(10) + '💸 کارمزد: ' + str(fee)) if fee else ''}")
    return (why + "\n" if why else "") + res


def du_view(gid):
    d = DUEL[gid]; h = du_head(d)
    if d["st"] == "ask":
        return h + f"\n\n❓ {_dm(d['b'], d['bn'])}، چالش را می‌پذیری؟", [[B("✅ قبول", callback_data=f"du:{gid}:acc"), B("❌ رد", callback_data=f"du:{gid}:rej")]]
    g = d["game"]
    if g == "rps":
        st = "  ".join(f"{esc(n)}: {'✔️' if u in d['pick'] else '⏳'}" for u, n in ((d["a"], d["an"]), (d["b"], d["bn"])))
        return h + f"\n\n🔄 دور {d['round']} — انتخاب مخفی\n{st}", [[B(e, callback_data=f"du:{gid}:p:{k}") for k, e in _RPS.items()]]
    if g in ("dice", "cards"):
        st = "  ".join(f"{esc(n)}: {'✔️' if u in d['roll'] else '⏳'}" for u, n in ((d["a"], d["an"]), (d["b"], d["bn"])))
        return h + f"\n\n🔄 دور {d['round']}\n{st}", [[B("🎲 تاس بنداز" if g == "dice" else "🃏 کارت بکش", callback_data=f"du:{gid}:r")]]
    if g == "bomb":
        rows = [[B("✅" if i in d["open"] else str(i + 1), callback_data=f"du:{gid}:b:{i}") for i in range(r * 3, r * 3 + 3)] for r in range(3)]
        tn = d["an"] if d["turn"] == d["a"] else d["bn"]
        return h + f"\n\n💣 یکی از ۹ خانه بمب است! نوبت: {_dm(d['turn'], tn)}", rows
    return h, []


async def du_edit(q, gid, extra="", final=False):
    d = DUEL[gid]
    if d["st"] == "done" or final: t, kb = du_head(d) + "\n\n" + extra, []
    else:
        t, kb = du_view(gid)
        if extra: t += "\n\n" + extra
    try: await q.edit_message_text(t, reply_markup=KM(kb) if kb else None, parse_mode=H)
    except Exception as e: log.debug(f"duel edit: {e}")


async def du_cb(q, d_):
    uid = q.from_user.id
    try: _, gid, act, *rest = d_.split(":")
    except Exception: await q.answer(); return
    d = DUEL.get(gid)
    if not d: await q.answer("⌛ این دوئل منقضی شده است.", show_alert=True); return
    arg = rest[0] if rest else ""; d["t"] = time.time()
    if d["done"]: await q.answer("این دوئل تمام شده است."); return
    if act == "rej":
        if uid not in (d["a"], d["b"]): await q.answer("⛔", show_alert=True); return
        d["done"] = True; d["st"] = "done"; await q.answer(); await du_edit(q, gid, "❌ چالش لغو شد.", True); return
    if act == "acc":
        if uid != d["b"]: await q.answer("⛔ فقط حریفِ دعوت‌شده می‌تواند قبول کند.", show_alert=True); return
        if d["st"] != "ask": await q.answer(); return
        if not feat("feat_league"): await q.answer("🚫 لیگ خاموش است.", show_alert=True); return
        if not (session_active(d["a"]) and session_active(d["b"])): await q.answer("⚠️ دوئل فقط بین سلف‌دارها است.", show_alert=True); return
        if get_credits(d["a"]) < d["amt"]: await q.answer("⚠️ موجودی چالش‌دهنده کافی نیست.", show_alert=True); return
        if get_credits(d["b"]) < d["amt"]: await q.answer(f"⚠️ موجودی شما کافی نیست (موجودی: {get_credits(d['b'])}).", show_alert=True); return
        duel_escrow_open(gid, d["a"], d["b"], d["amt"]); d["st"] = "play"; await q.answer("✅ دوئل شروع شد")
        if d["game"] == "dooz":
            g2 = dz_new(d["a"], d["an"]); G = DOOZ[g2]; G.update(mode="pvp", opp=d["b"], pname=d["bn"], duel=gid); d["dz"] = g2
            t, kb = dz_view(g2); t = du_head(d) + "\n\n" + t
            try: await q.edit_message_text(t, reply_markup=KM(kb), parse_mode=H)
            except Exception: pass
            return
        await du_edit(q, gid); return
    if d["st"] != "play": await q.answer(); return
    if uid not in (d["a"], d["b"]): await q.answer("⛔ این دوئل بین دو نفر دیگر است.", show_alert=True); return
    g = d["game"]
    if act == "p" and g == "rps":
        if uid in d["pick"]: await q.answer("قبلاً انتخاب کردی ✔️"); return
        d["pick"][uid] = arg; await q.answer("ثبت شد ✔️")
        if len(d["pick"]) == 2:
            x, y = d["pick"][d["a"]], d["pick"][d["b"]]; line = f"{_RPS[x]}  در برابر  {_RPS[y]}"
            if x == y: d["pick"] = {}; d["round"] += 1; await du_edit(q, gid, f"{line}\n🤝 مساوی! دور بعد…"); return
            w = d["a"] if (x, y) in (("r", "s"), ("s", "p"), ("p", "r")) else d["b"]
            await du_edit(q, gid, du_finish(gid, w, line), True); return
        await du_edit(q, gid); return
    if act == "r" and g in ("dice", "cards"):
        if uid in d["roll"]: await q.answer("قبلاً انداختی ✔️"); return
        if g == "dice": a1, a2 = random.randint(1, 6), random.randint(1, 6); d["roll"][uid] = (a1 + a2, f"🎲 {a1}+{a2}={a1 + a2}")
        else: c = random.randint(2, 14); d["roll"][uid] = (c, f"🃏 {_CARD.get(c, c)}")
        await q.answer(d["roll"][uid][1])
        if len(d["roll"]) == 2:
            (va, ta), (vb, tb) = d["roll"][d["a"]], d["roll"][d["b"]]; line = f"{esc(d['an'])}: {ta}\n{esc(d['bn'])}: {tb}"
            if va == vb: d["roll"] = {}; d["round"] += 1; await du_edit(q, gid, f"{line}\n🤝 مساوی! دور بعد…"); return
            await du_edit(q, gid, du_finish(gid, d["a"] if va > vb else d["b"], line), True); return
        await du_edit(q, gid); return
    if act == "b" and g == "bomb":
        i = int(arg)
        if uid != d["turn"]: await q.answer("نوبت شما نیست ⏳"); return
        if i in d["open"]: await q.answer("باز شده"); return
        await q.answer()
        if i == d["bomb"]:
            w = d["b"] if uid == d["a"] else d["a"]; await du_edit(q, gid, du_finish(gid, w, f"💥 خانه‌ی {i + 1} بمب بود!"), True); return
        d["open"].append(i); d["turn"] = d["b"] if uid == d["a"] else d["a"]; await du_edit(q, gid); return
    await q.answer()


def lg_text(uid):
    t, w, l, ww = lg_get(uid)
    L = ["🏆 <b>لیگ ققنوس</b>", "━━━━━━━━━━━━━━━", f"رتبه‌ی شما: <b>{lg_rank(t)}</b>  |  🏅 {t} جام", f"✅ {w} برد  ·  ❌ {l} باخت  ·  🗓 برد این هفته: {ww}"]
    nxt = [(th, nm) for th, nm in LEAGUE_RANKS if th > t]
    if nxt: L.append(f"🎯 تا {nxt[0][1]}: {nxt[0][0] - t} جام")
    top = lg_top("trophies", 10)
    L += ["", "🔝 <b>برترین‌ها</b>"] + [f"{i}. {esc((get_user(u) or (0, 0, '-'))[2] or '-')} — {lg_rank(v)} ({v})" for i, (u, v) in enumerate(top, 1)] if top else ["", "هنوز کسی جام ندارد؛ اولین دوئل را شما شروع کنید: <code>.چالش دوز 100</code> (با ریپلای)"]
    wk = lg_top("week_wins", 3)
    if wk: L += ["", "🗓 <b>جدول این هفته</b> (جایزه‌ی پایان هفته)"] + [f"{['🥇', '🥈', '🥉'][i]} {esc((get_user(u) or (0, 0, '-'))[2] or '-')} — {v} برد" for i, (u, v) in enumerate(wk)]
    return "\n".join(L)


def ms_text(uid):
    L = ["🎯 <b>ماموریت‌های امروز</b>", "━━━━━━━━━━━━━━━"]
    for k, title, prog, tgt, rw, done in mission_state(uid):
        bar = "🟩" * int(prog * 8 / tgt) + "⬜" * (8 - int(prog * 8 / tgt))
        L.append(f"{'✅' if done else '▫️'} {title} ({prog}/{tgt})\n    {bar}  🎁 {rw} سکه")
    L.append("\nپاداش هر ماموریت به‌محض انجام خودکار به حساب شما می‌آید. ماموریت‌ها هر شب ریست می‌شوند.")
    return "\n".join(L)


# ============================================================ inline: پنل داخل هر چت
async def on_inline(update, ctx):
    iq = update.inline_query; uid = iq.from_user.id
    ensure_user(uid, iq.from_user.username, iq.from_user.first_name)
    if (iq.query or "").strip().lower().startswith("duel") and session_active(uid) and feat("feat_league"):
        try:
            _, game, amt, opp = iq.query.split(); amt = int(amt); opp = int(opp); assert game in _DG
        except Exception: await iq.answer([], cache_time=0); return
        ou = get_user(opp); gid = du_new(game, uid, iq.from_user.first_name, opp, (ou[2] if ou else None) or "حریف", amt)
        t, kb = du_view(gid)
        await iq.answer([InlineQueryResultArticle(id=f"du{gid}", title="⚔️ دوئل", description="ارسال چالش", input_message_content=InputTextMessageContent(t, parse_mode=H),
                         reply_markup=KM(kb))], cache_time=0, is_personal=True); return
    if (iq.query or "").strip().lower().startswith("assist") and session_active(uid):
        ou = get_user(uid); nm = esc((ou[2] if ou else None) or "صاحب این اکانت")
        await iq.answer([InlineQueryResultArticle(id=f"as{uid}", title="🤖 دستیار", description="پرسش از مخاطب",
                         input_message_content=InputTextMessageContent(f"🤖 <b>{nm}</b> در حال حاضر آنلاین نیست.\nبا دستیار او صحبت می‌کنید؟\n<i>(پیام‌ها با هوش مصنوعی پردازش می‌شود)</i>", parse_mode=H),
                         reply_markup=KM([[B("✅ بله", callback_data=f"as:{uid}:y"), B("❌ خیر", callback_data=f"as:{uid}:n")]]))], cache_time=0, is_personal=True); return
    if (iq.query or "").strip().lower().startswith("dooz") and session_active(uid) and not is_banned(uid):
        gid = dz_new(uid, iq.from_user.first_name)
        if "robot" in iq.query.lower(): DOOZ[gid]["mode"] = "bot"
        t, kb = dz_view(gid)
        await iq.answer([InlineQueryResultArticle(id=f"dz{gid}", title="❌⭕ بازی دوز", description="شروع بازی دوز توی همین چت",
                         input_message_content=InputTextMessageContent(t, parse_mode=H), reply_markup=KM(kb))], cache_time=0, is_personal=True); return
    if session_active(uid) and not is_banned(uid):
        res = InlineQueryResultArticle(id=f"panel{uid}", title="🦅 پنل سلف", description="باز کردن پنل سلف",
                                       input_message_content=InputTextMessageContent(sp_root_text(uid), parse_mode=H),
                                       reply_markup=KM(wrap_kb(sp_root_kb(uid), uid)))
    else:
        res = InlineQueryResultArticle(id="na", title="⛔ سلف فعال نیست", description="اول از ربات سلف رو فعال کن",
                                       input_message_content=InputTextMessageContent("⛔ سلف این اکانت فعال نیست."))
    await iq.answer([res], cache_time=0, is_personal=True)


# ============================================================ ورود به سلف
async def activation_cost(uid):
    g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
    if g or is_admin(uid) or paid_mode(): return 0, g
    price, disc = apply_discount(uid, get_price("self_activate"))
    return price, None


async def send_code(uid, ctx, phone):
    c = get_client(uid)
    if not c.is_connected(): await c.connect()
    s = await c.send_code_request(phone)
    ctx.user_data.update(phone=phone, pch=s.phone_code_hash, code_buf="", code_len=getattr(getattr(s, "type", None), "length", 5) or 5)


async def complete_activation(uid, phone):
    g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
    if g:
        minutes = g[0]; dbq("DELETE FROM self_grants WHERE user_id=?", (uid,)); note = "🎁 هدیه‌ی ادمین"
    elif paid_mode():
        if not is_admin(uid):
            await disconnect_self(uid, logout=True)
            return "⚠️ برای فعال‌سازی سلف ابتدا باید اشتراک تهیه کنید (🛒 خرید اشتراک)."
        minutes = get_int("self_default_minutes", 1440); note = "👑 ادمین"
    else:
        price, disc = apply_discount(uid, get_price("self_activate"))
        if not spend_credits(uid, price):
            await disconnect_self(uid, logout=True)
            return f"💸 سکه کافی نیست (نیاز: {price} | موجودی: {get_credits(uid)})"
        if price: log_tx(uid, "self_activate", -price)
        if disc: consume_discount(uid, disc[0])
        minutes = get_int("self_default_minutes", 1440); note = f"💸 {price} سکه کسر شد" + (f" (تخفیف {disc[1]}٪)" if disc else "")
    set_self_session(uid, phone, minutes); await setup_self_handlers(uid)
    log_event(uid, "self_activate", {"min": minutes, "phone": phone[-4:]})
    notify_admin(f"👻 <b>سلف جدید فعال شد</b>\n{user_label(uid)}\n⏳ {fmt_dur(minutes * 60)}", "notify_self")
    return (f"✅ <b>ورود با موفقیت انجام شد.</b>\n👻 سلف فعال شد — مدت: <b>{fmt_dur(minutes * 60)}</b>\n{note}\n💰 موجودی: <b>{fmt_toman(tw_get(uid)) if paid_mode() else get_credits(uid)}</b>\n\n"
            f"🛠 توی هر چتی «<code>.پنل</code>» بنویس تا پنل باز بشه.  |  «<code>.help</code>» لیست دستورها")


async def submit_code(update, ctx, q=None):
    uid = update.effective_user.id; d = ctx.user_data
    phone, pch, code = d.get("phone"), d.get("pch"), d.get("code_buf", "")
    async def say(t, kb=None):
        if q: await edit_q(q, t, kb)
        else: await reply(update, t, kb)
    if not (phone and pch and code): await say("از اول شروع کن: «👻 سلف من»", back("m:self")); return
    try:
        await get_client(uid).sign_in(phone=phone, code=code, phone_code_hash=pch)
    except errors.SessionPasswordNeededError:
        d["await"] = "login_pass"
        await say("🔐 <b>رمز دومرحله‌ای</b> حساب خود را ارسال نمایید (پیام شما به‌صورت خودکار حذف می‌شود):", [[B("❌ لغو", callback_data="kp:cancel")]]); return
    except (errors.PhoneCodeInvalidError, errors.PhoneCodeExpiredError) as e:
        d["code_buf"] = ""
        await say(f"❌ کد {'منقضی شده' if 'Expired' in type(e).__name__ else 'اشتباهه'}.\n«📩 ارسال مجدد کد» رو بزن یا دوباره وارد کن.\n\n" + keypad_text("", d.get("code_len", 5), phone), kb_keypad()); return
    except Exception as e:
        await say(f"❌ خطا: {esc(e)}", kb_keypad()); return
    d["await"] = None
    await say(await complete_activation(uid, phone), back("m:self"))


# ============================================================ منوها
def self_menu_text(uid):
    s = get_session(uid); g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
    if session_active(uid):
        t = (f"👻 <b>سلف من</b>\n━━━━━━━━━━━━━━━\n📱 شماره: <code>{esc(s[1])}</code>\n📶 وضعیت: {'🟢 روشن' if uid not in self_paused else '🔴 خاموش (.روشن)'}\n"
             f"⏳ باقی‌مانده: <b>{fmt_dur(s[4] - time.time())}</b>\n\n🛠 توی هر چتی «<code>.پنل</code>» بنویس.")
    else:
        t = ("👻 <b>سلف من</b>\n━━━━━━━━━━━━━━━\nسلف فعال نیست.\n"
             f"💵 فعال‌سازی: <b>{get_price('self_activate')}</b> سکه | تمدید هر روز: <b>{get_price('self_per_day')}</b>")
    if paid_mode() and not session_active(uid):
        t = "👻 <b>سلف من</b>\n━━━━━━━━━━━━━━━\nسلف فعال نیست.\n🛒 برای فعال‌سازی، از «خرید اشتراک» یک پلن تهیه کنید."
    if g: t += f"\n\n🎁 ادمین <b>{fmt_dur(g[0] * 60)}</b> سلف برات هدیه کرده! «فعال‌سازی» رو بزن، سکه‌ای کم نمی‌شه."
    return t


def kb_self_menu(uid):
    rows = []
    if session_active(uid):
        rows += [[B("📶 وضعیت زنده", callback_data="slf:status"), B("🔁 تمدید", callback_data="slf:renew")],
                 [B("🛠 باز کردن پنل همین‌جا", callback_data="m:main")], [B("🚪 خروج کامل", callback_data="slf:logout")]]
    else:
        rows += [[B("🔓 فعال‌سازی سلف", callback_data="slf:login")]]
        if os.path.exists(f"{SESSIONS_DIR}/self_{uid}.session"): rows.append([B("🔁 تمدید (بدون ورود دوباره)", callback_data="slf:renew")])
    rows.append([B("🔙 بازگشت", callback_data="m:main")])
    return rows


def cmds_cat_text():
    cat = selfcmds.catalog()
    ok = sum(1 for c in cat for k in c["cmds"] if selfcmds.is_impl(k["name"])); n = sum(len(c["cmds"]) for c in cat)
    return (f"📜 <b>دستورهای سلف</b>\n━━━━━━━━━━━━━━━\nکل: <b>{n}</b> دستور | ✅ فعال: <b>{ok}</b> | 🚧 به‌زودی: <b>{n - ok}</b>\n\n"
            "یک دسته رو انتخاب کن 👇\n💡 توی چت‌ها <code>.help نام‌دستور</code> رو هم بزن.")


def cmd_all_view(pg):
    items = [(k["name"], k["desc"]) for c in selfcmds.catalog() for k in c["cmds"]]
    per = 18; tot = (len(items) + per - 1) // per; pg = max(0, min(pg, tot - 1))
    ok = sum(1 for n, _ in items if selfcmds.is_impl(n))
    lines = [f"📋 <b>دستور کل</b> — صفحه {pg + 1}/{tot}", f"✅ کار می‌کنه: {ok} | ❌ هنوز نه: {len(items) - ok}", "━━━━━━━━━━━━━━━"]
    for n, dsc in items[pg * per:(pg + 1) * per]:
        lines.append(f"{'✅' if selfcmds.is_impl(n) else '❌'} <b>.{esc(n)}</b> — {esc(dsc[:48])}{'…' if len(dsc) > 48 else ''}")
    nav = []
    if pg > 0: nav.append(B("⬅️ قبلی", callback_data=f"cmd:all:{pg - 1}"))
    nav.append(B(f"{pg + 1}/{tot}", callback_data=f"cmd:all:{pg}"))
    if pg < tot - 1: nav.append(B("بعدی ➡️", callback_data=f"cmd:all:{pg + 1}"))
    return "\n".join(lines), [nav] + back("m:commands")


def cmd_tools_view(pg):
    cats = [c for c in selfcmds.catalog() if any(w in c["name"] for w in ("ابزار", "رسانه", "ترجمه", "آنلاین", "گیت", "کریپتو"))]
    items = [(k["name"], k["desc"], k["ex"]) for c in cats for k in c["cmds"]]
    per = 9; tot = (len(items) + per - 1) // per; pg = max(0, min(pg, tot - 1))
    lines = [f"🧰 <b>ابزار کل</b> — صفحه {pg + 1}/{tot}", "(آهنگش، تبدیل به گیف، ترجمه، قیمت، کیوآر و …)", "━━━━━━━━━━━━━━━"]
    for n, dsc, ex in items[pg * per:(pg + 1) * per]:
        lines.append(f"{'✅' if selfcmds.is_impl(n) else '❌'} <b>.{esc(n)}</b> — {esc(dsc[:60])}\n    💡 <code>{esc(ex[:50])}</code>")
    nav = []
    if pg > 0: nav.append(B("⬅️ قبلی", callback_data=f"cmd:tools:{pg - 1}"))
    nav.append(B(f"{pg + 1}/{tot}", callback_data=f"cmd:tools:{pg}"))
    if pg < tot - 1: nav.append(B("بعدی ➡️", callback_data=f"cmd:tools:{pg + 1}"))
    return "\n".join(lines), [nav] + back("m:commands")


def kb_cmds():
    cat = selfcmds.catalog(); kb, row = [[B("📋 دستور کل", callback_data="cmd:all:0"), B("🧰 ابزار کل", callback_data="cmd:tools:0")]], []
    for i, c in enumerate(cat):
        ok = sum(1 for k in c["cmds"] if selfcmds.is_impl(k["name"]))
        row.append(B(f"{c['name']} {ok}/{len(c['cmds'])}", callback_data=f"cmd:c:{i}:0"))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    return kb + back()


def cmd_cat_view(ci, pg):
    c = selfcmds.catalog()[ci]; per = 6; items = c["cmds"][pg * per:(pg + 1) * per]
    lines = [f"{c['name']} — صفحه {pg + 1}/{(len(c['cmds']) + per - 1) // per}", "━━━━━━━━━━━━━━━"]
    kb = []
    for j, k in enumerate(items):
        idx = pg * per + j; m = "✅" if selfcmds.is_impl(k["name"]) else "🚧"
        lines.append(f"{m} <b>.{esc(k['name'])}</b>\n   {esc(k['desc'][:90])}{'…' if len(k['desc']) > 90 else ''}")
        kb.append([B(f"{m} .{k['name']}", callback_data=f"cmd:d:{ci}:{idx}")])
    nav = []
    if pg > 0: nav.append(B("⬅️", callback_data=f"cmd:c:{ci}:{pg - 1}"))
    if (pg + 1) * per < len(c["cmds"]): nav.append(B("➡️", callback_data=f"cmd:c:{ci}:{pg + 1}"))
    if nav: kb.append(nav)
    kb += back("m:commands")
    return "\n".join(lines), kb


GAMES_KB = [
    [B("🎰 شرطبندی توپ رنگی", callback_data="bet:menu")],
    [B("🏟 تورنمنت", callback_data="tn:menu"), B("🛡 تیم", callback_data="tm:menu")],
    [B("🛒 بازارچه", callback_data="bz:menu"), B("🪪 کارت پروفایل", callback_data="pf:card")],
    [B("🎰 اسلات", callback_data="f:slot"), B("🎲 تاس", callback_data="f:dice")],
    [B("🪙 شیر یا خط", callback_data="f:coin"), B("✊ سنگ‌کاغذ‌قیچی", callback_data="f:rps")],
    [B("🔢 حدس عدد", callback_data="f:guess"), B("🎱 توپ جادویی", callback_data="f:8ball")],
    [B("😂 جوک", callback_data="f:joke"), B("🔮 فال", callback_data="f:fortune")],
    [B("🎡 گردونه", callback_data="f:wheel"), B("🃏 کارت", callback_data="f:cards")],
    [B("❌⭕ دوز", callback_data="dz:new")],
    [B("🏆 لیگ", callback_data="lg:view"), B("🎯 ماموریت‌ها", callback_data="ms:view")],
    [B("💡 دستورهای متنی: .تاس .بولینگ .جوک .فال .دوز", callback_data="f:hint")],
]


async def game(q, ctx, kind):
    uid = q.from_user.id; gb = back("m:games")
    if kind == "slot":
        r = [random.choice(SLOT_SYM) for _ in range(3)]
        if r[0] == r[1] == r[2]: track_game(uid, True); n = "🎉 جکپات!"
        elif r[0] == r[1] or r[1] == r[2]: track_game(uid, True); n = "✨ جفت!"
        else: track_game(uid, False); n = "😅 دوباره امتحان کن"
        await edit_q(q, f"🎰 <b>اسلات</b>\n\n{' | '.join(r)}\n\n{n}", [[B("🔁 دوباره", callback_data="f:slot")]] + gb)
    elif kind == "dice":
        p, b = random.randint(1, 6), random.randint(1, 6)
        t = "🟢 بردی!" if p > b else ("🔴 باختی!" if p < b else "⚪ مساوی")
        if p != b: track_game(uid, p > b)
        await edit_q(q, f"🎲 <b>تاس</b>\nتو: <b>{p}</b>   ربات: <b>{b}</b>\n{t}", [[B("🔁 دوباره", callback_data="f:dice")]] + gb)
    elif kind == "coin": await edit_q(q, f"🪙 <b>{random.choice(['شیر', 'خط'])}</b>", [[B("🔁 دوباره", callback_data="f:coin")]] + gb)
    elif kind == "rps":
        await edit_q(q, "✊ <b>سنگ کاغذ قیچی</b>\nانتخاب کن:", [[B("🪨 سنگ", callback_data="f:rps:0"), B("📄 کاغذ", callback_data="f:rps:1"), B("✂️ قیچی", callback_data="f:rps:2")]] + gb)
    elif kind.startswith("rps:"):
        p = int(kind.split(":")[1]); b = random.randint(0, 2); ns = ["🪨 سنگ", "📄 کاغذ", "✂️ قیچی"]
        if (p, b) in ((0, 2), (1, 0), (2, 1)): track_game(uid, True); t = "🟢 بردی!"
        elif p == b: t = "⚪ مساوی"
        else: track_game(uid, False); t = "🔴 باختی!"
        await edit_q(q, f"تو: {ns[p]}\nربات: {ns[b]}\n\n{t}", [[B("🔁 دوباره", callback_data="f:rps")]] + gb)
    elif kind == "guess":
        ctx.user_data["await"] = "guess"; ctx.user_data["guess_n"] = random.randint(1, 10)
        await edit_q(q, "🔢 <b>حدس عدد</b>\nیه عدد بین ۱ تا ۱۰ بفرست:", gb)
    elif kind == "8ball": await edit_q(q, "🎱 " + random.choice(["بله ✅", "نه ❌", "شاید 🤔", "قطعاً! 💯", "بعداً بپرس ⏳"]), [[B("🔁 دوباره", callback_data="f:8ball")]] + gb)
    elif kind == "hint": await q.answer("توی هر چت با اکانتت بنویس: .سرگرمی", show_alert=True)
    elif kind == "joke": await edit_q(q, "😂 " + random.choice(ai_brain.JOKES), [[B("😂 یکی دیگه", callback_data="f:joke")]] + gb)
    elif kind == "fortune": await edit_q(q, "🔮 " + random.choice(FORTUNES), [[B("🔮 فال جدید", callback_data="f:fortune")]] + gb)
    elif kind == "wheel":
        e, m = random.choice(WHEEL); await edit_q(q, f"🎡 <b>گردونه</b>: {e} (×{m})", [[B("🔁 دوباره", callback_data="f:wheel")]] + gb)
    elif kind == "cards":
        e, m = random.choice(CARDS); await edit_q(q, f"🃏 <b>کارت</b>: {e} (×{m})", [[B("🔁 دوباره", callback_data="f:cards")]] + gb)


TOOLS = {"calc": ("🧮 ماشین‌حساب", "عبارت رو بفرست (مثلاً <code>(2+3)*4</code>):"), "clock": ("🕒 ساعت جهانی", "اسم کشور/شهر (ژاپن، france ...):"),
         "enc": ("🔐 رمزنگاری", "متن رو بفرست:"), "dec": ("🔓 رمزگشایی", "متن رمزشده رو بفرست:"), "font": ("🎨 فونت‌ساز", "متن انگلیسی رو بفرست:")}
SOON_TOOLS = ["🎞 تنظیمات گیف", "🎵 یافتن آهنگ", "🖼 جستجوی گیف", "📷 جستجوی عکس", "🎬 متن به گیف", "⬇️ دانلود از لینک"]


# ============================================================ روتر کالبک
async def cb_router(update, ctx):
    q = update.callback_query; d = q.data or ""; uid = q.from_user.id
    texts.cur_uid.set(uid)
    token = None
    if paid_mode() and d.startswith(("dz:", "du:", "gb:")):
        try: await q.answer("این بخش در حالت اشتراکی فعال نیست.", show_alert=True)
        except Exception: pass
        return
    if d.startswith("dz:"):
        await dz_cb(q, d); return
    if d.startswith("du:"):
        await du_cb(q, d); return
    if d.startswith("as:"):
        try: _, ow, ans = d.split(":"); ow = int(ow)
        except Exception: await q.answer(); return
        if uid == ow: await q.answer("این دکمه مخصوص مخاطب است.", show_alert=True); return
        dbq("INSERT OR REPLACE INTO assist_chats VALUES (?,?,?,?)", (ow, uid, "yes" if ans == "y" else "no", time.time()))
        ou = get_user(ow); nm = esc((ou[2] if ou else None) or "صاحب این اکانت")
        await q.answer()
        try: await q.edit_message_text("🤖 <b>دستیار فعال شد.</b> پیام خود را بنویسید." if ans == "y" else f"👌 پیام شما ثبت شد؛ {nm} به‌محض حضور پاسخ می‌دهد.", parse_mode=H)
        except Exception: pass
        return
    if d.startswith("gb:"):                      # دکمه‌ی شرط داخل گروه (فقط برای کسی که دستور رو زده)
        try: _, ow, amt = d.split(":"); ow = int(ow); amt = int(amt)
        except Exception: await q.answer(); return
        if uid != ow: await q.answer("⛔ این دکمه برای شخص دیگه‌ایه؛ خودت بنویس: .شرطبندی", show_alert=True); return
        if time.time() - _GROUP_CD.get(uid, 0) < 2: await q.answer("⏳ کمی صبر کن"); return
        _GROUP_CD[uid] = time.time()
        err = check_bet_amount(uid, amt)
        if err: await q.answer(re.sub("<[^>]+>", "", err), show_alert=True); return
        await q.answer()
        res = play_bet(uid, amt)
        try: await q.edit_message_text(f"👤 {mention(q.from_user)}\n" + bet_text(res, amt), parse_mode=H,
                                       reply_markup=KM([[B(f"🔁 دوباره {amt}", callback_data=f"gb:{uid}:{amt}")]]))
        except Exception: pass
        return
    if d.startswith("o") and "|" in d:
        os_, d = d[1:].split("|", 1)
        try: owner = int(os_)
        except ValueError: await q.answer(); return
        if uid != owner:
            await q.answer("⛔ این پنل مال کس دیگه‌ایه!", show_alert=True); return
        token = _INLINE.set(owner)
    t2 = _CTX.set(ctx)
    try:
        await q.answer()
    except Exception: pass
    try:
        await _route(update, ctx, q, d, uid)
    except Exception as e:
        log.error(f"cb {d}: {e}", exc_info=True)
        try: await q.answer("⚠️ خطایی رخ داد", show_alert=False)
        except Exception: pass
    finally:
        if token: _INLINE.reset(token)
        _CTX.reset(t2)


# ============================================================ پنل سلف (چندصفحه‌ای)
SP_PAGES = {
    "look": ("🎨 ظاهر و پروفایل", ["clock_name", "clock_bio", "always_online", "signature"],
             [("🎨 فونت‌ها", "m:font"), ("⚙️ ایموجی، نقل‌قول و بولد", "m:settings")]),
    "reply": ("💬 پاسخ‌ها", ["auto_reply_offline", "auto_reply_manual", "auto_reply_smart", "reply_to_reply"],
              [("🌙 تنظیم پاسخ آفلاین", "m:autoreply"), ("⚡ پاسخ سریع", "m:quickreply"), ("📋 مدیریت تسک", "m:tasks")]),
    "assist": ("🤖 دستیار و هوش مصنوعی", ["assistant", "learn", "tone_detect"], [("🤖 چت با هوش مصنوعی", "ai:start")]),
    "rel": ("👥 روابط", ["reply_enemy", "react_enemy", "reply_friend", "react_friend", "reply_rafigh", "react_rafigh"],
            [("🔇 سکوت", "m:silence"), ("⚔️ دشمن‌ها", "m:enemies"), ("🤝 رفیق‌ها", "m:rafighs"), ("💛 دوست‌ها", "m:friends")]),
    "sec": ("🔐 امنیت و حریم", ["bad_words", "save_deleted", "auto_seen_pv", "auto_seen_group", "auto_seen_channel"], [("🔒 قفل‌های پی‌وی", "m:pvlock")]),
    "rep": ("📋 گزارش‌ها", ["rp_" + k for k, _ in _RKL], []),
}


def sp_root_kb(uid):
    kb = [[B(SP_PAGES[k][0], callback_data=f"sp:{k}") for k in ks] for ks in (("look", "reply"), ("assist", "rel"), ("sec", "rep"))]
    kb += [[B("🛠 ابزارها", callback_data="m:tools"), B("📜 دستورها", callback_data="m:commands")],
           [B("👻 وضعیت سلف", callback_data="m:self"), B("🔀 همهٔ سوئیچ‌ها", callback_data="m:switches")],
           [B("❌ بستن", callback_data="m:close")]]
    return kb


def sp_root_text(uid):
    s = get_session(uid)
    st = f"🟢 فعال ({fmt_dur(s[4] - time.time())} مانده)" if session_active(uid) else "⚪ غیرفعال"
    return f"🦅 <b>پنل سلف | ققنوس</b>\n\n👻 وضعیت\n • سلف: {st}\n • حالت: {'روشن' if uid not in self_paused else 'خاموش (.روشن)'}\n\nبخش موردنظر را انتخاب کنید."


def sp_page(uid, key):
    title, sws, links = SP_PAGES[key]; kb, row = [], []
    for k in sws:
        lab = dict(SWITCHES).get(k, k)
        row.append(B(f"{'✅' if sw_state(uid, k) else '❌'} {lab}", callback_data=f"sws:{key}:{k}"))
        if len(row) == 2: kb.append(row); row = []
    if row: kb.append(row)
    for i in range(0, len(links), 2): kb.append([B(t, callback_data=cb) for t, cb in links[i:i + 2]])
    return f"<b>{title}</b>\n\n✅ روشن   ❌ خاموش\nروی هر مورد بزنید تا روشن/خاموش شود.", kb + [[B("🔙 بازگشت", callback_data="sp:root")]]


# ============================================================ رقابت (کاربر)
async def comp_cb(update, ctx, q, d, uid):
    ud = ctx.user_data; ud["await"] = None; p = d.split(":"); k = p[0]; a = p[1] if len(p) > 1 else "menu"
    if k == "pf":
        await edit_q(q, profile_text(uid), back("m:games"))
        bio = profile_card_png(uid)
        if bio:
            try: await ctx.bot.send_photo(uid, bio)
            except Exception as e: log.debug(f"card send: {e}")
        return True
    if k == "tn":
        t = tn_current()
        if a == "join":
            ok, r = tn_join(uid); await q.answer("✅ ثبت‌نام شدید" if ok else r, show_alert=not ok)
        elif a == "leave":
            await q.answer("✅ انصراف ثبت شد و ورودیه برگشت" if tn_leave(uid) else "امکان انصراف نیست", show_alert=True)
        t = tn_current()
        if not t:
            await edit_q(q, "🏟 <b>تورنمنت | ققنوس</b>\n\nدر حال حاضر تورنمنت فعالی وجود ندارد. اعلام برگزاری از طریق کانال انجام می‌شود.", back("m:games")); return True
        pl = tn_players(t[0]); mine = uid in pl
        st = "ثبت‌نام باز" if t[1] == "reg" else "در حال برگزاری"
        when = f"\n • شروع: {datetime.fromtimestamp(t[6], _tehran_tz()).strftime('%Y/%m/%d %H:%M')}" if t[6] else ""
        txt = (f"🏟 <b>تورنمنت | ققنوس</b>\n\n📌 وضعیت: {st}\n • ظرفیت: {fa(len(pl))}/{fa(t[4])}\n • ورودیه: {fa(t[2])} سکه\n • جایزه: {fa(t[3])} سکه + مجموع ورودیه‌ها{when}\n"
               "• شیوهٔ برگزاری: قرعه‌کشی و مسابقهٔ تاس خودکار حذفی\n\n" + ("✅ شما ثبت‌نام کرده‌اید." if mine else "شما ثبت‌نام نکرده‌اید."))
        kb = []
        if t[1] == "reg": kb.append([B("❌ انصراف", callback_data="tn:leave")] if mine else [B("✅ ثبت‌نام", callback_data="tn:join")])
        await edit_q(q, txt, kb + back("m:games")); return True
    if k == "tm":
        tmm = team_of(uid)
        if a == "create": ud["await"] = "team_name"; await edit_q(q, f"🛡 نام تیم (۳ تا ۲۴ حرف) را بفرستید:" + (f"\nهزینهٔ ساخت: {get_int('team_create_fee', 0)} سکه" if get_int("team_create_fee", 0) else ""), back("tm:menu")); return True
        if a == "leave": ok, r = team_leave(uid); await q.answer("✅ از تیم خارج شدید" if ok else r, show_alert=True); tmm = team_of(uid)
        if a == "join":
            ok, r = team_join(uid, int(p[2])); await q.answer(f"✅ به تیم {r} پیوستید" if ok else r, show_alert=True); tmm = team_of(uid)
        if a == "list":
            rows = all_("SELECT id,name,(SELECT COUNT(*) FROM team_members WHERE team_id=teams.id) c FROM teams ORDER BY points DESC LIMIT 10")
            await edit_q(q, "🛡 <b>تیم‌ها</b>\n\nبرای پیوستن روی تیم بزنید:", [[B(f"{n} ({fa(c)} نفر)", callback_data=f"tm:join:{i}")] for i, n, c in rows] + back("tm:menu")); return True
        if a == "top":
            rows = team_top(10)
            await edit_q(q, "🏆 <b>رتبه‌بندی تیم‌های هفته</b>\n\n" + ("\n".join(f" {i}. {esc(n)} — {fa(pt)} امتیاز ({fa(c)} نفر)" for i, (_, n, pt, c) in enumerate(rows, 1)) or "هنوز امتیازی ثبت نشده."), back("tm:menu")); return True
        if tmm:
            mem = all_("SELECT user_id FROM team_members WHERE team_id=?", (tmm[0],)); pts = one("SELECT points,week_points FROM teams WHERE id=?", (tmm[0],))
            txt = f"🛡 <b>تیم {esc(tmm[1])}</b>\n\n • اعضا: {fa(len(mem))}\n • امتیاز کل: {fa(pts[0])}\n • امتیاز هفته: {fa(pts[1])}\n\n" + "\n".join(f" • {user_label(m_[0])}" for m_ in mem[:12])
            kb = [[B("🏆 رتبه‌بندی", callback_data="tm:top"), B("🚪 خروج از تیم", callback_data="tm:leave")]]
        else:
            txt = "🛡 <b>تیم | ققنوس</b>\n\nشما عضو تیمی نیستید. هر برد دوئل، یک امتیاز برای تیم شما است و تیم‌های برتر هفته جایزه می‌گیرند."
            kb = [[B("➕ ساخت تیم", callback_data="tm:create"), B("📋 پیوستن", callback_data="tm:list")], [B("🏆 رتبه‌بندی", callback_data="tm:top")]]
        await edit_q(q, txt, kb + back("m:games")); return True
    if k == "bz":
        if a == "sell": ud["await"] = "bz_sell"; await edit_q(q, "🛒 برای فروش بنویسید: <code>تعداد_روز قیمت_به_سکه</code>\nمثال: <code>3 500</code>", back("bz:menu")); return True
        if a == "buy":
            ok, r = await bz_buy(uid, int(p[2])); await q.answer(("✅ " if ok else "⚠️ ") + r, show_alert=True)
        if a == "cancel":
            await q.answer("✅ آگهی لغو و روزها برگشت" if await bz_cancel(uid, int(p[2])) else "امکان لغو نیست", show_alert=True)
        rows = all_("SELECT id,seller_id,qty,price FROM bazaar WHERE status='open' ORDER BY id DESC LIMIT 10")
        kb = [[B(f"{fa(r[2])} روز | {fa(r[3])} سکه" + (" (آگهی من ✖️)" if r[1] == uid else ""), callback_data=(f"bz:cancel:{r[0]}" if r[1] == uid else f"bz:buy:{r[0]}"))] for r in rows]
        await edit_q(q, f"🛒 <b>بازارچه | ققنوس</b>\n\nخرید و فروش روز سلف بین کاربران (کارمزد فروش: {fa(get_int('bazaar_fee_pct', 5))}٪).\nروز فروخته‌شده از اشتراک فروشنده کم و پس از خرید به خریدار اضافه می‌شود.\n\n💰 موجودی شما: {fa(get_credits(uid))} سکه",
                   kb + [[B("➕ ثبت آگهی فروش", callback_data="bz:sell")]] + back("m:games")); return True
    return False


async def comp_text(update, ctx, aw, text):
    uid = update.effective_user.id; ud = ctx.user_data
    if aw == "team_name":
        ud["await"] = None; ok, r = team_create(uid, text)
        await reply(update, f"✅ تیم «{esc(text.strip()[:24])}» ساخته شد." if ok else f"⚠️ {esc(r)}", [[B("🛡 تیم من", callback_data="tm:menu")]]); return True
    if aw == "bz_sell":
        ud["await"] = None; parts = digits(text).split()
        try: days, price = int(parts[0]), int(parts[1])
        except Exception: await reply(update, "⚠️ قالب نادرست. مثال: <code>3 500</code>", back("bz:menu")); return True
        ok, r = bz_list(uid, days, price)
        await reply(update, f"✅ آگهی شمارهٔ {r} ثبت شد." if ok else f"⚠️ {esc(r)}", [[B("🛒 بازارچه", callback_data="bz:menu")]]); return True
    return False


# ============================================================ حالت پولی (سمت کاربر)
PAY_BLOCKED = ("bet:", "w:", "lg:", "ms:", "du:", "dz:", "gb:", "tn:", "tm:", "bz:", "pf:")
PAY_BLOCKED_EXACT = {"m:games", "m:lb", "m:stats"}
PAY_BLOCKED_AW = {"redeem", "transfer", "bet_amt"}


def pay_self_state(uid):
    s = get_session(uid)
    if session_active(uid): return f"🟢 فعال ({fmt_dur(s[4] - time.time())} مانده)"
    g = one("SELECT minutes FROM self_grants WHERE user_id=?", (uid,))
    if g: return f"🎁 آمادهٔ فعال‌سازی ({fmt_dur(g[0] * 60)})"
    return "⚪ غیرفعال"


def pay_vars(uid):
    return {"bal": fmt_toman(tw_get(uid)), "self_state": pay_self_state(uid), "p30": fmt_toman(plan_price(30)), "p90": fmt_toman(plan_price(90)), "p180": fmt_toman(plan_price(180))}


def kb_pay_methods():
    rows = []
    if get_setting("gw_enabled") == "1" and (get_setting("gw_merchant") or "").strip(): rows.append([B("🌐 پرداخت آنلاین", callback_data="pay:gw")])
    if get_setting("card_enabled") != "0": rows.append([B("💳 کارت به کارت", callback_data="pay:card")])
    return rows


async def pay_cb(update, ctx, q, d, uid):
    """کالبک‌های حالت پولی. True یعنی رسیدگی شد."""
    if d in ("st:buy", "pay:plans"): d = "pay:plans"
    elif d in ("st:wallet", "pay:wallet"): d = "pay:wallet"
    elif d in ("st:ref", "pay:ref"): d = "pay:ref"
    elif not d.startswith("pay:"): return False
    ud = ctx.user_data; ud["await"] = None; p = d.split(":"); a = p[1]
    if a == "wallet":
        await edit_q(q, texts.render("pay_wallet", **pay_vars(uid)), [[B("➕ شارژ کیف پول", callback_data="pay:chg"), B("🛒 خرید اشتراک", callback_data="pay:plans")],
                                                                    [B("📜 تراکنش‌ها", callback_data="pay:tx")]] + back("st:menu")); return True
    if a == "tx":
        rows = all_("SELECT kind,amount,created_at FROM wtx WHERE user_id=? ORDER BY id DESC LIMIT 15", (uid,))
        names = {"charge_card": "شارژ کارت به کارت", "charge_gateway": "شارژ آنلاین", "buy_self": "خرید اشتراک", "admin_set": "تنظیم توسط ادمین", "admin_adjust": "اصلاح توسط ادمین"}
        t = "🦅 <b>تراکنش‌ها | ققنوس</b>\n\n" + ("\n".join(f" • {'🟢' if r[1] > 0 else '🔴'} {names.get(r[0], esc(r[0]))}: {fmt_toman(abs(r[1]))} — {datetime.fromtimestamp(r[2] or 0).strftime('%m/%d %H:%M')}" for r in rows) if rows else "تراکنشی ثبت نشده است.")
        await edit_q(q, t, back("pay:wallet")); return True
    if a == "chg":
        pre = [50000, 100000, 200000, 500000]; pre = [x for x in pre if pay_min() <= x <= pay_max()]
        rows = [[B(fmt_toman(x), callback_data=f"pay:amt:{x}") for x in pre[i:i + 2]] for i in range(0, len(pre), 2)]
        rows.append([B("✏️ مبلغ دلخواه", callback_data="pay:amt:custom")])
        await edit_q(q, f"🦅 <b>شارژ کیف پول | ققنوس</b>\n\nمبلغ شارژ را انتخاب کنید.\n • حداقل: {fmt_toman(pay_min())}\n • حداکثر: {fmt_toman(pay_max())}", rows + back("pay:wallet")); return True
    if a == "amt":
        if p[2] == "custom":
            ud["await"] = "pay_amt"; await edit_q(q, "✏️ مبلغ موردنظر را به تومان (فقط عدد) ارسال کنید:", back("pay:chg")); return True
        try: amt = int(p[2])
        except Exception: return True
        await pay_pick_amount(q, ud, amt); return True
    if a == "gw":
        amt = ud.get("pay_amt")
        if not amt: await edit_q(q, "مبلغ انتخاب نشده است.", back("pay:chg")); return True
        if len(all_("SELECT 1 FROM receipts WHERE user_id=? AND status='pending' AND kind='gateway' AND created_at>?", (uid, time.time() - 1800))) >= 5:
            await edit_q(q, "⚠️ تعداد تراکنش‌های باز شما زیاد است؛ ابتدا آن‌ها را بررسی کنید یا کمی صبر کنید.", back("pay:wallet")); return True
        ok, url, rid = await gw_request(uid, amt)
        if not ok: await edit_q(q, f"❌ {esc(url)}", back("pay:chg")); return True
        await edit_q(q, f"🦅 <b>پرداخت آنلاین | ققنوس</b>\n\n • مبلغ: <b>{fmt_toman(amt)}</b>\n • شمارهٔ تراکنش: <code>{rid}</code>\n\nبعد از پرداخت، دکمهٔ «پرداخت کردم» را بزنید تا بررسی شود.",
                     [[B("🌐 رفتن به درگاه پرداخت", url=url)], [B("✅ پرداخت کردم", callback_data=f"pay:chk:{rid}")]] + back("pay:wallet")); return True
    if a == "chk":
        try: rid = int(p[2])
        except Exception: return True
        st, msg = await gw_verify(rid, uid)
        kb = back("pay:wallet") if st in ("ok", "already") else [[B("🔄 بررسی دوباره", callback_data=f"pay:chk:{rid}")]] + back("pay:wallet")
        await edit_q(q, ("✅ " if st == "ok" else "ℹ️ ") + esc(msg) + (f"\n\n💰 موجودی: <b>{fmt_toman(tw_get(uid))}</b>" if st == "ok" else ""), kb); return True
    if a == "card":
        amt = ud.get("pay_amt")
        if not amt: await edit_q(q, "مبلغ انتخاب نشده است.", back("pay:chg")); return True
        await edit_q(q, texts.render("pay_card", amount=fmt_toman(amt), card_name=esc(get_setting("card_name")), card_number=esc(get_setting("card_number"))),
                     [[B("📤 ارسال رسید", callback_data="pay:rcpt")]] + back("pay:chg")); return True
    if a == "rcpt":
        if not ud.get("pay_amt"): await edit_q(q, "مبلغ انتخاب نشده است.", back("pay:chg")); return True
        if one("SELECT COUNT(*) FROM receipts WHERE user_id=? AND status='pending' AND kind='card'", (uid,))[0] >= 3:
            await edit_q(q, "⚠️ شما ۳ رسید در انتظار بررسی دارید؛ لطفاً تا نتیجهٔ آن‌ها صبر کنید.", back("pay:wallet")); return True
        ud["await"] = "rcpt_photo"; await edit_q(q, f"📤 تصویر رسید واریز <b>{fmt_toman(ud['pay_amt'])}</b> را ارسال کنید (به‌صورت عکس).", back("pay:card")); return True
    if a == "plans":
        rows = [[B(f"📦 {fa(dd)} روزه — {fmt_toman(plan_price(dd))}", callback_data=f"pay:buy:{dd}")] for dd in PLAN_DAYS]
        rows.append([B("🏷 ثبت کد تخفیف", callback_data="pay:disc"), B("➕ شارژ کیف پول", callback_data="pay:chg")])
        await edit_q(q, texts.render("pay_plans", **pay_vars(uid)) + (f"\n\n🏷 کد تخفیف فعال: <code>{esc(ud['pay_code'])}</code> ({fa(code_percent(ud['pay_code']) or 0)}٪)" if ud.get("pay_code") and code_percent(ud["pay_code"]) else ""), rows + back("st:menu")); return True
    if a == "disc":
        ud["await"] = "pay_disc"; await edit_q(q, "🏷 کد تخفیف را ارسال کنید:", back("pay:plans")); return True
    if a == "buy":
        try: days = int(p[2])
        except Exception: return True
        if days not in PLAN_DAYS: return True
        price = plan_price(days); pc = code_percent(ud.get("pay_code")); final = max(0, price - price * pc // 100) if pc else price
        await edit_q(q, f"🦅 <b>تأیید خرید | ققنوس</b>\n\n📦 اشتراک\n • مدت: {fa(days)} روز\n • قیمت: {fmt_toman(price)}" + (f"\n • تخفیف: {fa(pc)}٪" if pc else "") + f"\n • مبلغ نهایی: <b>{fmt_toman(final)}</b>\n\n💰 موجودی شما: {fmt_toman(tw_get(uid))}\n\nمبلغ از کیف پول شما کسر می‌شود.",
                     [[B("✅ تأیید و پرداخت از کیف پول", callback_data=f"pay:do:{days}")]] + back("pay:plans")); return True
    if a == "do":
        try: days = int(p[2])
        except Exception: return True
        ok, res, final = await buy_self(uid, days, ud.get("pay_code"))
        if not ok and res == "low":
            await edit_q(q, texts.render("pay_buy_low", need=fmt_toman(final), bal=fmt_toman(tw_get(uid))), [[B("➕ شارژ کیف پول", callback_data="pay:chg")]] + back("pay:plans")); return True
        if not ok: await edit_q(q, f"❌ {esc(res)}", back("pay:plans")); return True
        ud.pop("pay_code", None)
        nxt = {"pending": "برای فعال‌سازی، از «👻 سلف من» گزینهٔ «فعال‌سازی سلف» را بزنید و وارد حساب شوید.", "activated": "👻 سلف شما فعال شد.", "extended": "👻 اشتراک شما تمدید شد."}.get(res, "")
        await edit_q(q, texts.render("pay_buy_ok", days=fa(days), price=fmt_toman(final), bal=fmt_toman(tw_get(uid)), next=nxt), [[B("👻 سلف من", callback_data="m:self")]] + back("st:menu")); return True
    if a == "ref":
        link = f"https://t.me/{C.BOT_USERNAME}?start=ref_{uid}"; rc = one("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,))[0]
        await edit_q(q, texts.render("pay_ref", link=link, count=fa(rc), days=fa(get_int("ref_paid_days", 2))), back("st:menu")); return True
    return True


async def pay_pick_amount(q, ud, amt):
    if amt < pay_min() or amt > pay_max():
        await edit_q(q, f"⚠️ مبلغ باید بین {fmt_toman(pay_min())} و {fmt_toman(pay_max())} باشد.", back("pay:chg")); return
    ud["pay_amt"] = amt; rows = kb_pay_methods()
    if not rows: await edit_q(q, "⚠️ در حال حاضر روش پرداختی فعال نیست؛ با پشتیبانی تماس بگیرید.", back("pay:wallet")); return
    await edit_q(q, f"🦅 <b>روش پرداخت | ققنوس</b>\n\n • مبلغ شارژ: <b>{fmt_toman(amt)}</b>\n\nروش پرداخت را انتخاب کنید.", rows + back("pay:chg"))


async def pay_text(update, ctx, aw, text):
    """متن‌های حالت پولی (مبلغ دلخواه، کد تخفیف). True یعنی رسیدگی شد."""
    ud = ctx.user_data; uid = update.effective_user.id
    if aw == "pay_amt":
        amt = parse_amount(text); ud["await"] = None
        if amt is None or amt < pay_min() or amt > pay_max():
            await reply(update, f"⚠️ مبلغ نامعتبر است. عددی بین {fmt_toman(pay_min())} و {fmt_toman(pay_max())} ارسال کنید.", back("pay:chg")); return True
        ud["pay_amt"] = amt; rows = kb_pay_methods()
        await reply(update, f"🦅 <b>روش پرداخت | ققنوس</b>\n\n • مبلغ شارژ: <b>{fmt_toman(amt)}</b>\n\nروش پرداخت را انتخاب کنید." if rows else "⚠️ در حال حاضر روش پرداختی فعال نیست.", rows + back("pay:chg")); return True
    if aw == "pay_disc":
        ud["await"] = None; code = text.strip()
        if code_percent(code): ud["pay_code"] = code; await reply(update, f"✅ کد تخفیف ثبت شد ({fa(code_percent(code))}٪).", [[B("🛒 پلن‌ها", callback_data="pay:plans")]])
        else: await reply(update, "❌ کد تخفیف نامعتبر یا منقضی است.", back("pay:plans"))
        return True
    return False


async def submit_receipt(update, ctx, file_id, is_photo=True):
    uid = update.effective_user.id; ud = ctx.user_data; amt = ud.get("pay_amt"); m = update.effective_message
    ud["await"] = None
    if not amt: await m.reply_text("مبلغ انتخاب نشده بود؛ از «کیف پول ← شارژ» دوباره شروع کنید."); return
    rid = create_receipt(uid, amt, "card", file_id)
    u = update.effective_user
    cap = (f"🧾 <b>رسید جدید #{rid}</b>\n👤 {esc(u.first_name)} | @{esc(u.username or '-')}\n🆔 <code>{uid}</code>\n💵 مبلغ اعلامی: <b>{fmt_toman(amt)}</b>\n"
           f"💰 موجودی فعلی: {fmt_toman(tw_get(uid))}\n🛒 خریدهای قبلی: {fa(one('SELECT COUNT(*) FROM orders WHERE user_id=?', (uid,))[0])}\n🕐 {C.fa_now()}")
    kb = KM([[B("✅ تأیید", callback_data=f"a:rcok:{rid}"), B("❌ رد", callback_data=f"a:rcno:{rid}")],
             [B("✏️ تغییر مبلغ و تأیید", callback_data=f"a:rcamt:{rid}"), B("👤 کاربر", callback_data=f"a:u:{uid}")]])
    try:
        if is_photo: await ctx.bot.send_photo(ADMIN_ID, file_id, caption=cap, parse_mode=H, reply_markup=kb)
        else: await ctx.bot.send_document(ADMIN_ID, file_id, caption=cap, parse_mode=H, reply_markup=kb)
    except Exception as e:
        log.error(f"rcpt->admin: {e}"); log_err("receipt", e)
    ud.pop("pay_amt", None)
    await m.reply_text(texts.render("pay_rcpt_sent", id=rid), parse_mode=H)


async def handle_photo(update, ctx):
    m = update.effective_message
    if not m or not update.effective_user or not m.photo: return
    if ctx.user_data.get("await") != "rcpt_photo": return
    await submit_receipt(update, ctx, m.photo[-1].file_id, True)


async def _route(update, ctx, q, d, uid):
    ensure_user(uid, q.from_user.username, q.from_user.first_name)
    if d == "joincheck":
        if await is_joined(ctx.bot, uid): await render_main(update, ctx)
        else: await q.answer("هنوز عضو نشدی ❌", show_alert=True)
        return
    if not await gate(update, ctx): return
    if d == "nop": return
    if paid_mode():
        if d.startswith(PAY_BLOCKED) or d in PAY_BLOCKED_EXACT:
            await q.answer("این بخش در حالت اشتراکی فعال نیست.", show_alert=True); return
        if await pay_cb(update, ctx, q, d, uid): return
    elif d.startswith("pay:"): await q.answer("حالت پولی فعال نیست.", show_alert=True); return
    if d[:3] in ("tn:", "tm:", "bz:", "pf:") and not paid_mode():
        if not feat("feat_games"): await q.answer("🚫 بازی‌ها خاموش‌اند", show_alert=True); return
        if await comp_cb(update, ctx, q, d, uid): return
    ctx_aw = ctx.user_data
    if not d.startswith(("kp:", "bet:custom")): pass

    # ---------------- شروع
    if d == "st:menu": await edit_q(q, start_text(uid, q.from_user.first_name), kb_start(uid)); return
    if d.startswith("st:"):
        sub = d[3:]; bk = back("st:menu")
        if sub == "buy": await edit_q(q, texts.render("buy", **tvars(uid)), [[B("👻 رفتن به سلف من", callback_data="m:self")], [B("🎁 هدیه روزانه", callback_data="w:daily"), B("🎟 کد هدیه", callback_data="w:gift")]] + bk)
        elif sub == "wallet":
            c = get_credits(uid); st = one("SELECT wins,losses,total_bet FROM user_stats WHERE user_id=?", (uid,)) or (0, 0, 0)
            nxt = next((l for l, n in TITLES if c < l and l != float("inf")), None)
            tx = all_("SELECT kind,amount,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 5", (uid,))
            lines = [f"💼 <b>کیف پول</b>\n━━━━━━━━━━━━━━━\n💰 موجودی: <b>{c}</b> سکه\n🏷 رتبه: {get_title(c)}" + (f"\n📈 تا رتبه‌ی بعد: {nxt - c} سکه" if nxt else ""),
                     f"🎮 برد/باخت: {st[0]}/{st[1]} | 🎲 کل شرط‌ها: {st[2]}", "", "🧾 <b>آخرین تراکنش‌ها:</b>"]
            lines += [f"{'🟢' if a > 0 else ('🔴' if a < 0 else '⚪')} {esc(k)}: {a:+d} — {datetime.fromtimestamp(t or 0).strftime('%m/%d %H:%M')}" for k, a, t in tx] or ["—"]
            await edit_q(q, "\n".join(lines), [[B("🎁 هدیه روزانه", callback_data="w:daily"), B("🎟 کد هدیه", callback_data="w:gift")], [B("🔁 انتقال سکه", callback_data="w:transfer"), B("📜 همه تراکنش‌ها", callback_data="w:tx")]] + bk)
        elif sub == "ref":
            if not feat("feat_referral"): await edit_q(q, "🚫 سیستم رفرال در حال حاضر غیرفعال است.", bk); return
            await C.refresh_bot_username(ctx.bot)
            link = f"https://t.me/{C.BOT_USERNAME}?start=ref_{uid}"; rc = one("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,))[0]
            earned = one("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND kind='referral'", (uid,))[0]
            await edit_q(q, f"🎁 <b>سیستم رفرال</b>\n━━━━━━━━━━━━━━━\nلینک اختصاصی تو:\n<code>{link}</code>\n\n💰 پاداش هر دعوت: <b>{get_price('referral_bonus')}</b> سکه\n"
                            f"👥 دعوت‌شده‌ها: <b>{rc}</b>\n💎 درآمد از رفرال: <b>{earned}</b> سکه\n\n📌 لینک رو برای دوستات بفرست؛ همین که ربات رو استارت کنن، سکه می‌گیری!", bk)
        elif sub == "trial":
            if not feat("feat_trial"): await edit_q(q, "🚫 تست رایگان در حال حاضر غیرفعال است.", bk)
            elif one("SELECT 1 FROM settings WHERE key=?", (f"trial_{uid}",)): await edit_q(q, "🧪 تست رایگان رو قبلاً استفاده کردی!", bk)
            else:
                b = get_int("trial_bonus_coins", 20); add_credits(uid, b); log_tx(uid, "trial", b); set_setting(f"trial_{uid}", "1"); log_event(uid, "trial", {"amt": b})
                await edit_q(q, f"🧪 <b>تست رایگان فعال شد!</b>\n🎁 +{b} سکه به کیف پولت اضافه شد.\n💼 موجودی: <b>{get_credits(uid)}</b>", bk)
        elif sub in ("feedback", "support"):
            if sub == "support" and not feat("feat_support"): await edit_q(q, "🚫 پشتیبانی موقتاً بسته‌ست.", bk); return
            ctx.user_data["await"] = sub
            await edit_q(q, (texts.render("support") if sub == "support" else "💬 <b>ثبت رضایت</b>\nنظر یا پیشنهادت رو بنویس:"), bk)
        elif sub == "channel":
            ch = get_setting("force_channel"); link = (ch if ch.startswith("http") else f"https://t.me/{ch.lstrip('@')}") if ch else None
            await edit_q(q, f"📢 <b>کانال رسمی</b>\n{link or 'هنوز کانالی ثبت نشده.'}", ([[B("📣 رفتن به کانال", url=link)]] if link else []) + bk)
        elif sub == "selfinfo": await edit_q(q, texts.render("selfinfo"), bk)
        elif sub == "rules": await edit_q(q, texts.render("rules"), bk)
        return

    # ---------------- کیف پول و ابزارهای پول
    if d.startswith("w:"):
        sub = d[2:]
        if sub == "daily": await edit_q(q, await do_daily(uid), [[B("💼 کیف پول", callback_data="st:wallet")]] + back())
        elif sub == "gift":
            ctx.user_data["await"] = "redeem"; await edit_q(q, "🎟 <b>کد هدیه</b>\nکد رو بفرست:", back())
        elif sub == "transfer":
            ctx.user_data["await"] = "transfer"
            await edit_q(q, f"🔁 <b>انتقال سکه</b>\nبفرست: <code>آیدی_عددی مبلغ</code>\nکارمزد: {get_int('transfer_fee_pct', 0)}٪ | حداقل: {get_int('transfer_min', 1)}", back("st:wallet"))
        elif sub == "tx":
            tx = all_("SELECT kind,amount,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 20", (uid,))
            await edit_q(q, "📜 <b>۲۰ تراکنش آخر</b>\n━━━━━━━━━━━━━━━\n" + ("\n".join(f"{'🟢' if a > 0 else ('🔴' if a < 0 else '⚪')} {esc(k)}: <b>{a:+d}</b> — {datetime.fromtimestamp(t or 0).strftime('%m/%d %H:%M')}" for k, a, t in tx) or "—"), back("st:wallet"))
        return

    # ---------------- شرطبندی
    if d.startswith("bet:"):
        sub = d[4:]
        if sub == "menu":
            await edit_q(q, (f"🎰 <b>شرطبندی توپ رنگی</b>\n━━━━━━━━━━━━━━━\n۱۰ توپ سبز و قرمز پخش می‌شه:\n🟢 سبز بیشتر = <b>برد</b> (نصف مبلغ شرط سود)\n"
                             f"🔴 قرمز بیشتر = <b>باخت</b> (کل مبلغ شرط کم می‌شه)\n⚪ مساوی (۵ به ۵) = بدون تغییر\n\n"
                             f"🎯 شانس: برد <b>{get_int('bet_win_pct', 35)}٪</b> | باخت <b>{get_int('bet_lose_pct', 50)}٪</b> | مساوی <b>{get_int('bet_tie_pct', 15)}٪</b>\n"
                             f"💵 حداقل {get_int('bet_min', 10)} — حداکثر {get_int('bet_max', 10000)}\n💰 موجودی تو: <b>{get_credits(uid)}</b>\n\n👇 مبلغ شرط رو انتخاب کن:"), bet_kb())
        elif sub == "custom":
            ctx.user_data["await"] = "bet_amt"; await edit_q(q, "✏️ مبلغ شرط رو بفرست (عدد):", back("bet:menu"))
        else:
            try: amt = int(sub)
            except ValueError: return
            async def ed(t, kb): await edit_q(q, t, kb)
            await do_bet(update, uid, amt, edit=ed)
        return

    # ---------------- هوش مصنوعی
    if d == "ai:start":
        ctx.user_data["await"] = "ai_chat"
        await edit_q(q, f"🤖 <b>چت با هوش مصنوعی</b>\n━━━━━━━━━━━━━━━\n🧠 مغز آفلاین: <b>{ai_brain.count_triggers()}</b> جمله‌ی آماده"
                        f"{' + API آنلاین' if (get_setting('ai_api_key') or AI_API_KEY) and feat('ai_use_api') else ''}\nهر چی خواستی بپرس؛ پیام‌هات جواب داده می‌شن.\n"
                        "برای خروج «🔙» رو بزن.", [[B("🎭 جوک", callback_data="ai:q:جوک بگو"), B("💡 نکته", callback_data="ai:q:یه نکته بگو")], [B("🧠 فکت", callback_data="ai:q:یه چیز جالب بگو"), B("🔮 انگیزه", callback_data="ai:q:انگیزشی بگو")]] + back("m:page2")); return
    if d.startswith("ai:q:"):
        ans = await ai_ask(d[5:]); await edit_q(q, f"🤖 {esc(ans)}", [[B("🔁 یکی دیگه", callback_data=d)]] + back("ai:start")); return

    # ---------------- منوی اصلی
    if d == "m:main" and _INLINE.get(): d = "sp:root"
    if d == "sp:root": ctx.user_data["await"] = None; await edit_q(q, sp_root_text(uid), sp_root_kb(uid)); return
    if d.startswith("sp:") and d[3:] in SP_PAGES:
        t, kb = sp_page(uid, d[3:]); await edit_q(q, t, kb); return
    if d.startswith("sws:"):
        _, pg, k = d.split(":", 2)
        if pg in SP_PAGES and k in SW_READY:
            if not session_active(uid) and k in ("clock_name", "clock_bio", "always_online", "auto_seen_pv", "auto_seen_channel", "auto_seen_group"):
                await q.answer("⚠️ این قابلیت نیاز به سلف فعال دارد", show_alert=True); return
            new = await toggle_sw(uid, k); await q.answer("✅ روشن شد" if new else "❌ خاموش شد")
            t, kb = sp_page(uid, pg); await edit_q(q, t, kb)
        return
    if d == "m:main": ctx.user_data["await"] = None; await render_main(update, ctx); return
    if d == "lg:view": await edit_q(q, lg_text(uid), [[B("🎯 ماموریت‌ها", callback_data="ms:view")]] + back("m:games")); return
    if d == "ms:view": await edit_q(q, ms_text(uid), [[B("🏆 لیگ", callback_data="lg:view")]] + back("m:games")); return
    if d == "m:page2": d = "m:hub:acct"
    if d.startswith("m:hub:"):
        t, kb = kb_hub(d[6:]); await edit_q(q, t + "\n━━━━━━━━━━━━━━━\nیک گزینه را انتخاب کنید:", kb); return
    if d == "m:close":
        if _INLINE.get(): await edit_q(q, "✅ پنل بسته شد.\nدوباره «<code>.پنل</code>» بنویس.")
        else:
            try: await q.message.delete()
            except Exception: pass
        return
    if d == "m:font": await edit_q(q, font_text(uid), kb_font_menu(uid)); return
    if d == "m:switches":
        await edit_q(q, "🔀 <b>سوئیچ قابلیت‌ها</b>\n━━━━━━━━━━━━━━━\n✅ روشن  ❌ خاموش  🚧 به‌زودی\nروی هر مورد بزنی روشن/خاموش می‌شه.", kb_switches(uid)); return
    if d == "m:autoreply":
        s = get_ar_setting(uid)
        kb = [[B(f"{'✅' if sw_state(uid, 'auto_reply_offline') else '❌'} جواب آفلاین (غیبت)", callback_data="ar:online")],
              [B("✏️ متن جواب آفلاین", callback_data="ar:edit_online")],
              [B("📋 متن آماده: رسمی", callback_data="ar:preset:rasmi"), B("کوتاه", callback_data="ar:preset:kootah")],
              [B("💼 مشغولم", callback_data="ar:preset:kar"), B("😴 استراحت", callback_data="ar:preset:khab")],
              [B("🕒 زمان‌بندی", callback_data="ar:sched"), B("⏰ ساعت بازگشت", callback_data="ar:back"), B("⌛ آستانهٔ غیبت", callback_data="ar:min")],
              [B(f"{'✅' if sw_state(uid, 'reply_to_reply') else '❌'} پاسخ به تگ/ریپلای", callback_data="ar:reply")],
              [B("✏️ متن پاسخ ریپلای", callback_data="ar:edit_reply")],
              [B(f"{'✅' if sw_state(uid, 'auto_reply_smart') else '❌'} جواب هوشمند (AI)", callback_data="ar:smart")]] + back()
        await edit_q(q, f"💬 <b>پاسخ خودکار</b>\n━━━━━━━━━━━━━━━\n🌙 متن آفلاین: {esc(s['online_reply_text'] or 'تنظیم نشده')}\n↩️ متن ریپلای: {esc(s['reply_reply_text'])}", kb); return
    if d.startswith("ar:"):
        sub = d[3:]
        if sub in ("online", "reply", "smart"):
            await toggle_sw(uid, {"online": "auto_reply_offline", "reply": "reply_to_reply", "smart": "auto_reply_smart"}[sub])
            await _route(update, ctx, q, "m:autoreply", uid); return
        if sub.startswith("preset:"):
            t = OFFLINE_PRESETS.get(sub[7:])
            if t: set_ar(uid, "online_reply_text", t)
            await _route(update, ctx, q, "m:autoreply", uid); return
        if sub in ("sched", "back", "min"):
            hint = {"sched": "بازهٔ ساعت پاسخ آفلاین را بفرستید، مثل <code>23:00-08:00</code> (برای حذف زمان‌بندی «-» بفرستید):",
                    "back": "ساعت بازگشت را بفرستید، مثل <code>18:30</code> (برای حذف «-»). در متن، عبارت <code>{back}</code> جایگزین می‌شود:",
                    "min": "بعد از چند دقیقه بی‌فعالیتی، آفلاین حساب شوم؟ (عدد، مثلاً 10):"}[sub]
            ctx.user_data["await"] = "ar_" + sub; await edit_q(q, hint, back("m:autoreply")); return
        if sub in ("edit_online", "edit_reply"):
            ctx.user_data["await"] = sub; await edit_q(q, "✏️ متن جدید رو بفرست:", back("m:autoreply")); return
    if d == "m:quickreply":
        rows = all_("SELECT id,trigger,reply,enabled FROM quick_replies WHERE user_id=?", (uid,))
        kb = [[B(f"{'✅' if en else '❌'} {tr[:20]}", callback_data=f"qr:view:{rid}")] for rid, tr, rp, en in rows[:15]] + [[B("➕ افزودن پاسخ سریع", callback_data="qr:add")]] + back()
        await edit_q(q, f"⚡ <b>پاسخ سریع</b> ({len(rows)})\nوقتی کسی پیامی با عبارت محرک بفرسته، جواب خودکار می‌گیره.", kb); return
    if d == "qr:add": ctx.user_data["await"] = "qr_trig"; await edit_q(q, "⚡ عبارت محرک رو بفرست:", back("m:quickreply")); return
    if d.startswith("qr:view:"):
        r = one("SELECT trigger,reply,enabled FROM quick_replies WHERE id=?", (int(d.split(":")[2]),)); rid = int(d.split(":")[2])
        if not r: await q.answer("پیدا نشد"); return
        await edit_q(q, f"⚡ محرک: <code>{esc(r[0])}</code>\n💬 پاسخ: {esc(r[1])}", [[B("🔁 روشن/خاموش", callback_data=f"qr:tog:{rid}"), B("🗑 حذف", callback_data=f"qr:del:{rid}")]] + back("m:quickreply")); return
    if d.startswith("qr:tog:"):
        dbq("UPDATE quick_replies SET enabled=1-enabled WHERE id=? AND user_id=?", (int(d.split(":")[2]), uid)); await _route(update, ctx, q, "m:quickreply", uid); return
    if d.startswith("qr:del:"):
        dbq("DELETE FROM quick_replies WHERE id=? AND user_id=?", (int(d.split(":")[2]), uid)); await _route(update, ctx, q, "m:quickreply", uid); return

    if d == "m:tasks":
        rows = all_("SELECT id,peer,payload,send_at,done,result FROM tasks WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,))
        lines = ["📋 <b>مدیریت تسک</b>\n━━━━━━━━━━━━━━━\nارسال پیام زمان‌دار از اکانت سلفت (سلف باید فعال باشه)."]
        kb = []
        for tid, peer, pj, sat, done, res in rows:
            try: tx = json.loads(pj).get("text", "")[:20]
            except Exception: tx = ""
            st = "✅" if done and str(res).startswith("ok") else ("❌" if done else "⏳")
            lines.append(f"{st} #{tid} → {esc(peer)} | {datetime.fromtimestamp(sat).strftime('%m/%d %H:%M')} | {esc(tx)}")
            kb.append([B(f"🗑 حذف #{tid}", callback_data=f"tk:del:{tid}")])
        await edit_q(q, "\n".join(lines), [[B("➕ تسک جدید", callback_data="tk:add")]] + kb + back()); return
    if d == "tk:add":
        if not session_active(uid): await q.answer("اول سلف رو فعال کن", show_alert=True); return
        ctx.user_data["await"] = "tk_peer"; await edit_q(q, "📋 مقصد رو بفرست (@یوزرنیم یا آیدی عددی یا «me» برای پیام‌های ذخیره‌شده):", back("m:tasks")); return
    if d.startswith("tk:del:"):
        dbq("DELETE FROM tasks WHERE id=? AND user_id=?", (int(d.split(":")[2]), uid)); await _route(update, ctx, q, "m:tasks", uid); return

    if d == "m:silence" or d in ("m:enemies", "m:friends", "m:rafighs"):
        cat = {"m:silence": "silence", "m:enemies": "enemy", "m:friends": "friend", "m:rafighs": "rafigh"}[d]
        em = {"silence": "🔇", "enemy": "⚔️", "friend": "💛", "rafigh": "🤝"}[cat]
        nm = {"silence": "مدیریت سکوت", "enemy": "دشمن‌ها", "friend": "دوست‌ها", "rafigh": "رفیق‌ها"}[cat]
        ts = list_targets(uid, cat)
        desc = {"silence": "پیام‌های این افراد به‌محض رسیدن پاک می‌شه.", "enemy": "به پیام‌هاشون جواب‌های «دشمن» (از ادمین) داده می‌شه.",
                "friend": "به پیام‌هاشون جواب‌های «دوست» داده می‌شه.", "rafigh": "به پیام‌هاشون جواب‌های «رفیق» داده می‌شه."}[cat]
        kb = [[B(f"{em} {t}", callback_data=f"cat:{cat}:{t}")] for t in ts[:15]] + [[B("➕ افزودن با آیدی عددی", callback_data=f"catadd:{cat}")]] + back()
        await edit_q(q, f"{em} <b>{nm}</b> ({len(ts)})\n━━━━━━━━━━━━━━━\n{desc}\n💡 توی چت هم می‌تونی ریپلای کنی و <code>.{ {'silence': 'سکوت', 'enemy': 'دشمن', 'friend': 'دوست', 'rafigh': 'رفیق'}[cat]}</code> بزنی.", kb); return
    if d.startswith("catadd:"):
        ctx.user_data["await"] = f"cat_add_{d[7:]}"; await edit_q(q, "🆔 آیدی عددی کاربر رو بفرست:", back()); return
    if d.startswith("cat:"):
        _, cat, t = d.split(":"); t = int(t); tx = get_replies(uid, t, cat)
        lines = [f"👤 کاربر <code>{t}</code> ({cat})"] + [f"{i}. {'🛡 پاسخ‌های ادمین (سراسری)' if x == '@global' else esc(x)}" for i, x in enumerate(tx[:10], 1)]
        back_cb = {"silence": "m:silence", "enemy": "m:enemies", "friend": "m:friends", "rafigh": "m:rafighs"}[cat]
        kb = ([[B("➕ افزودن متن", callback_data=f"addre:{cat}:{t}")]] if cat != "silence" else []) + [[B("🗑 حذف از لیست", callback_data=f"delre:{cat}:{t}")]] + back(back_cb)
        await edit_q(q, "\n".join(lines), kb); return
    if d.startswith("addre:"):
        _, cat, t = d.split(":"); ctx.user_data["await"] = f"addre_{cat}_{t}"; await edit_q(q, "متن‌ها رو بفرست (هر خط یک متن):", back()); return
    if d.startswith("delre:"):
        _, cat, t = d.split(":"); del_reply(uid, int(t), cat)
        await q.answer("حذف شد 🗑"); await _route(update, ctx, q, {"silence": "m:silence", "enemy": "m:enemies", "friend": "m:friends", "rafigh": "m:rafighs"}[cat], uid); return

    if d == "m:pvlock":
        await edit_q(q, "🔒 <b>قفل‌های پی‌وی</b>\n━━━━━━━━━━━━━━━\nاگه کسی توی پی‌وی تو چیز قفل‌شده بفرسته، پیامش برای هر دو طرف پاک می‌شه.\n🔒 قفل | 🔓 آزاد", kb_pvlock(uid)); return
    if d.startswith("pvl:"):
        f = d[4:]
        if f not in {x[1] for x in db_cols("pv_locks")} or f in ("user_id", "whitelist"): return
        if not one("SELECT 1 FROM pv_locks WHERE user_id=?", (uid,)): dbq("INSERT INTO pv_locks (user_id) VALUES (?)", (uid,))
        cur = one(f"SELECT {f} FROM pv_locks WHERE user_id=?", (uid,))[0]
        dbq(f"UPDATE pv_locks SET {f}=? WHERE user_id=?", (0 if cur else 1, uid))
        await q.answer("🔒 قفل شد" if not cur else "🔓 آزاد شد"); await _route(update, ctx, q, "m:pvlock", uid); return

    if d == "m:wallets":
        rows = all_("SELECT id,kind,address FROM wallets WHERE user_id=?", (uid,))
        kb = [[B(f"👛 {k}: {a[:18]}…", callback_data=f"wal:view:{i}")] for i, k, a in rows[:15]] + [[B("➕ افزودن ولت", callback_data="wal:add")]] + back()
        await edit_q(q, f"👛 <b>ولت‌ها</b> ({len(rows)})\nآدرس ولت‌های رمزارزت رو ذخیره کن.", kb); return
    if d == "wal:add": ctx.user_data["await"] = "wal_add_kind"; await edit_q(q, "👛 نام/شبکه ولت (مثلاً TRX یا TON):", back("m:wallets")); return
    if d.startswith("wal:view:"):
        i = int(d.split(":")[2]); r = one("SELECT kind,address FROM wallets WHERE id=? AND user_id=?", (i, uid))
        if not r: await q.answer("پیدا نشد"); return
        await edit_q(q, f"👛 <b>{esc(r[0])}</b>\n<code>{esc(r[1])}</code>", [[B("🗑 حذف", callback_data=f"wal:del:{i}")]] + back("m:wallets")); return
    if d.startswith("wal:del:"):
        dbq("DELETE FROM wallets WHERE id=? AND user_id=?", (int(d.split(":")[2]), uid)); await _route(update, ctx, q, "m:wallets", uid); return

    if d == "m:games":
        if not feat("feat_games") and not feat("feat_bet"): await edit_q(q, "🚫 بازی‌ها فعلاً توسط ادمین خاموشن.", back()); return
        await edit_q(q, f"🎮 <b>بازی‌ها</b>\n━━━━━━━━━━━━━━━\n💰 موجودی: <b>{get_credits(uid)}</b>\nبازی‌های ساده رایگانن؛ شرطبندی با سکه‌ست.", GAMES_KB + back()); return
    if d.startswith("f:"):
        if not feat("feat_games"): await q.answer("🚫 بازی‌ها خاموشن", show_alert=True); return
        await game(q, ctx, d[2:]); return

    if d == "m:tools":
        kb = [[B(TOOLS[k][0], callback_data=f"tool:{k}") for k in ("calc", "clock")], [B(TOOLS[k][0], callback_data=f"tool:{k}") for k in ("enc", "dec")], [B(TOOLS["font"][0], callback_data="tool:font")]]
        await edit_q(q, "🛠 <b>ابزارها</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(["✅ ماشین‌حساب | ساعت جهانی | رمزنگاری | رمزگشایی | فونت‌ساز", "", "🚧 به‌زودی (نیازمند سرویس آنلاین):"] + [f"  {x}" for x in SOON_TOOLS]
                  + ["", "📎 ابزارهای ریپلایی: <code>.استیکر</code> <code>.تبدیل به گیف</code> <code>.آهنگش</code> <code>.متن</code> (روی رسانه ریپلای کن)"]), kb + back()); return
    if d.startswith("tool:"):
        k = d[5:]
        if k in TOOLS: ctx.user_data["await"] = k; await edit_q(q, f"<b>{TOOLS[k][0]}</b>\n{TOOLS[k][1]}", back("m:tools"))
        return

    if d == "m:stats":
        s = one("SELECT wins,losses,total_bet FROM user_stats WHERE user_id=?", (uid,)) or (0, 0, 0); u = get_user(uid)
        rc = one("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,))[0]
        await edit_q(q, f"📊 <b>آمار من</b>\n━━━━━━━━━━━━━━━\n💰 سکه: <b>{u[3]}</b> | 🏷 {get_title(u[3])}\n💬 پیام امروز: {today_count(uid)}\n🎮 برد/باخت: {s[0]}/{s[1]}\n🎲 مجموع شرط‌ها: {s[2]}\n"
                        f"🔥 پیاپی روزانه: {u[7] or 0}\n👥 دعوت‌شده‌ها: {rc}\n📅 عضویت: {datetime.fromtimestamp(u[9] or 0).strftime('%Y/%m/%d')}", back()); return
    if d == "m:lb":
        rows = all_("SELECT user_id,username,credits FROM users WHERE banned=0 AND is_admin=0 ORDER BY credits DESC LIMIT 10"); medals = ["🥇", "🥈", "🥉"]
        me = one("SELECT COUNT(*)+1 FROM users WHERE credits>? AND banned=0 AND is_admin=0", (get_credits(uid),))[0]
        await edit_q(q, "🏆 <b>لیدربورد</b>\n━━━━━━━━━━━━━━━\n" + "\n".join(f"{medals[i] if i < 3 else str(i + 1) + '.'} <code>{u}</code> @{esc(un or '-')} — <b>{c}</b> 💰" for i, (u, un, c) in enumerate(rows)) + f"\n━━━━━━━━━━━━━━━\n📍 رتبه‌ی تو: <b>{me}</b>", back()); return

    if d == "m:commands": await edit_q(q, cmds_cat_text(), kb_cmds()); return
    if d.startswith("cmd:all:"): t, kb = cmd_all_view(int(d.split(":")[2])); await edit_q(q, t, kb); return
    if d.startswith("cmd:tools:"): t, kb = cmd_tools_view(int(d.split(":")[2])); await edit_q(q, t, kb); return
    if d.startswith("cmd:c:"):
        _, _, ci, pg = d.split(":"); t, kb = cmd_cat_view(int(ci), int(pg)); await edit_q(q, t, kb); return
    if d.startswith("cmd:d:"):
        _, _, ci, ki = d.split(":"); k = selfcmds.catalog()[int(ci)]["cmds"][int(ki)]
        await edit_q(q, f"📖 <b>.{esc(k['name'])}</b> — {'✅ فعال' if selfcmds.is_impl(k['name']) else '🚧 در نسخه‌های بعد'}\n━━━━━━━━━━━━━━━\n{esc(k['desc'])}\n\n💡 مثال:\n<code>{esc(k['ex'])}</code>",
                     back(f"cmd:c:{ci}:{int(ki) // 6}")); return

    if d == "m:settings":
        p = get_prefs(uid)
        kb = [[B(f"{'✅' if p['quote_mode'] else '❌'} نقل‌قول خودکار", callback_data="set:quote"), B(f"{'✅' if p['bold_mode'] else '❌'} بولد خودکار", callback_data="set:bold")],
              [B(f"😀 ایموجی پیشوند: {p['emoji_prefix'] or 'ندارد'}", callback_data="set:emoji")],
              [B("👻 مدیریت سلف", callback_data="m:self"), B("🗑 حذف ایموجی", callback_data="set:emoji_off")],
              [B(f"🎭 لحن ربات: {texts.TONE_NAMES.get(get_setting(f'utone_{uid}'), 'پیش‌فرض (رسمی)')}", callback_data="ut:menu")]] + back()
        await edit_q(q, "⚙️ <b>تنظیمات</b>\n━━━━━━━━━━━━━━━\nنحوه‌ی نمایش پیام‌هایی که از اکانتت می‌فرستی. (روی پیام‌های متنیِ بدون فرمت اعمال می‌شه)", kb); return
    if d.startswith("ut:"):
        sub = d[3:]
        if sub != "menu" and (sub in texts.TONE_NAMES or sub == "x"):
            set_setting(f"utone_{uid}", "" if sub == "x" else sub); texts.cur_uid.set(uid)
        cur = get_setting(f"utone_{uid}"); names = list(texts.TONE_NAMES.items())
        rows = [[B(("✅ " if cur == k else "") + n, callback_data=f"ut:{k}") for k, n in names[i:i + 2]] for i in range(0, len(names), 2)]
        rows.append([B(("✅ " if not cur else "") + "پیش‌فرض ربات", callback_data="ut:x")])
        await edit_q(q, "🎭 <b>لحن ربات</b>\n\nلحن پیام‌های ربات برای شما را انتخاب کنید.\nمتن‌هایی که ادمین به‌صورت دستی ویرایش کرده، همیشه بدون تغییر نمایش داده می‌شوند.", rows + back("m:settings")); return
    if d.startswith("set:"):
        sub = d[4:]; p = get_prefs(uid)
        if sub == "quote": set_pref(uid, quote_mode=not p["quote_mode"])
        elif sub == "bold": set_pref(uid, bold_mode=not p["bold_mode"])
        elif sub == "emoji_off": set_pref(uid, emoji_prefix="")
        elif sub == "emoji": ctx.user_data["await"] = "emoji_set"; await edit_q(q, "😀 یک ایموجی بفرست:", back("m:settings")); return
        await _route(update, ctx, q, "m:settings", uid); return

    # ---------------- فونت
    if d.startswith("fnt:"):
        pp = d.split(":")
        if pp[1] == "reset_all":
            set_pref(uid, name_font="normal", bio_font="normal", msg_font="normal", clock_font="normal"); await q.answer("✅ ریست شد")
            await edit_q(q, font_text(uid), kb_font_menu(uid)); return
        if pp[1] == "t":
            w = pp[2]; cur = get_prefs(uid)[f"{w}_font"]
            if cur != "normal": set_setting(f"fm_{uid}_{w}", cur); set_pref(uid, **{f"{w}_font": "normal"})
            else: set_pref(uid, **{f"{w}_font": get_setting(f"fm_{uid}_{w}") or "bold"})
            await edit_q(q, font_text(uid), kb_font_menu(uid)); return
        w = pp[1]; pg = int(pp[2][1:]) if len(pp) > 2 and pp[2].startswith("p") else 0
        cur = get_prefs(uid)[f"{w}_font"]
        await edit_q(q, f"🎨 <b>{dict(FONT_ROWS)[w]}</b>\nانتخاب فعلی: <b>{_FN_FA.get(cur, cur)}</b>\nنمونه: {style_text('Qoqnoos 0123', cur)}", kb_font(w, uid, pg)); return
    if d.startswith("fnts:"):
        _, w, st, pg = d.split(":"); set_pref(uid, **{f"{w}_font": st}); await q.answer(f"✅ {_FN_FA.get(st, st)}")
        await edit_q(q, f"🎨 <b>{dict(FONT_ROWS)[w]}</b>\nانتخاب فعلی: <b>{_FN_FA.get(st, st)}</b>\nنمونه: {style_text('Qoqnoos 0123', st)}", kb_font(w, uid, int(pg))); return

    # ---------------- سوئیچ‌ها
    if d.startswith("sw:"):
        k = d[3:]
        if k not in SW_READY: await q.answer("🚧 این قابلیت در نسخه‌های بعدی اضافه می‌شه", show_alert=True); return
        if not session_active(uid) and k in ("clock_name", "clock_bio", "always_online", "auto_seen_pv", "auto_seen_channel", "auto_seen_group"):
            await q.answer("⚠️ این قابلیت نیاز به سلف فعال داره", show_alert=True); return
        new = await toggle_sw(uid, k); await q.answer("✅ روشن شد" if new else "❌ خاموش شد")
        await edit_q(q, "🔀 <b>سوئیچ قابلیت‌ها</b>\n━━━━━━━━━━━━━━━\n✅ روشن  ❌ خاموش  🚧 به‌زودی", kb_switches(uid)); return

    # ---------------- سلف
    if d == "m:self": await edit_q(q, self_menu_text(uid), kb_self_menu(uid)); return
    if d == "slf:status":
        conn = await ensure_connected(uid) if session_active(uid) else False
        await edit_q(q, self_menu_text(uid) + f"\n\n📡 اتصال به تلگرام: {'🟢 برقرار' if conn else '🔴 قطع'}", kb_self_menu(uid)); return
    if d == "slf:login":
        if not feat("feat_self_sale") and not is_admin(uid) and not one("SELECT 1 FROM self_grants WHERE user_id=?", (uid,)):
            await edit_q(q, "🚫 فروش سلف در حال حاضر متوقف است.", back("m:self")); return
        if paid_mode() and not is_admin(uid) and not one("SELECT 1 FROM self_grants WHERE user_id=?", (uid,)):
            await edit_q(q, "🦅 <b>فعال‌سازی سلف</b>\n\nبرای فعال‌سازی ابتدا باید اشتراک تهیه کنید.", [[B("🛒 خرید اشتراک", callback_data="st:buy")]] + back("m:self")); return
        price, g = await activation_cost(uid)
        if price and get_credits(uid) < price:
            await edit_q(q, f"💸 <b>سکه کافی نیست</b>\nنیاز: {price} | موجودی: {get_credits(uid)}\n🎁 از هدیه روزانه، رفرال و تست رایگان سکه جمع کن.", [[B("🎁 هدیه روزانه", callback_data="w:daily")]] + back("m:self")); return
        ctx.user_data["await"] = "login_phone"
        await edit_q(q, "📱 <b>شماره‌ی تلگرامت</b> رو با کد کشور بفرست\nمثال: <code>+989121234567</code>\n\n🔒 اطلاعاتت فقط برای ورود استفاده می‌شه.", back("m:self")); return
    if d == "slf:renew" and paid_mode(): await pay_cb(update, ctx, q, "pay:plans", uid); return
    if d == "slf:renew":
        if not os.path.exists(f"{SESSIONS_DIR}/self_{uid}.session"): await q.answer("اول باید یک‌بار وارد بشی", show_alert=True); return
        pd = get_price("self_per_day")
        await edit_q(q, f"🔁 <b>تمدید سلف</b>\nهر روز: <b>{pd}</b> سکه | موجودی: <b>{get_credits(uid)}</b>\nچند روز؟",
                     [[B(f"1 روز ({pd})", callback_data=f"slf:buy:1"), B(f"7 روز ({pd * 7})", callback_data=f"slf:buy:7")], [B(f"30 روز ({pd * 30})", callback_data=f"slf:buy:30")]] + back("m:self")); return
    if d.startswith("slf:buy:") and paid_mode(): await pay_cb(update, ctx, q, "pay:plans", uid); return
    if d.startswith("slf:buy:"):
        days = int(d.split(":")[2]); cost = get_price("self_per_day") * days
        if not feat("feat_self_sale") and not is_admin(uid): await q.answer("🚫 فروش سلف متوقفه", show_alert=True); return
        if not spend_credits(uid, cost): await q.answer(f"💸 سکه کافی نیست ({cost})", show_alert=True); return
        log_tx(uid, "self_renew", -cost, {"days": days}); mode = await grant_self(uid, days * 1440, uid)
        notify_admin(f"🔁 تمدید سلف: {user_label(uid)} +{days} روز (−{cost})", "notify_self")
        await edit_q(q, f"✅ <b>تمدید شد!</b> +{days} روز\n{'⚠️ برای فعال‌شدن دوباره باید وارد بشی.' if mode == 'pending' else ''}\n💰 موجودی: {get_credits(uid)}", back("m:self")); return
    if d == "slf:logout":
        await disconnect_self(uid, logout=True); deactivate_self(uid); self_paused.discard(uid)
        try: os.remove(f"{SESSIONS_DIR}/self_{uid}.session")
        except Exception: pass
        log_event(uid, "self_logout"); await edit_q(q, "🚪 <b>خروج انجام شد</b> و نشست حذف شد.", back("m:self")); return
    if d == "slf:cancel": ctx.user_data["await"] = None; await edit_q(q, "لغو شد.", back("m:self")); return

    # کیبورد عددی ورود
    if d.startswith("kp:"):
        sub = d[3:]; dd = ctx.user_data
        if sub == "cancel":
            dd["await"] = None; dd["code_buf"] = ""; await edit_q(q, "❌ ورود لغو شد.", back("m:self")); return
        if sub == "resend":
            try: await send_code(uid, ctx, dd.get("phone")); await edit_q(q, "📩 کد جدید ارسال شد.\n\n" + keypad_text("", dd["code_len"], dd.get("phone")), kb_keypad())
            except Exception as e: await edit_q(q, f"❌ {esc(e)}", kb_keypad())
            return
        if dd.get("await") != "login_code": await q.answer("این کیبورد منقضی شده؛ دوباره «فعال‌سازی» رو بزن", show_alert=True); return
        buf = dd.get("code_buf", ""); n = dd.get("code_len", 5)
        if sub.startswith("d:") and len(buf) < 8: buf += sub[2:]
        elif sub == "del": buf = buf[:-1]
        elif sub == "clr": buf = ""
        dd["code_buf"] = buf
        if sub == "ok" or (sub.startswith("d:") and len(buf) >= n):
            if not buf: await q.answer("اول کد رو وارد کن", show_alert=True); return
            await edit_q(q, "⏳ در حال ورود..."); await submit_code(update, ctx, q); return
        await edit_q(q, keypad_text(buf, n, dd.get("phone")), kb_keypad()); return

    # ---------------- ادمین
    if d.startswith("a:"):
        if not is_admin(uid): await q.answer("⛔ فقط ادمین", show_alert=True); return
        await admin_panel.handle(update, ctx, d); return


# ============================================================ پیام‌های متنی
async def handle_msg(update, ctx):
    if not update.effective_message or not update.effective_user: return
    uid = update.effective_user.id; text = (update.effective_message.text or "").strip()
    texts.cur_uid.set(uid)
    if not text: return
    if is_group(update):
        try:
            ch = update.effective_chat
            if get_setting("group_log") != "0": log.info(f"[group] chat={ch.id} user={uid} text={text[:60]!r}")
            dbq("INSERT INTO grp_log (ts,chat_id,user_id,text) VALUES (?,?,?,?)", (time.time(), ch.id, uid, text[:120]))
            dbq("DELETE FROM grp_log WHERE id < (SELECT COALESCE(MAX(id),0)-300 FROM grp_log)")
        except Exception: pass
        await group_handle(update, ctx, text); return
    ensure_user(uid, update.effective_user.username, update.effective_user.first_name)
    if text.startswith("/"):
        await handle_cmd(update, ctx, text); return
    if not await gate(update, ctx): return
    dbq("UPDATE users SET msg_count=COALESCE(msg_count,0)+1, last_seen=? WHERE user_id=?", (time.time(), uid)); log_msg(uid)
    bucket = rate_bucket.setdefault(uid, []); now = time.time(); bucket[:] = [t for t in bucket if now - t < 60]
    if len(bucket) >= get_int("rate_limit_per_minute", 20) and not is_admin(uid): return
    bucket.append(now)
    aw = ctx.user_data.get("await"); m = update.effective_message
    if aw in ("team_name", "bz_sell") and not paid_mode():
        if await comp_text(update, ctx, aw, text): return
    if aw in ("pay_amt", "pay_disc") and paid_mode():
        if await pay_text(update, ctx, aw, text): return
    if paid_mode() and aw in PAY_BLOCKED_AW: ctx.user_data["await"] = None; return
    async def done(t, kb=None):
        ctx.user_data["await"] = None; await reply(update, t, kb)

    if aw and aw.startswith("adm:"):
        if is_admin(uid) and await admin_panel.handle_text(update, ctx, aw, text): return
        ctx.user_data["await"] = None; return

    if aw == "login_phone":
        phone = text.replace(" ", "").replace("-", "")
        if not phone.startswith("+"): phone = "+" + phone
        try:
            await send_code(uid, ctx, phone); ctx.user_data["await"] = "login_code"
            await reply(update, keypad_text("", ctx.user_data["code_len"], phone), kb_keypad())
        except Exception as e:
            ctx.user_data["await"] = None; await reply(update, f"❌ خطا در ارسال کد: {esc(e)}\nشماره رو با کد کشور بفرست.", back("m:self"))
        return
    if aw == "login_code":
        await reply(update, "⚠️ کد رو <b>تایپ نکن</b>؛ با دکمه‌های شیشه‌ای بالا وارد کن.")
        try: await m.delete()
        except Exception: pass
        return
    if aw == "login_pass":
        try: await m.delete()
        except Exception: pass
        try:
            await get_client(uid).sign_in(password=text); ctx.user_data["await"] = None
            await reply(update, await complete_activation(uid, ctx.user_data.get("phone", "?")), back("m:self"))
        except Exception as e: await reply(update, f"❌ رمز اشتباهه یا خطا: {esc(e)}")
        return

    if aw == "guess":
        try: g = int(digits(text))
        except Exception: await reply(update, "عدد بفرست."); return
        t = ctx.user_data.get("guess_n", 5)
        track_game(uid, g == t); await done("🎉 <b>درست حدس زدی!</b>" if g == t else f"❌ نه! عدد <b>{t}</b> بود.", back("m:games")); return
    if aw == "bet_amt":
        try: amt = int(digits(text))
        except Exception: await reply(update, "عدد بفرست."); return
        ctx.user_data["await"] = None; await do_bet(update, uid, amt); return
    if aw == "calc":
        try: await done(f"🧮 = <code>{safe_calc(text)}</code>", back("m:tools"))
        except Exception as e: await done(f"❌ {esc(e)}")
        return
    if aw == "clock":
        tz = WORLD_CLOCK.get(text.lower()) or WORLD_CLOCK.get(text)
        await done(f"🕒 <b>{esc(text)}</b>: <code>{datetime.now(ZoneInfo(tz)).strftime('%H:%M:%S')}</code>" if tz else "❓ ناشناخته. مثال: ژاپن، france", back("m:tools")); return
    if aw == "enc": await done(f"🔒 <code>{encrypt(text)}</code>", back("m:tools")); return
    if aw == "dec":
        try: await done(f"🔓 {esc(decrypt(text))}", back("m:tools"))
        except Exception as e: await done(f"❌ {esc(e)}")
        return
    if aw == "font": await done("\n".join(f"• {_FN_FA.get(n, n)}: {style_text(text, n)}" for n in list_fonts()), back("m:tools")); return

    if aw in ("feedback", "support"):
        dbq("INSERT INTO tickets (user_id,text,created_at) VALUES (?,?,?)", (uid, ("[رضایت] " if aw == "feedback" else "") + text, time.time()))
        tid = one("SELECT MAX(id) FROM tickets")[0]; log_event(uid, "ticket", {"id": tid})
        notify_admin(f"📩 <b>{'رضایت' if aw == 'feedback' else 'تیکت'} #{tid}</b>\n{user_label(uid)}\n\n{esc(text[:500])}", "notify_ticket")
        await done(f"✅ <b>درخواست شما ثبت شد.</b> شماره‌ی پیگیری: <code>#{tid}</code>\nپاسخ مدیر در همین ربات برای شما ارسال خواهد شد. 🙏", back("st:menu")); return
    if aw == "redeem": await done(await do_gift(uid, text.strip()), back("m:page2")); return
    if aw == "transfer": await done(await do_transfer(uid, text.split()), back("st:wallet")); return
    if aw in ("ar_sched", "ar_back", "ar_min"):
        t = digits(text.strip()) if text.strip() != "-" else ""
        if aw == "ar_sched" and t and not re.match(r"^\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}$", t): await done("❌ قالب نادرست. مثال: 23:00-08:00", back("m:autoreply")); return
        if aw == "ar_back" and t and not re.match(r"^\d{1,2}:\d{2}$", t): await done("❌ قالب نادرست. مثال: 18:30", back("m:autoreply")); return
        if aw == "ar_min" and t and not t.isdigit(): await done("❌ عدد معتبر بفرستید.", back("m:autoreply")); return
        set_setting({"ar_sched": f"offline_sched_{uid}", "ar_back": f"offline_back_{uid}", "ar_min": f"offline_min_{uid}"}[aw], t); await done("✅ ذخیره شد.", back("m:autoreply")); return
    if aw == "edit_online": set_ar(uid, "online_reply_text", text); await done("✅ ذخیره شد.", back("m:autoreply")); return
    if aw == "edit_reply": set_ar(uid, "reply_reply_text", text); await done("✅ ذخیره شد.", back("m:autoreply")); return
    if aw == "emoji_set": set_pref(uid, emoji_prefix=text[:4]); await done("✅ ایموجی ست شد.", back("m:settings")); return
    if aw == "qr_trig": ctx.user_data["qr_t"] = text; ctx.user_data["await"] = "qr_reply"; await reply(update, "💬 حالا متن پاسخ رو بفرست:"); return
    if aw == "qr_reply":
        dbq("INSERT INTO quick_replies (user_id,trigger,reply) VALUES (?,?,?)", (uid, ctx.user_data.get("qr_t", ""), text)); await done("✅ پاسخ سریع اضافه شد.", back("m:quickreply")); return
    if aw and aw.startswith("addre_"):
        _, cat, t = aw.split("_"); add_reply(uid, int(t), cat, text.split("\n")); await done("✅ اضافه شد.", back()); return
    if aw and aw.startswith("cat_add_"):
        cat = aw[8:]
        try: t = int(digits(text))
        except Exception: await reply(update, "آیدی عددی بفرست."); return
        words = ["_"] if cat == "silence" else ["@global"]
        add_reply(uid, t, cat, words); await done("✅ اضافه شد.", back()); return
    if aw == "wal_add_kind": ctx.user_data["wal_k"] = text; ctx.user_data["await"] = "wal_add_addr"; await reply(update, "📋 آدرس ولت:"); return
    if aw == "wal_add_addr":
        dbq("INSERT INTO wallets (user_id,kind,address,created_at) VALUES (?,?,?,?)", (uid, ctx.user_data.get("wal_k", "?"), text, time.time())); await done("✅ ولت ذخیره شد.", back("m:wallets")); return
    if aw == "tk_peer": ctx.user_data["tk_peer"] = text; ctx.user_data["await"] = "tk_text"; await reply(update, "💬 متن پیام:"); return
    if aw == "tk_text": ctx.user_data["tk_text"] = text; ctx.user_data["await"] = "tk_time"; await reply(update, "⏱ چه مدت دیگه ارسال بشه؟ مثال: <code>30 دقیقه</code> | <code>2 ساعت</code> | <code>1 روز</code>"); return
    if aw == "tk_time":
        mins = parse_duration(text)
        if not mins: await reply(update, "❌ فرمت زمان نامعتبره (مثل 30 دقیقه)."); return
        dbq("INSERT INTO tasks (user_id,kind,peer,payload,send_at,created_at) VALUES (?,?,?,?,?,?)",
            (uid, "send", ctx.user_data.get("tk_peer"), json.dumps({"text": ctx.user_data.get("tk_text")}, ensure_ascii=False), time.time() + mins * 60, time.time()))
        await done(f"✅ تسک ثبت شد؛ {fmt_dur(mins * 60)} دیگه ارسال می‌شه.", back("m:tasks")); return
    if aw == "ai_chat":
        await reply(update, f"🤖 {esc(await ai_ask(text, 'پاسخ فارسی کوتاه و دوستانه بده'))}", back("m:page2")); return

    # متن آزاد
    if text.startswith("."):
        await reply(update, "⚠️ دستورهای نقطه‌دار رو <b>داخل چت‌های اکانت سلف</b> بزن، نه اینجا.\n🛠 توی هر چتی «<code>.پنل</code>» بنویس."); return
    low = text.split()
    if low and low[0] in ("شرطبندی", "شرط") and feat("feat_bet"):
        try: amt = int(digits(low[1]))
        except Exception: await reply(update, f"🎰 مثال: <code>شرطبندی 100</code>", bet_kb()); return
        await do_bet(update, uid, amt); return
    if feat("feat_ai_brain"):
        r, sc = ai_brain.reply(text)
        if r: await reply(update, esc(r) if "<" not in r else r); return
    await reply(update, "❓ پیام شما شناسایی نشد. برای دسترسی به امکانات از دکمه‌ی زیر یا دستور /menu استفاده نمایید.", [[B("🏠 پنل", callback_data="m:main")]])


def _w(key):
    ws = [w for w in get_setting(key).split("\n") if w.strip()]
    return ws or ["🙂"]


async def handle_doc(update, ctx):
    """دریافت فایل بکاپ از ادمین (فقط وقتی «بازگردانی» رو زده)"""
    if not update.effective_message or not update.effective_user: return
    uid = update.effective_user.id
    d0 = update.effective_message.document
    if ctx.user_data.get("await") == "rcpt_photo" and d0 and (d0.mime_type or "").startswith("image/"):
        await submit_receipt(update, ctx, d0.file_id, False); return
    if not is_admin(uid) or ctx.user_data.get("await") != "adm:restore": return
    ctx.user_data["await"] = None; m = update.effective_message; d = m.document
    if not d: return
    if (d.file_size or 0) > 20 * 1024 * 1024:
        await m.reply_text("❌ حجم فایل بیشتر از ۲۰ مگابایت است و ربات تلگرام اجازهٔ دانلودش را نمی‌دهد.\nفایل را روی سرور در پوشهٔ بکاپ بگذارید یا فقط فایل .db را بفرستید.", parse_mode="HTML"); return
    wait = await m.reply_text("⏳ در حال بررسی و بازگردانی…")
    tmp = os.path.join(tempfile.gettempdir(), f"qoq_in_{int(time.time())}_{(d.file_name or 'f')[-20:]}")
    try:
        f = await ctx.bot.get_file(d.file_id); await f.download_to_drive(tmp)
        ok, msg = await restore_from_file(tmp)
    except Exception as e: ok, msg = False, f"خطا: {e}"
    finally:
        try: os.remove(tmp)
        except Exception: pass
    try: await wait.edit_text((msg if ok else "❌ " + msg)[:3900], parse_mode="HTML")
    except Exception: await m.reply_text((msg if ok else "❌ " + msg)[:3900])


async def error_handler(update, ctx):
    log.error(f"err: {ctx.error}", exc_info=ctx.error)
    log_err("handler", ctx.error)
    try:
        if feat("notify_error") and time.time() - rate_bucket.get("_err", [0])[-1] > 60:
            rate_bucket["_err"] = [time.time()]; notify_admin(f"⚠️ <b>خطای ربات</b>\n<code>{esc(str(ctx.error)[:300])}</code>")
    except Exception: pass


#@@DATA commands.json
#| [
#|  {
#|   "name": "🧰 عمومی",
#|   "cmds": [
#|    {
#|     "name": "ping",
#|     "desc": "سنجش سرعت پاسخ‌گویی بات",
#|     "ex": ".ping"
#|    },
#|    {
#|     "name": "alive",
#|     "desc": "نمایش وضعیت و مشخصات بات",
#|     "ex": ".alive"
#|    },
#|    {
#|     "name": "prefix",
#|     "desc": "نمایش پیشوند فعلی دستورها",
#|     "ex": ".prefix"
#|    },
#|    {
#|     "name": "خاموش",
#|     "desc": "خاموش‌کردن سلف (همه‌ی دستورها و اتوماسیون‌ها متوقف می‌شن)",
#|     "ex": ".خاموش"
#|    },
#|    {
#|     "name": "روشن",
#|     "desc": "روشن‌کردن دوباره‌ی سلف",
#|     "ex": ".روشن"
#|    },
#|    {
#|     "name": "درباره خطا",
#|     "desc": "توضیح کد خطای سایت‌ها (HTTP و کلادفلر و خطاهای مرورگر) با علت و راه‌حل",
#|     "ex": ".درباره خطا 403  ·  .درباره خطا 1020  ·  .درباره خطا ERR_CONNECTION_RESET"
#|    },
#|    {
#|     "name": "ساخت ایمیل فیک",
#|     "desc": "ساخت یه ایمیل موقت (فیک) برای ثبت‌نام‌ها و کدهای تأیید",
#|     "ex": ".ساخت ایمیل فیک  ·  .ساخت ایمیل فیک ali123"
#|    },
#|    {
#|     "name": "ایمیل فیک من",
#|     "desc": "نمایش ایمیل موقتی که قبلاً ساختی",
#|     "ex": ".ایمیل فیک من"
#|    },
#|    {
#|     "name": "صندوق ایمیل فیک",
#|     "desc": "نمایش صندوق ورودی ایمیل موقت (و باز کردن یه نامه با شماره‌اش)",
#|     "ex": ".صندوق ایمیل فیک  ·  .صندوق ایمیل فیک 2"
#|    },
#|    {
#|     "name": "menu",
#|     "desc": "باز کردن پنل شیشه‌ای سلف (قابلیت‌ها، فونت، تسک، سکوت، لیست‌ها و دستورها)",
#|     "ex": ".منو"
#|    },
#|    {
#|     "name": "help",
#|     "desc": "لیست متنی دستورها، یا راهنمای یه دستور خاص",
#|     "ex": ".راهنما  یا  .راهنما calc"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "💰 حساب",
#|   "cmds": [
#|    {
#|     "name": "موجودی",
#|     "desc": "نمایش موجودی سکه و رتبه‌ی حساب",
#|     "ex": ".موجودی"
#|    },
#|    {
#|     "name": "انقضا",
#|     "desc": "نمایش اعتبار باقی‌مانده و تاریخ انقضای سلف",
#|     "ex": ".انقضا"
#|    },
#|    {
#|     "name": "انتقال",
#|     "desc": "انتقال سکه به کاربر دیگر (ریپلای یا آیدی عددی) با نمایش وضعیت",
#|     "ex": "ریپلای + .انتقال 100  ·  .انتقال 123456789 100"
#|    },
#|    {
#|     "name": "شرطبندی",
#|     "desc": "شرط‌بندی توپ رنگی با سکه‌ی حساب",
#|     "ex": ".شرطبندی 100"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "👤 پروفایل",
#|   "cmds": [
#|    {
#|     "name": "نقل قول",
#|     "desc": "روشن/خاموش‌کردن ارسال خودکار پیام‌ها به‌صورت نقل‌قول (blockquote)",
#|     "ex": ".نقل قول  ·  .Quote on  ·  .Quote off"
#|    },
#|    {
#|     "name": "swrite",
#|     "desc": "100 مدل فونت از یه اسم یا کلمه، یکجا (روی ریپلای هم کار می‌کنه)",
#|     "ex": ".swrite Reza | .فونت محمد"
#|    },
#|    {
#|     "name": "setfont",
#|     "desc": "فونت پیام‌های ارسالی‌ات رو تنظیم کن (نمونه‌ها: .setfont bold | .setfont normal)",
#|     "ex": ".setfont bold"
#|    },
#|    {
#|     "name": "بولد",
#|     "desc": "روشن/خاموش‌کردن بولد خودکار پیام‌های ارسالی (روی فارسی هم کار می‌کنه)",
#|     "ex": ".بولد"
#|    },
#|    {
#|     "name": "online",
#|     "desc": "روشن/خاموش کردن «همیشه آنلاین» (اکانت دائماً آنلاین نشان داده می‌شه) — «.آنلاین وضعیت» برای بررسی، «.آنلاین همه» برای نمایان‌کردن آنلاین به همه",
#|     "ex": ".online | .آنلاین وضعیت | .آنلاین همه"
#|    },
#|    {
#|     "name": "افزودن کانال",
#|     "desc": "افزودن یه کانال به لیست «کانال تصادفی پروفایل»",
#|     "ex": ".افزودن کانال @mychannel"
#|    },
#|    {
#|     "name": "حذف کانال",
#|     "desc": "حذف یه کانال از لیست «کانال تصادفی پروفایل» («همه» کل لیست رو پاک می‌کنه)",
#|     "ex": ".حذف کانال @mychannel  ·  .حذف کانال 2  ·  .حذف کانال همه"
#|    },
#|    {
#|     "name": "کانال ها",
#|     "desc": "لیست کانال‌های «کانال تصادفی پروفایل» با وضعیت چرخش",
#|     "ex": ".کانال ها"
#|    },
#|    {
#|     "name": "کانال تصادفی",
#|     "desc": "روشن/خاموش‌کردن چرخش کانال روی پروفایل، یا تنظیم فاصله‌ی چرخش به دقیقه",
#|     "ex": ".کانال تصادفی روشن  ·  .randomchannel off  ·  .کانال تصادفی 30"
#|    },
#|    {
#|     "name": "nameclock",
#|     "desc": "روشن/خاموش کردن ساعت زنده در نام",
#|     "ex": ".nameclock"
#|    },
#|    {
#|     "name": "bioclock",
#|     "desc": "روشن/خاموش کردن ساعت زنده در بیو",
#|     "ex": ".bioclock"
#|    },
#|    {
#|     "name": "setname",
#|     "desc": "تغییر نام پروفایل",
#|     "ex": ".setname علی"
#|    },
#|    {
#|     "name": "setbio",
#|     "desc": "تغییر بیو پروفایل",
#|     "ex": ".setbio متن بیو"
#|    },
#|    {
#|     "name": "setpfp",
#|     "desc": "تنظیم عکس پروفایل (با ریپلای روی عکس)",
#|     "ex": "ریپلای + .setpfp"
#|    },
#|    {
#|     "name": "delpfp",
#|     "desc": "حذف عکس پروفایل فعلی",
#|     "ex": ".delpfp"
#|    },
#|    {
#|     "name": "clone",
#|     "desc": "کپی نام/بیو/عکس کاربر ریپلای‌شده روی اکانت خودت (عکس تا 10مگ)",
#|     "ex": "ریپلای روی کاربر + .clone"
#|    },
#|    {
#|     "name": "تصحیح",
#|     "desc": "تصحیح خودکار غلط املایی پیام‌هایی که می‌فرستی (آفلاین، روی خود سرور)",
#|     "ex": ".تصحیح  ·  .تصحیح روشن|خاموش  ·  .تصحیح شدت 1|2  ·  .تصحیح مجاز <کلمه>  ·  .تصحیح حذف <کلمه>  ·  .تصحیح لیست"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🧰 ابزار",
#|   "cmds": [
#|    {
#|     "name": "ai",
#|     "desc": "پرسش از هوش مصنوعی (Gemini/GPT/Grok/Claude/DeepSeek — با کلید خودت)",
#|     "ex": ".ai سوالت رو بنویس"
#|    },
#|    {
#|     "name": "setaikey",
#|     "desc": "انتخاب ارائه‌دهنده‌ی هوش مصنوعی با دکمه‌های شیشه‌ای و ثبت کلیدش",
#|     "ex": ".setaikey  یا  .تنظیم کلید هوش مصنوعی"
#|    },
#|    {
#|     "name": "کپی",
#|     "desc": "کپی متن یا رسانه‌ی یه پیام — حتی در گروه‌هایی که تلگرام کپی و فوروارد رو در اونا بسته — و نگه‌داشتنش تا 24 ساعت. با لینک پیام هم کار می‌کنه (کانال خصوصی هم، اگه عضوش باشی)",
#|     "ex": "ریپلای روی پیام + .کپی  ·  .کپی https://t.me/c/1234567890/55"
#|    },
#|    {
#|     "name": "پیست",
#|     "desc": "فرستادن آخرین چیزی که کپی کردی، همین‌جا — با شماره هم می‌شه: .پیست 2",
#|     "ex": ".پیست  ·  .پیست 2"
#|    },
#|    {
#|     "name": "کلیپ",
#|     "desc": "فهرست چیزهایی که کپی کردی — «.کلیپ پاک» خالی‌اش می‌کنه، «.کلیپ پاک 2» فقط شماره‌ی 2 رو برمی‌داره",
#|     "ex": ".کلیپ  ·  .کلیپ پاک  ·  .کلیپ پاک 2"
#|    },
#|    {
#|     "name": "فیک",
#|     "desc": "ساخت هویت آزمایشی/جعلی (نام، آدرس، شماره، ایمیل، کارت تستی…)",
#|     "ex": ".فیک  ·  .فیک 3  ·  .دریافت آدرس فیک"
#|    },
#|    {
#|     "name": "لوکیشن فیک",
#|     "desc": "ارسال بی‌صدای لوکیشن زنده‌ی فیک (مختصات و مدت از پنل؛ قابل هدف‌گیری روی کاربر)",
#|     "ex": ".لوکیشن جعلی  ·  .لوکیشن جعلی <lat> <lon> [دقیقه]  ·  .لوکیشن جعلی @user"
#|    },
#|    {
#|     "name": "لغو لوکیشن جعلی",
#|     "desc": "متوقف‌کردن لوکیشن‌های زنده‌ی فیکی که فرستادی",
#|     "ex": ".لغو لوکیشن جعلی  ·  .لغو لوکیشن جعلی اینجا"
#|    },
#|    {
#|     "name": "قرعه کشی",
#|     "desc": "انتخاب شانسی برنده بین اعضای گروه/کانال",
#|     "ex": ".قرعه‌کشی  ·  یا .قرعه‌کشی 3"
#|    },
#|    {
#|     "name": "درگاه",
#|     "desc": "ساخت درگاه پرداخت کارت‌به‌کارت هوش‌پی با مبلغ دلخواه (تومان) — کلیدت خودکار از @HooshPayBot گرفته می‌شه",
#|     "ex": ".درگاه 50000 | .درگاه کلید"
#|    },
#|    {
#|     "name": "لوگو",
#|     "desc": "لوگوساز: سبک، فونت و رنگ رو انتخاب کن و فایل باکیفیت رو توی Saved Messages بگیر",
#|     "ex": ".لوگو"
#|    },
#|    {
#|     "name": "متن عکس",
#|     "desc": "استخراج متن از روی عکس (OCR) — با ریپلای روی عکس",
#|     "ex": "ریپلای روی عکس + «.متن عکس»"
#|    },
#|    {
#|     "name": "قیمت",
#|     "desc": "قیمت لحظه‌ای ارز دیجیتال، طلا، سکه و دلار به تومان (بدون آرگومان: لیست کامل ارز دیجیتال)",
#|     "ex": ".قیمت بیت‌کوین | .قیمت دلار | .قیمت طلا | .قیمت بازار"
#|    },
#|    {
#|     "name": "کیوآر",
#|     "desc": "ساخت کد QR از متن یا لینک (یا متن ریپلای‌شده)",
#|     "ex": ".کیوآر https://example.com  ·  یا ریپلای روی متن + .کیوآر"
#|    },
#|    {
#|     "name": "اسکن",
#|     "desc": "خواندن کد QR/بارکد از یه عکس — با ریپلای",
#|     "ex": "ریپلای روی عکس دارای QR + «.اسکن»"
#|    },
#|    {
#|     "name": "قافیه",
#|     "desc": "یافتن واژه‌های هم‌قافیه (قافیه‌یاب هم‌صدا)",
#|     "ex": ".قافیه باران [تعداد حروف] [هموزن|حروف]"
#|    },
#|    {
#|     "name": "فروشگاه",
#|     "desc": "هوش مصنوعی پاسخ‌گوی خودکار فروشگاه (بر اساس کانال دانش)",
#|     "ex": ".فروشگاه روشن | .فروشگاه کلید <کلید API> | .فروشگاه کانال @یوزرنیم"
#|    },
#|    {
#|     "name": "تقویم",
#|     "desc": "تقویم شمسی با تاریخ میلادی و قمری، جدول ماه و مناسبت‌های روزها",
#|     "ex": ".تقویم  ·  .تقویم بعد  ·  .تقویم 1405/9  ·  .تقویم امروز"
#|    },
#|    {
#|     "name": "مناسبت ها",
#|     "desc": "مناسبت‌های امروز (یا یه ماه مشخص) بدون نمایش جدول تقویم",
#|     "ex": ".مناسبت ها  ·  .مناسبت ها آذر"
#|    },
#|    {
#|     "name": "قیمت استارز",
#|     "desc": "قیمت رسمی استارز تلگرام (پک‌ها و نرخ هر استار) به دلار و تومان",
#|     "ex": ".قیمت استارز"
#|    },
#|    {
#|     "name": "قیمت پرمیوم",
#|     "desc": "قیمت رسمی اشتراک پرمیوم تلگرام (1 تا 12 ماهه) به دلار و تومان",
#|     "ex": ".قیمت پرمیوم"
#|    },
#|    {
#|     "name": "استارز",
#|     "desc": "قیمت تعداد دلخواهی استارز — عدد رو قبل یا بعد از دستور بنویس",
#|     "ex": ".100 استارز  ·  .استارز 500  ·  .استارز (لیست پک‌ها)"
#|    },
#|    {
#|     "name": "calc",
#|     "desc": "ماشین‌حساب شیشه‌ای ربات اینلاین (یا محاسبه‌ی متنی)",
#|     "ex": ".calc  یا  .calc (2+3)*4"
#|    },
#|    {
#|     "name": "time",
#|     "desc": "ساعت هر کشور یا شهری در دنیا",
#|     "ex": ".ساعت ژاپن  ·  .time france  ·  .time Europe/Paris"
#|    },
#|    {
#|     "name": "رمزنگاری",
#|     "desc": "رمزنگاری متن با رمزنگاری قوی اختصاصی (متن رو رمز می‌کنه تا امن بفرستی)",
#|     "ex": ".رمزنگاری متن سری"
#|    },
#|    {
#|     "name": "رمزگشایی",
#|     "desc": "رمزگشایی پیام رمزنگاری‌شده (روی پیام ریپلای کن) — نتیجه به تاپیک رمزگشایی می‌ره",
#|     "ex": "ریپلای روی پیام رمز + .رمزگشایی"
#|    },
#|    {
#|     "name": "متن به ورد",
#|     "desc": "تبدیل متن به فایل ورد (docx) — متن رو بعد از دستور بنویس یا روی پیام ریپلای کن",
#|     "ex": ".متن به ورد سلام دنیا (یا ریپلای روی یک پیام متنی)"
#|    },
#|    {
#|     "name": "متن",
#|     "desc": "تبدیل ویس/صوت به متن با هوش Gemini — روی ویس ریپلای کن",
#|     "ex": "ریپلای روی ویس + «.متن»"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🎬 رسانه",
#|   "cmds": [
#|    {
#|     "name": "ابشاری",
#|     "desc": "انیمیشن آبشاری: کلمه‌ها مثل غبار از بالا می‌ریزن و پایین سر جاشون می‌شینن",
#|     "ex": ".ابشاری سلام دنیا"
#|    },
#|    {
#|     "name": "تایپی",
#|     "desc": "انیمیشن ماشین‌تحریر: حرف‌به‌حرف با فونت تایپی و نشانگر چشمک‌زن",
#|     "ex": ".تایپی سلام"
#|    },
#|    {
#|     "name": "موجی",
#|     "desc": "انیمیشن موجی: یه موج واقعی زیر متن رد می‌شه و کلمه‌ها رو یکی‌یکی بلند می‌کنه",
#|     "ex": ".موجی سلام"
#|    },
#|    {
#|     "name": "قلبی",
#|     "desc": "انیمیشن قلبی: حلقه‌ی رنگین‌کمانی قلب‌ها دور متن می‌چرخه و روش بسته می‌شه",
#|     "ex": ".قلبی عشق"
#|    },
#|    {
#|     "name": "تبدیل به ویس",
#|     "desc": "تبدیل آهنگ/صدا به پیام صوتی (ویس) — با ریپلای",
#|     "ex": "ریپلای روی آهنگ + «.تبدیل به ویس»"
#|    },
#|    {
#|     "name": "تبدیل به اهنگ",
#|     "desc": "تبدیل ویس به فایل آهنگ، با ریپلای روی ویس",
#|     "ex": "ریپلای روی ویس + «.تبدیل به آهنگ»"
#|    },
#|    {
#|     "name": "اسکرین",
#|     "desc": "اسکرین‌شات از چت به سبک خود تلگرام — با ریپلای، تعداد، یا آیدی یه چت دیگه",
#|     "ex": ".اسکرین  ·  .اسکرین 10  ·  .اسکرین @user 10  ·  .اسکرین تیره"
#|    },
#|    {
#|     "name": "کیفیت",
#|     "desc": "کیفیت عکس رو بالا می‌بره: تعادل نور و رنگ، حذف نویز، کنتراست موضعی و شارپ (ریپلای روی عکس). برای دوبرابر کردن: «.کیفیت 2»",
#|     "ex": "ریپلای روی عکس + «.کیفیت»  ·  «.کیفیت 2»  ·  «.کیفیت عکس»"
#|    },
#|    {
#|     "name": "افزودن متن",
#|     "desc": "افزودن متن روی گیف، با ریپلای روی گیف. رنگ/جا/فونت/سرعت از پنل یا «.تنظیمات گیف»",
#|     "ex": "ریپلای روی گیف + «.افزودن متن سلام دنیا»"
#|    },
#|    {
#|     "name": "تنظیمات گیف",
#|     "desc": "باز کردن دکمه‌های شیشه‌ای برای تنظیم رنگ/جا/فونت/سرعت متن گیف",
#|     "ex": ".تنظیمات گیف"
#|    },
#|    {
#|     "name": "gif",
#|     "desc": "جستجو و ارسال گیف مرتبط با متن",
#|     "ex": ".gif gato"
#|    },
#|    {
#|     "name": "image",
#|     "desc": "جستجو و ارسال عکس مرتبط با متن",
#|     "ex": ".image گربه"
#|    },
#|    {
#|     "name": "music",
#|     "desc": "جستجو و ارسال موزیک دلخواه",
#|     "ex": ".music shadmehr"
#|    },
#|    {
#|     "name": "dl",
#|     "desc": "دانلود از یوتیوب/اسپاتیفای/اینستا/تیک‌تاک/فیسبوک/توییتر(X)/پینترست/گوگل‌درایو/کپ‌کات/اسنک‌ویدیو/Sfile/ساندکلاد و استوری تلگرام — با لینک یا ریپلای. استوری‌های فعال هر کس با آیدی عددیش، بدون سین: .استوری 123456789",
#|     "ex": ".dl <link>  ·  .دریافت مدیا <link>  ·  .استوری <آیدی عددی یا @یوزرنیم>  ·  یا ریپلای روی پیام دارای لینک + .dl"
#|    },
#|    {
#|     "name": "ذخیره",
#|     "desc": "ذخیره‌ی عکس/ویدیوی زمان‌دار (خودتخریب) با ریپلای → تاپیک «زمان‌دارهای سیو شده» (سقف 40مگ)",
#|     "ex": "ریپلای روی رسانه + .ذخیره"
#|    },
#|    {
#|     "name": "آهنگش",
#|     "desc": "شناسایی آهنگ از روی ویس، ویدیو یا لینک (با ریپلای) و ارسال همون آهنگ",
#|     "ex": "ریپلای روی ویس/ویدیو/لینک + .آهنگش"
#|    },
#|    {
#|     "name": "تگ",
#|     "desc": "ویرایش تگ آهنگ (عنوان | خواننده | آلبوم) — روی آهنگ ریپلای کن",
#|     "ex": "ریپلای روی آهنگ + .تگ عنوان | خواننده | آلبوم"
#|    },
#|    {
#|     "name": "cover",
#|     "desc": "تنظیم کاور آهنگ — روی آهنگ، یه عکس با کپشن .cover بفرست",
#|     "ex": "ریپلای روی آهنگ با یک عکس که کپشنش .cover است"
#|    },
#|    {
#|     "name": "عکس به pdf",
#|     "desc": "تبدیل عکس (یا آلبوم عکس) به فایل PDF — با ریپلای روی عکس",
#|     "ex": "ریپلای روی عکس + «.عکس به PDF»"
#|    },
#|    {
#|     "name": "pdf به عکس",
#|     "desc": "تبدیل صفحات یه PDF به عکس — با ریپلای روی فایل PDF",
#|     "ex": "ریپلای روی PDF + «.PDF به عکس» یا «.به عکس»"
#|    },
#|    {
#|     "name": "فیلتر",
#|     "desc": "اعمال فیلتر رنگی روی عکس (ریپلای روی عکس + نام فیلتر)",
#|     "ex": "ریپلای روی عکس + «.فیلتر سپیا»"
#|    },
#|    {
#|     "name": "استیکر",
#|     "desc": "تبدیل عکس به استیکر و افزودن آن به پک اختصاصی خودت (ریپلای روی عکس) — با تپ روی استیکر، پک باز می‌شه",
#|     "ex": "ریپلای روی عکس + «.استیکر»  ·  انتخاب ایموجی: «.استیکر 😍»"
#|    },
#|    {
#|     "name": "پک",
#|     "desc": "نمایش لینک پک استیکر اختصاصی اکانت",
#|     "ex": ".پک"
#|    },
#|    {
#|     "name": "tophoto",
#|     "desc": "تبدیل استیکر به عکس (ریپلای روی استیکر)",
#|     "ex": "ریپلای روی استیکر + «.tophoto»"
#|    },
#|    {
#|     "name": "تبدیل به گیف",
#|     "desc": "تبدیل عکس یا استیکر به گیف (ریپلای روی عکس/استیکر)",
#|     "ex": "ریپلای روی عکس یا استیکر + «.تبدیل به گیف»"
#|    },
#|    {
#|     "name": "متن به گیف",
#|     "desc": "تبدیل متن به گیف — متن داخل یه مستطیل با گوشه‌های نرم و قاب رنگی متحرک",
#|     "ex": ".متن به گیف سلام دنیا (یا ریپلای روی یک پیام متنی)"
#|    },
#|    {
#|     "name": "گفتار",
#|     "desc": "تبدیل متن به پیام صوتی/ویس (با صدای طبیعی، فارسی/انگلیسی خودکار)",
#|     "ex": ".گفتار سلام دنیا  ·  .متن به ویس سلام  ·  یا ریپلای روی متن + .گفتار  ·  .گفتار مرد متن…"
#|    },
#|    {
#|     "name": "پخش ویسکال",
#|     "desc": "پخش آهنگ/ویس با پنل کنترل (ریپلای روی آهنگ) توی ویسکال گروه یا لایو کانال؛ از هر جای دیگه (مثلاً پیام‌های ذخیره‌شده) لینک گروه رو جلوش بنویس — آهنگ‌ها به همون ترتیبی که می‌فرستی پخش می‌شن",
#|     "ex": "ریپلای روی آهنگ + «.پخش ویسکال» — از جای دیگر: «.پخش ویسکال https://t.me/group»"
#|    },
#|    {
#|     "name": "ویسکال",
#|     "desc": "کنترل پخش ویسکال: پنل، توقف، ادامه، بعدی، قبلی، سرعت، بستن، ورود با کانال",
#|     "ex": ".ویسکال [توقف|ادامه|بعدی|قبلی|سرعت 1.5|بستن|کانال @کانال]"
#|    },
#|    {
#|     "name": "گرد",
#|     "desc": "تبدیل ویدیوی معمولی به ویدیومسیج دایره‌ای — با ریپلای",
#|     "ex": "ریپلای روی ویدیو + «.گرد»"
#|    },
#|    {
#|     "name": "مربع",
#|     "desc": "تبدیل ویدیومسیج دایره‌ای به ویدیوی معمولی — با ریپلای",
#|     "ex": "ریپلای روی ویدیومسیج + «.مربع»"
#|    },
#|    {
#|     "name": "تغییر صدا",
#|     "desc": "تغییر صدای یه ویس/صدا (مرد، زن، بچه، ربات، اکو، غار) — با ریپلای",
#|     "ex": "ریپلای روی ویس + «.تغییر صدا ربات»"
#|    },
#|    {
#|     "name": "واترمارک",
#|     "desc": "افزودن واترمارک متنی روی عکس (≤4مگ) یا ویدیو (≤16مگ) — با ریپلای",
#|     "ex": "ریپلای روی رسانه + «.واترمارک کانال من»"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🔎 اطلاعات",
#|   "cmds": [
#|    {
#|     "name": "id",
#|     "desc": "آیدی و مشخصات کاربر: آیدی عددی، نام، تعداد عکس پروفایل، تولد، سن و تاریخ ساخت تقریبی حساب",
#|     "ex": ".id @user  ·  ریپلای + .id  ·  در پی‌وی فقط .id"
#|    },
#|    {
#|     "name": "my id",
#|     "desc": "آیدی عددی و مشخصات حساب خودت — در هر چتی کار می‌کنه",
#|     "ex": ".ایدی من  ·  .my id"
#|    },
#|    {
#|     "name": "whois",
#|     "desc": "اطلاعات کامل یه کاربر",
#|     "ex": ".whois @user"
#|    },
#|    {
#|     "name": "chatinfo",
#|     "desc": "اطلاعات گروه/کانال — یا آمار پیام‌ها و رسانه‌ها در پی‌وی",
#|     "ex": ".chatinfo"
#|    },
#|    {
#|     "name": "save",
#|     "desc": "ذخیره پیام در تاپیک «ذخیره‌شده‌ها»ی گروه گزارشات — با ریپلای یا با لینک پیام. از کانال و گروه خصوصی هم می‌گیره (باید عضوش باشی)، حتی اگه فوروارد بسته باشه. آلبوم کامل ذخیره می‌شه",
#|     "ex": "ریپلای + .save  ·  .save https://t.me/c/1234567890/55"
#|    },
#|    {
#|     "name": "news",
#|     "desc": "ده خبر مهم امروز از خبرگزاری‌های فارسی‌زبان",
#|     "ex": ".خبر"
#|    },
#|    {
#|     "name": "شماره",
#|     "desc": "یافتن پروفایل کاربر از روی شماره‌ی تلفن (با کد کشور)",
#|     "ex": ".شماره +989121234567"
#|    },
#|    {
#|     "name": "getpfp",
#|     "desc": "گرفتن عکس پروفایل کاربر ریپلای‌شده/یوزرنیم",
#|     "ex": "ریپلای + .getpfp  ·  یا .getpfp @user"
#|    },
#|    {
#|     "name": "تعقیب",
#|     "desc": "اضافه‌کردن یه نفر به لیست تعقیب — هر تغییر پروفایلش توی تاپیک «تحت تعقیب‌ها» گزارش می‌شه",
#|     "ex": ".تعقیب (تو پی‌وی / ریپلای / .تعقیب آیدی)"
#|    },
#|    {
#|     "name": "لغو تعقیب",
#|     "desc": "برداشتن یه نفر از لیست تعقیب",
#|     "ex": ".لغو تعقیب (تو پی‌وی / ریپلای / .لغو تعقیب آیدی)"
#|    },
#|    {
#|     "name": "لیست تعقیب",
#|     "desc": "لیست کسانی که تحت تعقیب‌اند",
#|     "ex": ".لیست تعقیب"
#|    },
#|    {
#|     "name": "سرچ ترب",
#|     "desc": "جستجوی محصول و مقایسه‌ی قیمت در ترب (torob.com)",
#|     "ex": ".سرچ ترب گوشی شیائومی"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🌐 ترجمه",
#|   "cmds": [
#|    {
#|     "name": "fin",
#|     "desc": "تبدیل فینگلیش به فارسی (متن خودت یا پیام ریپلای‌شده)",
#|     "ex": ".fin salam chetori  ·  یا ریپلای + .fin"
#|    },
#|    {
#|     "name": "translate",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به انگلیسی",
#|     "ex": ".translate متن  ·  یا ریپلای + .translate"
#|    },
#|    {
#|     "name": "ترجمه",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به فارسی",
#|     "ex": ".ترجمه متن  ·  یا ریپلای + .ترجمه"
#|    },
#|    {
#|     "name": "arabic",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به عربی",
#|     "ex": ".arabic متن  ·  یا ریپلای + .arabic"
#|    },
#|    {
#|     "name": "turkish",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به ترکی",
#|     "ex": ".turkish متن  ·  یا ریپلای + .turkish"
#|    },
#|    {
#|     "name": "russian",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به روسی",
#|     "ex": ".russian متن  ·  یا ریپلای + .russian"
#|    },
#|    {
#|     "name": "chinese",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به چینی",
#|     "ex": ".chinese متن  ·  یا ریپلای + .chinese"
#|    },
#|    {
#|     "name": "german",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به آلمانی",
#|     "ex": ".german متن  ·  یا ریپلای + .german"
#|    },
#|    {
#|     "name": "french",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به فرانسوی",
#|     "ex": ".french متن  ·  یا ریپلای + .french"
#|    },
#|    {
#|     "name": "spanish",
#|     "desc": "ترجمه‌ی متن خودت یا پیام ریپلای‌شده به اسپانیایی",
#|     "ex": ".spanish متن  ·  یا ریپلای + .spanish"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🌐 آنلاین",
#|   "cmds": [
#|    {
#|     "name": "weather",
#|     "desc": "وضعیت آب‌وهوای یه شهر",
#|     "ex": ".weather tehran"
#|    },
#|    {
#|     "name": "wiki",
#|     "desc": "جستجو در ویکی‌پدیای فارسی",
#|     "ex": ".wiki انیشتین"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🤝 اجتماعی",
#|   "cmds": [
#|    {
#|     "name": "like",
#|     "desc": "ساخت پست نظرسنجی با دکمه‌های شیشه‌ای لایک/دیسلایک",
#|     "ex": ".like متن پست"
#|    },
#|    {
#|     "name": "addcc",
#|     "desc": "افزودن کانال هدف کامنت‌گذار (کامنت‌ها با | جدا بشن)",
#|     "ex": ".addcc @channel | عالی بود | 🔥 | لایک"
#|    },
#|    {
#|     "name": "delcc",
#|     "desc": "حذف کانال از کامنت‌گذار",
#|     "ex": ".delcc @channel"
#|    },
#|    {
#|     "name": "ccdelay",
#|     "desc": "تنظیم تأخیر کامنت (ثانیه بعد از انتشار پست)",
#|     "ex": ".ccdelay @channel 10"
#|    },
#|    {
#|     "name": "listcc",
#|     "desc": "لیست کانال‌های کامنت‌گذار",
#|     "ex": ".listcc"
#|    },
#|    {
#|     "name": "بکاپ گیف",
#|     "desc": "بکاپ گیف‌های ذخیره‌شده + لینک پک‌های استیکر در یه فایل ZIP (سقف 100 مگ) — به «پیام‌های ذخیره‌شده» فرستاده می‌شه",
#|     "ex": ".بکاپ گیف"
#|    },
#|    {
#|     "name": "restore",
#|     "desc": "بازگرداندن گیف‌ها و استیکرها از فایل بکاپ — روی فایل ZIP بکاپ ریپلای کن و .restore بزن",
#|     "ex": "ریپلای روی فایل بکاپ گیف + .restore"
#|    },
#|    {
#|     "name": "savestory",
#|     "desc": "ذخیره‌ی خودکار استوری مخاطبین: هر استوری تازه‌ی مخاطبینت دانلود و در تاپیک «📸 استوری مخاطبین» گروه گزارشات ذخیره می‌شه",
#|     "ex": ".SaveStory On  ·  .ذخیره استوری خاموش  ·  .ذخیره استوری الان"
#|    },
#|    {
#|     "name": "spam",
#|     "desc": "ارسال یه متن به تعداد دلخواه (با تأخیر ضدبن) — یا روی متن/گیف/استیکر/عکس/ویدیو ریپلای کن و «.spam 20» بزن (گیف و استیکر دوباره فرستاده و عکس و ویدیو بدون نمایش منبع فوروارد می‌شن)",
#|     "ex": ".spam 10 سلام  ·  ریپلای + .spam 20"
#|    },
#|    {
#|     "name": "stopspam",
#|     "desc": "ترمز همه‌کاره: هر چیزی که در حال اجراست رو نگه می‌داره (اسپم، فحش، حمله، حذف پیام های ارسالی، پاکسازی اکانت، سین کردن همه، سکوت همگانی و دعوت ویس‌چت). اگه چیزی در جریان نباشه، همون رو بهت می‌گه",
#|     "ex": ".توقف  ·  .کنسل  ·  .لغو"
#|    },
#|    {
#|     "name": "q",
#|     "desc": "فهرست پاسخ‌های سریع — برای ارسال، مستقیم «.کلید» رو بزن",
#|     "ex": ".q  ·  یا مستقیم: .card"
#|    },
#|    {
#|     "name": "fquick",
#|     "desc": "پاسخ سریع فورواردی: روی یه پیام ریپلای کن تا با «.کلید» همون پیام فوروارد بشه — با کلمه‌ی «مخفی» بعد از کلید، بدون نمایش منبع فوروارد ارسال می‌شه",
#|     "ex": "ریپلای + .fquick کارت  ·  ریپلای + .fquick کارت مخفی"
#|    },
#|    {
#|     "name": "جواب فوروارد",
#|     "desc": "ارسال پیام به پیوی یه کاربر بدون سین‌خوردن پیام‌هایش — آیدی/یوزرنیم بده و متن بنویس، یا روی پیام ریپلای کن",
#|     "ex": ".جواب فوروارد 123456789 سلام  ·  یا ریپلای + .جواب فوروارد @user"
#|    },
#|    {
#|     "name": "setfriend",
#|     "desc": "ثبت کاربر به‌عنوان دوست (ریپلای، آیدی/یوزرنیم، یا داخل پی‌وی همون فرد)",
#|     "ex": "ریپلای + .دوست · داخل پی‌وی: فقط .دوست · .دوست @user"
#|    },
#|    {
#|     "name": "setenemy",
#|     "desc": "ثبت کاربر به‌عنوان دشمن (ریپلای، آیدی/یوزرنیم، یا داخل پی‌وی همون فرد)",
#|     "ex": "ریپلای + .دشمن · داخل پی‌وی: فقط .دشمن · .دشمن @user"
#|    },
#|    {
#|     "name": "setbuddy",
#|     "desc": "ثبت کاربر به‌عنوان رفیق (ریپلای، آیدی/یوزرنیم، یا داخل پی‌وی همون فرد) — متن پاسخ رفیق در پنل تنظیم می‌شه",
#|     "ex": "ریپلای + .رفیق · داخل پی‌وی: فقط .رفیق · .رفیق @user"
#|    },
#|    {
#|     "name": "unrel",
#|     "desc": "حذف کاربر از لیست دوست/دشمن/رفیق (ریپلای، آیدی/یوزرنیم، یا داخل پی‌وی همون فرد)",
#|     "ex": "ریپلای + .حذف دوست · داخل پی‌وی: فقط .حذف رفیق · .حذف رابطه @user"
#|    },
#|    {
#|     "name": "reaction",
#|     "desc": "ری‌اکشن رگباری: روی پیام یه نفر ریپلای کن (یا آیدی/یوزرنیمش رو بده، یا توی پیویش بزن) تا از این به بعد هر پیامی که می‌ده همون ری‌اکشن رو بگیره — «تکی» فقط همون یه پیام، «لیست» و «خاموش» برای مدیریت",
#|     "ex": "ریپلای + .ری اکشن ❤️ · .ری اکشن ❤️ @user · .ری اکشن تکی ❤️ · .ری اکشن لیست · .ری اکشن خاموش (ریپلای/آیدی/همه)"
#|    },
#|    {
#|     "name": "ری اکشن رگباری",
#|     "desc": "هر پیامی که یه نفر بده، خودکار با ایموجی دلخواهت ری‌اکشن می‌خوره (پیوی و گروه) — همون «.ری اکشن»، با اسم صریح",
#|     "ex": "ریپلای + .ری اکشن رگباری ❤️ · .ری اکشن رگباری ❤️ @user · .ری اکشن رگباری خاموش · .ری اکشن رگباری لیست"
#|    },
#|    {
#|     "name": "ثبت استوری",
#|     "desc": "انتشار عکس/ویدیوی ریپلای‌شده در استوری خودت (ویدیوی طولانی خودکار به قطعات 60ثانیه‌ای تقسیم می‌شه)",
#|     "ex": "ریپلای روی عکس/ویدیو + «.ثبت استوری 24 کپشن دلخواه»"
#|    },
#|    {
#|     "name": "ویس اینوایت",
#|     "desc": "دعوت اعضای گروه به ویس‌چت فعال (حداکثر 220 نفر)",
#|     "ex": "در گروه: .ویس‌اینوایت  ·  .ویس‌اینوایت 100"
#|    },
#|    {
#|     "name": "استاپ ویس",
#|     "desc": "توقف دعوت گروهی به ویس‌چت",
#|     "ex": ".استاپ‌ویس"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "📢 کانال",
#|   "cmds": [
#|    {
#|     "name": "تنظیم کانال زمانبندی",
#|     "desc": "ثبت کانالی که پست‌های «.زمانبندی کانال» توش زمان‌بندی می‌شن",
#|     "ex": ".تنظیم کانال زمانبندی @mychannel"
#|    },
#|    {
#|     "name": "تنظیم فوتر کانال",
#|     "desc": "تنظیم فوتری که به ته پست‌های زمان‌بندی‌شده اضافه می‌شه",
#|     "ex": ".تنظیم فوتر کانال 🆔 @mychannel"
#|    },
#|    {
#|     "name": "autofooter",
#|     "desc": "روشن/خاموش‌کردن افزودن خودکار فوتر به پست‌های زمان‌بندی‌شده",
#|     "ex": ".autofooter on"
#|    },
#|    {
#|     "name": "زمانبندی کانال",
#|     "desc": "کپی پست ریپلای‌شده به کانال خودت، با لینک‌های اصلاح‌شده و زمان‌بندی برای یه روز بعد",
#|     "ex": ".زمانبندی کانال"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🛡️ مدیریت",
#|   "cmds": [
#|    {
#|     "name": "ضد فحش",
#|     "desc": "ضد فحش پی‌وی: هر پیامی که فحش داشته باشه پاک می‌شه، به فرستنده اخطار می‌ره و بعد از چند تخلف بلاک می‌شه. لیست کلمه‌ها رو ادمین تنظیم می‌کنه؛ متن اخطار رو خودت هم می‌تونی عوض کنی و با {تعداد} شماره‌ی اخطار رو نشان بدی. با «کم» یه اخطار یه نفر پاک می‌شه. با «نمایش روشن» متن پیام پاک‌شده هم توی گزارش میاد. هر دو پیش‌فرض خاموش‌اند.",
#|     "ex": ".ضد فحش روشن  ·  .ضد فحش خاموش  ·  .ضد فحش لیست  ·  .ضد فحش پاک  ·  .ضد فحش کم 123456789 (یا ریپلای)  ·  .ضد فحش متن ⚠️ اخطار {تعداد} از {سقف}  ·  .ضد فحش متن پیش‌فرض  ·  .ضد فحش نمایش روشن/خاموش"
#|    },
#|    {
#|     "name": "وایت لیست",
#|     "desc": "وایت‌لیست ضد فحش: هرکس این‌جا باشه هر فحشی بده نادیده گرفته می‌شه. رو پیامش ریپلای کن (تو گروه هم کار می‌کنه)، یا بدون آرگومان داخل پی‌وی طرف بزن، یا آیدی عددی/یوزرنیمش رو جلوش بنویس.",
#|     "ex": "ریپلای + .وایت لیست  ·  .وایت لیست 123456789  ·  .وایت لیست حذف 123456789  ·  .وایت لیست لیست"
#|    },
#|    {
#|     "name": "اتومنشن",
#|     "desc": "پاسخ خودکار ضداسپم به منشن/ریپلای در گروه‌ها",
#|     "ex": ".اتومنشن  ·  .اتومنشن متن پاسخ"
#|    },
#|    {
#|     "name": "اتوسین",
#|     "desc": "سین‌کردن خودکار پیام‌ها. برای هر نوع چت جداست: «.اتوسین پیوی» یا «.اتوسین گروه» یا «.اتوسین کانال». «.اتوسین همه» هر سه رو روشن می‌کنه و «.اتوسین خاموش» هر سه رو خاموش. بدون ورودی، وضعیت رو نشون می‌ده.",
#|     "ex": ".اتوسین  ·  .اتوسین پیوی  ·  .اتوسین گروه  ·  .اتوسین کانال  ·  .اتوسین همه  ·  .اتوسین خاموش"
#|    },
#|    {
#|     "name": "سین خودکار",
#|     "desc": "سین خودکار فقط برای یه چت خاص یا برای یه نوع چت. داخل هر چت «.سین خودکار» بزنی همون چت سین خودکار می‌گیره؛ یا آیدی/یوزرنیم/لینک چت رو جلوش بذار. «.سین خودکار همه» همه‌ی چت‌ها، «.سین خودکار گروه» همه‌ی گروه‌ها، «.سین خودکار کانال» همه‌ی کانال‌ها، «.سین خودکار پیوی» همه‌ی پی‌وی‌ها. «خاموش» جلوی هر کدوم برعکسش می‌کنه. «.سین خودکار لیست» وضعیت و لیست چت‌ها رو نشون می‌ده.",
#|     "ex": ".سین خودکار  ·  .سین خودکار @group  ·  .سین خودکار همه  ·  .سین خودکار گروه  ·  .سین خودکار کانال  ·  .سین خودکار خاموش  ·  .سین خودکار لیست"
#|    },
#|    {
#|     "name": "سین همه",
#|     "desc": "همه‌ی چت‌ها رو یک‌بار سین می‌کنه (پی‌وی و گروه و کانال، حتی آرشیو). با کلمه‌ی «پیوی» یا «گروه» یا «کانال» فقط همون نوع سین می‌شه. توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".سین همه  ·  .سین همه پیوی  ·  .سین همه گروه  ·  .سین همه کانال"
#|    },
#|    {
#|     "name": "بکاپ",
#|     "desc": "گرفتن بکاپ متنی یا HTML از یه پیوی و ارسال به تاپیک بکاپ گروه گزارشات",
#|     "ex": ".بکاپ  ·  .بکاپ 1000  ·  .بکاپ html  ·  .بکاپ @user 2000 html"
#|    },
#|    {
#|     "name": "قفل عکس چت",
#|     "desc": "عکس گروه رو قفل می‌کنه: هرکس عوض یا پاکش کند، ربات مدیر گروهت همون عکس قبلی رو برمی‌گردونه (خودت مستثنایی).",
#|     "ex": ".قفل عکس چت روشن  ·  .قفل عکس چت خاموش"
#|    },
#|    {
#|     "name": "قفل سنجاق",
#|     "desc": "پیام سنجاق‌شده رو قفل می‌کنه: هر سنجاق تازه‌ای برداشته و همون پیام قبلی دوباره سنجاق می‌شه. کارش رو ربات مدیر گروهت انجام می‌ده.",
#|     "ex": ".قفل سنجاق روشن  ·  .قفل سنجاق خاموش"
#|    },
#|    {
#|     "name": "قفل عنوان",
#|     "desc": "اسم گروه رو قفل می‌کنه: هر ادمینی عوضش کند، ربات مدیر گروهت اسم قبلی رو برمی‌گردونه (خودت مستثنایی).",
#|     "ex": ".قفل عنوان روشن  ·  .قفل عنوان خاموش"
#|    },
#|    {
#|     "name": "قفل ها",
#|     "desc": "وضعیت هر سه قفل گروه (عکس، سنجاق، عنوان) در همین چت",
#|     "ex": ".قفل ها"
#|    },
#|    {
#|     "name": "دریافت کامنت ها",
#|     "desc": "استخراج کامنت‌های یه پست کانال و تحویل به‌صورت سه فایل HTML و JSON و Excel",
#|     "ex": ".دریافت کامنت ها (ریپلای روی پست)  ·  .دریافت کامنت ها https://t.me/ch/123  ·  .دریافت کامنت ها 200"
#|    },
#|    {
#|     "name": "ربات گروه",
#|     "desc": "ربات مدیر گروه: ثبت توکن، روشن/خاموش، وضعیت",
#|     "ex": ".رباتگروه توکن <token>  ·  .رباتگروه روشن/خاموش/ریست/گروه‌ها"
#|    },
#|    {
#|     "name": "mute",
#|     "desc": "سکوت: در گروه (با ریپلای یا آیدی/یوزرنیم) طرف رو میوت می‌کنه؛ در پی‌وی هر پیام طرف برای دو طرف پاک می‌شه · «.سکوت همه» همه‌ی پی‌وی‌ها رو سکوت می‌کنه",
#|     "ex": "گروه: ریپلای + .سکوت · یا .سکوت آیدی/یوزرنیم · پی‌وی: .سکوت · همه: .سکوت همه"
#|    },
#|    {
#|     "name": "unmute",
#|     "desc": "برداشتن سکوت (گروه: با ریپلای یا آیدی/یوزرنیم · پی‌وی: همون چت)",
#|     "ex": "در گروه: ریپلای + .حذف سکوت · یا .حذف سکوت آیدی/یوزرنیم · در پی‌وی: .حذف سکوت"
#|    },
#|    {
#|     "name": "سکوت همگانی",
#|     "desc": "سکوت همه‌ی اعضای یه گروه با یه دستور — داخل خود گروه یا با آیدی گروه. با کلمه‌ی «تکی» هر عضو جداگانه هم محدود می‌شه (سقف‌دار و قابل توقف با «.توقف»)",
#|     "ex": ".سکوت همگانی  ·  .سکوت همگانی -۱۰۰۱۲۳۴۵۶۷۸۹۰  ·  .سکوت همگانی تکی"
#|    },
#|    {
#|     "name": "حذف سکوت همگانی",
#|     "desc": "برداشتن سکوت همگانی یه گروه — همه دوباره می‌توانند پیام بدن",
#|     "ex": ".حذف سکوت همگانی  ·  .حذف سکوت همگانی -۱۰۰۱۲۳۴۵۶۷۸۹۰"
#|    },
#|    {
#|     "name": "mutelist",
#|     "desc": "لیست پی‌وی‌هایی که در حالت سکوت‌اند",
#|     "ex": ".mutelist"
#|    },
#|    {
#|     "name": "ban",
#|     "desc": "بن‌کردن کاربر در گروه — با ریپلای روی پیامش یا با آیدی/یوزرنیم",
#|     "ex": "در گروه: ریپلای + .بن · یا .بن آیدی/یوزرنیم"
#|    },
#|    {
#|     "name": "unban",
#|     "desc": "برداشتن بن کاربر در گروه — با ریپلای یا آیدی/یوزرنیم",
#|     "ex": "در گروه: ریپلای + .حذف بن · یا .حذف بن آیدی/یوزرنیم"
#|    },
#|    {
#|     "name": "block",
#|     "desc": "بلاک‌کردن کاربر روی اکانت خودت — با ریپلای روی پیامش، با آیدی/یوزرنیم، یا داخل پی‌وی همون فرد",
#|     "ex": "ریپلای + .بلاک · یا .بلاک آیدی/یوزرنیم · یا داخل پی‌وی: .بلاک"
#|    },
#|    {
#|     "name": "unblock",
#|     "desc": "برداشتن بلاک کاربر — با ریپلای روی پیامش، با آیدی/یوزرنیم، یا داخل پی‌وی همون فرد",
#|     "ex": "ریپلای + .حذف بلاک · یا .حذف بلاک آیدی/یوزرنیم · یا داخل پی‌وی: .حذف بلاک"
#|    },
#|    {
#|     "name": "قفل پی وی",
#|     "desc": "قفل‌های پی‌وی: استیکر، گیف، ویس، موسیقی، ویدیو مسیج، ویدیو، تصویر و لینک. اگه کسی چیز قفل‌شده بفرسته برای هر دو طرف پاک می‌شه. عضویت اجباری و کانال‌هاش تو بخش «قفل‌ها» مینی‌اپه.",
#|     "ex": ".قفل پیوی  ·  .قفل پیوی استیکر روشن  ·  .قفل پیوی ویدیو مسیج خاموش  ·  .قفل پیوی عضویت روشن  ·  .قفل پیوی متن  ·  .قفل پیوی متن <متن تازه>  ·  .قفل پیوی متن پیش‌فرض  ·  .قفل پیوی معاف (ریپلای)  ·  .قفل پیوی معاف حذف"
#|    },
#|    {
#|     "name": "وایت لیست استیکر",
#|     "desc": "وایت لیست قفل استیکر: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست استیکر  ·  .وایت لیست استیکر 123456789  ·  .وایت لیست استیکر حذف  ·  .وایت لیست استیکر حذف 123456789  ·  .وایت لیست استیکر لیست"
#|    },
#|    {
#|     "name": "وایت لیست گیف",
#|     "desc": "وایت لیست قفل گیف: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست گیف  ·  .وایت لیست گیف 123456789  ·  .وایت لیست گیف حذف  ·  .وایت لیست گیف حذف 123456789  ·  .وایت لیست گیف لیست"
#|    },
#|    {
#|     "name": "وایت لیست ویس",
#|     "desc": "وایت لیست قفل ویس: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست ویس  ·  .وایت لیست ویس 123456789  ·  .وایت لیست ویس حذف  ·  .وایت لیست ویس حذف 123456789  ·  .وایت لیست ویس لیست"
#|    },
#|    {
#|     "name": "وایت لیست موسیقی",
#|     "desc": "وایت لیست قفل موسیقی: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست موسیقی  ·  .وایت لیست موسیقی 123456789  ·  .وایت لیست موسیقی حذف  ·  .وایت لیست موسیقی حذف 123456789  ·  .وایت لیست موسیقی لیست"
#|    },
#|    {
#|     "name": "وایت لیست ویدیومسیج",
#|     "desc": "وایت لیست قفل ویدیو مسیج: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست ویدیومسیج  ·  .وایت لیست ویدیومسیج 123456789  ·  .وایت لیست ویدیومسیج حذف  ·  .وایت لیست ویدیومسیج حذف 123456789  ·  .وایت لیست ویدیومسیج لیست"
#|    },
#|    {
#|     "name": "وایت لیست ویدیو",
#|     "desc": "وایت لیست قفل ویدیو: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست ویدیو  ·  .وایت لیست ویدیو 123456789  ·  .وایت لیست ویدیو حذف  ·  .وایت لیست ویدیو حذف 123456789  ·  .وایت لیست ویدیو لیست"
#|    },
#|    {
#|     "name": "وایت لیست تصویر",
#|     "desc": "وایت لیست قفل تصویر: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست تصویر  ·  .وایت لیست تصویر 123456789  ·  .وایت لیست تصویر حذف  ·  .وایت لیست تصویر حذف 123456789  ·  .وایت لیست تصویر لیست"
#|    },
#|    {
#|     "name": "وایت لیست لینک",
#|     "desc": "وایت لیست قفل لینک: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست لینک  ·  .وایت لیست لینک 123456789  ·  .وایت لیست لینک حذف  ·  .وایت لیست لینک حذف 123456789  ·  .وایت لیست لینک لیست"
#|    },
#|    {
#|     "name": "وایت لیست عضویت",
#|     "desc": "وایت لیست قفل عضویت اجباری: هر کی این‌جا باشه فقط از همین قفل معافه. داخل پی‌وی طرف بزن، یا آیدی عددی‌اش رو جلوی دستور بنویس.",
#|     "ex": ".وایت لیست عضویت  ·  .وایت لیست عضویت 123456789  ·  .وایت لیست عضویت حذف  ·  .وایت لیست عضویت حذف 123456789  ·  .وایت لیست عضویت لیست"
#|    },
#|    {
#|     "name": "ریپورت",
#|     "desc": "ریپورت چند پیام آخر یه گروه یا کانال با یه دستور: تعداد و لینک (یا @یوزرنیم یا آیدی عددی) رو بده؛ داخل خود اون چت فقط تعداد کافیه. حداکثر 60 پیام. دلیل اختیاری آخر دستور میاد (اسپم، خشونت، مستهجن، کودک‌آزاری، غیرقانونی، تروریسم، اطلاعات شخصی، کپی‌رایت، جعلی، دیگر)؛ پیش‌فرض اسپم.",
#|     "ex": ".ریپورت 50 https://t.me/channel · .ریپورت 30 @channel · .ریپورت 20 -1001234567890 · .ریپورت 40 · .ریپورت 50 @channel خشونت"
#|    },
#|    {
#|     "name": "تگ ادمین",
#|     "desc": "تگ‌کردن همه‌ی ادمین‌های گروه",
#|     "ex": ".تگ ادمین  ·  یا .تگ ادمین متن"
#|    },
#|    {
#|     "name": "تگ همه",
#|     "desc": "تگ‌کردن اعضای گروه (حداکثر 200 نفر، دسته‌ای)",
#|     "ex": ".تگ همه  ·  یا .تگ همه سلام"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🧹 پاکسازی",
#|   "cmds": [
#|    {
#|     "name": "پاکسازی گیف ها",
#|     "desc": "همه‌ی گیف‌های همین چت رو پاک می‌کنه (با عدد فقط همون تعداد آخر). توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی گیف ها  ·  .پاکسازی گیف ها 10"
#|    },
#|    {
#|     "name": "پاکسازی ویدئو ها",
#|     "desc": "همه‌ی ویدیوهای همین چت رو پاک می‌کنه (گیف و ویدئو نوت جدا حساب می‌شن). توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی ویدئو ها  ·  .پاکسازی ویدئو ها 10"
#|    },
#|    {
#|     "name": "پاکسازی عکس ها",
#|     "desc": "همه‌ی عکس‌های همین چت رو پاک می‌کنه (عکسی که به‌صورت فایل فرستاده شده با «پاکسازی فایل ها» پاک می‌شه). توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی عکس ها  ·  .پاکسازی عکس ها 10"
#|    },
#|    {
#|     "name": "پاکسازی ویس ها",
#|     "desc": "همه‌ی ویس‌های همین چت رو پاک می‌کنه (آهنگ جدا حساب می‌شه). توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی ویس ها  ·  .پاکسازی ویس ها 10"
#|    },
#|    {
#|     "name": "پاکسازی فایل ها",
#|     "desc": "همه‌ی فایل‌های همین چت رو پاک می‌کنه (آهنگ هم فایل حساب می‌شه؛ گیف، ویدیو، ویس و استیکر نه). توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی فایل ها  ·  .پاکسازی فایل ها 10"
#|    },
#|    {
#|     "name": "پاکسازی ویدئو نوت ها",
#|     "desc": "همه‌ی ویدیو نوت‌های (ویدیوی گرد) همین چت رو پاک می‌کنه. توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".پاکسازی ویدئو نوت ها  ·  .پاکسازی ویدئو نوت ها 10"
#|    },
#|    {
#|     "name": "حذف پیام های ارسالی",
#|     "desc": "پیام‌هایی که خودت تو همین چت فرستادی رو پاک می‌کنه (برای هر دو طرف). با عدد فقط همون تعداد آخر پاک می‌شه. برای همه‌ی پیوی‌ها: «همه چت ها». توقف: «.توقف» یا «.کنسل»",
#|     "ex": ".حذف پیام های ارسالی  ·  .حذف پیام های ارسالی 10  ·  .حذف پیام های ارسالی همه چت ها"
#|    },
#|    {
#|     "name": "تایید",
#|     "desc": "تأیید کاری که منتظر تأییده (مثل «حذف پیام های ارسالی»)",
#|     "ex": ".تایید"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🤖 پاسخ خودکار",
#|   "cmds": [
#|    {
#|     "name": "offline",
#|     "desc": "نشان می‌ده تشخیص «آفلاین بودن» همین حالا چه می‌بینه: هر سشن حساب با آخرین فعالیتش",
#|     "ex": ".offline | .آفلاین"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "⚔️ حمله",
#|   "cmds": [
#|    {
#|     "name": "حمله",
#|     "desc": "رگبار حمله: توی هر چتی بزنی، همه متن‌ها و گیف/استیکر/ویدیوهای حمله همون‌جا فرستاده می‌شن؛ روی پیام کسی ریپلای کنی، همه روی پیام همون فرد می‌خوره (رسانه بدون اسم کانال). توقف: .حمله توقف یا .توقف. حالت قبلی (جواب خودکار به هر پیام یه نفر): .حمله خودکار. متن و رسانه‌ها از پنل، بخش دوست و دشمن، یا پیش‌فرض ادمین میاد.",
#|     "ex": ".حمله · ریپلای + .حمله · .حمله توقف · .حمله خودکار @user · .حمله لیست · .حمله خاموش (ریپلای/آیدی/همه)"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🤬 فحش",
#|   "cmds": [
#|    {
#|     "name": "فحش بده",
#|     "desc": "رگبار فحش روی یه کاربر: ریپلای کن (یا آیدی/یوزرنیم بده) تا چند فحش پشت‌سرهم روی پیامش ریپلای و تگش کند. متن‌ها رو در پنل، بخش «فحش» تنظیم کن (هر متن با / جدا). برای توقف: .توقف",
#|     "ex": "ریپلای + .فحش بده  ·  .فحش بده @user  ·  .ناموسی"
#|    },
#|    {
#|     "name": "فحش کشش کن",
#|     "desc": "رگبار فحش روی یه کاربر: ریپلای کن (یا آیدی/یوزرنیم بده) تا چند فحش پشت‌سرهم روی پیامش ریپلای و تگش کند. متن‌ها رو در پنل، بخش «فحش» تنظیم کن (هر متن با / جدا). برای توقف: .توقف",
#|     "ex": "ریپلای + .فحش بده  ·  .فحش بده @user  ·  .ناموسی"
#|    },
#|    {
#|     "name": "فحش رگباری",
#|     "desc": "رگبار فحش روی یه کاربر: ریپلای کن (یا آیدی/یوزرنیم بده) تا چند فحش پشت‌سرهم روی پیامش ریپلای و تگش کند. متن‌ها رو در پنل، بخش «فحش» تنظیم کن (هر متن با / جدا). برای توقف: .توقف",
#|     "ex": "ریپلای + .فحش بده  ·  .فحش بده @user  ·  .ناموسی"
#|    },
#|    {
#|     "name": "ناموسی",
#|     "desc": "رگبار فحش روی یه کاربر: ریپلای کن (یا آیدی/یوزرنیم بده) تا چند فحش پشت‌سرهم روی پیامش ریپلای و تگش کند. متن‌ها رو در پنل، بخش «فحش» تنظیم کن (هر متن با / جدا). برای توقف: .توقف",
#|     "ex": "ریپلای + .فحش بده  ·  .فحش بده @user  ·  .ناموسی"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🎲 سرگرمی",
#|   "cmds": [
#|    {
#|     "name": "dice",
#|     "desc": "انداختن تاس — با عدد (1 تا 6) همان عدد میاد (فقط گروه و کانال)",
#|     "ex": ".dice — یا «.تاس 6»"
#|    },
#|    {
#|     "name": "dart",
#|     "desc": "پرتاب دارت 🎯 — با عدد (1 تا 6) یا «وسط» همان میاد (فقط گروه و کانال)",
#|     "ex": ".dart — یا «.دارت 6» · «.دارت وسط»"
#|    },
#|    {
#|     "name": "basketball",
#|     "desc": "پرتاب بسکتبال 🏀 — با عدد (1 تا 5) یا «گل» همان میاد (فقط گروه و کانال)",
#|     "ex": ".basketball — یا «.بسکتبال 5» · «.بسکتبال گل»"
#|    },
#|    {
#|     "name": "football",
#|     "desc": "شوت فوتبال ⚽ — با عدد (1 تا 5) یا «گل» همان میاد (فقط گروه و کانال)",
#|     "ex": ".football — یا «.فوتبال 5» · «.فوتبال گل»"
#|    },
#|    {
#|     "name": "bowling",
#|     "desc": "بولینگ 🎳 — با عدد (1 تا 6) یا «استرایک» همان میاد (فقط گروه و کانال)",
#|     "ex": ".bowling — یا «.بولینگ 6» · «.بولینگ استرایک»"
#|    },
#|    {
#|     "name": "slot",
#|     "desc": "ماشین اسلات 🎰 — «777»، «انگور»، «لیمو» یا «بار» همان میاد (فقط گروه و کانال؛ شانس هر بار 1 از 64)",
#|     "ex": ".slot — یا «.اسلات 777» · «.اسلات انگور»"
#|    },
#|    {
#|     "name": "flip",
#|     "desc": "شیر یا خط",
#|     "ex": ".flip"
#|    },
#|    {
#|     "name": "rand",
#|     "desc": "عدد تصادفی بین دو عدد",
#|     "ex": ".rand 1 100"
#|    },
#|    {
#|     "name": "love",
#|     "desc": "درصد عشق بین دو نفر",
#|     "ex": ".love علی سارا"
#|    },
#|    {
#|     "name": "fal",
#|     "desc": "فال حافظ (200 غزل با تعبیر کامل)",
#|     "ex": ".fal"
#|    },
#|    {
#|     "name": "joke",
#|     "desc": "جوک از JokeAPI با ترجمه‌ی فارسی",
#|     "ex": ".joke"
#|    },
#|    {
#|     "name": "shans",
#|     "desc": "فال شانس امروز",
#|     "ex": ".shans"
#|    },
#|    {
#|     "name": "fun",
#|     "desc": "منوی سرگرمی با دکمه‌های شیشه‌ای (ربات واسطه)",
#|     "ex": ".سرگرمی"
#|    },
#|    {
#|     "name": "fun2",
#|     "desc": "صفحه‌ی سرگرمی 2",
#|     "ex": ".fun2"
#|    },
#|    {
#|     "name": "topmovies",
#|     "desc": "250 فیلم برتر تاریخ سینما (IMDb)، صفحه‌به‌صفحه یا بر اساس ژانر",
#|     "ex": ".topmovies [صفحه] [ژانر]"
#|    },
#|    {
#|     "name": "movie",
#|     "desc": "جزئیات و پوستر یه فیلم از 250 فیلم برتر (با رتبه یا اسم)",
#|     "ex": ".movie 1  ·  .movie godfather"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🎮 بازی",
#|   "cmds": [
#|    {
#|     "name": "dooz",
#|     "desc": "دوز؛ پیش‌فرض چندنفره، با «robot» مقابل هوش مصنوعی",
#|     "ex": ".dooz  یا  .dooz robot"
#|    },
#|    {
#|     "name": "سنگ کاغذ قیچی",
#|     "desc": "سنگ‌کاغذقیچی با دکمه‌های شیشه‌ای (مقابل ربات)",
#|     "ex": ".rps  ·  یا متنی: .rps سنگ"
#|    },
#|    {
#|     "name": "kalame",
#|     "desc": "بازی کلمه‌ی دونفره؛ اولین نفری که با ریپلای جواب درست بده حریف می‌شه",
#|     "ex": ".kalame  ·  .kalame پایان"
#|    },
#|    {
#|     "name": "hokm",
#|     "desc": "بازی حکم با دکمه‌های شیشه‌ای (3 حریف هوشمند)",
#|     "ex": ".hokm"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "🐙 گیت‌هاب",
#|   "cmds": [
#|    {
#|     "name": "گیت دانلود",
#|     "desc": "دانلود یه مخزن گیت‌هاب به‌صورت zip + اطلاعات کامل",
#|     "ex": ".گیت‌دانلود owner/repo  ·  .دریافت گیت user/repo@branch  ·  .Ggit owner/repo"
#|    },
#|    {
#|     "name": "گیت یوزر",
#|     "desc": "نمایش کامل پروفایل گیت‌هاب یه کاربر",
#|     "ex": ".گیت‌یوزر torvalds"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "💎 کریپتو",
#|   "cmds": [
#|    {
#|     "name": "ترون",
#|     "desc": "بررسی هش تراکنش شبکه‌ی ترون (TRX/TRC20)",
#|     "ex": ".ترون <hash>  ·  ریپلای روی هش + .ترون"
#|    },
#|    {
#|     "name": "چک ولت",
#|     "desc": "بررسی موجودی و 20 تراکنش اخیر ولت TON یا TRON (شبکه خودکار تشخیص داده می‌شه)",
#|     "ex": ".چک ولت <آدرس>  ·  .چک ولت (آخرین ولت)  ·  .چک ولت پاک"
#|    },
#|    {
#|     "name": "ولت",
#|     "desc": "ارسال آدرس یکی از ولت‌های ذخیره‌شده — «.ولت trx». بدون اسم، لیست رو نشان می‌ده",
#|     "ex": ".ولت trx"
#|    },
#|    {
#|     "name": "ولت ها",
#|     "desc": "نمایش همه‌ی ولت‌های ذخیره‌شده با آدرس‌هاشون",
#|     "ex": ".ولت ها"
#|    },
#|    {
#|     "name": "افزودن ولت",
#|     "desc": "ثبت یا ویرایش یه ولت با اسم دلخواه — «.افزودن ولت trx TXxxxx»",
#|     "ex": ".افزودن ولت trx TXxxxxxxxxxxxxxxxxxxxx"
#|    },
#|    {
#|     "name": "حذف ولت",
#|     "desc": "پاک‌کردن یه ولت ذخیره‌شده",
#|     "ex": ".حذف ولت trx"
#|    },
#|    {
#|     "name": "پنل ولت",
#|     "desc": "باز کردن پنل شیشه‌ای مدیریت ولت‌ها (افزودن، حذف، دیدن لیست)",
#|     "ex": ".پنل ولت"
#|    }
#|   ]
#|  },
#|  {
#|   "name": "📣 تبچی",
#|   "cmds": [
#|    {
#|     "name": "تبچی",
#|     "desc": "پنل تبچی: تبلیغ‌ها، گروه‌های هدف، جوین و لینکدونی",
#|     "ex": ".تبچی  ·  .پنل تبچی  ·  .تبچی ارسال  ·  .تبچی تبلیغ (ریپلای)"
#|    },
#|    {
#|     "name": "پنل تبچی",
#|     "desc": "باز کردن پنل شیشه‌ای تبچی",
#|     "ex": ".پنل تبچی"
#|    }
#|   ]
#|  }
#| ]
