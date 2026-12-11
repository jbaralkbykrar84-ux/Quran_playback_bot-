import json
import os
import re
import time
import threading
import requests
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()
ADMIN_ID_RAW = os.environ.get("ADMIN_ID", "").strip()
ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW.isdigit() else 0

STATE_FILE = os.environ.get("STATE_FILE", "quran_state.json").strip()
TOTAL_AYAHS = 6236

if not BOT_TOKEN or not CHANNEL_ID:
    raise ValueError("يرجى ضبط BOT_TOKEN و CHANNEL_ID في متغيرات البيئة.")

bot = telebot.TeleBot(BOT_TOKEN)


def is_admin(message):
    if not ADMIN_ID:
        return True
    return message.from_user and message.from_user.id == ADMIN_ID


def load_state():
    default_state = {
        "ayah_number": 1,
        "day": 1,
        "finished": False,
        "times": ["09:00"]
    }
    if not os.path.exists(STATE_FILE):
        return default_state
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_state.items():
            data.setdefault(k, v)
        return data
    except Exception:
        return default_state


def save_state(state):
    parent_dir = os.path.dirname(STATE_FILE)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_ayah(ayah_number):
    url = f"https://api.alquran.cloud/v1/ayah/{ayah_number}/quran-uthmani"
    res = requests.get(url, timeout=15)
    res.raise_for_status()
    data = res.json()["data"]

    return {
        "text": data["text"].strip(),
        "surah_name": data["surah"]["name"],
        "number_in_surah": data["numberInSurah"],
    }


def format_post(day_num, ayah_data):
    return (
        f"اليوم {day_num}: 🌙\n\n"
        f"﴿ {ayah_data['text']} ﴾ ✨📖\n\n"
        f"{ayah_data['surah_name']} — الآية {ayah_data['number_in_surah']}. 🕌"
    )


def send_next_ayah():
    state = load_state()

    if state.get("finished"):
        bot.send_message(CHANNEL_ID, "الحمد لله، تم ختم القرآن الكريم بالكامل في القناة! 🤍📖")
        return

    current_ayah = state["ayah_number"]
    day_num = state["day"]

    ayah_data = fetch_ayah(current_ayah)
    post_text = format_post(day_num, ayah_data)

    bot.send_message(CHANNEL_ID, post_text)

    if current_ayah >= TOTAL_AYAHS:
        state["finished"] = True
        bot.send_message(CHANNEL_ID, "مبارك للجميع، وصلنا إلى نهاية المصحف الشريف وتم الختم بنجاح ✨🕌")
    else:
        state["ayah_number"] = current_ayah + 1
        state["day"] = day_num + 1

    save_state(state)


def schedule_loop():
    sent_slots = set()
    while True:
        now = time.localtime()
        current_hm = time.strftime("%H:%M", now)
        slot_key = time.strftime("%Y-%m-%d %H:%M", now)

        state = load_state()
        target_times = state.get("times", ["09:00"])

        if current_hm in target_times and slot_key not in sent_slots:
            try:
                send_next_ayah()
                sent_slots.add(slot_key)
                today_prefix = time.strftime("%Y-%m-%d", now)
                sent_slots = {k for k in sent_slots if k.startswith(today_prefix)}
            except Exception as e:
                print("خطأ أثناء الإرسال:", e)
            time.sleep(45)

        time.sleep(10)


@bot.message_handler(commands=["settime"])
def cmd_settime(message):
    if not is_admin(message):
        return
    parts = message.text.split()[1:]
    valid_times = []
    for t_str in parts:
        t_str = t_str.strip()
        if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t_str):
            valid_times.append(t_str)

    if not valid_times:
        bot.reply_to(
            message,
            "صيغة الوقت غير صحيحة ⚠️\n"
            "اكتب الوقت بنظام 24 ساعة مثل:\n"
            "`/settime 09:00`\n"
            "أو أكثر من وقت:\n"
            "`/settime 09:00 18:30`",
            parse_mode="Markdown"
        )
        return

    state = load_state()
    state["times"] = valid_times
    save_state(state)
    bot.reply_to(message, f"تم تحديث أوقات الإرسال بنجاح ✅\nالأوقات الحالية: {', '.join(valid_times)}")


@bot.message_handler(commands=["next_ayah"])
def cmd_next_ayah(message):
    if not is_admin(message):
        return
    try:
        send_next_ayah()
        bot.reply_to(message, "تم إرسال الآية التالية إلى القناة ✅")
    except Exception as e:
        bot.reply_to(message, f"صار خطأ: {e}")


@bot.message_handler(commands=["status"])
def cmd_status(message):
    if not is_admin(message):
        return
    state = load_state()
    bot.reply_to(
        message,
        f"📖 الآية القادمة: {state['ayah_number']} من {TOTAL_AYAHS}\n"
        f"📅 رقم اليوم التالي: {state['day']}\n"
        f"⏰ أوقات الإرسال: {', '.join(state.get('times', []))}\n"
        f"📌 الحالة: {'مكتملة' if state.get('finished') else 'مستمرة'}"
    )


if __name__ == "__main__":
    t = threading.Thread(target=schedule_loop, daemon=True)
    t.start()
    print("البوت يعمل الآن...")
    bot.infinity_polling(skip_pending=True)
