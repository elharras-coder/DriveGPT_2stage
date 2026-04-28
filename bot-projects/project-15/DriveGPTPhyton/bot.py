import os
import re
import json
import logging
from datetime import datetime
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Request

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:%(name)s:%(message)s",
)
log = logging.getLogger("bot")

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
INTERNAL_API_URL = os.getenv("INTERNAL_API_URL", "https://api.drivegpt.pro/internal").rstrip("/")
PAYMENTS_API_URL = os.getenv("PAYMENTS_API_URL", "https://api.drivegpt.pro/payments").rstrip("/")

PROJECT_ID = int(os.getenv("PROJECT_ID", "1"))
PORT = int(os.getenv("PORT", "9002"))

MAKE_WEBHOOK_URL = os.getenv("MAKE_WEBHOOK_URL", "").strip()
RAKURS = os.getenv("RAKURS", "1")

UPLOAD_DIR = "/opt/drivegpt/uploads"
PUBLIC_UPLOAD_BASE_URL = "https://api.drivegpt.pro/uploads"

ASSETS_DIR = os.getenv("ASSETS_DIR", "assets")
CAR_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Отправь фото авто.jpg")
DISK_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Отправь фото диска.jpg")
TEST_DISKS_IMAGE = os.path.join(ASSETS_DIR, "Тестовые диски 1-4.jpg")
DOUBLE_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Двойной ракурс.jpg")
DOUBLE_NEW_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Двойной ракурс нов.jpg")
PAINT_PREVIEW_IMAGE = os.path.join(ASSETS_DIR, "Покраска дисков превью.jpg")
PAINT_COLORS_IMAGE = os.path.join(ASSETS_DIR, "Цвета дисков 1-4.jpg")
RESIZE_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Изменить размер диска.jpg")

EXAMPLE_IMAGES = [
    os.path.join(ASSETS_DIR, "Пример 1.jpg"),
    os.path.join(ASSETS_DIR, "Пример 2.jpg"),
    os.path.join(ASSETS_DIR, "Пример 3.jpg"),
    os.path.join(ASSETS_DIR, "Пример 4.jpg"),
    os.path.join(ASSETS_DIR, "Пример 5.jpg"),
    os.path.join(ASSETS_DIR, "Пример 6.jpg"),
]

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN / TELEGRAM_TOKEN not set")

app = FastAPI()

WAIT_CAR = "WAIT_CAR"
WAIT_WHEEL = "WAIT_WHEEL"
WAIT_CONFIRM = "WAIT_CONFIRM"
WAIT_EMAIL = "WAIT_EMAIL"
WAIT_COLOR = "WAIT_COLOR"
WAIT_TIP = "WAIT_TIP"
WAIT_RADIUS1 = "WAIT_RADIUS1"
WAIT_RADIUS2 = "WAIT_RADIUS2"

SESSIONS: Dict[int, Dict[str, Any]] = {}

TARIFFS = {
    "tariff_1": {
        "amount": 399.0,
        "generations_to_add": 1,
        "label": "1 генерация",
        "button": "1 генерация — 399₽",
        "description": "1 генерация",
    },
    "tariff_3": {
        "amount": 499.0,
        "generations_to_add": 3,
        "label": "3 генерации",
        "button": "3 генерации — 499₽ 💎 TOP",
        "description": "3 генерации",
    },
    "tariff_5": {
        "amount": 599.0,
        "generations_to_add": 5,
        "label": "5 генераций",
        "button": "5 генераций — 599₽",
        "description": "5 генераций",
    },
    "tariff_10": {
        "amount": 699.0,
        "generations_to_add": 10,
        "label": "10 генераций",
        "button": "10 генераций — 699₽",
        "description": "10 генераций",
    },
    "shop_tariff_1": {
        "amount": 299.0,
        "generations_to_add": 1,
        "label": "1 генерация",
        "button": "✅ 1 за 299₽",
        "description": "1 генерация",
    },
    "shop_tariff_3": {
        "amount": 399.0,
        "generations_to_add": 3,
        "label": "3 генерации",
        "button": "✅ 3 за 399₽",
        "description": "3 генерации",
    },
    "shop_tariff_5": {
        "amount": 499.0,
        "generations_to_add": 5,
        "label": "5 генераций",
        "button": "✅ 5 за 499₽ 💎TOP-выбор💎",
        "description": "5 генераций",
    },
    "shop_tariff_10": {
        "amount": 599.0,
        "generations_to_add": 10,
        "label": "10 генераций",
        "button": "✅ 10 за 599₽",
        "description": "10 генераций",
    },
    "shop_tariff_30": {
        "amount": 1470.0,
        "generations_to_add": 30,
        "label": "30 генераций",
        "button": "✅ 30 за 1.470₽",
        "description": "30 генераций",
    },
    "shop_tariff_50": {
        "amount": 1950.0,
        "generations_to_add": 50,
        "label": "50 генераций",
        "button": "✅ 50 за 1.950₽ 🎁",
        "description": "50 генераций",
    },
    "shop_tariff_100": {
        "amount": 2900.0,
        "generations_to_add": 100,
        "label": "100 генераций",
        "button": "✅ 100 за 2.900₽ 🚀Лучшая цена🚀",
        "description": "100 генераций",
    },
}

SERVICES = {
    "fit_disk_basic": {
        "label": "Примерить диск",
        "webhook": "https://hook.eu2.make.com/kq1cjj59330mev3jmb6lx53vst1d2eml",
    },
    "fit_disk_double": {
        "label": "Примерка 2 (двойной ракурс)",
        "webhook": "https://hook.eu2.make.com/wxgaygmsxtpqszc52rnf1ycq6cbgi2xu",
    },
    "fit_disk_double_new": {
        "label": "Примерка 3 (разворот)",
        "webhook": "https://hook.eu2.make.com/ki803itoqcaj74lffbs3mrioxkqvxrpw",
    },
    "fit_disk_original": {
        "label": "Примерка 4 (исх фото)",
        "webhook": "https://hook.eu2.make.com/ql1g1gmb2gmf4nh5fb4myc3xmqftzicc",
    },
    "paint_disk": {
        "label": "Покраска дисков",
        "webhook": "https://hook.eu2.make.com/ygqrebotzfr8tgj2jycsjzwc77xal9s9",
    },
    "resize_disk": {
        "label": "Изм. размер диска",
        "webhook": "https://hook.eu2.make.com/q319slnmq4bcw171hx4cqiefjtfsjbip",
    },
}

SERVICE_COSTS = {
    "fit_disk_basic": 1.0,
    "fit_disk_double": 1.0,
    "fit_disk_double_new": 1.0,
    "fit_disk_original": 1.0,
    "paint_disk": 1.0,
    "resize_disk": 0.2,
}

BUTTON_LABELS = {
    "fit_disk": "Примерка 1",
    "fit_disk_double": "Примерка 2 (двойной ракурс)",
    "fit_disk_double_new": "Примерка 3 (разворот)",
    "fit_disk_original": "Примерка 4 (исх фото)",
    "paint_disk": "Покраска дисков",
    "resize_disk": "Изм. размер диска",
    "examples": "Примеры",
    "referral_program": "Реферальная программа",
    "balance": "Узнать баланс",
    "tarif": "Тарифы",
    "help": "Поддержка",
    "info": "Инфо",
    "buy_tariffs": "Купить",
    "buy_tariff_1": "Купить 1 генерацию",
    "buy_tariff_3": "Купить 3 генерации",
    "buy_tariff_5": "Купить 5 генераций",
    "buy_tariff_10": "Купить 10 генераций",
    "buy_shop_tariff_1": "Купить 1 генерацию магазин",
    "buy_shop_tariff_3": "Купить 3 генерации магазин",
    "buy_shop_tariff_5": "Купить 5 генераций магазин",
    "buy_shop_tariff_10": "Купить 10 генераций магазин",
    "buy_shop_tariff_30": "Купить 30 генераций магазин",
    "buy_shop_tariff_50": "Купить 50 генераций магазин",
    "buy_shop_tariff_100": "Купить 100 генераций магазин",
    "submit_generation": "Отправить загруженные",
    "restart_generation": "Заполнить заново",
    "fill_test_email": "Вставить тестовую почту",
    "main_menu": "В главное меню",
    "help_disk": "Неточная отрисовка дисков",
    "help_car": "Неточная отрисовка автомобиля",
    "diskitest_1": "Выбрал тестовый диск 1",
    "diskitest_2": "Выбрал тестовый диск 2",
    "diskitest_3": "Выбрал тестовый диск 3",
    "diskitest_4": "Выбрал тестовый диск 4",
    "color_1": "Выбрал цвет 1",
    "color_2": "Выбрал цвет 2",
    "color_3": "Выбрал цвет 3",
    "color_4": "Выбрал цвет 4",
    "tip_1": "Тип покраски 1",
    "tip_2": "Тип покраски 2",
}

TEXT_START = (
    "🤖 Я - ИИ-редактор для внешнего вида твоего автомобиля.\n\n"
    "Выбери, что ты хочешь сделать:"
)

TEXT_WELCOME_NEW = (
    "🤖 Привет! Я – ИИ-редактор для внешнего вида твоего автомобиля.\n\n"
    "💎 Дарим тебе в подарок 1 бесплатную генерацию на любой вид услуги! 💎\n\n"
    "Хочешь увидеть примеры работ?"
)

TEXT_USLUGI = (
    "🤖 Я - ИИ-редактор для внешнего вида твоего автомобиля.\n\n"
    "Я могу:"
)

TEXT_FIT_SELECTED = (
    "🤖 Выбрано: примерить диск.\n\n"
    "🚗 Загрузи фото своего авто.\n\n"
    "📷 Для точной примерки дисков рекомендуем загружать четкое фото авто сбоку, "
    "снятое в светлое время суток. Автомобиль должен занимать как можно больше места "
    "в кадре, чтобы по бокам было меньше пустого пространства. Итоговое фото будет в таком же ракурсе"
)

TEXT_DISK_PROMPT = (
    "🛞 Пришли свое фото диска для примерки в ответном сообщении.\n\n"
    "📷 Фото должно содержать только диск или колесо в сборе с шиной. Желательно, "
    "чтобы в кадре не было элементов автомобиля (арки, крылья, двери и т.д.), других машин, "
    "бликов, отражений и лишнего фона — всё это может повлиять на точность генерации."
)

TEXT_DISK_TEST_PROMPT = (
    "🛞 Выбери фото диска.\n\n"
    "Доступно для тестовой генерации:\n"
    "1️⃣ Укажи номер диска из нашей коллекции.\n\n"
    "Доступно в платных тарифах:\n"
    "2️⃣ Пришли свое фото диска.\n\n"
    "Выбери удобный вариант и отправь его нам 👇"
)

TEXT_DOUBLE_PROMPT = (
    "🤖 Выбрано: примерить диск.\n\n"
    "🚗 Загрузи фото своего авто.\n\n"
    "📷 Для точной идентификации авто рекомендуем сделать фото "
    "с переднего угла. После примерки авто будет показано сбоку.\n\n"
    "ℹ️ Обрати внимание: китайские и российские автомобили "
    "нейросеть может отрисовать с неточностями."
)

TEXT_DOUBLE_NEW_PROMPT = (
    "🚗 Загрузи фото своего авто.\n\n"
    "📷 Для точной примерки рекомендуем загружать четкое фото авто с переднего угла. "
    "Итоговое фото будет в обновленном двойном ракурсе."
)

TEXT_PAINT_PREVIEW = (
    "🎨 Ниже пример услуги покраски дисков.\n\n"
    "Теперь пришли фото диска или колеса в сборе для покраски."
)

TEXT_PAINT_FIRST_PROMPT = (
    "🤖 Выбрано: сменить цвет диска.\n\n"
    "🚗 Загрузи фото своего авто.\n\n"
    "📷 Для точной идентификации авто рекомендуем сделать фото "
    "с переднего угла. После примерки авто будет показано сбоку.\n\n"
    "ℹ️ Обрати внимание: китайские и российские автомобили "
    "нейросеть может отрисовать с неточностями."
)

TEXT_PAINT_COLOR_PROMPT = (
    "🎨 Выбери цвет диска.\n\n"
    "Доступно для тестовой генерации:\n"
    "1️⃣ Укажи номер цвета из нашей коллекции.\n\n"
    "Доступно в платных тарифах:\n"
    "2️⃣ Пришли код RAL.\n\n"
    "Допустимые варианты: 1, 2, 3, 4 или RAL 9005 / 9005"
)

TEXT_PAINT_TIP_PROMPT = (
    "Выбери 1 из вариантов покраски:\n\n"
    "1. Глянцевый\n"
    "2. Матовый"
)

TEXT_RESIZE_PROMPT = (
    "🛞 Загрузи фото диска.\n\n"
    "📷 Фото должно быть четким. После этого укажи текущий размер, а затем желаемый размер диска."
)

TEXT_RADIUS1_PROMPT = (
    "Укажи текущий размер диска на исходном фото цифрой.\n\n"
    "Например: 15, 16, 18, 20"
)

TEXT_RADIUS2_PROMPT = (
    "Укажи желаемый размер диска цифрой.\n\n"
    "Например: 18, 19, 20, 21"
)

TEXT_CONFIRM = (
    "Ты успешно добавил диск 👍\n\n"
    "Отправляя на генерацию, вы принимаете условия:\n"
    "https://telegra.ph/Usloviya-10-07-9\n\n"
    "ℹ️ 1 диск = 1 генерация\n\n"
    "✅ Отправить на генерацию или заполнить заявку заново?"
)

TEXT_AFTER_SEND = (
    "🤖 Фото получено! Начинаю его обработку, обычно это занимает до 5 минут. "
    "В редких случаях генерация может занять до 10-15 минут. "
    "Как только фото будет готово - пришлю тебе уведомление.\n\n"
    "Пока идет генерация ты можешь отправить еще 👇"
)

TEXT_TARIF = (
    "🤖 Пакеты можно использовать под разные виды генераций.\n\n"
    "Генерации производятся через ИИ (нейросеть). Иногда полученный результат "
    "может немного отличаться от оригинала.\n\n"
    "🔥 Акция 🔥\n\n"
    "✅ 1 генерация\n"
    "399₽\n\n"
    "✅ 3 генерации 💎 TOP-выбор 💎\n"
    "499₽ (166₽ за 1 генерацию)\n\n"
    "✅ 5 генераций\n"
    "599₽ (119₽ за 1 генерацию)\n\n"
    "✅ 10 генераций\n"
    "699₽ (69₽ за 1 штуку)\n\n"
    "Выбери вариант и начнем делать твое авто круче!\n\n"
    "Совершая оплату, вы соглашаетесь с условиями Оферты:\n"
    "https://carmeleon.ru/privacy.html"
)

TEXT_TARIF_SHOP = (
    "🤖 Пакеты можно использовать под разные виды генераций.\n\n"
    "Генерации производятся через ИИ (нейросеть). Иногда полученный результат "
    "может немного отличаться от оригинала.\n\n"
    "🔥 Акция 🔥\n\n"
    "✅ 1 генерация\n"
    "299₽\n\n"
    "✅ 3 генерации\n"
    "399₽ (133₽ за 1 генерацию)\n\n"
    "✅ 5 генераций 💎TOP-выбор💎\n"
    "499₽ (99₽ за 1 генерацию)\n\n"
    "✅ 10 генераций\n"
    "599₽ (59₽ за 1 генерацию)\n\n"
    "✅ 30 генераций\n"
    "1.470₽ (49₽ за 1 генерацию)\n\n"
    "✅ 50 генераций\n"
    "1.950₽ (39₽ за 1 генерацию)\n\n"
    "✅ 100 генераций 🚀Лучшая цена🚀\n"
    "2.900₽ (29₽ за 1 генерацию)\n\n"
    "Выбери вариант и начнем делать твое авто круче!\n\n"
    "_Совершая оплату, вы соглашаетесь с условиями Оферты:_"
)

TEXT_TARIF_PICK = "🤖 Выбери пакет 👇"

TEXT_INFO = (
    "Почта hotel-go@yandex.ru\n"
    "Тел.: +79510998825"
)

TEXT_HELP = (
    "🤖 Ты в поддержке бота.\n\n"
    "Если вопрос связан с неточной отрисовкой дисков или авто - "
    "вначале рекомендуем ознакомиться с материалами по кнопкам ниже ⬇️\n\n"
    "Если возникли иные проблемы с ботом или оплатой - пишите\n"
    "@help_drivegpt."
)

TEXT_HELP_DISK = (
    "Неточная отрисовка диска?\n\n"
    "📷 Фото должно содержать только диск или колесо в сборе с шиной. Не допускается "
    "попадание в кадр других автомобилей или посторонних элементов (например, арок, "
    "крыльев, дверей и т.д.), так как это может привести к некорректной генерации и "
    "переносу лишних параметров автомобиля с фотографии диска.\n\n"
    "ℹ️ 97% визуализаций дисков происходят точно. Для точной генерации рекомендуется "
    "загружать фото только одного диска без видимых элементов автомобиля (арки, крылья и т.д.). "
    "И еще момент: генерацию более вероятно будет точнее, если прислать фото диска на белом фоне "
    "(для удаления фона можно воспользоваться сервисом https://picsart.com/ru/background-remover/)\n\n"
    "• Нейросеть в редких случаях может внести незначительные изменения в дизайн диска "
    "(немного изменить рисунок или количество спиц). Но это почти не влияет на общий вид авто "
    "с новыми дисками. И мы это не считаем браком.\n\n"
    "• В редких случаях (менее 3%) нейросеть может выдавать брак и отрисовать другие диски.\n\n"
    "• Мы знаем и понимаем эти моменты, поэтому компенсируем (но только в платных генерациях) "
    "в виде начисления дополнительных 10% к оплаченному тарифу. Если у вас был отрисован диск "
    "с другим дизайном, то просто отправьте новую генерацию.\n\n"
    "• Технические параметры дисков (диаметр, вылет) и шин (профиль, ширина) и авто "
    "(например, занижение) могут не распознаваться системой и отрисоваться не точно как на "
    "исходном фото. С данными технологиями нейросети вы сможете примерно понять, как тот или иной "
    "диск будет смотреться на авто"
)

TEXT_HELP_CAR = (
    "Неточная отрисовка автомобиля?\n\n"
    "Дублируем рекомендации, которые вам отправлялись выше при загрузке фото:\n\n"
    "📷 Для точной идентификации авто рекомендуем сделать четкое фото с переднего угла "
    "(чтобы хорошо были видны перед и бок для идентификации типа кузова) в светлое время.\n\n"
    "ℹ️ Благодаря уникальной комбинации нейросетей наша система безошибочно отрисовывает 98% "
    "марок и моделей автомобилей. Фотография автомобиля с новыми дисками полностью генерируется "
    "заново: это гарантирует идеальную интеграцию дисков в общий облик автомобиля. При этом могут "
    "отсутствовать некоторые индивидуальные внешние элементы кузова с изначального авто.\n\n"
    "• Система может иметь незначительные погрешности при определении поколения автомобиля, "
    "рейлинга или точного оттенка цвета — но это практически не влияет на качество итоговой визуализации\n\n"
    "• В редких случаях (менее 2%) с некоторыми моделями (преимущественно китайские авто, "
    "японские до 2003 года, отдельные модели ВАЗ) система использует визуально схожий автомобиль "
    "для демонстрации дисков (аналогичное авто по типу кузова, форме, цвету), т.к. нейросети имеют "
    "американское происхождение\n\n"
    "• Технические параметры дисков (диаметр, вылет) и шин (профиль, ширина) и авто "
    "(например, занижение) могут не распознаваться системой и отрисоваться не точно как на "
    "исходном фото. С данными технологиями нейросети вы сможете примерно понять, как тот или иной "
    "диск будет смотреться на авто"
)

FIT_DISK_SERVICES = {"fit_disk_basic", "fit_disk_original", "fit_disk_double", "fit_disk_double_new"}


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def format_tokens(value: float) -> str:
    try:
        value = float(value)
    except Exception:
        return str(value)
    return f"{value:.2f}".rstrip("0").rstrip(".")

def telegram_api_url(method: str) -> str:
    return f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"


def telegram_file_url(file_path: str) -> str:
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"


def start_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⚙️ Примерить диск", "callback_data": "fit_disk"}],
            [{"text": "📦 Примеры", "callback_data": "examples"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
        ]
    }


def start_inline_keyboard_shop() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⚙️ Примерка 1", "callback_data": "fit_disk"}],
            [{"text": "⚙️ Примерка 2 (двойной ракурс)", "callback_data": "fit_disk_double"}],
            [{"text": "⚙️ Примерка 3 (разворот)", "callback_data": "fit_disk_double_new"}],
            [{"text": "⚙️ Примерка 4 (исх фото)", "callback_data": "fit_disk_original"}],
            [{"text": "🎨 Покраска дисков", "callback_data": "paint_disk"}],
            [{"text": "📏 Изм. размер диска", "callback_data": "resize_disk"}],
            [{"text": "📦 Примеры", "callback_data": "examples"}],
            [{"text": "💎 Реферальная программа", "callback_data": "referral_program"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
        ]
    }


def examples_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⚙️ Примерить диск", "callback_data": "fit_disk"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def welcome_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "Да, покажи", "callback_data": "examples"}],
            [{"text": "Нет, сразу к делу", "callback_data": "fit_disk"}],
        ]
    }


def uslugi_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⚙️ Примерить диск", "callback_data": "fit_disk"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def tarif_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "💎 Купить", "callback_data": "buy_tariffs"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def buy_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": TARIFFS["tariff_1"]["button"], "callback_data": "buy_tariff_1"}],
            [{"text": TARIFFS["tariff_3"]["button"], "callback_data": "buy_tariff_3"}],
            [{"text": TARIFFS["tariff_5"]["button"], "callback_data": "buy_tariff_5"}],
            [{"text": TARIFFS["tariff_10"]["button"], "callback_data": "buy_tariff_10"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def buy_inline_keyboard_shop() -> dict:
    return {
        "inline_keyboard": [
            [{"text": TARIFFS["shop_tariff_1"]["button"], "callback_data": "buy_shop_tariff_1"}],
            [{"text": TARIFFS["shop_tariff_3"]["button"], "callback_data": "buy_shop_tariff_3"}],
            [{"text": TARIFFS["shop_tariff_5"]["button"], "callback_data": "buy_shop_tariff_5"}],
            [{"text": TARIFFS["shop_tariff_10"]["button"], "callback_data": "buy_shop_tariff_10"}],
            [{"text": TARIFFS["shop_tariff_30"]["button"], "callback_data": "buy_shop_tariff_30"}],
            [{"text": TARIFFS["shop_tariff_50"]["button"], "callback_data": "buy_shop_tariff_50"}],
            [{"text": TARIFFS["shop_tariff_100"]["button"], "callback_data": "buy_shop_tariff_100"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def info_inline_keyboard() -> dict:
    return {"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]}


def help_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "Неточная отрисовка дисков", "callback_data": "help_disk"}],
            [{"text": "Неточная отрисовка автомобиля", "callback_data": "help_car"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def back_help_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⬅️ Назад", "callback_data": "help"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def prompt_back_inline_keyboard() -> dict:
    return {"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]}


def confirm_generation_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "✅ Отправить загруженные →", "callback_data": "submit_generation"}],
            [{"text": "✖️ Заполнить заново", "callback_data": "restart_generation"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def after_send_inline_keyboard(service: str) -> dict:
    callback_map = {
        "fit_disk_basic": "fit_disk",
        "fit_disk_original": "fit_disk_original",
        "fit_disk_double": "fit_disk_double",
        "fit_disk_double_new": "fit_disk_double_new",
        "paint_disk": "paint_disk",
        "resize_disk": "resize_disk",
    }

    callback_data = callback_map.get(service, "fit_disk")

    return {
        "inline_keyboard": [
            [{"text": "🔥 Сделать еще генерацию", "callback_data": callback_data}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def email_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "📩 Вставить тестовую почту", "callback_data": "fill_test_email"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def payment_link_keyboard(payment_url: str) -> dict:
    return {
        "inline_keyboard": [
            [{"text": "💳 Оплатить", "url": payment_url}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def low_balance_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "💎 Купить", "callback_data": "buy_tariffs"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def payment_success_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "⚙️ Примерить диск", "callback_data": "fit_disk"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def balance_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "💎 Купить", "callback_data": "buy_tariffs"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def disk_test_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "1", "callback_data": "diskitest_1"},
                {"text": "2", "callback_data": "diskitest_2"},
                {"text": "3", "callback_data": "diskitest_3"},
                {"text": "4", "callback_data": "diskitest_4"},
            ],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def paint_colors_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "1", "callback_data": "color_1"},
                {"text": "2", "callback_data": "color_2"},
                {"text": "3", "callback_data": "color_3"},
                {"text": "4", "callback_data": "color_4"},
            ],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def paint_tip_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "1", "callback_data": "tip_1"},
                {"text": "2", "callback_data": "tip_2"},
            ],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def referral_placeholder_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def show_referral_placeholder(chat_id: int) -> None:
    send_message(
        chat_id,
        "💎 Реферальная программа находится в разработке.\n\nСкоро этот раздел станет доступен.",
        reply_markup=referral_placeholder_inline_keyboard(),
    )


def safe_post_json(url: str, payload: dict, timeout: int = 10) -> Optional[dict]:
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        log.info("POST %s -> %s | response=%s", url, resp.status_code, resp.text)
        resp.raise_for_status()
        if resp.text:
            return resp.json()
        return {"ok": True}
    except Exception as e:
        log.warning("POST JSON failed: %s | payload=%s | error=%s", url, payload, e)
        return None


def ensure_session(chat_id: int, from_user: dict) -> Dict[str, Any]:
    if chat_id not in SESSIONS:
        SESSIONS[chat_id] = {
            "state": WAIT_CAR,
            "user": {
                "chat_id": chat_id,
                "username": from_user.get("username", "") or "",
                "first_name": from_user.get("first_name", "") or "",
                "last_name": from_user.get("last_name", "") or "",
                "registered_at": ts(),
                "bot_user_id": None,
                "is_new_user_session": False,
            },
            "draft": {
                "car_url": None,
                "disk_url": None,
                "car_file_id": None,
                "disk_file_id": None,
                "diskitest": None,
                "disk_mode": None,   # photo / test / ral / color
                "tip": None,
                "radius1": None,
                "radius2": None,
                "ral_code": None,
                "source_kind": "car",
            },
            "payment": {
                "selected_tariff_id": None,
                "email": None,
                "payment_id": None,
                "payment_url": None,
            },
            "service": None,
            "submit_in_progress": False,
        }
    return SESSIONS[chat_id]


def reset_draft(session: Dict[str, Any]) -> None:
    session["draft"] = {
        "car_url": None,
        "disk_url": None,
        "car_file_id": None,
        "disk_file_id": None,
        "diskitest": None,
        "disk_mode": None,
        "tip": None,
        "radius1": None,
        "radius2": None,
        "ral_code": None,
        "source_kind": "car",
    }


def reset_payment(session: Dict[str, Any]) -> None:
    session["payment"] = {
        "selected_tariff_id": None,
        "email": None,
        "payment_id": None,
        "payment_url": None,
    }


def sync_user(from_user: dict, chat_id: int, session: Optional[Dict[str, Any]] = None) -> Optional[dict]:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(chat_id),
        "username": from_user.get("username"),
        "first_name": from_user.get("first_name"),
        "last_name": from_user.get("last_name"),
    }
    resp = safe_post_json(f"{INTERNAL_API_URL}/users", payload, timeout=5)

    if session and resp and isinstance(resp, dict):
        bot_user_id = resp.get("bot_user_id") or resp.get("user_id") or resp.get("id")
        if bot_user_id is not None:
            session["user"]["bot_user_id"] = bot_user_id
            log.info("Resolved bot_user_id=%s for chat_id=%s", bot_user_id, chat_id)

        session["user"]["is_store"] = bool(resp.get("is_store", False))
        log.info("Resolved is_store=%s for chat_id=%s", session["user"]["is_store"], chat_id)

    return resp


def log_message(
    telegram_id: int,
    text: Optional[str],
    direction: str,
    sent_by: str,
    media_url: Optional[str] = None,
) -> None:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(telegram_id),
        "direction": direction,
        "text": text,
        "sent_by": sent_by,
        "media_url": media_url,
    }
    safe_post_json(f"{INTERNAL_API_URL}/messages", payload, timeout=5)


def create_request_log(telegram_id: int, car_photo_url: str, wheel_photo_url: str, cost: int = 1) -> None:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(telegram_id),
        "car_photo_url": car_photo_url,
        "wheel_photo_url": wheel_photo_url,
        "cost": cost,
    }
    safe_post_json(f"{INTERNAL_API_URL}/requests", payload, timeout=5)


def check_balance(telegram_id: int, cost: float = 1.0) -> Optional[dict]:
    url = f"{INTERNAL_API_URL}/check-balance/{PROJECT_ID}/{telegram_id}"
    try:
        resp = requests.get(url, params={"cost": cost}, timeout=10)
        log.info("GET %s -> %s | response=%s", resp.url, resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        log.warning("Balance check failed: %s | error=%s", url, e)
        return None


def create_payment_link(telegram_id: int, amount: float, generations_to_add: int, description: str) -> Optional[dict]:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(telegram_id),
        "amount": amount,
        "description": description,
        "generations_to_add": generations_to_add,
    }
    log.info("PAYMENT CREATE URL = %s", f"{PAYMENTS_API_URL}/create")
    return safe_post_json(f"{PAYMENTS_API_URL}/create", payload, timeout=15)


def save_file_to_public_uploads(file_bytes: bytes, filename: str) -> str:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    full_path = os.path.join(UPLOAD_DIR, filename)
    with open(full_path, "wb") as f:
        f.write(file_bytes)
    os.chmod(full_path, 0o644)
    public_url = f"{PUBLIC_UPLOAD_BASE_URL}/{filename}"
    log.info("Saved file locally: %s -> %s", full_path, public_url)
    return public_url


def send_message(chat_id: int, text: str, reply_markup: Optional[dict] = None) -> Optional[dict]:
    payload = {
        "chat_id": chat_id,
        "text": text,
        "link_preview_options": {"is_disabled": True},
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    try:
        resp = requests.post(telegram_api_url("sendMessage"), json=payload, timeout=15)
        log.info("sendMessage -> %s | response=%s", resp.status_code, resp.text)
        resp.raise_for_status()
        data = resp.json()
        log_message(chat_id, text, "out", "bot")
        return data
    except Exception as e:
        log.error("send_message failed: %s", e)
        return None


def send_media_group(chat_id: int, media: list[dict]) -> Optional[dict]:
    data = {
        "chat_id": str(chat_id),
        "media": json.dumps(media, ensure_ascii=False),
    }

    try:
        resp = requests.post(telegram_api_url("sendMediaGroup"), data=data, timeout=30)
        log.info("sendMediaGroup -> %s | response=%s", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        log.error("send_media_group failed: %s", e)
        return None


def send_local_photo(chat_id: int, path: str, caption: Optional[str] = None, reply_markup: Optional[dict] = None) -> Optional[dict]:
    if not os.path.exists(path):
        log.warning("Local photo not found: %s", path)
        return None

    data = {"chat_id": str(chat_id)}
    if caption:
        data["caption"] = caption
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

    try:
        with open(path, "rb") as f:
            files = {"photo": f}
            resp = requests.post(telegram_api_url("sendPhoto"), data=data, files=files, timeout=30)
        log.info("sendPhoto(local) -> %s | response=%s", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        log.error("send_local_photo failed: %s", e)
        return None


def send_existing_photo(chat_id: int, photo: str, caption: Optional[str] = None, reply_markup: Optional[dict] = None) -> Optional[dict]:
    data = {"chat_id": str(chat_id), "photo": photo}
    if caption:
        data["caption"] = caption
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)

    try:
        resp = requests.post(telegram_api_url("sendPhoto"), data=data, timeout=30)
        log.info("sendPhoto(existing) -> %s | response=%s", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        log.error("send_existing_photo failed: %s", e)
        return None


def answer_callback_query(callback_query_id: str) -> None:
    try:
        requests.post(
            telegram_api_url("answerCallbackQuery"),
            json={"callback_query_id": callback_query_id},
            timeout=10,
        )
    except Exception as e:
        log.warning("answerCallbackQuery failed: %s", e)


def get_file_path(file_id: str) -> str:
    resp = requests.get(telegram_api_url("getFile"), params={"file_id": file_id}, timeout=15)
    log.info("getFile -> %s | response=%s", resp.status_code, resp.text)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"getFile failed: {data}")
    return data["result"]["file_path"]


def download_telegram_file(file_id: str) -> tuple[bytes, str]:
    file_path = get_file_path(file_id)
    file_url = telegram_file_url(file_path)
    resp = requests.get(file_url, timeout=30)
    log.info(
        "download telegram file -> %s | content-type=%s | bytes=%s",
        resp.status_code,
        resp.headers.get("Content-Type"),
        len(resp.content),
    )
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "application/octet-stream")
    return resp.content, content_type


def send_to_make_formdata(fields: dict, webhook_url: str) -> dict:
    try:
        resp = requests.post(webhook_url, data=fields, timeout=20)
        log.info("MAKE POST %s -> %s | response=%s", webhook_url, resp.status_code, resp.text)
        return {
            "ok": resp.ok,
            "status": resp.status_code,
            "text": resp.text,
        }
    except Exception as e:
        log.exception("MAKE POST failed")
        return {"ok": False, "error": str(e)}


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def is_shop_user(chat_id: int) -> bool:
    session = SESSIONS.get(chat_id)
    if not session:
        return False
    return bool(session["user"].get("is_store", False))


def is_new_user_session(session: Dict[str, Any]) -> bool:
    return bool(session["user"].get("is_new_user_session"))


def normalize_ral(value: str) -> Optional[str]:
    value = (value or "").strip().upper()
    if not value:
        return None

    match = re.fullmatch(r"(?:RAL\s*)?(\d{1,4})", value)
    if not match:
        return None

    code = match.group(1)
    return f"RAL {code}"


def is_valid_radius(value: str) -> bool:
    return bool(re.fullmatch(r"\d{2}", (value or "").strip()))


def get_service_label(service: str) -> str:
    return SERVICES.get(service, {}).get("label", service)

def get_service_cost(service: str) -> int:
    if service == "fit_disk_original":
        return 2
    return 1

def get_confirm_text(service: str) -> str:
    if service == "fit_disk_original":
        return (
            "Ты успешно добавил диск 👍\n\n"
            "Отправляя на генерацию, вы принимаете условия:\n"
            "https://telegra.ph/Usloviya-10-07-9\n\n"
            "ℹ️ 1 диск = 2 генерации\n\n"
            "✅ Отправить на генерацию или заполнить заявку заново?"
        )
    return TEXT_CONFIRM

def get_service_webhook(service: str) -> Optional[str]:
    if service in SERVICES:
        return SERVICES[service]["webhook"]
    if MAKE_WEBHOOK_URL:
        return MAKE_WEBHOOK_URL
    return None


def show_main_menu(chat_id: int) -> None:
    if is_shop_user(chat_id):
        send_message(chat_id, TEXT_START, reply_markup=start_inline_keyboard_shop())
    else:
        send_message(chat_id, TEXT_START, reply_markup=start_inline_keyboard())


def show_welcome_new(chat_id: int) -> None:
    send_message(chat_id, TEXT_WELCOME_NEW, reply_markup=welcome_inline_keyboard())


def show_uslugi(chat_id: int) -> None:
    send_message(chat_id, TEXT_USLUGI, reply_markup=uslugi_inline_keyboard())


def show_tarif(chat_id: int) -> None:
    if is_shop_user(chat_id):
        send_message(chat_id, TEXT_TARIF_SHOP, reply_markup=buy_inline_keyboard_shop())
    else:
        send_message(chat_id, TEXT_TARIF, reply_markup=tarif_inline_keyboard())


def show_info(chat_id: int) -> None:
    send_message(chat_id, TEXT_INFO, reply_markup=info_inline_keyboard())


def show_help(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP, reply_markup=help_inline_keyboard())


def show_help_disk(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_DISK, reply_markup=back_help_inline_keyboard())


def show_help_car(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_CAR, reply_markup=back_help_inline_keyboard())


def show_examples_placeholder(chat_id: int) -> None:
    sent_any = False
    for image_path in EXAMPLE_IMAGES:
        if os.path.exists(image_path):
            result = send_local_photo(chat_id, image_path)
            if result:
                sent_any = True
        else:
            log.warning("Example image not found: %s", image_path)

    if sent_any:
        send_message(chat_id, "Вот несколько примеров работ 👆", reply_markup=examples_inline_keyboard())
    else:
        send_message(chat_id, "Примеры пока не загружены.", reply_markup=examples_inline_keyboard())


def show_balance_result(chat_id: int, balance_info: Optional[dict]) -> None:
    if not balance_info:
        send_message(chat_id, "Не удалось получить баланс. Попробуй ещё раз чуть позже.", reply_markup=balance_inline_keyboard())
        return

    value = (
        balance_info.get("balance")
        or balance_info.get("generations_balance")
        or balance_info.get("current_balance")
        or 0
    )

    send_message(chat_id, f"🔑 Текущий баланс: {format_tokens(value)}", reply_markup=balance_inline_keyboard())


def ask_for_email(chat_id: int, tariff_label: str, amount: float, generations_to_add: int) -> None:
    send_message(
        chat_id,
        f"Выбран тариф:\n{tariff_label} — {int(amount)}₽\n"
        f"Генераций будет начислено: {generations_to_add}\n\n"
        "Для получения чека необходимо будет ввести почту ниже.\n"
        "Для простоты можете воспользоваться нашей:\n\n"
        "➡️ mail_test@gmail.com ⬅️\n"
        "➡️ mail_test@gmail.com ⬅️\n"
        "➡️ mail_test@gmail.com ⬅️\n\n"
        "Введите email для формирования ссылки на оплату.",
        reply_markup=email_inline_keyboard(),
    )


def show_payment_link(chat_id: int, payment_url: str, tariff_label: str) -> None:
    payment_msg = (
        f"Отлично! Ссылка на оплату для тарифа «{tariff_label}» готова.\n\n"
        f"Ссылка:\n{payment_url}"
    )
    send_message(chat_id, payment_msg, reply_markup=payment_link_keyboard(payment_url))


def show_fit_disk_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, CAR_PROMPT_IMAGE)
    send_message(chat_id, TEXT_FIT_SELECTED, reply_markup=prompt_back_inline_keyboard())


def show_fit_disk_original_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, CAR_PROMPT_IMAGE)
    send_message(chat_id, TEXT_FIT_SELECTED, reply_markup=prompt_back_inline_keyboard())


def show_fit_disk_double_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, DOUBLE_PROMPT_IMAGE)
    send_message(chat_id, TEXT_DOUBLE_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_fit_disk_double_new_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, DOUBLE_NEW_PROMPT_IMAGE)
    send_message(chat_id, TEXT_DOUBLE_NEW_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_disk_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, DISK_PROMPT_IMAGE)
    send_message(chat_id, TEXT_DISK_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_disk_test_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, TEST_DISKS_IMAGE)
    send_message(chat_id, TEXT_DISK_TEST_PROMPT, reply_markup=disk_test_inline_keyboard())


def show_paint_first_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, PAINT_PREVIEW_IMAGE)
    send_local_photo(chat_id, DOUBLE_PROMPT_IMAGE)
    send_message(chat_id, TEXT_PAINT_FIRST_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_paint_color_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, PAINT_COLORS_IMAGE)
    send_message(chat_id, TEXT_PAINT_COLOR_PROMPT, reply_markup=paint_colors_inline_keyboard())


def show_paint_tip_prompt(chat_id: int) -> None:
    send_message(chat_id, TEXT_PAINT_TIP_PROMPT, reply_markup=paint_tip_inline_keyboard())


def show_resize_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, RESIZE_PROMPT_IMAGE)
    send_message(chat_id, TEXT_RESIZE_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_buy_tariffs(chat_id: int) -> None:
    if is_shop_user(chat_id):
        send_message(chat_id, TEXT_TARIF_SHOP, reply_markup=buy_inline_keyboard_shop())
    else:
        send_message(chat_id, TEXT_TARIF_PICK, reply_markup=buy_inline_keyboard())


def service_start(chat_id: int, service: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    session["service"] = service
    session["state"] = WAIT_CAR
    reset_draft(session)

    if service == "fit_disk_basic":
        show_fit_disk_original_prompt(chat_id)
    elif service == "fit_disk_original":
        show_fit_disk_original_prompt(chat_id)
    elif service == "fit_disk_double":
        show_fit_disk_original_prompt(chat_id)
    elif service == "fit_disk_double_new":
        show_fit_disk_original_prompt(chat_id)
    elif service == "paint_disk":
        session["draft"]["source_kind"] = "disk"
        show_paint_first_prompt(chat_id)
    elif service == "resize_disk":
        session["draft"]["source_kind"] = "disk"
        show_resize_prompt(chat_id)
    else:
        show_main_menu(chat_id)


def handle_start(chat_id: int, from_user: dict) -> None:
    session = ensure_session(chat_id, from_user)
    session["state"] = WAIT_CAR
    reset_draft(session)
    reset_payment(session)
    show_main_menu(chat_id)


def handle_car_photo(chat_id: int, from_user: dict, file_id: str) -> None:
    session = ensure_session(chat_id, from_user)
    service = session.get("service") or "fit_disk_basic"

    file_bytes, _ = download_telegram_file(file_id)

    kind = "disk" if service == "paint_disk" else "car"
    filename = f"{chat_id}_{kind}_{int(datetime.now().timestamp())}.jpg"
    uploaded_url = save_file_to_public_uploads(file_bytes, filename)

    session["draft"]["car_url"] = uploaded_url
    session["draft"]["car_file_id"] = file_id
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)

    if service in {"fit_disk_basic", "fit_disk_original", "fit_disk_double", "fit_disk_double_new"}:
        session["state"] = WAIT_WHEEL
        if service in {"fit_disk_basic", "fit_disk_original"} and is_new_user_session(session):
            show_disk_test_prompt(chat_id)
        else:
            show_disk_prompt(chat_id)
        return


    if service == "paint_disk":
        session["state"] = WAIT_COLOR
        show_paint_color_prompt(chat_id)
        return

    if service == "resize_disk":
        session["state"] = WAIT_RADIUS1
        send_message(chat_id, TEXT_RADIUS1_PROMPT, reply_markup=prompt_back_inline_keyboard())
        return

    session["state"] = WAIT_WHEEL
    show_disk_prompt(chat_id)


def finish_test_disk_selection(chat_id: int, disk_number: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    session["draft"]["diskitest"] = disk_number
    session["draft"]["disk_mode"] = "test"
    session["state"] = WAIT_CONFIRM

    send_message(chat_id, "Анализируем данные...⚙️")

    car_file_id = session["draft"].get("car_file_id")
    if car_file_id:
        send_existing_photo(
            chat_id,
            car_file_id,
            caption=f"📷 Фото авто\n🛞 Выбран тестовый диск: №{disk_number}",
        )

    service = session.get("service") or "fit_disk_original"
    send_message(chat_id, get_confirm_text(service), reply_markup=confirm_generation_inline_keyboard())


def handle_wheel_photo(chat_id: int, from_user: dict, file_id: str) -> None:
    session = ensure_session(chat_id, from_user)

    file_bytes, _ = download_telegram_file(file_id)
    filename = f"{chat_id}_disk_{int(datetime.now().timestamp())}.jpg"
    uploaded_url = save_file_to_public_uploads(file_bytes, filename)

    session["draft"]["disk_url"] = uploaded_url
    session["draft"]["disk_file_id"] = file_id
    session["draft"]["disk_mode"] = "photo"
    session["state"] = WAIT_CONFIRM
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)

    send_message(chat_id, "Анализируем данные...⚙️")

    draft = session["draft"]
    media = []
    if draft.get("car_file_id"):
        media.append({
            "type": "photo",
            "media": draft["car_file_id"],
            "caption": "📷 Фото авто\n🛞 Фото диска ниже",
        })
    if draft.get("disk_file_id"):
        media.append({
            "type": "photo",
            "media": draft["disk_file_id"],
        })

    if media:
        send_media_group(chat_id, media)

    service = session.get("service") or "fit_disk_original"
    send_message(chat_id, get_confirm_text(service), reply_markup=confirm_generation_inline_keyboard())


def handle_color_selection(chat_id: int, value: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    normalized = value.strip()

    if normalized in {"1", "2", "3", "4"}:
        session["draft"]["disk"] = normalized
        session["draft"]["disk_mode"] = "color"
        session["draft"]["ral_code"] = None
        session["state"] = WAIT_TIP
        show_paint_tip_prompt(chat_id)
        return

    ral_value = normalize_ral(normalized)
    if ral_value:
        session["draft"]["disk"] = ral_value
        session["draft"]["disk_mode"] = "ral"
        session["draft"]["ral_code"] = ral_value
        session["state"] = WAIT_TIP
        show_paint_tip_prompt(chat_id)
        return

    send_message(
        chat_id,
        "Укажи номер цвета 1, 2, 3, 4 или код RAL в формате 9005 / RAL 9005.",
        reply_markup=paint_colors_inline_keyboard(),
    )


def finish_paint_tip(chat_id: int, tip_value: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    if tip_value not in {"1", "2"}:
        send_message(chat_id, "Выбери тип покраски: 1 или 2.", reply_markup=paint_tip_inline_keyboard())
        return

    session["draft"]["tip"] = tip_value
    session["state"] = WAIT_CONFIRM

    send_message(chat_id, "Анализируем данные...⚙️")

    source_file = session["draft"].get("car_file_id")
    selected_color = session["draft"].get("ral_code") or session["draft"].get("disk")
    if source_file:
        send_existing_photo(
            chat_id,
            source_file,
            caption=f"📷 Фото диска\n🎨 Цвет: {selected_color}\n✨ Тип покраски: {tip_value}",
        )

    service = session.get("service") or "paint_disk"
    send_message(chat_id, get_confirm_text(service), reply_markup=confirm_generation_inline_keyboard())


def finish_resize_confirm(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    session["state"] = WAIT_CONFIRM
    send_message(chat_id, "Анализируем данные...⚙️")

    source_file = session["draft"].get("car_file_id")
    radius1 = session["draft"].get("radius1")
    radius2 = session["draft"].get("radius2")

    if source_file:
        send_existing_photo(
            chat_id,
            source_file,
            caption=f"📷 Фото диска\n📏 Исходный размер: R{radius1}\n📏 Желаемый размер: R{radius2}",
        )

    send_message(
        chat_id,
        f"Ты успешно добавил фото диска, а также указал текущий размер R{radius1} и желаемый R{radius2} 👍\n\n"
        "Отправляя на генерацию, вы принимаете условия:\n"
        "https://telegra.ph/Usloviya-10-07-9\n\n"
        "ℹ️ 1 изменение размера = 0.2 токена\n\n"
        "✅ Отправить на генерацию или заполнить заявку заново?",
        reply_markup=confirm_generation_inline_keyboard(),
    )


def handle_confirm_yes(chat_id: int, callback_message: Optional[dict] = None) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return

    service = session.get("service") or "fit_disk_basic"
    log.info("Using service: %s", service)

    if session.get("submit_in_progress"):
        log.info("Submit ignored: already in progress for chat_id=%s", chat_id)
        return

    session["submit_in_progress"] = True

    try:
        if callback_message and callback_message.get("message_id"):
            try:
                requests.post(
                    telegram_api_url("editMessageReplyMarkup"),
                    json={
                        "chat_id": chat_id,
                        "message_id": callback_message["message_id"],
                        "reply_markup": {"inline_keyboard": []},
                    },
                    timeout=10,
                )
            except Exception as e:
                log.warning("Failed to clear confirm keyboard: %s", e)

        service_cost = get_service_cost(service)
        balance_info = check_balance(chat_id, cost=service_cost)
        if not balance_info:
            send_message(chat_id, "Не удалось проверить баланс. Попробуй ещё раз чуть позже.", reply_markup=low_balance_inline_keyboard())
            return

        current_balance = (
            balance_info.get("balance")
            or balance_info.get("generations_balance")
            or balance_info.get("current_balance")
            or 0
        )
        try:
            current_balance_value = float(current_balance)
        except Exception:
            current_balance_value = 0.0

        if current_balance_value <= 0:
            send_message(
                chat_id,
                f"💎Твое количество генераций: {current_balance}💎\n\n"
                "Пожалуйста, пополни счет.\n\n"
                "🎁 Успей воспользоваться акцией: купи 5 генераций с выгодой 67%.",
                reply_markup=low_balance_inline_keyboard(),
            )
            return

        user = session["user"]
        draft = session["draft"]
        photo_url = draft.get("car_url")
        if not photo_url:
            send_message(chat_id, "Не хватает данных заявки. Нажми /start и попробуй заново.")
            return

        send_message(chat_id, TEXT_AFTER_SEND, reply_markup=after_send_inline_keyboard(service))

        wheel_log_value = draft.get("disk_url") or draft.get("diskitest") or draft.get("ral_code") or draft.get("disk", "")
        create_request_log(chat_id, photo_url, str(wheel_log_value), cost=service_cost)

        webhook_url = get_service_webhook(service)
        if not webhook_url:
            send_message(chat_id, "❌ Не удалось определить тип услуги. Напиши /start")
            return

        fields = {
            "chat_id": str(user["chat_id"]),
            "photo": photo_url,
            "username": user["username"] or "",
            "service": service,
        }

        if service in FIT_DISK_SERVICES:
            if draft.get("disk_mode") == "test":
                fields["disk"] = draft.get("diskitest", "")
            else:
                fields["disk"] = draft.get("disk_url", "")
        elif service == "paint_disk":
            fields["disk"] = draft.get("ral_code") or draft.get("disk", "")
            fields["tip"] = draft.get("tip", "")
        elif service == "resize_disk":
            fields["radius1"] = draft.get("radius1", "")
            fields["radius2"] = draft.get("radius2", "")
        else:
            fields["disk"] = draft.get("disk_url", "")

        make_result = send_to_make_formdata(fields, webhook_url)

        if make_result.get("ok"):
            send_message(chat_id, f"✅ Заявка отправлена.")
        else:
            send_message(
                chat_id,
                "❌ Не удалось отправить заявку.\n\n",
            )

        session["state"] = WAIT_CAR
        reset_draft(session)

    finally:
        session["submit_in_progress"] = False


def handle_confirm_no(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return

    service = session.get("service") or "fit_disk_basic"
    reset_draft(session)
    service_start(chat_id, service)


def begin_payment_flow(chat_id: int, tariff_id: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session or tariff_id not in TARIFFS:
        send_message(chat_id, "Не удалось определить тариф.")
        return

    tariff = TARIFFS[tariff_id]
    session["payment"]["selected_tariff_id"] = tariff_id
    session["payment"]["email"] = None
    session["state"] = WAIT_EMAIL

    ask_for_email(
        chat_id,
        tariff_label=tariff["label"],
        amount=tariff["amount"],
        generations_to_add=tariff["generations_to_add"],
    )


def handle_email_input(chat_id: int, email: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return

    if not is_valid_email(email):
        send_message(
            chat_id,
            "Пожалуйста, введи корректный email.\n\nПример: example@mail.ru",
            reply_markup=email_inline_keyboard(),
        )
        return

    tariff_id = session["payment"].get("selected_tariff_id")
    if not tariff_id or tariff_id not in TARIFFS:
        send_message(chat_id, "Не удалось определить выбранный тариф.")
        session["state"] = WAIT_CAR
        reset_payment(session)
        return

    tariff = TARIFFS[tariff_id]
    session["payment"]["email"] = email

    send_message(chat_id, "Формирую ссылку на оплату...")

    payment_resp = create_payment_link(
        telegram_id=chat_id,
        amount=tariff["amount"],
        generations_to_add=tariff["generations_to_add"],
        description=tariff["description"],
    )

    if not payment_resp:
        send_message(chat_id, "Сервис оплаты временно недоступен. Попробуй ещё раз чуть позже.")
        session["state"] = WAIT_CAR
        return

    payment_url = payment_resp.get("payment_url")
    payment_id = payment_resp.get("payment_id")

    if not payment_url:
        send_message(chat_id, f"Backend не вернул ссылку на оплату.\nОтвет: {payment_resp}")
        session["state"] = WAIT_CAR
        return

    session["payment"]["payment_url"] = payment_url
    session["payment"]["payment_id"] = payment_id
    session["state"] = WAIT_CAR

    show_payment_link(chat_id, payment_url=payment_url, tariff_label=tariff["label"])


def process_callback(chat_id: int, data: str) -> Optional[str]:
    session = SESSIONS.get(chat_id)

    if data == "main_menu":
        show_main_menu(chat_id)
        return None

    if data == "fit_disk":
        service_start(chat_id, "fit_disk_basic")
        return None

    if data == "fit_disk_original":
        service_start(chat_id, "fit_disk_original")
        return None

    if data == "fit_disk_double":
        service_start(chat_id, "fit_disk_double")
        return None

    if data == "fit_disk_double_new":
        service_start(chat_id, "fit_disk_double_new")
        return None

    if data == "paint_disk":
        service_start(chat_id, "paint_disk")
        return None

    if data == "resize_disk":
        service_start(chat_id, "resize_disk")
        return None

    if data == "referral_program":
        show_referral_placeholder(chat_id)
        return None

    if data == "diskitest_1":
        finish_test_disk_selection(chat_id, "1")
        return None

    if data == "diskitest_2":
        finish_test_disk_selection(chat_id, "2")
        return None

    if data == "diskitest_3":
        finish_test_disk_selection(chat_id, "3")
        return None

    if data == "diskitest_4":
        finish_test_disk_selection(chat_id, "4")
        return None

    if data == "color_1":
        handle_color_selection(chat_id, "1")
        return None

    if data == "color_2":
        handle_color_selection(chat_id, "2")
        return None

    if data == "color_3":
        handle_color_selection(chat_id, "3")
        return None

    if data == "color_4":
        handle_color_selection(chat_id, "4")
        return None

    if data == "tip_1":
        finish_paint_tip(chat_id, "1")
        return None

    if data == "tip_2":
        finish_paint_tip(chat_id, "2")
        return None

    if data == "examples":
        show_examples_placeholder(chat_id)
        return None

    if data == "balance":
        balance_info = check_balance(chat_id, cost=1)
        show_balance_result(chat_id, balance_info)
        return None

    if data == "tarif":
        show_tarif(chat_id)
        return None

    if data == "buy_tariffs":
        show_buy_tariffs(chat_id)
        return None

    if data == "help":
        show_help(chat_id)
        return None

    if data == "help_disk":
        show_help_disk(chat_id)
        return None

    if data == "help_car":
        show_help_car(chat_id)
        return None

    if data == "info":
        show_info(chat_id)
        return None

    if data == "submit_generation":
        return "submit_generation"

    if data == "restart_generation":
        handle_confirm_no(chat_id)
        return None

    if data == "fill_test_email":
        if session and session["state"] == WAIT_EMAIL:
            handle_email_input(chat_id, "mail_test@gmail.com")
        return None

    if data == "buy_tariff_1":
        begin_payment_flow(chat_id, "tariff_1")
        return None

    if data == "buy_tariff_3":
        begin_payment_flow(chat_id, "tariff_3")
        return None

    if data == "buy_tariff_5":
        begin_payment_flow(chat_id, "tariff_5")
        return None

    if data == "buy_tariff_10":
        begin_payment_flow(chat_id, "tariff_10")
        return None

    if data == "buy_shop_tariff_1":
        begin_payment_flow(chat_id, "shop_tariff_1")
        return None

    if data == "buy_shop_tariff_3":
        begin_payment_flow(chat_id, "shop_tariff_3")
        return None

    if data == "buy_shop_tariff_5":
        begin_payment_flow(chat_id, "shop_tariff_5")
        return None

    if data == "buy_shop_tariff_10":
        begin_payment_flow(chat_id, "shop_tariff_10")
        return None

    if data == "buy_shop_tariff_30":
        begin_payment_flow(chat_id, "shop_tariff_30")
        return None

    if data == "buy_shop_tariff_50":
        begin_payment_flow(chat_id, "shop_tariff_50")
        return None

    if data == "buy_shop_tariff_100":
        begin_payment_flow(chat_id, "shop_tariff_100")
        return None

    send_message(chat_id, "Неизвестное действие.")
    return None


@app.get("/")
async def root():
    return {"ok": True, "service": "drivegpt-telegram-bot"}


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/webhook")
@app.post("/webhook/")
@app.post("/webhook1")
@app.post("/webhook1/")
@app.post(f"/webhook/{PROJECT_ID}")
async def webhook(request: Request):
    update = await request.json()
    log.info("Incoming update: %s", update)

    if "callback_query" in update:
        callback = update["callback_query"]
        answer_callback_query(callback["id"])
        log.info("Received callback_query: %s", callback)

        message = callback.get("message", {})
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        data = callback.get("data", "")

        if chat_id:
            button_text = BUTTON_LABELS.get(data, data)
            log_message(
                telegram_id=chat_id,
                text=f"🔘 Кнопка: {button_text}",
                direction="in",
                sent_by="user",
            )

            result = process_callback(chat_id, data)
            if result == "submit_generation":
                handle_confirm_yes(chat_id, callback_message=message)

        return {"ok": True}

    if "message" not in update:
        return {"ok": True}

    message = update["message"]
    chat_id = message["chat"]["id"]
    from_user = message.get("from", {})
    text = message.get("text", "")

    session = ensure_session(chat_id, from_user)
    state = session["state"]

    if text == "/start":
        resp = sync_user(from_user, chat_id, session=session)

        is_new_user = False
        balance_value = 0.0

        if resp and isinstance(resp, dict):
            is_new_user = bool(resp.get("is_new_user", False))
            try:
                balance_value = float(resp.get("balance", 0.0))
            except Exception:
                balance_value = 0.0

            session["user"]["is_store"] = bool(resp.get("is_store", False))
        else:
            session["user"]["is_store"] = False

        log.info("START resolved is_store=%s for chat_id=%s", session["user"]["is_store"], chat_id)

        session["state"] = WAIT_CAR
        reset_draft(session)
        reset_payment(session)
        session["user"]["is_new_user_session"] = is_new_user and balance_value <= 1.0

        log_message(chat_id, text, "in", "user")

        if session["user"]["is_new_user_session"]:
            show_welcome_new(chat_id)
            try:
                requests.patch(
                    f"{INTERNAL_API_URL}/user-status/{PROJECT_ID}/{chat_id}",
                    json={"is_new_user": False},
                    timeout=5,
                )
            except Exception as e:
                log.warning("PATCH user-status failed: %s", e)
            return {"ok": True}

        show_main_menu(chat_id)
        return {"ok": True}

    if text:
        log_message(chat_id, text, "in", "user")

    if text == "/uslugi":
        show_uslugi(chat_id)
        return {"ok": True}

    if text == "/tarif":
        show_tarif(chat_id)
        return {"ok": True}

    if text == "/info":
        show_info(chat_id)
        return {"ok": True}

    if text == "/help":
        show_help(chat_id)
        return {"ok": True}

    if text == "/cancel":
        session["state"] = WAIT_CAR
        reset_draft(session)
        reset_payment(session)
        show_main_menu(chat_id)
        return {"ok": True}

    if state == WAIT_EMAIL and text:
        handle_email_input(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_COLOR and text:
        handle_color_selection(chat_id, text)
        return {"ok": True}

    if state == WAIT_TIP and text:
        finish_paint_tip(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_RADIUS1 and text:
        value = text.strip()
        if not is_valid_radius(value):
            send_message(chat_id, "Укажи текущий размер диска только двумя цифрами. Например: 18")
            return {"ok": True}
        session["draft"]["radius1"] = value
        session["state"] = WAIT_RADIUS2
        send_message(chat_id, TEXT_RADIUS2_PROMPT, reply_markup=prompt_back_inline_keyboard())
        return {"ok": True}

    if state == WAIT_RADIUS2 and text:
        value = text.strip()
        if not is_valid_radius(value):
            send_message(chat_id, "Укажи желаемый размер диска только двумя цифрами. Например: 20")
            return {"ok": True}
        session["draft"]["radius2"] = value
        finish_resize_confirm(chat_id)
        return {"ok": True}

    if state == WAIT_WHEEL and text:
        service = session.get("service") or "fit_disk_basic"
        if service in {"fit_disk_basic", "fit_disk_original"} and is_new_user_session(session):
            normalized = text.strip()
            if normalized in {"1", "2", "3", "4"}:
                finish_test_disk_selection(chat_id, normalized)
                return {"ok": True}
            send_message(
                chat_id,
                "Для тестовой генерации укажи номер диска 1, 2, 3 или 4. "
                "Либо пришли своё фото диска.",
                reply_markup=disk_test_inline_keyboard(),
            )
            return {"ok": True}

    if "photo" in message and message["photo"]:
        best_photo = message["photo"][-1]
        file_id = best_photo["file_id"]

        try:
            if state == WAIT_CAR:
                handle_car_photo(chat_id, from_user, file_id)
            elif state == WAIT_WHEEL:
                handle_wheel_photo(chat_id, from_user, file_id)
            elif state == WAIT_CONFIRM:
                send_message(chat_id, "Используй кнопку подтверждения под сообщением.")
            elif state in {WAIT_COLOR, WAIT_TIP, WAIT_RADIUS1, WAIT_RADIUS2}:
                send_message(chat_id, "Сейчас я жду текстовый ввод или кнопку из сообщения выше.")
            else:
                show_main_menu(chat_id)
        except Exception as e:
            log.exception("Photo handling failed")
            send_message(chat_id, f"Ошибка при обработке фото: {e}")

        return {"ok": True}

    show_main_menu(chat_id)
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    log.info("Starting bot on port %s", PORT)
    log.info("INTERNAL_API_URL=%s", INTERNAL_API_URL)
    log.info("PAYMENTS_API_URL=%s", PAYMENTS_API_URL)
    log.info("PROJECT_ID=%s", PROJECT_ID)
    log.info("MAKE_WEBHOOK_URL exists=%s", bool(MAKE_WEBHOOK_URL))
    log.info("CAR_PROMPT_IMAGE exists=%s path=%s", os.path.exists(CAR_PROMPT_IMAGE), CAR_PROMPT_IMAGE)
    log.info("DISK_PROMPT_IMAGE exists=%s path=%s", os.path.exists(DISK_PROMPT_IMAGE), DISK_PROMPT_IMAGE)
    log.info("TEST_DISKS_IMAGE exists=%s path=%s", os.path.exists(TEST_DISKS_IMAGE), TEST_DISKS_IMAGE)
    log.info("DOUBLE_PROMPT_IMAGE exists=%s path=%s", os.path.exists(DOUBLE_PROMPT_IMAGE), DOUBLE_PROMPT_IMAGE)
    log.info("DOUBLE_NEW_PROMPT_IMAGE exists=%s path=%s", os.path.exists(DOUBLE_NEW_PROMPT_IMAGE), DOUBLE_NEW_PROMPT_IMAGE)
    log.info("PAINT_PREVIEW_IMAGE exists=%s path=%s", os.path.exists(PAINT_PREVIEW_IMAGE), PAINT_PREVIEW_IMAGE)
    log.info("PAINT_COLORS_IMAGE exists=%s path=%s", os.path.exists(PAINT_COLORS_IMAGE), PAINT_COLORS_IMAGE)
    log.info("RESIZE_PROMPT_IMAGE exists=%s path=%s", os.path.exists(RESIZE_PROMPT_IMAGE), RESIZE_PROMPT_IMAGE)

    uvicorn.run(app, host="0.0.0.0", port=PORT)