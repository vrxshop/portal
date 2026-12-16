import asyncio
import random
import os
from io import BytesIO

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BufferedInputFile,
)
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from aiohttp import web

# ================= НАСТРОЙКИ =================

BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("Не найдена переменная окружения BOT_TOKEN")

# Здесь добавляйте свои каналы и чаты.
# name — текст на кнопке
# url  — ссылка, куда ведёт кнопка (https://t.me/...)
LINKS = [
    {"name": "Prime guys", "url": "https://t.me/+R96X_DmE8VdkMGIy"},
    {"name": "Guys | информационный", "url": "https://t.me/+6MgTLdltH08xOTJi"},
    {"name": "Резерв 1", "url": "https://t.me/+4yih6KtdvAUyMGJl"},
    {"name": "Резерв 2", "url": "https://t.me/+87sNV9HHlrcwYmY1"},
    {"name": "Автогарант", "url": "https://t.me/guysrobot"},
    # Добавляйте новые строки по образцу выше
]

# =============================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class CaptchaState(StatesGroup):
    waiting = State()


def generate_math_captcha() -> tuple[BytesIO, str]:
    """
    Генерирует картинку с математическим примером, добавляет шум и линии.
    Возвращает (картинка в BytesIO, правильный ответ строкой).
    """
    a = random.randint(10, 40)
    b = random.randint(10, 40)
    answer = str(a + b)

    # Случайно выбираем сложение или вычитание (результат не отрицательный)
    if random.choice([True, False]):
        expression = f"{a} + {b} = ?"
    else:
        if a < b:
            a, b = b, a
        expression = f"{a} - {b} = ?"
        answer = str(a - b)

    width, height = 420, 160
    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)

    # Пытаемся загрузить шрифт, иначе используем стандартный
    try:
        font = ImageFont.truetype("arial.ttf", 64)
    except OSError:
        try:
            font = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 64
            )
        except OSError:
            font = ImageFont.load_default()

    # Рисуем текст со случайным смещением
    bbox = draw.textbbox((0, 0), expression, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (width - text_w) // 2 + random.randint(-15, 15)
    y = (height - text_h) // 2 + random.randint(-15, 15)

    text_color = (
        random.randint(0, 80),
        random.randint(0, 80),
        random.randint(0, 80),
    )
    draw.text((x, y), expression, font=font, fill=text_color)

    # Добавляем линии-помехи
    for _ in range(8):
        x1 = random.randint(0, width)
        y1 = random.randint(0, height)
        x2 = random.randint(0, width)
        y2 = random.randint(0, height)
        line_color = (
            random.randint(100, 200),
            random.randint(100, 200),
            random.randint(100, 200),
        )
        draw.line((x1, y1, x2, y2), fill=line_color, width=random.randint(1, 3))

    # Добавляем точки-шум
    for _ in range(600):
        px = random.randint(0, width - 1)
        py = random.randint(0, height - 1)
        draw.point((px, py), fill=(
            random.randint(0, 255),
            random.randint(0, 255),
            random.randint(0, 255),
        ))

    # Легкое размытие, чтобы усложнить распознавание
    image = image.filter(ImageFilter.SMOOTH)

    buf = BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)
    return buf, answer


def build_links_keyboard() -> InlineKeyboardMarkup:
    """Собирает клавиатуру из списка LINKS (по одной кнопке в ряд)."""
    buttons = [
        [InlineKeyboardButton(text=item["name"], url=item["url"])]
        for item in LINKS
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    # Каждый раз при /start генерируем новую капчу — без исключений
    image_buf, correct_answer = generate_math_captcha()

    # Сохраняем правильный ответ в состоянии пользователя
    await state.update_data(correct_answer=correct_answer)
    await state.set_state(CaptchaState.waiting)

    # Отправляем картинку с заданием
    await message.answer_photo(
        photo=BufferedInputFile(image_buf.read(), filename="captcha.png"),
        caption="🤖 Чтобы продолжить, решите пример на картинке.\n\n"
                "Введите только число:",
    )


@dp.message(CaptchaState.waiting, F.text)
async def process_captcha_answer(message: Message, state: FSMContext):
    data = await state.get_data()
    correct = data.get("correct_answer")
    user_input = message.text.strip()

    if user_input == correct:
        # Проверка пройдена — показываем меню и сбрасываем состояние
        await state.clear()
        await message.answer(
            "🎉 Проверка пройдена! Вот наши каналы и чаты:",
            reply_markup=build_links_keyboard(),
        )
    else:
        # Неверный ответ — выдаём новую капчу
        image_buf, new_answer = generate_math_captcha()
        await state.update_data(correct_answer=new_answer)
        await message.answer_photo(
            photo=BufferedInputFile(image_buf.read(), filename="captcha.png"),
            caption="❌ Неверно. Попробуйте ещё раз, введите число:",
        )


@dp.message(CaptchaState.waiting)
async def reject_non_text(message: Message):
    """Если во время ожидания ответа пришло не текстовое сообщение."""
    await message.answer("Пожалуйста, введите ответ числом (текстом).")


async def health_check(request):
    return web.Response(text="Bot is running", status=200)


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    # Render автоматически внедряет переменную PORT, обязательно нужно её использовать
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Веб-сервер запущен, порт: {port}")


async def main():
    print("Запуск бота...")
    # Сначала запускаем веб-сервер, чтобы Render сразу обнаружил порт
    await start_web_server()
    # Затем запускаем polling бота
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())