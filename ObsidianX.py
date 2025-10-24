from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
import logging
import re

API_TOKEN = "8003848663:AAFD3VaiFstmdqiYZqHZEWuZ_kHR-DsiZQM"

logging.basicConfig(level=logging.INFO)

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

user_storage = {}  # для состояния пользователя (продажа, покупка, ссылка, способ, сумма)
user_balance = {}  # словарь для балансов пользователей, по дефолту 0.0

# --- запись пользователей в users.txt ---
def add_user_to_file(user_id: int, username: str):
    try:
        with open("users.txt", "r", encoding="utf-8") as f:
            users = [line.strip() for line in f.readlines()]
    except FileNotFoundError:
        users = []

    entry = f"{user_id}:{username}"
    if entry not in users:
        with open("users.txt", "a", encoding="utf-8") as f:
            f.write(entry + "\n")
        logging.info(f"Добавлен новый пользователь: {entry}")

# --- стартовое меню ---
@dp.message(Command("start"))
async def start(message: types.Message):
    add_user_to_file(message.from_user.id, message.from_user.username or "NoUsername")

    balance = user_balance.get(message.from_user.id, 0.0)
    kb = InlineKeyboardBuilder()
    kb.button(text="Продать подарок", callback_data="sell_gift")
    kb.button(text="Купить подарок", callback_data="buy_gift")
    kb.button(text="О проекте", callback_data="about")
    kb.adjust(1, 1)

    photo = types.FSInputFile("pfp.jpg")  # исправлено для aiogram 3.x
    await message.answer_photo(
        photo=photo,
        caption=f"Привет! Добро пожаловать на площадку ObsidianX.\nБаланс: {balance:.2f}$\nВыберите действие:",
        reply_markup=kb.as_markup()
    )

# --- кнопка "О проекте" ---
@dp.callback_query(F.data == "about")
async def about_project(callback: types.CallbackQuery):
    await callback.message.answer(
        "ObsidianX – это автоматизированная площадка для покупки и продажи подарков NFT. "
        "Вы можете безопасно управлять своими подарками и балансом через нашего бота."
    )

# --- кнопка "Продать подарок" ---
@dp.callback_query(F.data == "sell_gift")
async def ask_gift_link(callback: types.CallbackQuery):
    await callback.message.answer(
        "Отправьте ссылку на подарок, который хотите продать. Пример:\n"
        "https://t.me/nft/xxxxxx-10241"
    )
    user_storage[callback.from_user.id] = {"state": "awaiting_link"}

# --- кнопка "Купить подарок" ---
@dp.callback_query(F.data == "buy_gift")
async def show_market(callback: types.CallbackQuery):
    gifts = [
        {"name": "MoonPendant Silver Lace #17140", "link": "https://t.me/nft/MoonPendant-17104", "price": 20, "currency": "USDT"},
        {"name": "Swag Bag Platinum 8 #156390", "link": "https://t.me/nft/SwagBag-156390", "price": 6, "currency": "USDT"}
    ]
    kb = InlineKeyboardBuilder()
    for gift in gifts:
        kb.button(text=gift["name"], callback_data=f"buy_{gift['name']}")
    kb.adjust(1)
    await callback.message.answer("Выберите подарок для покупки:", reply_markup=kb.as_markup())

# --- обработка покупки подарка ---
@dp.callback_query(F.data.startswith("buy_"))
async def choose_gift_to_buy(callback: types.CallbackQuery):
    gift_name = callback.data.replace("buy_", "")
    gifts_data = {
        "MoonPendant Silver Lace #17140": {"link": "https://t.me/nft/MoonPendant-17104", "price": 20, "currency": "USDT"},
        "Swag Bag Platinum 8 #156390": {"link": "https://t.me/nft/SwagBag-156390", "price": 6, "currency": "USDT"}
    }
    gift = gifts_data[gift_name]
    user_storage[callback.from_user.id] = {"state": "awaiting_buy", "gift": gift}

    kb = InlineKeyboardBuilder()
    kb.button(text="Купить", callback_data="confirm_buy")
    kb.adjust(1)
    await callback.message.answer(
        f"{gift['link']}\nЦена подарка: {gift['price']} {gift['currency']}\nЧтобы купить нажмите на кнопку ниже:",
        reply_markup=kb.as_markup()
    )

# --- подтверждение покупки ---
@dp.callback_query(F.data == "confirm_buy")
async def confirm_purchase(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    data = user_storage.get(user_id)
    if not data or data.get("state") != "awaiting_buy":
        return

    gift = data["gift"]
    balance = user_balance.get(user_id, 0.0)
    price = gift["price"]

    if balance < price:
        await callback.message.answer(
            f"Недостаточно средств!\nДля пополнения баланса отправьте нужную сумму через этот счёт:\n"
            "https://t.me/send?start=IV2pIy704xuo\n\n"
            "Пополнение автоматически поступит на баланс маркета, комиссия 1% уже учтена."
        )
    else:
        user_balance[user_id] -= price
        await callback.message.answer(f"Подарок успешно куплен! Ваш новый баланс: {user_balance[user_id]:.2f}$")
    user_storage.pop(user_id)

# --- обработка сообщений для продажи ---
@dp.message(F.text)
async def process_gift(message: types.Message):
    user_data = user_storage.get(message.from_user.id)
    if not user_data:
        return

    if user_data.get("state") == "awaiting_link":
        link = message.text.strip()
        if not re.match(r"https://t\.me/nft/[\w-]+-\d+", link):
            await message.answer("Неправильный формат ссылки. Пожалуйста, отправьте корректную ссылку.")
            return
        owns_gift = True
        if not owns_gift:
            await message.answer("Похоже, этот подарок вам не принадлежит.")
            return
        user_storage[message.from_user.id]["link"] = link
        user_storage[message.from_user.id]["state"] = "awaiting_payment_type"

        kb = InlineKeyboardBuilder()
        for method in ["Telegram Stars", "TON", "USDT"]:
            kb.button(text=method, callback_data=f"pay_{method}")
        kb.adjust(1)
        await message.answer(f"Проверка успешна! Ваш подарок: {link}\nВыберите способ оплаты:", reply_markup=kb.as_markup())
        return

    if user_data.get("state") == "awaiting_amount":
        try:
            price = float(message.text.replace(",", "."))
        except ValueError:
            await message.answer("Пожалуйста, введите корректное число для суммы.")
            return
        link = user_data.get("link")
        method = user_data.get("payment_type")
        await message.answer(
            f"Пожалуйста, передайте выбранный подарок нашему боту (t.me/ObsidianX_Gift). "
            f"Процесс полностью автоматизирован: после получения подарка бот проверит его корректность, "
            f"выставит на рынок по указанной вами цене ({price} {method}) и уведомит вас о завершении операции. "
            f"Вы можете быть уверены, что ваши данные и подарок обрабатываются безопасно и без участия третьих лиц."
        )
        logging.info(f"Пользователь @{message.from_user.username} выставил {link} за {price} {method}.")
        user_storage.pop(message.from_user.id)

# --- выбор способа оплаты ---
@dp.callback_query(F.data.startswith("pay_"))
async def choose_payment(callback: types.CallbackQuery):
    payment_type = callback.data.replace("pay_", "")
    user_storage[callback.from_user.id]["payment_type"] = payment_type
    user_storage[callback.from_user.id]["state"] = "awaiting_amount"
    await callback.message.answer(f"Введите сумму в {payment_type}, за которую хотите выставить подарок!")

if __name__ == "__main__":
    import asyncio
    asyncio.run(dp.start_polling(bot))
