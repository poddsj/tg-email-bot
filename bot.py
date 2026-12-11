from __future__ import annotations

import asyncio
import random
import time
from datetime import datetime, timedelta
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BOT_TOKEN = "9150227614:AAHSzCAj2iKmU3FoT8BISYmoQqY_ponFx58"

# ID пользователей, которым разрешён доступ (узнать можно у @userinfobot)
ALLOWED_USER_IDS: set[int] = {
    8237087185,
    8009647409
}

TOTAL_EMAILS = 65000
MIN_MINUTES = 45
MAX_MINUTES = 60
UPDATE_INTERVAL = 2.0  # секунд между апдейтами сообщения

bot = Bot(BOT_TOKEN)
dp = Dispatcher()


class State:
    def __init__(self) -> None:
        self.running: bool = False
        self.sent: float = 0.0
        self.total: int = TOTAL_EMAILS
        self.started_at: Optional[datetime] = None
        self.finish_at: Optional[datetime] = None
        self.rate: float = 0.0
        # chat_id -> message_id всех сообщений, которые надо обновлять
        self.messages: dict[int, int] = {}
        self.task: Optional[asyncio.Task] = None


state = State()


def is_allowed(user_id: int) -> bool:
    return user_id in ALLOWED_USER_IDS


def build_text() -> str:
    if not state.running and state.sent == 0:
        return "Готов к запуску. Нажмите кнопку ниже."

    if state.running and state.finish_at:
        remaining = state.finish_at - datetime.now()
        rem_sec = max(0, int(remaining.total_seconds()))
        mins, secs = divmod(rem_sec, 60)
        return (
            "📨 <b>mail sending</b>\n\n"
            f"sent: <b>{int(state.sent)}/{state.total}</b>\n"
            f"speed: <b>~{state.rate:.1f}</b> letters/second\n"
            f"approximate time: <b>~{mins} minute {secs} second</b>"
        )

    return (
        "✅ <b>succesfull</b>\n\n"
        f"sended: <b>{int(state.sent)}/{state.total}</b>"
    )


def build_keyboard() -> Optional[InlineKeyboardMarkup]:
    if state.running:
        return None  # пока идёт отправка — кнопки нет
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🚀 launch", callback_data="launch")]]
    )


async def broadcast() -> None:
    """Редактирует одно и то же сообщение у всех разрешённых пользователей."""
    text = build_text()
    kb = build_keyboard()
    dead: list[int] = []
    for chat_id, message_id in list(state.messages.items()):
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=kb,
                parse_mode="HTML",
            )
        except Exception:
            dead.append(chat_id)
    for chat_id in dead:
        state.messages.pop(chat_id, None)


async def sending_worker() -> None:
    state.running = True
    state.sent = 0.0
    state.started_at = datetime.now()

    # Случайный целевой интервал — от 45 до 60 минут
    target_seconds = random.uniform(MIN_MINUTES * 60, MAX_MINUTES * 60)
    state.finish_at = state.started_at + timedelta(seconds=target_seconds)

    # Первое сообщение: 0/65000, ~45 мин, «стартовая» скорость
    state.rate = (state.total / target_seconds) * random.uniform(0.85, 1.15)
    await broadcast()

    last = time.monotonic()
    while state.sent < state.total:
        await asyncio.sleep(UPDATE_INTERVAL)
        now = time.monotonic()
        dt = now - last
        last = now

        remaining_count = state.total - state.sent
        remaining_time = (state.finish_at - datetime.now()).total_seconds()

        if remaining_count <= 0 or remaining_time <= 0:
            state.sent = state.total
            break

        # Базовая скорость — такая, чтобы успеть закончить точно в дедлайн.
        base_rate = remaining_count / remaining_time

        # Колебания ±40% вокруг базовой скорости
        actual_rate = base_rate * random.uniform(0.6, 1.4)

        # Иногда — всплеск в 1.5–2.2 раза
        if random.random() < 0.10:
            actual_rate *= random.uniform(1.5, 2.2)

        state.rate = actual_rate
        state.sent = min(state.total, state.sent + actual_rate * dt)

        await broadcast()

    # Финал
    state.sent = state.total
    state.rate = 0.0
    state.running = False
    await broadcast()


@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    if not is_allowed(message.from_user.id):
        await message.answer("⛔ У вас нет доступа к этому боту.")
        return

    sent = await message.answer(
        build_text(), reply_markup=build_keyboard(), parse_mode="HTML"
    )
    # запоминаем это сообщение, чтобы его обновлять
    state.messages[message.chat.id] = sent.message_id


@dp.callback_query(F.data == "launch")
async def on_launch(callback: CallbackQuery) -> None:
    if not is_allowed(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    if state.running:
        await callback.answer("mailing already started", show_alert=True)
        return

    # Запоминаем сообщение, на котором нажали кнопку
    if callback.message:
        state.messages[callback.message.chat.id] = callback.message.message_id

    await callback.answer("Запускаю…")
    state.task = asyncio.create_task(sending_worker())


async def main() -> None:
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())