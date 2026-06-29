#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AXIS Logistics — Telegram-бот калькулятор доставки Дубай → Москва.
Клиент сам вводит вес, объём, категорию и получает цены по всем способам.

Запуск:
    pip install "python-telegram-bot==21.6"
    export BOT_TOKEN="123456:ABC..."   # токен от @BotFather
    python telegram_cargo_bot.py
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
#  НАСТРОЙКИ И ТАРИФЫ  (правьте здесь)
# ════════════════════════════════════════════════════════════════════
BOT_TOKEN = os.environ.get("BOT_TOKEN", "ВСТАВЬТЕ_ТОКЕН_СЮДА")

MANAGER_USERNAME = os.environ.get("MANAGER_USERNAME", "AlexCargoDubai")  # без @
MANAGER_PHONE    = os.environ.get("MANAGER_PHONE", "+971 52 320 7581")
ROUTE_TITLE      = "Дубай → Москва"

WAREHOUSE_FEE = 25        # складская обработка, USD (во всех ценах)
AED_RATE      = 3.6725    # курс AED → USD
AIR_DIVISOR   = 167       # объёмный делитель авиа, кг/м³

# Сроки доставки, дней
DAYS = {"air": "3–5", "container": "35", "ltl": "25–30", "ftl": "22–25"}

# Сборная фура «под ключ»
CONT_VOL_RATE = 600       # USD/м³ для объёмного груза
CONT_MIN_VOL  = 300       # минимум за объёмный, USD
CONT_MIN_HEAVY= 100       # минимум за тяжёлый, USD
CONT_THRESHOLD= 167       # плотность: объёмный если меньше
CONT_WEIGHT_TIERS = [(0, 3.75), (100, 3.30), (300, 3.00), (500, 2.80), (1000, 2.50)]

# Белый фрахт · LTL (сборный)
LTL_THRESHOLD = 300       # плотность: сборный если меньше
LTL_VOL_TIERS = [(0, 420), (5, 350), (15, 315), (25, 280), (35, 245)]
LTL_DENS_TIERS= [(300, 1.40), (400, 1.25), (500, 1.15)]
LTL_MAX_VOL   = 45        # выше — индивидуальный расчёт

# Белый фрахт · FTL (фура)
FTL_PRICE  = 12500        # USD за фуру
FTL_VOL    = 90           # вместимость, м³
FTL_WEIGHT = 20000        # грузоподъёмность, кг

# Доп. расходы белого фрахта (origin) — показываем справочно
DOP = {"JAFZA / DWC (до 3 т)": (200, "AED"),
       "ТОО (free zone)":      (280, "AED"),
       "Административный сбор": (150, "USD")}

# Забор груза по городам ОАЭ: (до 3 т, свыше 3 т) в AED
PICKUP_THRESHOLD_KG = 3000
PICKUP_RATES = {
    "Дубай":    (400, 600),
    "Шарджа":   (500, 700),
    "Аджман":   (600, 800),
    "Абу-Даби": (500, 700),
    "Фуджейра": (800, 1000),
}
PICKUP_CITIES = list(PICKUP_RATES.keys())

def pickup_aed(city, weight):
    low, high = PICKUP_RATES[city]
    return low if weight <= PICKUP_THRESHOLD_KG else high


# Авиа карго / экспресс — ставка USD/кг по категории
CATEGORIES = [
    ("Автозапчасти", 15), ("БУ автозапчасти", 18), ("Лодочные моторы", 15),
    ("Запчасти на спецтехнику", 15), ("Запчасти для лодок и кораблей", 15),
    ("Парашютное оборудование", 20), ("Фотоаппараты Kodak и фотопленка", 25),
    ("Игровые диски и приставки (PSP, XBOX)", 22), ("Аудиосистемы не ELI", 25),
    ("Спорттовары", 21), ("Одежда", 21), ("Сумки", 24), ("Чехлы для телефонов", 22),
    ("Синтетические масла (не DG)", 22), ("Пустые коробки от часов", 22),
    ("Лазеры промышленные", 25), ("Дисплеи для телефонов", 25),
    ("Камеры и видеооборудование не ELI", 25), ("Телевизоры", 22),
    ("Картриджи для принтеров", 19), ("Солнцезащитные очки", 25), ("Омниподы", 17),
    ("Мониторы", 22), ("Материнские платы", 26),
    ("Мед./стоматолог. оборудование", 35), ("Карты памяти SSD, HDD, RAM", 30),
    ("Процессоры", 40), ("Объективы/линзы к фотоаппаратам", 40),
    ("Ручки и канцелярия", 25), ("Dyson фены не ELI", 25),
    ("Гармины, эхолоты не ELI", 30), ("Ткани", 21), ("Лампы и светильники не ELI", 19),
    ("Книги", 15), ("Микрофонный кабель", 25), ("Сетевое оборудование", 30),
    ("Швейная фурнитура", 20), ("Лезвия для бритья", 22), ("Пудра", 35),
    ("Запчасти для часов", 40), ("Двигатели в сборе и б/у", 20),
    ("Экспонометр для фотосъёмки", 40), ("Блок питания", 25),
    ("Клавиатура, мышь (не Apple)", 25), ("Осциллограф", 30),
    ("Концертное оборудование", 30), ("Пудра Ponds", 35),
    ("Экспонометр (замер вспышки)", 40), ("Лезвия Gillette", 22),
    ("IT оборудование", 40), ("Криптокошельки и флэшки", 40),
    ("Мини-ПК/десктопы без АКБ", 40), ("Видеокарты", 40),
    ("Интернет-оборудование (свитчи)", 40), ("Игрушки, машинки", 25),
    ("Пакеты полиэтиленовые", 25),
]
DEFAULT_AIR_RATE = 15     # если категория пропущена

# ════════════════════════════════════════════════════════════════════
#  РАСЧЁТ
# ════════════════════════════════════════════════════════════════════
def tier(value, tiers):
    """Возвращает ставку: последний порог, который <= value."""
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
        basis = f"объёмный · {volume:g} м³"
    else:
        rate = tier(weight, CONT_WEIGHT_TIERS)
        base = max(weight * rate, CONT_MIN_HEAVY)
        basis = f"тяжёлый · {weight:g} кг × {rate:g}"
    return base + WAREHOUSE_FEE, basis

def calc_ltl(weight, volume, dop=0.0):
    if volume <= 0:
        return None, "нужен объём"
    density = weight / volume
    if density < LTL_THRESHOLD:
        rate = tier(volume, LTL_VOL_TIERS)
        base = volume * rate
        basis = f"сборный · {volume:g} м³ × {rate:g}"
        if volume > LTL_MAX_VOL:
            basis += " ⚠ >45 м³"
    else:
        rate = tier(density, LTL_DENS_TIERS)
        base = weight * rate
        basis = f"тяжёлый · {weight:g} кг × {rate:g}"
    return base + WAREHOUSE_FEE + dop, basis

def calc_ftl(weight, volume, dop=0.0):
    trucks = max(1, math.ceil(volume / FTL_VOL), math.ceil(weight / FTL_WEIGHT))
    return trucks * FTL_PRICE + WAREHOUSE_FEE + dop, f"{trucks} фур × {FTL_PRICE:,}".replace(",", " ")

def money(x):
    return f"{x:,.0f}".replace(",", " ")

# ════════════════════════════════════════════════════════════════════
#  ТЕКСТ РЕЗУЛЬТАТА
# ════════════════════════════════════════════════════════════════════
def build_result(weight, volume, cat_name, cat_rate, pickup_city=None, pickup_cost_aed=0, pickup_cost_usd=0):
    density = weight / volume if volume > 0 else 0
    air, charge = calc_air(weight, volume, cat_rate)
    cont, cont_b = calc_container(weight, volume)
    ltl, ltl_b = calc_ltl(weight, volume)
    # забор груза добавляется ко всем способам
    air += pickup_cost_usd
    cont += pickup_cost_usd
    if ltl is not None:
        ltl += pickup_cost_usd

    options = [
        ("✈️", "Авиа карго / экспресс", air, f"{money(charge)} кг × {cat_rate:g} $/кг", DAYS["air"]),
        ("🔑", "Сборная фура «под ключ»", cont, cont_b, DAYS["container"]),
        ("🚚", "Белый фрахт · LTL", ltl, ltl_b, DAYS["ltl"]),
    ]
    valid = [o for o in options if o[2] is not None]
    best = min(valid, key=lambda o: o[2]) if valid else None

    lines = [
        f"<b>📊 Расчёт доставки · {ROUTE_TITLE}</b>",
        f"Груз: <b>{weight:g} кг</b> · <b>{volume:g} м³</b> · плотность {density:.0f} кг/м³",
        f"Категория: <b>{cat_name}</b> · расч. вес авиа {money(charge)} кг",
    ]
    if pickup_city:
        lines.append(f"Забор груза: <b>{pickup_city}</b> — {pickup_cost_aed:g} AED (~{money(pickup_cost_usd)} $)")
    lines.append("")
    for icon, name, price, basis, days in options:
        if price is None:
            lines.append(f"{icon} <b>{name}</b> — по запросу")
            continue
        mark = "  ✅" if best and price == best[2] else ""
        lines.append(f"{icon} <b>{name}</b> — <b>{money(price)} $</b>  · ~{days} дн{mark}")

    if best:
        lines += ["", f"💡 Самый выгодный: <b>{best[1]} — {money(best[2])} $</b>"]

    doplist = " · ".join(
        f"{k.split(' (')[0].split(' · ')[0]} ~{money(v/AED_RATE if u=='AED' else v)} $"
        for k, (v, u) in DOP.items())
    lines += [
        "",
        "ℹ️ В ценах учтена складская обработка 25 $" + (", забор груза включён" if pickup_city else "") + ".",
        "Белый фрахт — до СВХ, без таможни в РФ (платит получатель).",
        f"Доп. расходы белого фрахта (origin): {doplist}.",
        "Цены ориентировочные; точная — после замеров.",
    ]
    return "\n".join(lines)

# ════════════════════════════════════════════════════════════════════
#  TELEGRAM
# ════════════════════════════════════════════════════════════════════
WEIGHT, VOLUME, CATEGORY, PICKUP = range(4)
PAGE_SIZE = 8
logging.basicConfig(level=logging.INFO)

def kb_start():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🚀 Рассчитать стоимость", callback_data="calc_start")]])

def kb_categories(page=0):
    total = math.ceil(len(CATEGORIES) / PAGE_SIZE)
    page = page % total
    rows = []
    for i in range(page * PAGE_SIZE, min((page + 1) * PAGE_SIZE, len(CATEGORIES))):
        name = CATEGORIES[i][0]
        rows.append([InlineKeyboardButton(name, callback_data=f"cat_pick_{i}")])
    nav = [
        InlineKeyboardButton("◀", callback_data=f"cat_page_{page-1}"),
        InlineKeyboardButton(f"{page+1}/{total}", callback_data="noop"),
        InlineKeyboardButton("▶", callback_data=f"cat_page_{page+1}"),
    ]
    rows.append(nav)
    return InlineKeyboardMarkup(rows)

def kb_after():
    rows = []
    if MANAGER_USERNAME and MANAGER_USERNAME != "your_username":
        rows.append([InlineKeyboardButton("📞 Написать менеджеру · оформить заявку",
                                          url=f"https://t.me/{MANAGER_USERNAME}")])
    rows.append([InlineKeyboardButton("🔄 Новый расчёт", callback_data="calc_start")])
    return InlineKeyboardMarkup(rows)

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        f"<b>AXIS Logistics</b> — калькулятор доставки {ROUTE_TITLE}\n\n"
        "Узнайте стоимость за 30 секунд: введите вес и объём груза, "
        "выберите категорию — и получите цены по всем способам доставки.\n\n"
        "Нажмите кнопку ниже 👇"
    )
    if update.message:
        await update.message.reply_html(text, reply_markup=kb_start())
    else:
        await update.callback_query.message.reply_html(text, reply_markup=kb_start())

async def ask_weight(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text("⚖️ Введите вес груза (брутто) в килограммах, например 1200:")
    else:
        await update.message.reply_text("⚖️ Введите вес груза (брутто) в килограммах, например 1200:")
    return WEIGHT

def parse_num(text):
    try:
        v = float(text.replace(",", ".").replace(" ", ""))
        return v if v > 0 else None
    except ValueError:
        return None

async def got_weight(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = parse_num(update.message.text)
    if v is None:
        await update.message.reply_text("Не понял вес. Введите число, например 1200:")
        return WEIGHT
    ctx.user_data["weight"] = v
    await update.message.reply_text("📦 Теперь введите объём груза в м³, например 4:")
    return VOLUME

async def got_volume(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    v = parse_num(update.message.text)
    if v is None:
        await update.message.reply_text("Не понял объём. Введите число, например 4 или 0.8:")
        return VOLUME
    ctx.user_data["volume"] = v
    await update.message.reply_html(
        "🏷 Выберите категорию груза (для авиа) — листайте кнопками, "
        "или пропустите, если не уверены:",
        reply_markup=kb_categories(0))
    return CATEGORY

def kb_pickup_ask():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Да, нужен забор груза", callback_data="pickup_yes")],
        [InlineKeyboardButton("➡️ Нет, привезу сам", callback_data="pickup_no")],
    ])

def kb_cities():
    rows = [[InlineKeyboardButton(city, callback_data=f"city_{i}")] for i, city in enumerate(PICKUP_CITIES)]
    rows.append([InlineKeyboardButton("⬅️ Без забора", callback_data="pickup_no")])
    return InlineKeyboardMarkup(rows)

async def cat_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    await q.answer()
    if data.startswith("cat_page_"):
        page = int(data.split("_")[-1])
        await q.edit_message_reply_markup(reply_markup=kb_categories(page))
        return CATEGORY
    if data == "cat_skip":
        cat_name, cat_rate = "Стандарт", DEFAULT_AIR_RATE
    else:  # cat_pick_i
        i = int(data.split("_")[-1])
        cat_name, cat_rate = CATEGORIES[i]
    ctx.user_data["cat_name"] = cat_name
    ctx.user_data["cat_rate"] = cat_rate
    await q.edit_message_text(
        "🚚 Нужно ли <b>забрать груз</b> со склада отправителя в ОАЭ?",
        parse_mode="HTML", reply_markup=kb_pickup_ask())
    return PICKUP

async def pickup_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data
    await q.answer()
    weight = ctx.user_data.get("weight", 0)
    volume = ctx.user_data.get("volume", 0)
    cat_name = ctx.user_data.get("cat_name", "Стандарт")
    cat_rate = ctx.user_data.get("cat_rate", DEFAULT_AIR_RATE)

    if data == "pickup_yes":
        await q.edit_message_text("🏙 Откуда забрать груз? Выберите город:", reply_markup=kb_cities())
        return PICKUP

    if data == "pickup_no":
        result = build_result(weight, volume, cat_name, cat_rate)
    else:  # city_i
        i = int(data.split("_")[-1])
        city = PICKUP_CITIES[i]
        aed = pickup_aed(city, weight)
        result = build_result(weight, volume, cat_name, cat_rate,
                              pickup_city=city, pickup_cost_aed=aed, pickup_cost_usd=aed / AED_RATE)
    await q.edit_message_text(result, parse_mode="HTML", reply_markup=kb_after())
    return ConversationHandler.END

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено. /start — начать заново.")
    return ConversationHandler.END

async def noop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()

def main():
    if BOT_TOKEN == "ВСТАВЬТЕ_ТОКЕН_СЮДА":
        raise SystemExit("Укажите токен бота в переменной BOT_TOKEN (от @BotFather).")

    # Для новых версий Python (3.13 / 3.14) — создаём event loop вручную,
    # иначе run_polling падает с "There is no current event loop".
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
    app.add_handler(conv)
    app.add_handler(CallbackQueryHandler(noop, pattern="^noop$"))
    print("Бот запущен. Ctrl+C для остановки.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
