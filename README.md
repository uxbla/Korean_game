# Korean Game Telegram Bot

O‘zbek tilida koreyscha so‘z yodlash uchun Telegram bot.

## Botni avtomatik ishga tushirish

Loyiha Render **Background Worker** sifatida ishlaydi. Worker doimiy polling jarayonini yuritadi; GitHub'ga yangi commit yuborilganda Render avtomatik deploy qiladi (autoDeploy yoqilgan bo‘lsa).

### Render sozlamalari

1. Render'da **New → Background Worker** orqali `uxbla/Korean_game` reposini ulang.
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `python bot.py`
4. **Environment** bo‘limida quyidagi qiymatlarni kiriting:
   - `TELEGRAM_BOT_TOKEN` — BotFather bergan bot tokeni (majburiy).
   - `GEMINI_API_KEY` — Gemini API kaliti (ixtiyoriy, kelajakdagi AI funksiyalari uchun; hozirgi bot kodida ishlatilmaydi).

Token va API kalitlarini GitHub kodiga yozmang. Ularni faqat Render Environment bo‘limiga kiriting.

## Lokal ishga tushirish

1. Python 3.10+ o‘rnating.
2. `pip install -r requirements.txt` buyrug‘ini bajaring.
3. `.env.example` faylidagi nomlardan foydalanib, muhit o‘zgaruvchilarini sozlang.
4. `python bot.py` buyrug‘ini bajaring.

## Buyruqlar

- `/start` — botni boshlash
- `/menu` — o‘yinlar menyusi
- `/help` — yordam
