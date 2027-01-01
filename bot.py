import os
import random
import sqlite3
import logging
import asyncio
import time
import json
import base64
import gzip
import urllib.parse
import urllib.request
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, PollAnswerHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

DB_PATH = os.getenv("DB_PATH", "korean_game.db")
ROUND_SECONDS = 60
ADMIN_IDS = {7060961318}
GAME_REWARDS = {'word': 1, 'translate': 3, 'match': 2, 'quick': 2, 'timed': 5}

WORDS = [
    ("안녕하세요", "salom"), ("감사합니다", "rahmat"), ("사랑", "sevgi"),
    ("학교", "maktab"), ("친구", "do‘st"), ("물", "suv"),
    ("책", "kitob"), ("집", "uy"), ("음식", "ovqat"),
    ("오늘", "bugun"), ("내일", "ertaga"), ("가족", "oila"),
    ("시간", "vaqt"), ("사람", "odam"), ("공부", "o‘qish"),
    ("한국", "Koreya"), ("이름", "ism"), ("고양이", "mushuk"),
    ("강아지", "kuchuk"), ("학교", "maktab")
]

def load_book_pages():
    path = Path(__file__).resolve().parent / "data" / "ssokssok_pages.json.gz.b64"
    compressed = base64.b64decode(path.read_text(encoding="ascii"))
    payload = json.loads(gzip.decompress(compressed).decode("utf-8"))
    pages = payload.get("pages", [])
    result = {
        int(page["page"]): [(str(word["ko"]), str(word["uz"])) for word in page["words"]]
        for page in pages
    }
    if sum(len(words) for words in result.values()) != 1200:
        raise ValueError("Ssokssok vocabulary must contain exactly 1200 words")
    return result


BOOK_PAGES = load_book_pages()


def load_topik_words():
    levels = {}
    base = Path(__file__).resolve().parent / "data"
    for level in range(1, 7):
        path = base / f"topik{level}.json"
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        words = payload.get("words", [])
        if payload.get("level") != f"TOPIK-{level}" or not words:
            raise ValueError(f"Invalid TOPIK-{level} vocabulary file")
        levels[level] = [(str(ko), str(uz)) for ko, uz in words]
    return levels


TOPIK_LEVELS = load_topik_words()
SENTENCES = [
    ("저는 학생이에요.", "Men o‘quvchiman."),
    ("물이 있어요.", "Suv bor."),
    ("오늘은 날씨가 좋아요.", "Bugun havo yaxshi."),
    ("제 이름은 민수예요.", "Mening ismim Minsu."),
    ("한국어를 공부해요.", "Koreys tilini o‘rganyapman.")
]
ALPHABET = [
    "ㄱ", "ㄴ", "ㄷ", "ㄹ", "ㅁ", "ㅂ", "ㅅ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
    "ㅏ", "ㅑ", "ㅓ", "ㅕ", "ㅗ", "ㅛ", "ㅜ", "ㅠ", "ㅡ", "ㅣ"
]


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS players (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                coins INTEGER NOT NULL DEFAULT 0,
                correct INTEGER NOT NULL DEFAULT 0,
                joined_at INTEGER NOT NULL DEFAULT 0,
                last_seen INTEGER NOT NULL DEFAULT 0,
                blocked INTEGER NOT NULL DEFAULT 0
            )
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(players)")}
        for column, definition in (("joined_at", "INTEGER NOT NULL DEFAULT 0"),
                                   ("last_seen", "INTEGER NOT NULL DEFAULT 0"),
                                   ("blocked", "INTEGER NOT NULL DEFAULT 0")):
            if column not in columns:
                db.execute(f"ALTER TABLE players ADD COLUMN {column} {definition}")
        db.execute("UPDATE players SET joined_at=? WHERE joined_at=0", (int(time.time()),))
        db.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                referred_id INTEGER PRIMARY KEY,
                inviter_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)


def save_result(user, coins=0, correct=0):
    name = user.full_name or user.username or str(user.id)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            INSERT INTO players(user_id, name, coins, correct, joined_at, last_seen)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name=excluded.name,
                coins=players.coins + excluded.coins,
                correct=players.correct + excluded.correct,
                last_seen=excluded.last_seen
        """, (user.id, name, coins, correct, int(time.time()), int(time.time())))


def leaderboard_text():
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            "SELECT name, coins, correct FROM players ORDER BY coins DESC, correct DESC LIMIT 10"
        ).fetchall()
    if not rows:
        return "🏆 Reyting hozircha bo‘sh. Birinchi bo‘lib o‘ynang!"
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 **ENG KUCHLI O‘YINCHILAR**", ""]
    for i, (name, coins, correct) in enumerate(rows):
        mark = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{mark} {name} — **{coins} coin** · {correct} ta to‘g‘ri")
    return "\n".join(lines)


def is_admin(user_id):
    return user_id in ADMIN_IDS


def admin_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Statistika", callback_data="admin:stats"), InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="admin:users")],
        [InlineKeyboardButton("🕒 Faollik", callback_data="admin:activity"), InlineKeyboardButton("🏆 TOP 10", callback_data="admin:top")],
        [InlineKeyboardButton("🪙 Coin berish", callback_data="admin:give"), InlineKeyboardButton("➖ Coin olish", callback_data="admin:remove")],
        [InlineKeyboardButton("🚫 Bloklash", callback_data="admin:block"), InlineKeyboardButton("🔓 Blokdan chiqarish", callback_data="admin:unblock")],
        [InlineKeyboardButton("🔄 Yangilash", callback_data="admin:home")]
    ])


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Bu bo‘lim faqat administrator uchun.")
        return
    await update.message.reply_text("🛡 ADMIN PANEL\nBo‘limni tanlang:", reply_markup=admin_menu())


def admin_stats_text():
    with sqlite3.connect(DB_PATH) as db:
        users = db.execute("SELECT COUNT(*) FROM players").fetchone()[0]
        coins = db.execute("SELECT COALESCE(SUM(coins),0) FROM players").fetchone()[0]
        correct = db.execute("SELECT COALESCE(SUM(correct),0) FROM players").fetchone()[0]
        referrals = db.execute("SELECT COUNT(*) FROM referrals").fetchone()[0]
        blocked = db.execute("SELECT COUNT(*) FROM players WHERE blocked=1").fetchone()[0]
        today = db.execute("SELECT COUNT(*) FROM players WHERE joined_at>=?", (int(time.time())-86400,)).fetchone()[0]
    return (f"📊 BOT STATISTIKASI\n\n👥 Jami: {users}\n🆕 24 soatda qo‘shilgan: {today}\n"
            f"🚫 Bloklangan: {blocked}\n🪙 Jami coin: {coins}\n✅ To‘g‘ri javob: {correct}\n👥 Referal: {referrals}")


def admin_users_text():
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute("SELECT user_id,name,joined_at,blocked FROM players ORDER BY joined_at DESC LIMIT 15").fetchall()
    lines = ["👥 SO‘NGGI 15 FOYDALANUVCHI", ""]
    for uid, name, joined, blocked in rows:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(joined))
        lines.append(f"{name} · ID {uid}\nQo‘shilgan: {stamp} · {'Bloklangan' if blocked else 'Faol'}")
    return "\n".join(lines) if rows else "Foydalanuvchilar yo‘q."


def admin_activity_text():
    now = int(time.time())
    with sqlite3.connect(DB_PATH) as db:
        counts = db.execute("SELECT SUM(last_seen>=?),SUM(last_seen>=?),SUM(last_seen>=?) FROM players",
                            (now-86400, now-604800, now-2592000)).fetchone()
        rows = db.execute("SELECT name,user_id,last_seen FROM players ORDER BY last_seen DESC LIMIT 12").fetchall()
    lines = [f"📈 FAOLLIK\n24 soat: {counts[0] or 0} · 7 kun: {counts[1] or 0} · 30 kun: {counts[2] or 0}", "", "Oxirgi kirganlar:"]
    for name, uid, seen in rows:
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(seen)) if seen else "Noma’lum"
        lines.append(f"{name} ({uid}) — {stamp}")
    return "\n".join(lines)


async def admin_input(update, context):
    action = context.user_data.pop("admin_action", None)
    if not action:
        return False
    parts = update.message.text.strip().split()
    try:
        uid = int(parts[0])
        with sqlite3.connect(DB_PATH) as db:
            if action in ("give", "remove"):
                if len(parts) != 2:
                    raise ValueError
                amount = int(parts[1])
                if amount < 1:
                    raise ValueError
                row = db.execute("SELECT coins FROM players WHERE user_id=?", (uid,)).fetchone()
                if not row:
                    await update.message.reply_text("Bu ID topilmadi.")
                    return True
                current = int(row[0] or 0)
                if action == "give":
                    if current + amount > 9223372036854775807:
                        await update.message.reply_text("SQLite coin saqlash chegarasidan oshib ketdi.")
                        return True
                    db.execute("UPDATE players SET coins=? WHERE user_id=?", (current + amount, uid))
                else:
                    db.execute("UPDATE players SET coins=? WHERE user_id=?", (max(0, current - amount), uid))
            else:
                cur = db.execute("UPDATE players SET blocked=? WHERE user_id=?", (1 if action == "block" else 0, uid))
                if not cur.rowcount:
                    await update.message.reply_text("Bu ID topilmadi.")
                    return True
        if action == "give":
            await update.message.reply_text(f"{uid} ga {amount} coin berildi.")
            try:
                await context.bot.send_message(uid, f"Hisobingizga {amount} coin qo‘shildi.")
            except Exception:
                pass
        elif action == "remove":
            await update.message.reply_text(f"{uid} hisobidan {amount} coin olindi. Balans 0 dan tushmaydi.")
            try:
                await context.bot.send_message(uid, f"Hisobingizdan {amount} coin olindi.")
            except Exception:
                pass
        else:
            await update.message.reply_text("Amal bajarildi.")
    except (ValueError, IndexError):
        await update.message.reply_text("Format: ID MIQDOR. Masalan: 123456 100")
    return True


def bottom_menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("🎮 O‘yinlar"), KeyboardButton("🏆 Reyting")],
            [KeyboardButton("📚 Darajalar"), KeyboardButton("❌ Bekor qilish")],
            [KeyboardButton("🌐 Tarjimon"), KeyboardButton("⚔️ Online Battle")],
            [KeyboardButton("👥 Referal")]
        ],
        resize_keyboard=True,
        is_persistent=True
    )


def games_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 So‘zni top", callback_data="game:word"),
         InlineKeyboardButton("🌐 Gap tarjimasi", callback_data="game:translate")],
        [InlineKeyboardButton("🧩 Juftini top", callback_data="game:match"),
         InlineKeyboardButton("⚡ Tezkor test", callback_data="game:quick")],
        [InlineKeyboardButton("⏱ 60 soniyalik", callback_data="game:timed")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel")]
    ])


def levels_menu():
    rows = [
        [InlineKeyboardButton("🟢 TOPIK-1 · Juda oson", callback_data="level:1"), InlineKeyboardButton("🟢 TOPIK-2 · Oson", callback_data="level:2")],
        [InlineKeyboardButton("🟡 TOPIK-3 · O‘rta", callback_data="level:3"), InlineKeyboardButton("🟡 TOPIK-4 · O‘rtadan yuqori", callback_data="level:4")],
        [InlineKeyboardButton("🔴 TOPIK-5 · Qiyin", callback_data="level:5"), InlineKeyboardButton("🔴 TOPIK-6 · Juda qiyin", callback_data="level:6")],
        [InlineKeyboardButton("속속 TOPIK · 2–38-bet · 1200 so‘z", callback_data="level:book")]
    ]
    return InlineKeyboardMarkup(rows)


def book_pages_menu():
    rows = []
    for start in range(2, 39, 3):
        row = [
            InlineKeyboardButton(
                f"{page}-bet · {len(BOOK_PAGES[page])} so‘z",
                callback_data=f"page:{page}"
            )
            for page in range(start, min(start + 3, 39))
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")])
    return InlineKeyboardMarkup(rows)


def learn_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("한글 Hangul alifbosi", callback_data="learn:alphabet")],
        [InlineKeyboardButton("📖 10 ta so‘z", callback_data="learn:words")],
        [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]
    ])


def make_question(context, mode):
    level = context.user_data.get("selected_level", 1)
    pool = context.user_data.get("selected_words") or TOPIK_LEVELS.get(level, WORDS)
    used = context.user_data.setdefault("used_questions", set())
    if mode == "translate":
        sentence_pool = {
            1: [("저는 학생이에요.", "Men o‘quvchiman."), ("물을 마셔요.", "Suv ichaman."), ("학교에 가요.", "Maktabga boraman."), ("친구를 만나요.", "Do‘stim bilan uchrashaman.")],
            2: [("주말에 친구와 영화를 봤어요.", "Dam olish kuni do‘stim bilan kino ko‘rdim."), ("버스를 타고 회사에 가요.", "Avtobusda ishxonaga boraman."), ("내일 병원에 예약했어요.", "Ertaga shifoxonaga yozildim."), ("한국어를 매일 연습하고 있어요.", "Koreys tilini har kuni mashq qilyapman.")],
            3: [("환경을 보호하기 위해 노력해야 합니다.", "Atrof-muhitni himoya qilish uchun harakat qilishimiz kerak."), ("이 문제의 원인을 조사했습니다.", "Bu muammoning sababini tadqiq qildik."), ("문화의 차이를 이해하는 것이 중요합니다.", "Madaniyatlar farqini tushunish muhim."), ("교통 문제를 해결할 방법을 찾고 있습니다.", "Transport muammosini hal qilish usulini izlayapmiz.")],
            4: [("사회적 변화가 개인의 생활에 큰 영향을 미칩니다.", "Ijtimoiy o‘zgarishlar shaxs hayotiga katta ta’sir ko‘rsatadi."), ("다양한 관점에서 문제를 분석할 필요가 있습니다.", "Muammoni turli nuqtayi nazardan tahlil qilish zarur."), ("효율적인 대책을 마련해야 합니다.", "Samarali choralarni ishlab chiqish kerak."), ("이러한 현상은 여러 요인에서 비롯됩니다.", "Bu hodisa bir nechta omildan kelib chiqadi.")],
            5: [("지속 가능한 발전을 위해 사회적 합의가 필요합니다.", "Barqaror rivojlanish uchun ijtimoiy kelishuv zarur."), ("인구 구조의 변화는 복지 정책에 영향을 미칩니다.", "Aholi tarkibidagi o‘zgarishlar ijtimoiy ta’minot siyosatiga ta’sir qiladi."), ("객관적인 자료를 바탕으로 타당성을 검토해야 합니다.", "Xolis ma’lumotlar asosida asoslanganlikni tekshirish kerak."), ("불평등을 해소하기 위한 제도적 개선이 요구됩니다.", "Tengsizlikni bartaraf etish uchun institutsional yaxshilash talab qilinadi.")],
            6: [("기존의 패러다임을 재검토할 필요성이 제기되고 있습니다.", "Mavjud fikrlash modelini qayta ko‘rib chiqish zarurati ilgari surilmoqda."), ("이러한 논의는 사회 구조적 모순을 내포하고 있습니다.", "Bu munozara jamiyat tuzilmasidagi ziddiyatlarni o‘z ichiga oladi."), ("현상의 본질을 규명하기 위해 인과관계를 분석했습니다.", "Hodisaning mohiyatini aniqlash uchun sabab-oqibat aloqasi tahlil qilindi."), ("상충하는 이해관계를 조정하는 방안이 마련되어야 합니다.", "Qarama-qarshi manfaatlarni muvofiqlashtirish yo‘li ishlab chiqilishi kerak.")]
        }
        available = [item for item in sentence_pool.get(level, SENTENCES) if item[0] not in used]
        if not available:
            return None
        ko, uz = random.choice(available)
        distractor_pool = [item[1] for item in sentence_pool.get(level, SENTENCES) if item[1] != uz]
    else:
        unique_pool = list({item[0]: item for item in pool}.values())
        available = [item for item in unique_pool if item[0] not in used]
        if not available:
            return None
        ko, uz = random.choice(available)
        distractor_pool = list({item[1] for item in unique_pool if item[1] != uz})
    used.add(ko)
    choices = [uz] + random.sample(distractor_pool, min(3, len(distractor_pool)))
    random.shuffle(choices)
    context.user_data["current_word"] = ko
    context.user_data["answer"] = uz
    return ko, choices, choices.index(uz)


async def send_question(target, context, mode):
    await context.bot.send_chat_action(chat_id=target.chat_id, action="typing")
    context.user_data["question_index"] = context.user_data.get("question_index", 0) + 1
    index = context.user_data["question_index"]
    question = make_question(context, mode)
    if question is None:
        await finish_round(context, target.chat_id, "🏁 Takrorlanmaydigan savollar tugadi!")
        return
    ko, choices, correct_index = question
    level = context.user_data.get("selected_level", 1)
    poll = await context.bot.send_poll(
        chat_id=target.chat_id,
        question=f"[{index}/20] {ko}",
        options=choices,
        type="quiz",
        correct_option_id=correct_index,
        is_anonymous=False,
        explanation=f"TOPIK-{level} · Ma’nosini tanlang"
    )
    context.user_data["active_poll_id"] = poll.poll.id
    context.bot_data.setdefault("active_polls", {})[poll.poll.id] = {
        "user_id": target.chat_id,
        "chat_id": target.chat_id,
        "message_id": poll.message_id,
        "round_id": context.user_data.get("round_id"),
        "answer": choices[correct_index],
        "correct_index": correct_index,
        "mode": mode
    }


async def handle_poll_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    answer = update.poll_answer
    if not answer or not answer.user:
        return
    active = context.bot_data.setdefault("active_polls", {})
    info = active.pop(answer.poll_id, None)
    if not info or info["user_id"] != answer.user.id:
        return
    user_data = context.application.user_data.get(answer.user.id)
    if user_data is None or not user_data.get("playing") or user_data.get("round_id") != info["round_id"]:
        return
    chosen_index = answer.option_ids[0] if answer.option_ids else -1
    try:
        await context.bot.stop_poll(info["chat_id"], info["message_id"])
    except Exception:
        log.exception("Could not stop quiz poll")
    correct = chosen_index == info["correct_index"]
    if correct:
        user_data["round_score"] = user_data.get("round_score", 0) + 1
        earned = GAME_REWARDS.get(info["mode"], 1) * max(1, user_data.get("selected_level", 1))
        user_data["round_coins"] = user_data.get("round_coins", 0) + earned
        save_result(answer.user, earned, 1)
    user_data.pop("active_poll_id", None)
    await asyncio.sleep(0.5)
    if not user_data.get("playing") or user_data.get("round_id") != info["round_id"]:
        return
    if info["mode"] == "timed" and time.monotonic() >= user_data.get("deadline", 0):
        await finish_round(context, info["chat_id"], "⏰ Vaqt tugadi!")
    elif user_data["question_index"] >= 20:
        await finish_round(context, info["chat_id"], "🏁 20 ta savol yakunlandi!")
    else:
        await send_question(type("Target", (), {"chat_id": info["chat_id"]})(), context, info["mode"])


async def start_round(update, context, mode):
    context.user_data["playing"] = True
    context.user_data["answer_pending"] = False
    context.user_data["mode"] = mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["question_index"] = 0
    context.user_data["used_questions"] = set()
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    round_id = context.user_data["round_id"]
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, update.effective_chat.id, round_id)
        )
        await update.effective_message.reply_text(
            f"⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +{GAME_REWARDS.get('timed', 5) * max(1, context.user_data.get('selected_level', 1))} coin.",
            parse_mode="Markdown"
        )
    await send_question(update.effective_message, context, mode)


async def finish_timer(context, chat_id, round_id):
    await asyncio.sleep(ROUND_SECONDS)
    if context.user_data.get("playing") and context.user_data.get("round_id") == round_id:
        await finish_round(context, chat_id, "⏰ Vaqt tugadi!")


async def finish_round(context, chat_id, heading="⏹ O‘yin yakunlandi"):
    context.user_data["playing"] = False
    context.user_data["answer_pending"] = False
    task = context.user_data.get("timer_task")
    if task and task is not asyncio.current_task():
        task.cancel()
    poll_id = context.user_data.pop("active_poll_id", None)
    if poll_id:
        active = context.bot_data.setdefault("active_polls", {})
        info = active.pop(poll_id, None)
        if info:
            try:
                await context.bot.stop_poll(info["chat_id"], info["message_id"])
            except Exception:
                pass
    coins = context.user_data.get("round_coins", 0)
    score = context.user_data.get("round_score", 0)
    await context.bot.send_message(
        chat_id,
        f"{heading}\n\n✅ To‘g‘ri javoblar: **{score}**\n🪙 Yig‘ilgan coin: **{coins}**",
        parse_mode="Markdown",
        reply_markup=bottom_menu()
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    context.user_data["playing"] = False
    user = update.effective_user
    with sqlite3.connect(DB_PATH) as db:
        blocked = db.execute("SELECT blocked FROM players WHERE user_id=?", (user.id,)).fetchone()
    if blocked and blocked[0]:
        await update.message.reply_text("⛔ Botdan foydalanishingiz bloklangan.")
        return
    with sqlite3.connect(DB_PATH) as db:
        is_new_user = db.execute("SELECT 1 FROM players WHERE user_id=?", (user.id,)).fetchone() is None
    save_result(user, 0, 0)
    if is_new_user and context.args and context.args[0].startswith("ref_"):
        try:
            inviter_id = int(context.args[0][4:])
            if inviter_id != user.id:
                with sqlite3.connect(DB_PATH) as db:
                    already = db.execute("SELECT 1 FROM referrals WHERE referred_id=?", (user.id,)).fetchone()
                    inviter = db.execute("SELECT 1 FROM players WHERE user_id=?", (inviter_id,)).fetchone()
                    if not already and inviter:
                        db.execute("INSERT INTO referrals(referred_id, inviter_id, created_at) VALUES (?, ?, ?)",
                                   (user.id, inviter_id, int(time.time())))
                        db.execute("UPDATE players SET coins=coins+50 WHERE user_id=?", (inviter_id,))
                        await context.bot.send_message(inviter_id, "Yangi referal! +50 coin hisobingizga qo‘shildi.")
        except (ValueError, sqlite3.Error):
            log.exception("Referral processing failed")
    await update.message.reply_text(
        "🇰🇷 **KOREAN QUEST**\n"
        "TOPIK 1–6 · 5 915 ta so‘z\n"
        "O‘yinlar va Online Battle\n\n"
        "Pastdagi menyudan bo‘limni tanlang.",
        reply_markup=bottom_menu(),
        parse_mode="Markdown"
    )



async def referral_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    me = await context.bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{update.effective_user.id}"
    with sqlite3.connect(DB_PATH) as db:
        count = db.execute("SELECT COUNT(*) FROM referrals WHERE inviter_id=?", (update.effective_user.id,)).fetchone()[0]
    await update.message.reply_text(
        f"REFERAL DASTURI\n\nDo‘stingiz botga havolangiz orqali birinchi marta kirsa, sizga 50 coin beriladi.\n\n"
        f"Havola: {link}\nReferallar: {count}\nJami mukofot: {count * 50} coin"
    )


async def menu_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Asosiy menyu:", reply_markup=bottom_menu())


async def text_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_input(update, context):
        return
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT blocked FROM players WHERE user_id=?", (update.effective_user.id,)).fetchone()
        if row and row[0]:
            await update.message.reply_text("⛔ Botdan foydalanishingiz bloklangan.")
            return
        db.execute("UPDATE players SET last_seen=? WHERE user_id=?", (int(time.time()), update.effective_user.id))
    text = update.message.text
    if text == "🎮 O‘yinlar":
        await update.message.reply_text("O‘yin turini tanlang:", reply_markup=games_menu())
    elif text == "🏆 Reyting":
        await update.message.reply_text(leaderboard_text(), parse_mode="Markdown", reply_markup=bottom_menu())
    elif text == "📚 Darajalar":
        await update.message.reply_text("Darajani tanlang:", reply_markup=levels_menu())
    elif text == "❌ Bekor qilish":
        await cancel_game(update, context)
    elif text == "⚔️ Online Battle":
        await update.message.reply_text("⚔️ ONLINE BATTLE\nHaqiqiy o‘yinchilar bilan bellashing.", reply_markup=battle_menu())
    elif text == "👥 Referal":
        await referral_cmd(update, context)
    elif text == "🛡 Admin panel" and is_admin(update.effective_user.id):
        await admin_cmd(update, context)
    elif context.user_data.get("awaiting_battle_id"):
        context.user_data["awaiting_battle_id"] = False
        code = text.strip().lstrip("#")
        if not code.isdigit() or len(code) != 6:
            await update.message.reply_text("Battle ID 6 ta raqamdan iborat bo‘lishi kerak.")
        else:
            result = await join_room_by_code(update.effective_user.id, update.effective_user,
                                             update.effective_chat.id, code, context)
            await update.message.reply_text(result)
    elif text == "🌐 Tarjimon":
        await update.message.reply_text(
            "🇰🇷 Koreyscha so‘z yoki gapni yuboring:\n/tarjima 안녕하세요\n\n"
            "Tarjima MyMemory orqali olinadi. Google Tarjimon va Glosbe havolalari ham beriladi."
        )


async def cancel_game(update, context):
    if context.user_data.get("playing"):
        await finish_round(context, update.effective_chat.id, "❌ O‘yin bekor qilindi")
    else:
        await update.effective_message.reply_text("Hozir faol o‘yin yo‘q.", reply_markup=bottom_menu())


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("admin:"):
        if not is_admin(query.from_user.id):
            await query.answer("Ruxsat yo‘q", show_alert=True)
            return
        action = data.split(":", 1)[1]
        if action in ("give", "remove", "block", "unblock"):
            context.user_data["admin_action"] = action
            prompt = {"give": "Coin berish: ID MIQDOR. Masalan: 123456 100",
                      "remove": "Coin olish: ID MIQDOR. Masalan: 123456 100",
                      "block": "Bloklanadigan foydalanuvchi ID sini yuboring:",
                      "unblock": "Blokdan chiqariladigan ID ni yuboring:"}[action]
            await query.message.reply_text(prompt)
            return
        if action == "stats":
            body = admin_stats_text()
        elif action == "users":
            body = admin_users_text()
        elif action == "activity":
            body = admin_activity_text()
        elif action == "top":
            with sqlite3.connect(DB_PATH) as db:
                rows = db.execute("SELECT name,coins,correct FROM players ORDER BY coins DESC,correct DESC LIMIT 10").fetchall()
            body = "🏆 TOP 10\n\n" + ("\n".join(f"{i}. {n} — {c} coin · {k} to‘g‘ri" for i,(n,c,k) in enumerate(rows,1)) or "Hozircha foydalanuvchilar yo‘q.")
        else:
            body = "🛡 ADMIN PANEL\nBo‘limni tanlang:"
        await query.edit_message_text(body, reply_markup=admin_menu())
        return

    if data.startswith("battle:") or data.startswith("battleans:"):
        if await handle_battle_callback(query, context):
            return

    if data == "levels":
        await query.edit_message_text("Darajani tanlang:", reply_markup=levels_menu())
        return
    if data.startswith("level:"):
        selected = data.split(":", 1)[1]
        if selected == "book":
            await query.edit_message_text("속속 TOPIK kitobidan betni tanlang:", reply_markup=book_pages_menu())
        else:
            level = int(selected)
            if context.user_data.get("playing"):
                await finish_round(context, query.message.chat_id, "⏹ Daraja o‘zgartirildi")
            context.user_data["selected_level"] = level
            context.user_data.pop("selected_words", None)
            context.user_data["selected_source"] = f"TOPIK-{level}"
            await query.edit_message_text(
                f"✅ Daraja yangilandi: TOPIK-{level}\n\n"
                f"🎚 Qiyinlik: {level}/6\n"
                f"📚 {len(TOPIK_LEVELS[level])} ta so‘z\n"
                f"🪙 Har bir o‘yinda TOPIK-{level} uchun coin mukofoti {level} baravar.\n\n"
                "Savollar yangi darajaga moslandi.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📖 Lug‘atni ko‘rish", callback_data="level:list")],
                    [InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")]
                ])
            )
        return
    if data == "level:list":
        words = context.user_data.get("selected_words") or TOPIK_LEVELS.get(context.user_data.get("selected_level", 1), WORDS)
        source = context.user_data.get("selected_source", f"TOPIK-{context.user_data.get('selected_level', 1)}")
        body = "\n".join(f"{i+1}. {ko} — {uz}" for i, (ko, uz) in enumerate(words))
        await query.edit_message_text(f"📚 {source}\n\n{body}", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🎯 O‘ynash", callback_data="game:word")],
            [InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")]
        ]))
        return
    if data.startswith("page:"):
        page = int(data.split(":", 1)[1])
        context.user_data["selected_words"] = BOOK_PAGES[page]
        context.user_data["selected_level"] = 1
        context.user_data["selected_source"] = f"속속 TOPIK · {page}-bet"
        await query.edit_message_text(
            f"📖 속속 TOPIK · {page}-bet\n{len(BOOK_PAGES[page])} ta so‘z yuklandi.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎯 Shu betdan o‘ynash", callback_data="game:word")],
                [InlineKeyboardButton("📚 So‘zlarni ko‘rish", callback_data="book:list")],
                [InlineKeyboardButton("⬅️ Betlar", callback_data="level:book")]
            ])
        )
        return
    if data == "book:list":
        words = context.user_data.get("selected_words", BOOK_PAGES[1])
        source = context.user_data.get("selected_source", "속속 한국어")
        body = "\n".join(f"{i+1}. {ko} — {uz}" for i, (ko, uz) in enumerate(words))
        await query.edit_message_text(f"📖 {source}\n\n{body}", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🎯 O‘ynash", callback_data="game:word")],
            [InlineKeyboardButton("⬅️ Betlar", callback_data="level:book")]
        ]))
        return
    if data == "home":
        await query.edit_message_text("Asosiy menyu pastda joylashgan.")
        return
    if data == "cancel":
        if context.user_data.get("playing"):
            await finish_round(context, query.message.chat_id, "❌ O‘yin bekor qilindi")
            await query.edit_message_text("O‘yin to‘xtatildi.")
        else:
            await query.edit_message_text("Faol o‘yin yo‘q.", reply_markup=games_menu())
        return
    if data.startswith("learn:"):
        if data == "learn:alphabet":
            rows = [" ".join(ALPHABET[:14]), " ".join(ALPHABET[14:])]
            await query.edit_message_text(
                "🇰🇷 **HANGUL ALIFBOSI**\n\n" + "\n".join(rows) +
                "\n\nMisol: ㄱ + ㅏ = 가", reply_markup=learn_menu(),
                parse_mode="Markdown"
            )
        else:
            sample = random.sample(WORDS, min(10, len(WORDS)))
            body = "\n".join(f"{i + 1}. {ko} — {uz}" for i, (ko, uz) in enumerate(sample))
            await query.edit_message_text("📚 **10 TA SO‘Z**\n\n" + body,
                                          reply_markup=learn_menu(), parse_mode="Markdown")
        return
    if data.startswith("game:"):
        mode = data.split(":", 1)[1]
        if context.user_data.get("playing"):
            task = context.user_data.get("timer_task")
            if task:
                task.cancel()
        await start_round_from_query(query, context, mode)
        return
    if data.startswith("ans:"):
        if not context.user_data.get("playing"):
            await query.edit_message_text(
                "⏹ **O‘YIN FAOL EMAS**\nYangi o‘yin boshlash uchun menyuga qayting.",
                parse_mode="Markdown"
            )
            return
        if context.user_data.get("answer_pending"):
            return
        context.user_data["answer_pending"] = True
        chosen = data[4:]
        answer = context.user_data.get("answer")
        correct = chosen == answer
        if correct:
            context.user_data["round_score"] = context.user_data.get("round_score", 0) + 1
            mode = context.user_data.get("mode", "word")
            earned = GAME_REWARDS.get(mode, 1) * max(1, context.user_data.get("selected_level", 1))
            context.user_data["round_coins"] = context.user_data.get("round_coins", 0) + earned
            save_result(query.from_user, earned, 1)
            feedback = (
                "🟢 **To‘g‘ri!**\n"
                f"{context.user_data.get('current_word', '')} — {answer}\n"
                f"+{earned} coin · Ball: {context.user_data['round_score']}"
            )
        else:
            feedback = (
                "🔴 **Noto‘g‘ri.**\n"
                f"Siz: {chosen}\nTo‘g‘ri: **{answer}**\n"
                f"Ball: {context.user_data.get('round_score', 0)}"
            )
        await query.edit_message_text(feedback, parse_mode="Markdown")
        if context.user_data.get("mode") == "timed" and time.monotonic() >= context.user_data.get("deadline", 0):
            context.user_data["answer_pending"] = False
            await finish_round(context, query.message.chat_id, "⏰ Vaqt tugadi!")
            return
        await asyncio.sleep(0.75)
        if not context.user_data.get("playing"):
            context.user_data["answer_pending"] = False
            return
        context.user_data["answer_pending"] = False
        await send_question(query.message, context, context.user_data.get("mode", "word"))

async def start_round_from_query(query, context, mode):
    context.user_data["playing"] = True
    context.user_data["answer_pending"] = False
    context.user_data["mode"] = "translate" if mode == "translate" else mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["question_index"] = 0
    context.user_data["used_questions"] = set()
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, query.message.chat_id, context.user_data["round_id"])
        )
        await query.edit_message_text(
            f"⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +{GAME_REWARDS.get('timed', 5) * max(1, context.user_data.get('selected_level', 1))} coin.",
            parse_mode="Markdown"
        )
        await send_question(query.message, context, "word")
    else:
        await query.message.reply_text("Test boshlandi.")
        await send_question(query.message, context, context.user_data["mode"])


def _mymemory_request(text, source_lang, target_lang):
    params = urllib.parse.urlencode({
        "q": text,
        "langpair": f"{source_lang}|{target_lang}",
        "mt": "1"
    })
    url = "https://api.mymemory.translated.net/get?" + params
    request = urllib.request.Request(
        url, headers={"User-Agent": "KoreanGameBot/1.0"}
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        data = json.loads(response.read().decode("utf-8"))
    translated = data.get("responseData", {}).get("translatedText", "").strip()
    if data.get("responseStatus") != 200 or not translated:
        return ""
    if translated.lower() == text.lower():
        return ""
    return translated


def _translate_korean_to_uzbek(text):
    direct = _mymemory_request(text, "ko", "uz")
    if direct:
        return direct, "Koreyscha → o‘zbekcha"
    english = _mymemory_request(text, "ko", "en")
    if english:
        uzbek = _mymemory_request(english, "en", "uz")
        if uzbek:
            return uzbek, "Koreyscha → inglizcha → o‘zbekcha"
    return "", ""


async def translate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    source = " ".join(context.args).strip()
    if not source:
        await update.message.reply_text(
            "Tarjima qilinadigan koreyscha so‘zni yozing.\nMasalan: /tarjima 안녕하세요"
        )
        return
    if len(source) > 120:
        await update.message.reply_text("Matn 120 belgidan oshmasin.")
        return

    google_url = "https://translate.google.com/?sl=ko&tl=uz&text=" + urllib.parse.quote(source)
    glosbe_url = "https://glosbe.com/ko/uz/" + urllib.parse.quote(source)
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Google Tarjimon", url=google_url),
        InlineKeyboardButton("Glosbe lug‘ati", url=glosbe_url)
    ]])

    status = await update.message.reply_text("Tarjima qidirilmoqda…")
    try:
        translated, method = await asyncio.to_thread(
            _translate_korean_to_uzbek, source
        )
        if translated:
            await status.edit_text(
                f"🇰🇷 {source}\n🇺🇿 {translated}\n\n"
                f"Manba: MyMemory ({method})\n"
                "Avtomatik tarjima, ma’noni kontekst bilan tekshiring.",
                reply_markup=keyboard
            )
        else:
            await status.edit_text(
                f"🇰🇷 {source}\n\nMyMemory bu so‘z uchun ishonchli tarjima topmadi. "
                "Quyidagi lug‘atlardan tekshiring.",
                reply_markup=keyboard
            )
    except Exception:
        log.exception("Translation lookup failed")
        await status.edit_text(
            f"🇰🇷 {source}\n\nTarjima xizmati hozir javob bermayapti. "
            "Quyidagi manbalardan foydalaning.",
            reply_markup=keyboard
        )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = (
        "✦━━━━━━━━━━━━━━✦\n"
        "👥 **𝗥𝗘𝗙𝗘𝗥𝗔𝗟**\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "🔗 𝘚𝘩𝘢𝘹𝘴𝘪𝘺 𝘵𝘢𝘬𝘭𝘪𝘧 𝘩𝘢𝘷𝘰𝘭𝘢𝘴𝘪\n"
        "🪙 𝘏𝘢𝘳 𝘣𝘪𝘳 𝘺𝘢𝘯𝘨𝘪 𝘳𝘦𝘧𝘦𝘳𝘢𝘭 𝘶𝘤𝘩𝘶𝘯 **+𝟱𝟬 𝗰𝗼𝗶𝗻**\n"
        "📊 𝘙𝘦𝘧𝘦𝘳𝘢𝘭𝘭𝘢𝘳 𝘴𝘰𝘯𝘪𝘯𝘪 𝘬𝘰‘𝘳𝘪𝘴𝘩\n\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "🏆 **𝗥𝗘𝗬𝗧𝗜𝗡𝗚**\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "🥇 𝘛𝘖𝘗-𝟣𝟢 𝘰‘𝘺𝘪𝘯𝘤𝘩𝘪\n"
        "📈 𝘊𝘰𝘪𝘯 𝘷𝘢 𝘵𝘰‘𝘨‘𝘳𝘪 𝘫𝘢𝘷𝘰𝘣𝘭𝘢𝘳 𝘴𝘵𝘢𝘵𝘪𝘴𝘵𝘪𝘬𝘢𝘴𝘪\n\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "🛡 **𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟**\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "👤 𝘑𝘢𝘮𝘪 𝘧𝘰𝘺𝘥𝘢𝘭𝘢𝘯𝘶𝘷𝘤𝘩𝘪𝘭𝘢𝘳 𝘴𝘰𝘯𝘪\n"
        "🆕 𝘠𝘢𝘯𝘨𝘪 𝘲𝘰‘𝘴𝘩𝘪𝘭𝘨𝘢𝘯𝘭𝘢𝘳 𝘴𝘵𝘢𝘵𝘪𝘴𝘵𝘪𝘬𝘢𝘴𝘪\n"
        "📅 𝘍𝘰𝘺𝘥𝘢𝘭𝘢𝘯𝘶𝘷𝘤𝘩𝘪 𝘲𝘰‘𝘴𝘩𝘪𝘭𝘨𝘢𝘯 𝘴𝘢𝘯𝘢\n"
        "🕒 𝘖𝘹𝘪𝘳𝘨𝘪 𝘬𝘪𝘳𝘪𝘴𝘩 𝘷𝘢𝘲𝘵𝘪\n"
        "⚡ 𝟤𝟦 𝘴𝘰𝘢𝘵 / 𝟩 𝘬𝘶𝘯 / 𝟥𝟢 𝘬𝘶𝘯𝘭𝘪𝘬 𝘧𝘢𝘰𝘭𝘭𝘪𝘬\n"
        "🎁 𝘍𝘰𝘺𝘥𝘢𝘭𝘢𝘯𝘶𝘷𝘤𝘩𝘪𝘨𝘢 𝘤𝘰𝘪𝘯 𝘣𝘦𝘳𝘪𝘴𝘩\n"
        "🚫 𝘍𝘰𝘺𝘥𝘢𝘭𝘢𝘯𝘶𝘷𝘤𝘩𝘪𝘯𝘪 𝘣𝘭𝘰𝘬𝘭𝘢𝘴𝘩\n"
        "✅ 𝘉𝘭𝘰𝘬𝘥𝘢𝘯 𝘤𝘩𝘪𝘲𝘢𝘳𝘪𝘴𝘩\n"
        "🏅 𝘛𝘖𝘗-𝟣𝟢 𝘰‘𝘺𝘪𝘯𝘤𝘩𝘪𝘭𝘢𝘳\n"
        "💰 𝘑𝘢𝘮𝘪 𝘤𝘰𝘪𝘯 𝘷𝘢 𝘵𝘰‘𝘨‘𝘳𝘪 𝘫𝘢𝘷𝘰𝘣𝘭𝘢𝘳 𝘴𝘵𝘢𝘵𝘪𝘴𝘵𝘪𝘬𝘢𝘴𝘪\n\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "⚙️ **𝗕𝗢𝗦𝗛𝗤𝗔𝗥𝗨𝗩**\n"
        "✦━━━━━━━━━━━━━━✦\n"
        "▶️ /start  📋 /menu  ❓ /help"
    )
    await update.message.reply_text(message, parse_mode="Markdown")


from battle import battle_menu, handle_battle_callback, cancel_battle, join_room_by_code, configure as configure_battle
configure_battle(TOPIK_LEVELS, save_result, DB_PATH)


async def battle_cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cancel_battle(update, context)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing")
    init_db()
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("menu", menu_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("tarjima", translate_cmd))
    app.add_handler(CommandHandler("battle_cancel", battle_cancel_cmd))
    app.add_handler(CommandHandler("referral", referral_cmd))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(PollAnswerHandler(handle_poll_answer))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_menu))

    external_url = os.getenv("RENDER_EXTERNAL_URL")
    if external_url:
        port = int(os.getenv("PORT", "10000"))
        webhook_url = f"{external_url.rstrip('/')}/{token}"
        app.run_webhook(
            listen="0.0.0.0", port=port, url_path=token,
            webhook_url=webhook_url, drop_pending_updates=True
        )
    else:
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
