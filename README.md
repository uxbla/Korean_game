# Korean Game Telegram Bot

Telegram bot for learning Korean in Uzbek.

## Features
- So‘zni top, Juftini top, Bo‘sh joyni to‘ldir
- To‘g‘ri tarjima, Xatoni top, Tezkor test
- Hangul alifbosi va 10 ta kunlik so‘z

## Run locally
1. Install Python 3.10+.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set the `TELEGRAM_BOT_TOKEN` environment variable.
4. Run: `python bot.py`.

## Deploy on Render
Create a new **Background Worker** from this repository. Build command: `pip install -r requirements.txt`. Start command: `python bot.py`. Add environment variable `TELEGRAM_BOT_TOKEN` with the token from BotFather. Never commit the token to GitHub.
