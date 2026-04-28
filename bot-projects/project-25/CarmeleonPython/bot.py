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

UPLOAD_DIR = "/opt/drivegpt/uploads"
PUBLIC_UPLOAD_BASE_URL = "https://api.drivegpt.pro/uploads"

ASSETS_DIR = os.getenv("ASSETS_DIR", "assets")
CAR_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Отправь фото авто.jpg")
COLOR_PROMPT_IMAGE = os.path.join(ASSETS_DIR, "Выбери цвет авто.jpg")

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
WAIT_COLOR = "WAIT_COLOR"
WAIT_CONFIRM = "WAIT_CONFIRM"
WAIT_EMAIL = "WAIT_EMAIL"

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
}

BUTTON_LABELS = {
    "change_car_color": "Сменить цвет авто",
    "fit_disk_placeholder": "Примерить диск",
    "color_1": "Белый",
    "color_2": "Черный",
    "color_3": "Серебристый",
    "color_4": "Синий",
    "color_5": "Красный",
    "color_6": "Зеленый",
    "color_7": "Желтый",
    "color_8": "Оранжевый",
    "examples": "Примеры",
    "balance": "Узнать баланс",
    "tarif": "Тарифы",
    "help": "Поддержка",
    "info": "Инфо",
    "buy_tariffs": "Купить",
    "buy_tariff_1": "Купить 1 генерацию",
    "buy_tariff_3": "Купить 3 генерации",
    "buy_tariff_5": "Купить 5 генераций",
    "buy_tariff_10": "Купить 10 генераций",
    "submit_generation": "Отправить загруженные",
    "restart_generation": "Заполнить заново",
    "fill_test_email": "Вставить тестовую почту",
    "main_menu": "В главное меню",
    "help_disk": "Неточная отрисовка дисков",
    "help_car": "Неточная отрисовка автомобиля",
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

TEXT_CAR_PROMPT = (
    "🤖 Выбрано: сменить цвет авто.\n\n"
    "🚗 Загрузи фото своего авто.\n\n"
    "📷 Для точной идентификации авто рекомендуем сделать фото с переднего угла.\n\n"
    "ℹ️ Обрати внимание: китайские и российские автомобили нейросеть может отрисовать с неточностями."
)

TEXT_COLOR_PROMPT = (
    "🤖 Теперь выбери желаемый цвет пленки.\n\n"
    "🎨 Как выбрать цвет для твоего авто:\n\n"
    "*Доступно для тестовой генерации:*\n"
    "1️⃣ По номеру цвета из нашей коллекции (смотри изображение выше). Отправь цифру в ответ на это сообщение.\n\n"
    "*Доступно в платных тарифах:*\n"
    "2️⃣ По цвету RAL из каталога. Укажи код цвета RAL из каталога "
    "(https://carmeleon.ru/ral.html) (например, 1003).\n\n"
    "3️⃣ По фото другого автомобиля или пленки в нужном цвете. Перейди по ссылке, "
    "загрузи фото, скопируй код цвета RAL (например, RAL 1001) и пришли ответным сообщением. "
    "Рекомендуем выбирать более светлую часть авто/пленки. "
    "(ссылка: https://carmeleon.ru/opredelenie-cveta.html)\n\n"
    "Выбери подходящий вариант и отправь его нам👇"
)

TEXT_CONFIRM = (
    "Ты успешно выбрал цвет авто 👍\n\n"
    "Отправляя на генерацию, вы принимаете условия:\n"
    "https://telegra.ph/Usloviya-10-07-9\n\n"
    "ℹ️ 1 цвет = 1 генерация\n\n"
    "✅ Отправить на генерацию или заполнить заявку заново?"
)

TEXT_AFTER_SEND = (
    "🤖 Фото получено! Начинаю его обработку, обычно это занимает до 5 минут. "
    "В редких случаях генерация может занять до 10-15 минут. "
    "Как только фото будет готово - пришлю тебе уведомление.\n\n"
    "Пока идет генерация ты можешь отправить еще 👇"
)

TEXT_FIT_DISK_PLACEHOLDER = (
    "🤖 Для примерки дисков в данный момент у нас реализован отдельный бот 💎\n\n"
    "🔗 Ссылка: @toprims_bot\n\n"
    "В текущем боте по прежнему можно сменить цвет авто ✨"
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
    "Сейчас примерка дисков вынесена в отдельного бота. Если нужна именно примерка — "
    "воспользуйтесь @toprims_bot."
)

TEXT_HELP_CAR = (
    "Неточная отрисовка автомобиля?\n\n"
    "📷 Для точной идентификации авто рекомендуем сделать четкое фото с переднего угла "
    "в светлое время.\n\n"
    "ℹ️ С некоторыми моделями и цветами нейросеть может допускать небольшие погрешности."
)


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def telegram_api_url(method: str) -> str:
    return f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"


def telegram_file_url(file_path: str) -> str:
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"


def start_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🎨 Сменить цвет авто", "callback_data": "change_car_color"}],
            [{"text": "⚙️ Примерить диск", "callback_data": "fit_disk_placeholder"}],
            [{"text": "📦 Примеры", "callback_data": "examples"}],
            [{"text": "🔑 Узнать баланс", "callback_data": "balance"}],
        ]
    }


def examples_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🎨 Сменить цвет авто", "callback_data": "change_car_color"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def welcome_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "Да, покажи", "callback_data": "examples"}],
            [{"text": "Нет, сразу к делу", "callback_data": "change_car_color"}],
        ]
    }


def uslugi_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🎨 Сменить цвет авто", "callback_data": "change_car_color"}],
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


def color_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "1", "callback_data": "color_1"},
                {"text": "2", "callback_data": "color_2"},
                {"text": "3", "callback_data": "color_3"},
                {"text": "4", "callback_data": "color_4"},
            ],
            [
                {"text": "5", "callback_data": "color_5"},
                {"text": "6", "callback_data": "color_6"},
                {"text": "7", "callback_data": "color_7"},
                {"text": "8", "callback_data": "color_8"},
            ],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def confirm_generation_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "✅ Отправить загруженные →", "callback_data": "submit_generation"}],
            [{"text": "✖️ Заполнить заново", "callback_data": "restart_generation"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def after_send_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🔥 Сделать еще генерацию", "callback_data": "change_car_color"}],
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


def fit_disk_placeholder_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "Перейти ➡️", "url": "https://t.me/toprims_bot"}],
            [{"text": "Назад", "callback_data": "main_menu"}],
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
            [{"text": "🎨 Сменить цвет авто", "callback_data": "change_car_color"}],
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
            },
            "draft": {
                "car_url": None,
                "car_file_id": None,
                "color": None,
            },
            "payment": {
                "selected_tariff_id": None,
                "email": None,
                "payment_id": None,
                "payment_url": None,
            },
            "submit_in_progress": False,
        }
    return SESSIONS[chat_id]


def reset_draft(session: Dict[str, Any]) -> None:
    session["draft"] = {
        "car_url": None,
        "car_file_id": None,
        "color": None,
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


def create_request_log(telegram_id: int, car_photo_url: str, second_value: str, cost: int = 1) -> None:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(telegram_id),
        "car_photo_url": car_photo_url,
        "wheel_photo_url": second_value,
        "cost": cost,
    }
    safe_post_json(f"{INTERNAL_API_URL}/requests", payload, timeout=5)


def check_balance(telegram_id: int, cost: int = 1) -> Optional[dict]:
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


def send_to_make_formdata(fields: dict) -> dict:
    if not MAKE_WEBHOOK_URL:
        return {"ok": False, "error": "MAKE_WEBHOOK_URL not set"}

    try:
        resp = requests.post(MAKE_WEBHOOK_URL, data=fields, timeout=25)
        log.info("MAKE POST -> %s | response=%s", resp.status_code, resp.text)
        return {"ok": True, "status": resp.status_code, "text": resp.text}
    except Exception as e:
        log.exception("MAKE POST failed")
        return {"ok": False, "error": str(e)}


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def show_main_menu(chat_id: int) -> None:
    send_message(chat_id, TEXT_START, reply_markup=start_inline_keyboard())


def show_welcome_new(chat_id: int) -> None:
    send_message(chat_id, TEXT_WELCOME_NEW, reply_markup=welcome_inline_keyboard())


def show_uslugi(chat_id: int) -> None:
    send_message(chat_id, TEXT_USLUGI, reply_markup=uslugi_inline_keyboard())


def show_tarif(chat_id: int) -> None:
    send_message(chat_id, TEXT_TARIF, reply_markup=tarif_inline_keyboard())


def show_info(chat_id: int) -> None:
    send_message(chat_id, TEXT_INFO, reply_markup=info_inline_keyboard())


def show_help(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP, reply_markup=help_inline_keyboard())


def show_help_disk(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_DISK, reply_markup=back_help_inline_keyboard())


def show_help_car(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_CAR, reply_markup=back_help_inline_keyboard())


def show_change_car_color_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, CAR_PROMPT_IMAGE)
    send_message(chat_id, TEXT_CAR_PROMPT, reply_markup=prompt_back_inline_keyboard())


def show_color_prompt(chat_id: int) -> None:
    send_local_photo(chat_id, COLOR_PROMPT_IMAGE)
    send_message(chat_id, TEXT_COLOR_PROMPT, reply_markup=color_inline_keyboard())


def show_fit_disk_placeholder(chat_id: int) -> None:
    send_message(chat_id, TEXT_FIT_DISK_PLACEHOLDER, reply_markup=fit_disk_placeholder_inline_keyboard())


def show_buy_tariffs(chat_id: int) -> None:
    send_message(chat_id, TEXT_TARIF_PICK, reply_markup=buy_inline_keyboard())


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
    send_message(chat_id, f"🔑 Текущий баланс: {value}", reply_markup=balance_inline_keyboard())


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


def handle_start(chat_id: int, from_user: dict) -> None:
    session = ensure_session(chat_id, from_user)
    session["state"] = WAIT_CAR
    session["user"] = {
        "chat_id": chat_id,
        "username": from_user.get("username", "") or "",
        "first_name": from_user.get("first_name", "") or "",
        "last_name": from_user.get("last_name", "") or "",
        "registered_at": ts(),
        "bot_user_id": session["user"].get("bot_user_id"),
    }
    reset_draft(session)
    reset_payment(session)
    show_main_menu(chat_id)


def handle_car_photo(chat_id: int, from_user: dict, file_id: str) -> None:
    session = ensure_session(chat_id, from_user)
    file_bytes, _ = download_telegram_file(file_id)
    filename = f"{chat_id}_car_{int(datetime.now().timestamp())}.jpg"
    uploaded_url = save_file_to_public_uploads(file_bytes, filename)
    session["draft"]["car_url"] = uploaded_url
    session["draft"]["car_file_id"] = file_id
    session["state"] = WAIT_COLOR
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)
    show_color_prompt(chat_id)


def handle_color_input(chat_id: int, color_value: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return

    color_value = (color_value or "").strip()
    if not color_value:
        send_message(chat_id, "Укажи номер цвета 1-8 или код RAL.", reply_markup=color_inline_keyboard())
        return

    session["draft"]["color"] = color_value
    session["state"] = WAIT_CONFIRM

    send_message(chat_id, "Анализируем данные...⚙️")

    car_file_id = session["draft"].get("car_file_id")
    if car_file_id:
        send_existing_photo(
            chat_id,
            car_file_id,
            caption=f"📷 Фото авто\n🎨 Выбранный цвет: {color_value}",
        )

    send_message(chat_id, TEXT_CONFIRM, reply_markup=confirm_generation_inline_keyboard())


def handle_confirm_yes(chat_id: int, callback_message: Optional[dict] = None) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return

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

        balance_info = check_balance(chat_id, cost=1)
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
        car_url = draft.get("car_url")
        color_value = draft.get("color")

        if not car_url or not color_value:
            send_message(chat_id, "Не хватает данных заявки. Нажми /start и попробуй заново.")
            return

        send_message(chat_id, TEXT_AFTER_SEND, reply_markup=after_send_inline_keyboard())
        create_request_log(chat_id, car_url, str(color_value), cost=1)

        if MAKE_WEBHOOK_URL:
            fields = {
                "chat_id": str(user["chat_id"]),
                "photo": car_url,
                "color": color_value,
                "disk": color_value,
                "username": user["username"] or "",
            }
            send_to_make_formdata(fields)
            send_message(chat_id, "✅ Заявка отправлена.")
        else:
            send_message(
                chat_id,
                "✅ Заявка сохранена в сервисе.\n\n"
                "MAKE_WEBHOOK_URL не задан, поэтому во внешний сценарий Make я её пока не отправлял.",
                reply_markup=after_send_inline_keyboard(),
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

    reset_draft(session)
    session["state"] = WAIT_CAR
    show_change_car_color_prompt(chat_id)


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
        send_message(chat_id, "Пожалуйста, введи корректный email.\n\nПример: example@mail.ru", reply_markup=email_inline_keyboard())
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


def process_callback(chat_id: int, data: str):
    if data == "main_menu":
        show_main_menu(chat_id)
        return None

    if data == "change_car_color":
        session = SESSIONS.get(chat_id)
        if session:
            session["state"] = WAIT_CAR
            reset_draft(session)
        show_change_car_color_prompt(chat_id)
        return None

    if data == "fit_disk_placeholder":
        show_fit_disk_placeholder(chat_id)
        return None

    if data in {"color_1", "color_2", "color_3", "color_4", "color_5", "color_6", "color_7", "color_8"}:
        handle_color_input(chat_id, data.split("_")[1])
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
        session = SESSIONS.get(chat_id)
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
                sent_by="user"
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

        session["state"] = WAIT_CAR
        reset_draft(session)
        reset_payment(session)

        log_message(chat_id, text, "in", "user")

        if is_new_user and balance_value <= 1.0:
            show_welcome_new(chat_id)
            try:
                requests.patch(
                    f"{INTERNAL_API_URL}/user-status/{PROJECT_ID}/{chat_id}",
                    json={"is_new_user": False},
                    timeout=5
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
        handle_color_input(chat_id, text.strip())
        return {"ok": True}

    if "photo" in message and message["photo"]:
        best_photo = message["photo"][-1]
        file_id = best_photo["file_id"]

        try:
            if state == WAIT_CAR:
                handle_car_photo(chat_id, from_user, file_id)
            elif state == WAIT_COLOR:
                send_message(chat_id, "Сейчас я жду номер цвета 1-8 или код RAL текстом.")
            elif state == WAIT_CONFIRM:
                send_message(chat_id, "Используй кнопку подтверждения под сообщением.")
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
    log.info("COLOR_PROMPT_IMAGE exists=%s path=%s", os.path.exists(COLOR_PROMPT_IMAGE), COLOR_PROMPT_IMAGE)

    uvicorn.run(app, host="0.0.0.0", port=PORT)