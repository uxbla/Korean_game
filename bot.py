import os
import random
import sqlite3
import logging
import asyncio
import time
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

DB_PATH = os.getenv("DB_PATH", "korean_game.db")
ROUND_SECONDS = 60

WORDS = [
    ("안녕하세요", "salom"), ("감사합니다", "rahmat"), ("사랑", "sevgi"),
    ("학교", "maktab"), ("친구", "do‘st"), ("물", "suv"),
    ("책", "kitob"), ("집", "uy"), ("음식", "ovqat"),
    ("오늘", "bugun"), ("내일", "ertaga"), ("가족", "oila"),
    ("시간", "vaqt"), ("사람", "odam"), ("공부", "o‘qish"),
    ("한국", "Koreya"), ("이름", "ism"), ("고양이", "mushuk"),
    ("강아지", "kuchuk"), ("학교", "maktab")
]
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
                correct INTEGER NOT NULL DEFAULT 0
            )
        """)


def save_result(user, coins=0, correct=0):
    name = user.full_name or user.username or str(user.id)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            INSERT INTO players(user_id, name, coins, correct)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name=excluded.name,
                coins=players.coins + excluded.coins,
                correct=players.correct + excluded.correct
        """, (user.id, name, coins, correct))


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


def bottom_menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("🎮 O‘yinlar"), KeyboardButton("🏆 Reyting")],
            [KeyboardButton("📚 O‘rganish"), KeyboardButton("❌ Bekor qilish")]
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


def learn_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("한글 Hangul alifbosi", callback_data="learn:alphabet")],
        [InlineKeyboardButton("📖 10 ta so‘z", callback_data="learn:words")],
        [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]
    ])


def make_question(context, mode):
    if mode == "translate":
        ko, uz = random.choice(SENTENCES)
        choices = [uz] + [item[1] for item in random.sample(
            [s for s in SENTENCES if s[1] != uz], 3
        )]
        answer = uz
        prompt = f"🇰🇷 **{ko}**\n\nTarjimasini tanlang:"
    else:
        ko, uz = random.choice(WORDS)
        choices = [uz] + random.sample(
            list({item[1] for item in WORDS if item[1] != uz}), 3
        )
        answer = uz
        prompt = f"🇰🇷 **{ko}**\n\nMa’nosini tanlang:"
    random.shuffle(choices)
    context.user_data["answer"] = answer
    buttons = [[InlineKeyboardButton(choice, callback_data=f"ans:{choice}")]
               for choice in choices]
    buttons.append([InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel")])
    return prompt, InlineKeyboardMarkup(buttons)


async def send_question(target, context, mode):
    prompt, keyboard = make_question(context, mode)
    await target.reply_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


async def start_round(update, context, mode):
    context.user_data["playing"] = True
    context.user_data["mode"] = mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    round_id = context.user_data["round_id"]
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, update.effective_chat.id, round_id)
        )
        await update.effective_message.reply_text(
            "⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +2 coin.",
            parse_mode="Markdown"
        )
    await send_question(update.effective_message, context, mode)


async def finish_timer(context, chat_id, round_id):
    await asyncio.sleep(ROUND_SECONDS)
    if context.user_data.get("playing") and context.user_data.get("round_id") == round_id:
        await finish_round(context, chat_id, "⏰ Vaqt tugadi!")


async def finish_round(context, chat_id, heading="⏹ O‘yin yakunlandi"):
    context.user_data["playing"] = False
    task = context.user_data.get("timer_task")
    if task and task is not asyncio.current_task():
        task.cancel()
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
    await update.message.reply_text(
        "🇰🇷 **KOREYS TILI GAME**\n\nTOPIK I so‘zlarini o‘yin orqali o‘rganing. "
        "O‘yinlar cheksiz davom etadi, istalgan payt bekor qilishingiz mumkin.",
        reply_markup=bottom_menu(),
        parse_mode="Markdown"
    )


async def menu_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Asosiy menyu:", reply_markup=bottom_menu())


async def text_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🎮 O‘yinlar":
        await update.message.reply_text("O‘yin turini tanlang:", reply_markup=games_menu())
    elif text == "🏆 Reyting":
        await update.message.reply_text(leaderboard_text(), parse_mode="Markdown", reply_markup=bottom_menu())
    elif text == "📚 O‘rganish":
        await update.message.reply_text("O‘rganish bo‘limi:", reply_markup=learn_menu())
    elif text == "❌ Bekor qilish":
        await cancel_game(update, context)


async def cancel_game(update, context):
    if context.user_data.get("playing"):
        await finish_round(context, update.effective_chat.id, "❌ O‘yin bekor qilindi")
    else:
        await update.effective_message.reply_text("Hozir faol o‘yin yo‘q.", reply_markup=bottom_menu())


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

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
            await query.edit_message_text("O‘yin faol emas. Menyudan yangi o‘yin boshlang.")
            return
        chosen = data[4:]
        answer = context.user_data.get("answer")
        if chosen == answer:
            context.user_data["round_score"] = context.user_data.get("round_score", 0) + 1
            earned = 2 if context.user_data.get("mode") == "timed" else 1
            context.user_data["round_coins"] = context.user_data.get("round_coins", 0) + earned
            save_result(query.from_user, earned, 1)
            await query.answer(f"To‘g‘ri! +{earned} coin", show_alert=False)
        else:
            await query.answer(f"To‘g‘ri javob: {answer}", show_alert=True)
        if context.user_data.get("mode") == "timed" and time.monotonic() >= context.user_data.get("deadline", 0):
            await finish_round(context, query.message.chat_id, "⏰ Vaqt tugadi!")
            return
        prompt, keyboard = make_question(context, context.user_data.get("mode", "word"))
        await query.edit_message_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


async def start_round_from_query(query, context, mode):
    context.user_data["playing"] = True
    context.user_data["mode"] = "translate" if mode == "translate" else mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, query.message.chat_id, context.user_data["round_id"])
        )
        await query.edit_message_text("⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +2 coin.",
                                      parse_mode="Markdown")
        await query.message.reply_text("Birinchi savol:")
        prompt, keyboard = make_question(context, "word")
    else:
        prompt, keyboard = make_question(context, context.user_data["mode"])
    await query.message.reply_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — botni boshlash\n/menu — menyu\n\nO‘yin davomida pastdagi Bekor qilish tugmasini bosing."
    )


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing")
    init_db()
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(callbacks))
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
