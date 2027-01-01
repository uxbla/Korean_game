import asyncio
import random
import time
import sqlite3
import os

DB_PATH = os.getenv("DB_PATH", "korean_game.db")
TOPIK_LEVELS = {}
save_result = None


def configure(levels, saver, db_path):
    global TOPIK_LEVELS, save_result, DB_PATH
    TOPIK_LEVELS = levels
    save_result = saver
    DB_PATH = db_path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

QUEUES = {}
MATCHES = {}
USER_MATCH = {}
ROOMS = {}
USER_ROOM = {}
LOCK = asyncio.Lock()


def battle_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚔️ 1:1", callback_data="battle:mode:1"),
         InlineKeyboardButton("🛡 2:2", callback_data="battle:mode:2")],
        [InlineKeyboardButton("➕ Battle yaratish", callback_data="battle:create")],
        [InlineKeyboardButton("🔎 ID orqali qidirish", callback_data="battle:find")],
        [InlineKeyboardButton("🏆 Mening reytingim", callback_data="battle:myrank"),
         InlineKeyboardButton("🌍 Reyting TOP-1000", callback_data="battle:rank:0")]
    ])


def settings_menu(settings):
    level = settings.get("level", 0)
    count = settings.get("count", 10)
    seconds = settings.get("seconds", 15)
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Daraja: Avto" if level == 0 else f"Daraja: TOPIK-{level}", callback_data="battle:level")],
        [InlineKeyboardButton(f"Savollar: {count}", callback_data="battle:count")],
        [InlineKeyboardButton(f"Vaqt: {seconds} soniya", callback_data="battle:seconds")],
        [InlineKeyboardButton("🔎 Raqib/jamoa qidirish", callback_data="battle:join")],
        [InlineKeyboardButton("⬅️ Battle menyusi", callback_data="battle:home")]
    ])


def question_for(level):
    actual = random.randint(1, 6) if level == 0 else level
    pool = TOPIK_LEVELS[actual]
    ko, uz = random.choice(pool)
    options = [uz]
    options += random.sample(list({x[1] for x in pool if x[1] != uz}), 3)
    random.shuffle(options)
    return ko, uz, options, actual


async def show_question(match, context):
    match["index"] += 1
    match["answers"] = {}
    match["question"] = question_for(match["settings"]["level"])
    ko, answer, options, actual = match["question"]
    match["actual_level"] = actual
    idx = match["index"]
    labels = ["①", "②", "③", "④"]
    rows = [[InlineKeyboardButton(f"{labels[i]}  {v}", callback_data=f"battleans:{match['id']}:{idx}:{i}")]
            for i, v in enumerate(options)]
    text = (
        f"⚔️ **Online Battle** · {idx}/{match['settings']['count']}\n"
        f"TOPIK-{actual} · {match['settings']['seconds']} soniya\n"
        f"🇰🇷 **{ko}**\n"
        f"🇺🇿 Ma’nosini tanlang"
    )
    keyboard = InlineKeyboardMarkup(rows)
    for uid in match["players"]:
        try:
            await context.bot.send_chat_action(chat_id=uid, action="typing")
            await context.bot.send_message(uid, text, reply_markup=keyboard, parse_mode="Markdown")
        except Exception:
            match["answers"][uid] = None
    old = match.get("timer")
    if old:
        old.cancel()
    match["timer"] = asyncio.create_task(question_timeout(match["id"], idx, context))


async def question_timeout(match_id, idx, context):
    await asyncio.sleep(MATCHES.get(match_id, {}).get("settings", {}).get("seconds", 15))
    async with LOCK:
        match = MATCHES.get(match_id)
        if not match or match["index"] != idx:
            return
        for uid in match["players"]:
            match["answers"].setdefault(uid, False)
        await advance_or_finish(match, context)


async def advance_or_finish(match, context):
    if len(match["answers"]) < len(match["players"]):
        return
    if match["index"] >= match["settings"]["count"]:
        await finish_match(match, context)
    else:
        await show_question(match, context)


async def finish_match(match, context):
    timer = match.get("timer")
    if timer and timer is not asyncio.current_task():
        timer.cancel()
    blue = sum(match["scores"].get(uid, 0) for uid in match["teams"]["blue"])
    red = sum(match["scores"].get(uid, 0) for uid in match["teams"]["red"])
    if blue == red:
        result = "🤝 Durang!"
        winners = []
        losers = []
    else:
        winning = "blue" if blue > red else "red"
        losing = "red" if winning == "blue" else "blue"
        winners = match["teams"][winning]
        losers = match["teams"][losing]
        result = "🔵 Ko‘k jamoa g‘olib!" if winning == "blue" else "🔴 Qizil jamoa g‘olib!"
    for uid in match["players"]:
        won = uid in winners
        reward = 20 if won else (10 if not losers else 5)
        user = match["users"].get(uid)
        if user:
            save_result(user, reward, match["scores"].get(uid, 0))
        try:
            await context.bot.send_message(
                uid,
                f"🏁 **BATTLE YAKUNLANDI**\n{result}\n\n"
                f"🔵 Ko‘k: {blue} ball\n🔴 Qizil: {red} ball\n"
                f"👤 Sizning ballingiz: {match['scores'].get(uid, 0)}\n"
                f"🪙 Mukofot: +{reward} coin",
                parse_mode="Markdown",
                reply_markup=battle_menu()
            )
        except Exception:
            pass
        USER_MATCH.pop(uid, None)
    MATCHES.pop(match["id"], None)



async def join_room_by_code(uid, user, chat_id, code, context):
    code = str(code).strip().lstrip("#")
    async with LOCK:
        room = ROOMS.get(code)
        if not room:
            return "❌ Bunday Battle ID topilmadi."
        if uid in USER_MATCH or uid in USER_ROOM:
            return "Siz allaqachon battle yoki xona ichidasiz."
        if len(room["players"]) >= room["settings"]["mode"] * 2:
            return "Bu xona to‘lib bo‘lgan."
        room["players"].append({"uid": uid, "user": user, "chat_id": chat_id})
        USER_ROOM[uid] = code
        needed = room["settings"]["mode"] * 2
        if len(room["players"]) < needed:
            return f"Xonaga qo‘shildingiz: {len(room['players'])}/{needed}. ID: {code}"
        players = room["players"][:]
        settings = dict(room["settings"])
        ROOMS.pop(code, None)
        for p in players:
            USER_ROOM.pop(p["uid"], None)
        mid = code
        teams = {"blue": [p["uid"] for p in players[:settings["mode"]]],
                 "red": [p["uid"] for p in players[settings["mode"]:]]}
        match = {"id": mid, "players": [p["uid"] for p in players],
                 "users": {p["uid"]: p["user"] for p in players},
                 "teams": teams, "scores": {p["uid"]: 0 for p in players},
                 "answers": {}, "index": 0, "settings": settings}
        MATCHES[mid] = match
        for p in players:
            USER_MATCH[p["uid"]] = mid
        await show_question(match, context)
        return f"⚔️ Battle #{mid} boshlandi!"


async def handle_battle_callback(query, context):
    data = query.data
    uid = query.from_user.id
    if data == "battle:create":
        settings = context.user_data.setdefault("battle_settings", {"level": 0, "count": 10, "seconds": 15, "mode": 1})
        async with LOCK:
            if uid in USER_MATCH or uid in USER_ROOM:
                await query.edit_message_text("Siz allaqachon battle yoki xona ichidasiz.")
                return True
            code = str(random.randint(100000, 999999))
            while code in ROOMS or code in MATCHES:
                code = str(random.randint(100000, 999999))
            ROOMS[code] = {"players": [{"uid": uid, "user": query.from_user, "chat_id": query.message.chat_id}], "settings": dict(settings)}
            USER_ROOM[uid] = code
        await query.edit_message_text(
            f"Battle xonasi yaratildi!\\nID: {code}\\nFormat: {settings['mode']}:{settings['mode']}\\n"
            f"Ishtirokchilar: 1/{settings['mode'] * 2}\\nID ni do‘stingizga yuboring.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Xonani yopish", callback_data=f"battle:close:{code}")]])
        )
        return True
    if data == "battle:find":
        context.user_data["awaiting_battle_id"] = True
        await query.edit_message_text("Battle ID raqamini yuboring (6 ta raqam).")
        return True
    if data.startswith("battle:close:"):
        code = data.rsplit(":", 1)[1]
        async with LOCK:
            room = ROOMS.get(code)
            if room and room["players"][0]["uid"] == uid:
                ROOMS.pop(code, None)
                USER_ROOM.pop(uid, None)
                msg = "Xona yopildi."
            else:
                msg = "Xonani yopib bo‘lmadi."
        await query.edit_message_text(msg, reply_markup=battle_menu())
        return True
    if data == "battle:home":
        await query.edit_message_text("⚔️ ONLINE BATTLE", reply_markup=battle_menu())
        return True
    if data == "battle:myrank":
        with sqlite3.connect(DB_PATH) as db:
            row = db.execute("SELECT coins FROM players WHERE user_id=?", (uid,)).fetchone()
            rank = db.execute("SELECT COUNT(*)+1 FROM players WHERE coins > ?", (row[0] if row else 0,)).fetchone()[0]
            total = db.execute("SELECT COUNT(*) FROM players").fetchone()[0]
        await query.edit_message_text(
            f"🏆 **Mening reytingim**\nO‘rin: {rank}/{total}\nCoin: {row[0] if row else 0}",
            reply_markup=battle_menu(), parse_mode="Markdown")
        return True
    if data.startswith("battle:rank:"):
        page = int(data.rsplit(":", 1)[1])
        with sqlite3.connect(DB_PATH) as db:
            rows = db.execute("SELECT name, coins FROM players ORDER BY coins DESC, correct DESC LIMIT 50 OFFSET ?", (page,)).fetchall()
            total = db.execute("SELECT COUNT(*) FROM players").fetchone()[0]
        start = page + 1
        body = "\n".join(f"{i+start}. {name[:24]} — {coins} coin" for i, (name, coins) in enumerate(rows))
        buttons = []
        if page + 50 < min(total, 1000):
            buttons.append(InlineKeyboardButton("Keyingi ➡️", callback_data=f"battle:rank:{page+50}"))
        if page > 0:
            buttons.append(InlineKeyboardButton("⬅️ Oldingi", callback_data=f"battle:rank:{max(0,page-50)}"))
        await query.edit_message_text("🌍 **REYTING**\n\n" + (body or "Hozircha bo‘sh."), reply_markup=InlineKeyboardMarkup([buttons] if buttons else [[InlineKeyboardButton("⬅️ Battle", callback_data="battle:home")]]), parse_mode="Markdown")
        return True
    if data.startswith("battle:mode:"):
        mode = int(data.rsplit(":", 1)[1])
        settings = context.user_data.setdefault("battle_settings", {"level": 0, "count": 10, "seconds": 15, "mode": mode})
        settings["mode"] = mode
        await query.edit_message_text("⚙️ **Battle sozlamalari**\nAvto daraja tanlansa, har savolda TOPIK 1–6 oralig‘idan avtomatik tanlanadi.", reply_markup=settings_menu(settings), parse_mode="Markdown")
        return True
    if data in ("battle:level", "battle:count", "battle:seconds"):
        settings = context.user_data.setdefault("battle_settings", {"level": 0, "count": 10, "seconds": 15, "mode": 1})
        if data == "battle:level":
            vals = [("Avtomatik", 0)] + [(f"TOPIK-{i}", i) for i in range(1, 7)]
            rows = [[InlineKeyboardButton(label, callback_data=f"battle:setlevel:{v}")] for label, v in vals]
        elif data == "battle:count":
            rows = [[InlineKeyboardButton(str(v), callback_data=f"battle:setcount:{v}") for v in (5, 10, 15, 20)]]
        else:
            rows = [[InlineKeyboardButton(f"{v} soniya", callback_data=f"battle:setseconds:{v}") for v in (10, 15, 20, 30)]]
        await query.edit_message_text("Tanlang:", reply_markup=InlineKeyboardMarkup(rows))
        return True
    if data.startswith(("battle:setlevel:", "battle:setcount:", "battle:setseconds:")):
        settings = context.user_data.setdefault("battle_settings", {"level": 0, "count": 10, "seconds": 15, "mode": 1})
        key, value = data.split(":")[1], int(data.rsplit(":", 1)[1])
        settings[{"setlevel":"level", "setcount":"count", "setseconds":"seconds"}[key]] = value
        await query.edit_message_text("✅ Sozlamalar yangilandi.", reply_markup=settings_menu(settings))
        return True
    if data == "battle:join":
        settings = context.user_data.setdefault("battle_settings", {"level": 0, "count": 10, "seconds": 15, "mode": 1})
        mode = settings["mode"]
        async with LOCK:
            if uid in USER_MATCH or uid in USER_ROOM or any(uid == item["uid"] for q in QUEUES.values() for item in q):
                await query.edit_message_text("Siz allaqachon navbatdasiz yoki battle ichidasiz.")
                return True
            key = (mode, settings["level"], settings["count"], settings["seconds"])
            queue = QUEUES.setdefault(key, [])
            queue.append({"uid": uid, "user": query.from_user, "chat_id": query.message.chat_id})
            needed = mode * 2
            if len(queue) < needed:
                await query.edit_message_text(f"🔎 Raqiblar qidirilmoqda…\nFormat: {mode}:{mode}\nNavbat: {len(queue)}/{needed}\nBekor qilish: /battle_cancel")
                return True
            players = queue[:needed]
            del queue[:needed]
            mid = str(time.time_ns())[-10:]
            teams = {"blue": [p["uid"] for p in players[:mode]], "red": [p["uid"] for p in players[mode:]]}
            match = {"id":mid,"players":[p["uid"] for p in players],"users":{p["uid"]:p["user"] for p in players},
                     "teams":teams,"scores":{p["uid"]:0 for p in players},"answers":{},"index":0,
                     "settings":dict(settings)}
            MATCHES[mid] = match
            for p in players:
                USER_MATCH[p["uid"]] = mid
                team = "🔵 Ko‘k" if p["uid"] in teams["blue"] else "🔴 Qizil"
                await context.bot.send_message(p["chat_id"], f"⚔️ Battle topildi! Sizning jamoangiz: {team}")
            await show_question(match, context)
        return True
    if data.startswith("battleans:"):
        parts = data.split(":")
        mid, idx, choice = parts[1], int(parts[2]), int(parts[3])
        async with LOCK:
            match = MATCHES.get(mid)
            if not match or match["index"] != idx or uid not in match["players"]:
                return True
            if uid in match["answers"]:
                return True
            correct = match["question"][1]
            options = match["question"][2]
            is_correct = 0 <= choice < len(options) and options[choice] == correct
            match["answers"][uid] = is_correct
            if is_correct:
                match["scores"][uid] += 1
                feedback = (
                    "🟢 **To‘g‘ri!**\n"
                    f"{match['question'][0]} — {correct}\n"
                    f"Ball: {match['scores'][uid]}"
                )
            else:
                feedback = (
                    "🔴 **Noto‘g‘ri.**\n"
                    f"{match['question'][0]}\nTo‘g‘ri: **{correct}**\n"
                    f"Ball: {match['scores'][uid]}"
                )
            try:
                await query.edit_message_text(feedback, parse_mode="Markdown")
            except Exception:
                pass
            if len(match["answers"]) == len(match["players"]):
                await advance_or_finish(match, context)
        return True
    return False


async def cancel_battle(update, context):
    uid = update.effective_user.id
    async with LOCK:
        for key, queue in list(QUEUES.items()):
            QUEUES[key] = [p for p in queue if p["uid"] != uid]
        room_code = USER_ROOM.pop(uid, None)
        if room_code:
            room = ROOMS.get(room_code)
            if room:
                room["players"] = [p for p in room["players"] if p["uid"] != uid]
                if not room["players"]:
                    ROOMS.pop(room_code, None)
        mid = USER_MATCH.get(uid)
        if mid:
            await update.effective_message.reply_text("Battle boshlanganidan keyin uni bekor qilib bo‘lmaydi.")
            return
    await update.effective_message.reply_text("Battle qidiruvi bekor qilindi.")
