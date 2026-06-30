#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AXIS Logistics — Telegram-бот калькулятор доставки UAE → Russia (RU / EN).

Запуск:
    pip install "python-telegram-bot==21.6"
    export BOT_TOKEN="..."        # токен от @BotFather
    python main.py
"""

import os
import math
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ConversationHandler, ContextTypes, filters,
)

# ════════════════════════════════════════════════════════════════════
#  НАСТРОЙКИ И ТАРИФЫ
# ════════════════════════════════════════════════════════════════════
BOT_TOKEN = os.environ.get("BOT_TOKEN", "ВСТАВЬТЕ_ТОКЕН_СЮДА")
MANAGER_USERNAME = os.environ.get("MANAGER_USERNAME", "AlexCargoDubai")  # без @
MANAGER_PHONE    = os.environ.get("MANAGER_PHONE", "+971 52 320 7581")

WAREHOUSE_FEE = 25        # складская обработка, USD
AED_RATE      = 3.6725    # курс AED → USD
AIR_DIVISOR   = 167       # объёмный делитель авиа, кг/м³

DAYS = {"air": "3–5", "container": "35", "ltl": "25–30"}

# Авиа под ключ — ставка USD/кг по категории
CONT_VOL_RATE = 600
CONT_MIN_VOL  = 300
CONT_MIN_HEAVY= 100
CONT_THRESHOLD= 167
CONT_WEIGHT_TIERS = [(0, 3.75), (100, 3.30), (300, 3.00), (500, 2.80), (1000, 2.50)]

# Белый фрахт LTL
LTL_THRESHOLD = 300
LTL_VOL_TIERS = [(0, 420), (5, 350), (15, 315), (25, 280), (35, 245)]
LTL_DENS_TIERS= [(300, 1.40), (400, 1.25), (500, 1.15)]
LTL_MAX_VOL   = 45

# Доп. расходы (origin): (ru, en, сумма, валюта)
DOP = [("JAFZA/DWC", "JAFZA/DWC", 200, "AED"),
       ("ТОО", "TOO", 280, "AED"),
       ("Админ. сбор", "Admin fee", 150, "USD")]

# Забор груза по городам: (ru, en, до 3 т AED, свыше 3 т AED)
PICKUP_THRESHOLD_KG = 3000
PICKUP_CITIES = [
    ("Дубай",    "Dubai",     400, 600),
    ("Шарджа",   "Sharjah",   500, 700),
    ("Аджман",   "Ajman",     600, 800),
    ("Абу-Даби", "Abu Dhabi", 500, 700),
    ("Фуджейра", "Fujairah",  800, 1000),
]

# Категории авиа: (ru, en, USD/кг)
CATEGORIES = [
    ("Автозапчасти", "Auto parts", 15),
    ("БУ автозапчасти", "Used auto parts", 18),
    ("Лодочные моторы", "Boat motors", 15),
    ("Запчасти на спецтехнику", "Special equipment parts", 15),
    ("Запчасти для лодок и кораблей", "Boat & ship parts", 15),
    ("Парашютное оборудование", "Parachute equipment", 20),
    ("Фотоаппараты Kodak и фотопленка", "Kodak cameras & film", 25),
    ("Игровые диски и приставки (PSP, XBOX)", "Game discs & consoles (PSP, XBOX)", 22),
    ("Аудиосистемы не ELI", "Audio systems (non-ELI)", 25),
    ("Спорттовары", "Sporting goods", 21),
    ("Одежда", "Clothing", 21),
    ("Сумки", "Bags", 24),
    ("Чехлы для телефонов", "Phone cases", 22),
    ("Синтетические масла (не DG)", "Synthetic oils (non-DG)", 22),
    ("Пустые коробки от часов", "Empty watch boxes", 22),
    ("Лазеры промышленные", "Industrial lasers", 25),
    ("Дисплеи для телефонов", "Phone displays", 25),
    ("Камеры и видеооборудование не ELI", "Cameras & video equipment (non-ELI)", 25),
    ("Телевизоры", "TVs", 22),
    ("Картриджи для принтеров", "Printer cartridges", 19),
    ("Солнцезащитные очки", "Sunglasses", 25),
    ("Омниподы", "Omnipods", 17),
    ("Мониторы", "Monitors", 22),
    ("Материнские платы", "Motherboards", 26),
    ("Мед./стоматолог. оборудование", "Medical/dental equipment", 35),
    ("Карты памяти SSD, HDD, RAM", "Memory: SSD, HDD, RAM", 30),
    ("Процессоры", "CPUs", 40),
    ("Объективы/линзы к фотоаппаратам", "Camera lenses", 40),
    ("Ручки и канцелярия", "Pens & stationery", 25),
    ("Dyson фены не ELI", "Dyson hair dryers (non-ELI)", 25),
    ("Гармины, эхолоты не ELI", "Garmin, fish finders (non-ELI)", 30),
    ("Ткани", "Fabrics", 21),
    ("Лампы и светильники не ELI", "Lamps & lighting (non-ELI)", 19),
    ("Книги", "Books", 15),
    ("Микрофонный кабель", "Microphone cable", 25),
    ("Сетевое оборудование", "Network equipment", 30),
    ("Швейная фурнитура", "Sewing accessories", 20),
    ("Лезвия для бритья", "Razor blades", 22),
    ("Пудра", "Powder", 35),
    ("Запчасти для часов", "Watch parts", 40),
    ("Двигатели в сборе и б/у", "Engines (assembled & used)", 20),
    ("Экспонометр для фотосъёмки", "Light meter (photo)", 40),
    ("Блок питания", "Power supply", 25),
    ("Клавиатура, мышь (не Apple)", "Keyboard, mouse (non-Apple)", 25),
    ("Осциллограф", "Oscilloscope", 30),
    ("Концертное оборудование", "Concert equipment", 30),
    ("Пудра Ponds", "Ponds powder", 35),
    ("Экспонометр (замер вспышки)", "Light/flash meter", 40),
    ("Лезвия Gillette", "Gillette blades", 22),
    ("IT оборудование", "IT equipment", 40),
    ("Криптокошельки и флэшки", "Crypto wallets & USB drives", 40),
    ("Мини-ПК/десктопы без АКБ", "Mini PCs/desktops (no battery)", 40),
    ("Видеокарты", "Graphics cards", 40),
    ("Интернет-оборудование (свитчи)", "Internet equipment (switches)", 40),
    ("Игрушки, машинки", "Toys, toy cars", 25),
    ("Пакеты полиэтиленовые", "Plastic bags", 25),
]
DEFAULT_AIR_RATE = 15

# ════════════════════════════════════════════════════════════════════
#  ТЕКСТЫ (RU / EN)
# ════════════════════════════════════════════════════════════════════
T = {
 "ru": {
   "welcome": "<b>AXIS Logistics</b> — калькулятор доставки {route}\n\nУзнайте стоимость за 30 секунд: введите вес и объём груза, выберите категорию — и получите цены по всем способам доставки.\n\nНажмите кнопку ниже 👇",
   "route": "ОАЭ → Россия",
   "btn_calc": "🚀 Рассчитать стоимость",
   "btn_lang": "🌐 English",
   "ask_weight": "⚖️ Введите вес груза (брутто) в килограммах, например 1200:",
   "err_weight": "Не понял вес. Введите число, например 1200:",
   "ask_volume": "📦 Теперь введите объём груза в м³, например 4:",
   "err_volume": "Не понял объём. Введите число, например 4 или 0.8:",
   "ask_category": "🏷 Выберите категорию груза (для авиа):",
   "ask_pickup": "🚚 Нужно ли <b>забрать груз</b> со склада отправителя в ОАЭ?",
   "pickup_yes": "✅ Да, нужен забор груза",
   "pickup_no": "➡️ Нет, привезу сам",
   "ask_city": "🏙 Откуда забрать груз? Выберите город:",
   "city_back": "⬅️ Без забора",
   "btn_manager": "📞 Написать менеджеру · оформить заявку",
   "btn_new": "🔄 Новый расчёт",
   "cancel": "Отменено. /start — начать заново.",
   "r_title": "📊 Расчёт доставки · {route}",
   "r_cargo": "Груз: <b>{w} кг</b> · <b>{v} м³</b> · плотность {d} кг/м³",
   "r_cat": "Категория: <b>{cat}</b> · расч. вес авиа {charge} кг",
   "r_pickup": "Забор груза: <b>{city}</b> — {aed} AED (~{usd} $)",
   "r_quote": "по запросу",
   "r_days": "дн",
   "r_best": "💡 Самый выгодный: <b>{name} — {price} $</b>",
   "r_wh": "ℹ️ В ценах учтена складская обработка 25 $",
   "r_wh_pickup": ", забор груза включён",
   "r_white": "Белый фрахт — до СВХ, без таможни в РФ (платит получатель).",
   "r_dop": "Доп. расходы белого фрахта (origin): {doplist}.",
   "r_approx": "Цены ориентировочные; точная — после замеров.",
   "m_air": "✈️ Авиа под ключ",
   "m_turnkey": "🔑 Сборная фура «под ключ»",
   "m_white": "🚚 Белый фрахт · LTL",
 },
 "en": {
   "welcome": "<b>AXIS Logistics</b> — shipping calculator {route}\n\nGet a quote in 30 seconds: enter the cargo weight and volume, pick a category — and see prices for all shipping methods.\n\nTap the button below 👇",
   "route": "UAE → Russia",
   "btn_calc": "🚀 Calculate shipping cost",
   "btn_lang": "🌐 Русский",
   "ask_weight": "⚖️ Enter the cargo gross weight in kg, e.g. 1200:",
   "err_weight": "I didn't get the weight. Enter a number, e.g. 1200:",
   "ask_volume": "📦 Now enter the cargo volume in m³, e.g. 4:",
   "err_volume": "I didn't get the volume. Enter a number, e.g. 4 or 0.8:",
   "ask_category": "🏷 Choose the cargo category (for air):",
   "ask_pickup": "🚚 Do you need <b>cargo pickup</b> from the shipper's location in the UAE?",
   "pickup_yes": "✅ Yes, need pickup",
   "pickup_no": "➡️ No, I'll bring it myself",
   "ask_city": "🏙 Where to pick up the cargo? Choose a city:",
   "city_back": "⬅️ No pickup",
   "btn_manager": "📞 Message the manager · place an order",
   "btn_new": "🔄 New calculation",
   "cancel": "Cancelled. /start to begin again.",
   "r_title": "📊 Shipping quote · {route}",
   "r_cargo": "Cargo: <b>{w} kg</b> · <b>{v} m³</b> · density {d} kg/m³",
   "r_cat": "Category: <b>{cat}</b> · chargeable air weight {charge} kg",
   "r_pickup": "Pickup: <b>{city}</b> — {aed} AED (~{usd} $)",
   "r_quote": "on request",
   "r_days": "days",
   "r_best": "💡 Best value: <b>{name} — {price} $</b>",
   "r_wh": "ℹ️ Prices include warehouse handling 25 $",
   "r_wh_pickup": ", pickup included",
   "r_white": "Road freight — to bonded warehouse; customs in Russia paid by consignee.",
   "r_dop": "Origin extras (road freight): {doplist}.",
   "r_approx": "Prices are indicative; final after actual measurement.",
   "m_air": "✈️ Air (turnkey)",
   "m_turnkey": "🔑 Consolidated truck (turnkey)",
   "m_white": "🚚 Road freight · LTL",
 },
}

def lang_of(ctx):
    return ctx.user_data.get("lang", "ru")

# ════════════════════════════════════════════════════════════════════
#  РАСЧЁТ
# ════════════════════════════════════════════════════════════════════
def tier(value, tiers):
    rate = tiers[0][1]
    for thr, r in tiers:
        if value >= thr:
            rate = r
    return rate

def calc_air(weight, volume, cat_rate):
    chargeable = max(weight, volume * AIR_DIVISOR)
    return chargeable * cat_rate + WAREHOUSE_FEE, chargeable

def calc_container(weight, volume):
    density = weight / volume if volume > 0 else 1e9
    if volume > 0 and density < CONT_THRESHOLD:
        base = max(volume * CONT_VOL_RATE, CONT_MIN_VOL)
    else:
        base = max(weight * tier(weight, CONT_WEIGHT_TIERS), CONT_MIN_HEAVY)
    return base + WAREHOUSE_FEE

def calc_ltl(weight, volume):
    if volume <= 0:
        return None
    density = weight / volume
    if density < LTL_THRESHOLD:
        base = volume * tier(volume, LTL_VOL_TIERS)
    else:
        base = weight * tier(density, LTL_DENS_TIERS)
    return base + WAREHOUSE_FEE

def pickup_aed(city_tuple, weight):
    _, _, low, high = city_tuple
    return low if weight <= PICKUP_THRESHOLD_KG else high

def money(x):
    return f"{x:,.0f}".replace(",", " ")

# ════════════════════════════════════════════════════════════════════
#  РЕЗУЛЬТАТ
# ════════════════════════════════════════════════════════════════════
def build_result(lang, weight, volume, cat_name, cat_rate,
                 pickup_city=None, pickup_cost_aed=0, pickup_cost_usd=0):
    tr = T[lang]
    density = weight / volume if volume > 0 else 0
    air, charge = calc_air(weight, volume, cat_rate)
    cont = calc_container(weight, volume)
    ltl = calc_ltl(weight, volume)
    air += pickup_cost_usd
    cont += pickup_cost_usd
    if ltl is not None:
        ltl += pickup_cost_usd

    options = [
        (tr["m_air"], air, DAYS["air"]),
        (tr["m_turnkey"], cont, DAYS["container"]),
        (tr["m_white"], ltl, DAYS["ltl"]),
    ]
    valid = [o for o in options if o[1] is not None]
    best = min(valid, key=lambda o: o[1]) if valid else None

    lines = [
        f"<b>{tr['r_title'].format(route=tr['route'])}</b>",
        tr["r_cargo"].format(w=f"{weight:g}", v=f"{volume:g}", d=f"{density:.0f}"),
        tr["r_cat"].format(cat=cat_name, charge=money(charge)),
    ]
    if pickup_city:
        lines.append(tr["r_pickup"].format(city=pickup_city,
                     aed=f"{pickup_cost_aed:g}", usd=money(pickup_cost_usd)))
    lines.append("")
    for name, price, days in options:
        if price is None:
            lines.append(f"<b>{name}</b> — {tr['r_quote']}")
            continue
        mark = "  ✅" if best and price == best[1] else ""
        lines.append(f"<b>{name}</b> — <b>{money(price)} $</b>  · ~{days} {tr['r_days']}{mark}")

    if best:
        lines += ["", tr["r_best"].format(name=best[0], price=money(best[1]))]

    i = 0 if lang == "ru" else 1
    doplist = " · ".join(
        f"{d[i]} ~{money(d[2] / AED_RATE if d[3] == 'AED' else d[2])} $" for d in DOP)
    lines += [
        "",
        tr["r_wh"] + (tr["r_wh_pickup"] if pickup_city else "") + ".",
        tr["r_white"],
        tr["r_dop"].format(doplist=doplist),
        tr["r_approx"],
    ]
    return "\n".join(lines)

# ════════════════════════════════════════════════════════════════════
#  TELEGRAM
# ════════════════════════════════════════════════════════════════════
WEIGHT, VOLUME, CATEGORY, PICKUP = range(4)
PAGE_SIZE = 8
logging.basicConfig(level=logging.INFO)

def kb_lang():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🇷🇺 RUS", callback_data="lang_ru"),
        InlineKeyboardButton("🇬🇧 ENG", callback_data="lang_en"),
    ]])

def kb_start(lang):
    other = "en" if lang == "ru" else "ru"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(T[lang]["btn_calc"], callback_data="calc_start")],
        [InlineKeyboardButton(T[lang]["btn_lang"], callback_data=f"lang_{other}")],
    ])

def kb_categories(lang, page=0):
    total = math.ceil(len(CATEGORIES) / PAGE_SIZE)
    page = page % total
    idx = 0 if lang == "ru" else 1
    rows = []
    for i in range(page * PAGE_SIZE, min((page + 1) * PAGE_SIZE, len(CATEGORIES))):
        rows.append([InlineKeyboardButton(CATEGORIES[i][idx], callback_data=f"cat_pick_{i}")])
    rows.append([
        InlineKeyboardButton("◀", callback_data=f"cat_page_{page-1}"),
        InlineKeyboardButton(f"{page+1}/{total}", callback_data="noop"),
        InlineKeyboardButton("▶", callback_data=f"cat_page_{page+1}"),
    ])
    return InlineKeyboardMarkup(rows)

def kb_pickup_ask(lang):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(T[lang]["pickup_yes"], callback_data="pickup_yes")],
        [InlineKeyboardButton(T[lang]["pickup_no"], callback_data="pickup_no")],
    ])

def kb_cities(lang):
    idx = 0 if lang == "ru" else 1
    rows = [[InlineKeyboardButton(c[idx], callback_data=f"city_{i}")] for i, c in enumerate(PICKUP_CITIES)]
    rows.append([InlineKeyboardButton(T[lang]["city_back"], callback_data="pickup_no")])
    return InlineKeyboardMarkup(rows)

def kb_after(lang):
    rows = []
    if MANAGER_USERNAME and MANAGER_USERNAME != "your_username":
        rows.append([InlineKeyboardButton(T[lang]["btn_manager"], url=f"https://t.me/{MANAGER_USERNAME}")])
    rows.append([InlineKeyboardButton(T[lang]["btn_new"], callback_data="calc_start")])
    return InlineKeyboardMarkup(rows)

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if "lang" not in ctx.user_data:
        code = (update.effective_user.language_code or "ru").lower()
        ctx.user_data["lang"] = "en" if code.startswith("en") else "ru"
    await update.message.reply_text("Выберите язык / Choose your language:", reply_markup=kb_lang())

async def cmd_language(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Выберите язык / Choose your language:", reply_markup=kb_lang())

async def set_lang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    ctx.user_data["lang"] = "en" if q.data == "lang_en" else "ru"
    lang = ctx.user_data["lang"]
    await q.edit_message_text(T[lang]["welcome"].format(route=T[lang]["route"]),
                              parse_mode="HTML", reply_markup=kb_start(lang))

async def ask_weight(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(ctx)
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(T[lang]["ask_weight"])
    else:
        await update.message.reply_text(T[lang]["ask_weight"])
    return WEIGHT

def parse_num(text):
    try:
        v = float(text.replace(",", ".").replace(" ", ""))
        return v if v > 0 else None
    except ValueError:
        return None

async def got_weight(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(ctx)
    v = parse_num(update.message.text)
    if v is None:
        await update.message.reply_text(T[lang]["err_weight"])
        return WEIGHT
    ctx.user_data["weight"] = v
    await update.message.reply_text(T[lang]["ask_volume"])
    return VOLUME

async def got_volume(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(ctx)
    v = parse_num(update.message.text)
    if v is None:
        await update.message.reply_text(T[lang]["err_volume"])
        return VOLUME
    ctx.user_data["volume"] = v
    await update.message.reply_html(T[lang]["ask_category"], reply_markup=kb_categories(lang, 0))
    return CATEGORY

async def cat_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    await q.answer()
    lang = lang_of(ctx)
    if data.startswith("cat_page_"):
        page = int(data.split("_")[-1])
        await q.edit_message_reply_markup(reply_markup=kb_categories(lang, page))
        return CATEGORY
    ctx.user_data["cat_idx"] = int(data.split("_")[-1])
    await q.edit_message_text(T[lang]["ask_pickup"], parse_mode="HTML", reply_markup=kb_pickup_ask(lang))
    return PICKUP

async def pickup_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    await q.answer()
    lang = lang_of(ctx)
    weight = ctx.user_data.get("weight", 0)
    volume = ctx.user_data.get("volume", 0)
    idx = ctx.user_data.get("cat_idx", 0)
    cat_ru, cat_en, cat_rate = CATEGORIES[idx]
    cat_name = cat_ru if lang == "ru" else cat_en

    if data == "pickup_yes":
        await q.edit_message_text(T[lang]["ask_city"], reply_markup=kb_cities(lang))
        return PICKUP

    if data == "pickup_no":
        result = build_result(lang, weight, volume, cat_name, cat_rate)
    else:  # city_i
        ci = int(data.split("_")[-1])
        city = PICKUP_CITIES[ci]
        city_name = city[0] if lang == "ru" else city[1]
        aed = pickup_aed(city, weight)
        result = build_result(lang, weight, volume, cat_name, cat_rate,
                              pickup_city=city_name, pickup_cost_aed=aed, pickup_cost_usd=aed / AED_RATE)
    await q.edit_message_text(result, parse_mode="HTML", reply_markup=kb_after(lang))
    return ConversationHandler.END

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(T[lang_of(ctx)]["cancel"])
    return ConversationHandler.END

async def noop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()

def main():
    if BOT_TOKEN == "ВСТАВЬТЕ_ТОКЕН_СЮДА":
        raise SystemExit("Укажите токен бота в переменной BOT_TOKEN (от @BotFather).")

    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    app = Application.builder().token(BOT_TOKEN).concurrent_updates(True).build()

    conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(ask_weight, pattern="^calc_start$"),
            CommandHandler("calc", ask_weight),
        ],
        states={
            WEIGHT:   [MessageHandler(filters.TEXT & ~filters.COMMAND, got_weight)],
            VOLUME:   [MessageHandler(filters.TEXT & ~filters.COMMAND, got_volume)],
            CATEGORY: [CallbackQueryHandler(cat_callback, pattern="^cat_")],
            PICKUP:   [CallbackQueryHandler(pickup_callback, pattern="^(pickup_|city_)")],
        },
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start)],
        allow_reentry=True,
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("language", cmd_language))
    app.add_handler(CallbackQueryHandler(set_lang, pattern="^lang_(ru|en)$"))
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(noop, pattern="^noop$"))
    print("Бот запущен. Ctrl+C для остановки.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
