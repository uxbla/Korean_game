import os
import random
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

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
ALPHABET = ["ㄱ", "ㄴ", "ㄷ", "ㄹ", "ㅁ", "ㅂ", "ㅅ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
            "ㅏ", "ㅑ", "ㅓ", "ㅕ", "ㅗ", "ㅛ", "ㅜ", "ㅠ", "ㅡ", "ㅣ"]

def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 So‘zni top", callback_data="game:word"),
         InlineKeyboardButton("🧩 Juftini top", callback_data="game:match")],
        [InlineKeyboardButton("✍️ Bo‘sh joyni to‘ldir", callback_data="game:blank"),
         InlineKeyboardButton("🌐 To‘g‘ri tarjima", callback_data="game:translate")],
        [InlineKeyboardButton("🔎 Xatoni top", callback_data="game:typo"),
         InlineKeyboardButton("⚡ Tezkor test", callback_data="game:quick")],
        [InlineKeyboardButton("한글 Alifbo", callback_data="learn:alphabet"),
         InlineKeyboardButton("📚 10 ta kunlik so‘z", callback_data="learn:words")],
    ])

def question(context, mode):
    if mode in ("word", "match", "quick"):
        ko, uz = random.choice(WORDS)
        options = {uz}
        while len(options) < 4:
            options.add(random.choice(WORDS)[1])
        choices = list(options)
        random.shuffle(choices)
        prompt = f"🇰🇷 **{ko}** so‘zining ma’nosi nima?"
        answer = uz
    elif mode == "blank":
        ko, uz = random.choice(WORDS)
        prompt = f"Bo‘sh joyni to‘ldiring:\n\n🇰🇷 {ko[0]}___\n\nMa’nosi: {uz}"
        answer = ko
        choices = []
    elif mode == "translate":
        ko, uz = random.choice(SENTENCES)
        prompt = f"Quyidagi gap tarjimasini tanlang:\n\n🇰🇷 **{ko}**"
        choices = [uz] + [x[1] for x in random.sample([s for s in SENTENCES if s[1] != uz], 3)]
        random.shuffle(choices)
        answer = uz
    else:
        ko, uz = random.choice(WORDS)
        wrong = ko[:-1] + random.choice(["ㅏ", "ㅓ", "ㅗ", "ㅜ"]) if len(ko) > 1 else ko + "ㅏ"
        prompt = f"Qaysi biri to‘g‘ri yozilgan?\n\n🇰🇷 **{ko}**"
        choices = [ko, wrong]
        random.shuffle(choices)
        answer = ko
    context.user_data["answer"] = answer
    context.user_data["mode"] = mode
    if choices:
        keyboard = [[InlineKeyboardButton(c, callback_data=f"ans:{c}")] for c in choices]
    else:
        keyboard = [[InlineKeyboardButton("Javobni ko‘rsatish", callback_data=f"ans:{answer}")]]
    return prompt, InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🇰🇷 **KOREYS TILI O‘YINLARI**\n\nSo‘z yodlang, Hangulni o‘rganing va TOPIK I ga tayyorlaning.\nO‘yinlardan birini tanlang:",
        reply_markup=menu(), parse_mode="Markdown"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Botni boshlash: /start\nMenyu: /menu")

async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data == "learn:alphabet":
        rows = [" ".join(ALPHABET[:14]), " ".join(ALPHABET[14:])]
        await q.edit_message_text("🇰🇷 **HANGUL ALIFBOSI**\n\n" + "\n".join(rows) +
                                  "\n\nUndosh va unlilarni birlashtirib bo‘g‘in tuziladi. Masalan: ㄱ + ㅏ = 가",
                                  reply_markup=menu(), parse_mode="Markdown")
        return
    if data == "learn:words":
        sample = random.sample(WORDS, 10)
        text = "📚 **BUGUNGI 10 TA SO‘Z**\n\n" + "\n".join(f"{i+1}. {ko} — {uz}" for i, (ko, uz) in enumerate(sample))
        await q.edit_message_text(text, reply_markup=menu(), parse_mode="Markdown")
        return
    if data.startswith("game:"):
        mode = data.split(":")[1]
        prompt, kb = question(context, mode)
        await q.edit_message_text(prompt, reply_markup=kb, parse_mode="Markdown")
        return
    if data.startswith("ans:"):
        chosen = data[4:]
        answer = context.user_data.get("answer")
        if answer is None:
            await q.edit_message_text("Savol muddati tugadi. /start ni bosing.", reply_markup=menu())
        elif chosen == answer:
            context.user_data["score"] = context.user_data.get("score", 0) + 1
            await q.edit_message_text(f"✅ To‘g‘ri!\n\nBall: {context.user_data['score']}", reply_markup=menu())
        else:
            await q.edit_message_text(f"❌ To‘g‘ri javob: **{answer}**", reply_markup=menu(), parse_mode="Markdown")
        context.user_data.pop("answer", None)

async def menu_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("O‘yin turini tanlang:", reply_markup=menu())

def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("menu", menu_cmd))
    app.add_handler(CallbackQueryHandler(callbacks))
    log.info("Korean learning bot started")

    # Render Free Web Service uses HTTPS webhooks; local runs can use polling.
    external_url = os.getenv("RENDER_EXTERNAL_URL")
    if external_url:
        port = int(os.getenv("PORT", "10000"))
        webhook_url = f"{external_url.rstrip('/')}/{token}"
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=token,
            webhook_url=webhook_url,
            drop_pending_updates=True,
        )
    else:
        app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
