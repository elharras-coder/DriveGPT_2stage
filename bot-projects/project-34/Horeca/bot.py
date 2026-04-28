import json
import logging
import os
import re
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

VOICE_TOKENS_PER_MINUTE = float(os.getenv("VOICE_TOKENS_PER_MINUTE", "3"))
PHOTO_REQUEST_COST = float(os.getenv("PHOTO_REQUEST_COST", "5"))
MAKE_WEBHOOK_URL_VOICE = os.getenv(
    "MAKE_WEBHOOK_URL_VOICE",
    "https://hook.eu2.make.com/dndascamn3qa1ehjuzaa7d32txy9pxqd",
).strip()
MAKE_WEBHOOK_URL_GENERATE = os.getenv(
    "MAKE_WEBHOOK_URL_GENERATE",
    "https://hook.eu2.make.com/wqvbp2tke6pvgwfi9uingew7fsgf18au",
).strip()
MAKE_WEBHOOK_URL_EDIT = os.getenv(
    "MAKE_WEBHOOK_URL_EDIT",
    "https://hook.eu2.make.com/wqvbp2tke6pvgwfi9uingew7fsgf18au",
).strip()

UPLOAD_DIR = "/opt/drivegpt/uploads"
PUBLIC_UPLOAD_BASE_URL = "https://api.drivegpt.pro/uploads"

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN / TELEGRAM_TOKEN not set")

app = FastAPI()

WAIT_MENU = "WAIT_MENU"
WAIT_VOICE = "WAIT_VOICE"
WAIT_GEN_PROMPT = "WAIT_GEN_PROMPT"
WAIT_GEN_RAZ = "WAIT_GEN_RAZ"
WAIT_EDIT_FIRST_PHOTO = "WAIT_EDIT_FIRST_PHOTO"
WAIT_EDIT_SECOND_OR_PROMPT = "WAIT_EDIT_SECOND_OR_PROMPT"
WAIT_EDIT_PROMPT_AFTER_SECOND = "WAIT_EDIT_PROMPT_AFTER_SECOND"
WAIT_CONFIRM = "WAIT_CONFIRM"
WAIT_EMAIL = "WAIT_EMAIL"

MODE_NONE = "none"
MODE_VOICE = "voice"
MODE_PHOTO_GENERATE = "photo_generate"
MODE_PHOTO_EDIT = "photo_edit"

SESSIONS: Dict[int, Dict[str, Any]] = {}

TARIFFS = {
    "tariff_1": {
        "amount": 100.0,
        "generations_to_add": 100,
        "label": "100 токенов",
        "button": "✅ 100₽",
        "description": "100 токенов",
    },
    "tariff_2": {
        "amount": 200.0,
        "generations_to_add": 200,
        "label": "200 токенов",
        "button": "✅ 200₽",
        "description": "200 токенов",
    },
    "tariff_3": {
        "amount": 300.0,
        "generations_to_add": 300,
        "label": "300 токенов",
        "button": "✅ 300₽",
        "description": "300 токенов",
    },
}

BUTTON_LABELS = {
    "voice_to_message": "🔊 Voice-to-message",
    "photo_menu": "🎨 Создать/редактировать фото",
    "help": "❓ Поддержка",
    "tarif": "💎 Тарифы",
    "main_menu": "В главное меню",
    "/start": "В главное меню",
    "photo_generate": "🖼 Сгенерировать новое",
    "/genphoto": "🔥 Сгенерировать еще",
    "photo_edit": "✍️ Изменить",
    "/editphoto": "🔥 Изменить еще",
    "format_1_1": "1:1",
    "format_3_2": "3:2",
    "format_2_3": "2:3",
    "format_3_4": "3:4",
    "format_9_16": "9:16",
    "format_16_9": "16:9",
    "submit_generation": "Отправить на генерацию",
    "restart_generation": "Заполнить заново",
    "balance": "Узнать баланс",
    "buy_tariffs": "Купить",
    "buy_tariff_1": "Купить 100 токенов",
    "buy_tariff_2": "Купить 200 токенов",
    "buy_tariff_3": "Купить 300 токенов",
    "pay_100": "✅ 100₽",
    "pay_200": "✅ 200₽",
    "pay_300": "✅ 300₽",
    "fill_test_email": "Вставить тестовую почту",
}

TEXT_HELP = (
    "🤖 Ты в поддержке бота.\n\n"
    "Если возникли вопросы по работе с голосовыми, фото или оплатой — пиши @help_drivegpt."
)

TEXT_TARIF = (
    "Выберите желаемое количество токенов👇\n\n"
    "Расшифровка - 3 токена/минута\n"
    "Генерация-редактирование фото - 5 токенов/фото.\n\n"
    "1 токен = 1₽"
)

TEXT_VOICE_START = "🎙 Выбрано: Voice-to-message.\n\nЗапишите голосовое или отправьте аудио 🎙"
TEXT_PHOTO_MENU = (
    "🖼 Выбрано: Работа с фото.\n\n"
    "Сгенерировать новое фото или изменить загруженное?\n\n"
    "Выберите пункт меню👇"
)
TEXT_PHOTO_GENERATE_PROMPT = "🖼 Выбрано: Сгенерировать новое фото.\n\nВведите промпт для генерации 👇"
TEXT_PHOTO_EDIT_START = "✍️ Выбрано: Изменить фото.\n\nПрикрепите фото 📎"
TEXT_PHOTO_EDIT_NEXT = (
    "📌 Первое фото получено.\n\n"
    "Теперь вы можете:\n"
    "• прислать ещё одно фото\n"
    "• или сразу ввести промпт\n\n"
    "Максимум: 2 изображения."
)
TEXT_PHOTO_EDIT_PROMPT_AFTER_SECOND = "📌 Второе фото получено.\n\nТеперь введите промпт для редактирования 👇"
TEXT_PROCESSING = "Готовлю ответ...⌛"

TEXT_RATIO_PROMPT = (
    "✅ Вы успешно добавили промт.\n\n"
    "<blockquote>"
    "▉ 1:1 — квадрат, для аватарок и постов\n"
    "▅ 3:2 — фото и печать\n"
    "▌ 2:3 — постеры и портреты\n"
    "▌ 3:4 — для мобильных фото\n"
    "▌ 9:16 — Reels, Stories, Shorts\n"
    "▅ 16:9 — широкоформат, видео и обложки"
    "</blockquote>\n"
    "Выберите размер фото для генерации 👇"
)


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
            "state": WAIT_MENU,
            "mode": MODE_NONE,
            "user": {
                "chat_id": chat_id,
                "username": from_user.get("username", "") or "",
                "first_name": from_user.get("first_name", "") or "",
                "last_name": from_user.get("last_name", "") or "",
                "registered_at": ts(),
                "bot_user_id": None,
            },
            "draft": {},
            "payment": {
                "selected_tariff_id": None,
                "email": None,
                "payment_id": None,
                "payment_url": None,
            },
            "submit_in_progress": False,
        }
        reset_draft(SESSIONS[chat_id])
    else:
        # Обновляем username/имя, если пользователь изменил их в Telegram.
        user = SESSIONS[chat_id]["user"]
        user["username"] = from_user.get("username", "") or user.get("username", "") or ""
        user["first_name"] = from_user.get("first_name", "") or user.get("first_name", "") or ""
        user["last_name"] = from_user.get("last_name", "") or user.get("last_name", "") or ""
    return SESSIONS[chat_id]


def reset_draft(session: Dict[str, Any]) -> None:
    session["draft"] = {
        "audio_file_id": None,
        "audio_file_url": None,
        "audio_seconds": 0.0,
        "voice_cost": 0.0,
        "prompt": None,
        "raz": None,
        "photo_file_id": None,
        "photo_file_id_2": None,
        "photo_url": None,
        "photo_url_2": None,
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


def create_request_log(telegram_id: int, first_url: str, second_url: str, cost: float = 1.0) -> None:
    payload = {
        "project_id": PROJECT_ID,
        "telegram_id": str(telegram_id),
        "car_photo_url": first_url,
        "wheel_photo_url": second_url,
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


def extract_balance_value(balance_info: Optional[dict]) -> float:
    if not balance_info:
        return 0.0
    raw = (
        balance_info.get("balance")
        or balance_info.get("generations_balance")
        or balance_info.get("current_balance")
        or 0
    )
    try:
        return float(raw)
    except Exception:
        return 0.0


def get_current_balance(chat_id: int) -> float:
    info = check_balance(chat_id, cost=0)
    if info is None:
        info = check_balance(chat_id, cost=1)
    return extract_balance_value(info)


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


def send_message(
    chat_id: int,
    text: str,
    reply_markup: Optional[dict] = None,
    parse_mode: Optional[str] = None,
) -> Optional[dict]:
    payload = {
        "chat_id": chat_id,
        "text": text,
        "link_preview_options": {"is_disabled": True},
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    if parse_mode:
        payload["parse_mode"] = parse_mode

    try:
        resp = requests.post(telegram_api_url("sendMessage"), json=payload, timeout=20)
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


def send_media_group(chat_id: int, media: list[dict]) -> Optional[dict]:
    data = {"chat_id": str(chat_id), "media": json.dumps(media, ensure_ascii=False)}
    try:
        resp = requests.post(telegram_api_url("sendMediaGroup"), data=data, timeout=30)
        log.info("sendMediaGroup -> %s | response=%s", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        log.error("send_media_group failed: %s", e)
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


def download_telegram_file(file_id: str) -> tuple[bytes, str, str]:
    file_path = get_file_path(file_id)
    file_url = telegram_file_url(file_path)
    resp = requests.get(file_url, timeout=60)
    log.info(
        "download telegram file -> %s | content-type=%s | bytes=%s",
        resp.status_code,
        resp.headers.get("Content-Type"),
        len(resp.content),
    )
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "application/octet-stream")
    return resp.content, content_type, file_path


def send_to_make_formdata(fields: dict, webhook_url: str) -> dict:
    if not webhook_url:
        return {"ok": False, "error": "webhook_url not set"}
    try:
        resp = requests.post(webhook_url, data=fields, timeout=25)
        log.info("MAKE POST %s -> %s | response=%s", webhook_url, resp.status_code, resp.text)
        return {"ok": True, "status": resp.status_code, "text": resp.text}
    except Exception as e:
        log.exception("MAKE POST failed")
        return {"ok": False, "error": str(e)}


def calc_voice_cost(duration_sec: int) -> float:
    cost = round((float(duration_sec) / 60.0) * VOICE_TOKENS_PER_MINUTE, 1)
    if duration_sec > 0 and cost < 0.1:
        cost = 0.1
    return cost


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def build_main_menu_text(chat_id: int) -> str:
    balance = get_current_balance(chat_id)
    return (
        "🤖 HorecaGPT! Со мной все проще, чем кажется 😉\n\n"
        f"Баланс токенов: {format_tokens(balance)}\n\n"
        "Выбери пункт меню:"
    )


def main_menu_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🔊 Voice-to-message", "callback_data": "voice_to_message"}],
            [{"text": "🖼 Создать/редактировать фото", "callback_data": "photo_menu"}],
            [{"text": "❓ Поддержка", "callback_data": "help"}],
            [{"text": "💎 Тарифы", "callback_data": "tarif"}],
        ]
    }


def photo_menu_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "В главное меню", "callback_data": "main_menu"}],
            [{"text": "🖼 Сгенерировать новое", "callback_data": "photo_generate"}],
            [{"text": "✍️ Изменить", "callback_data": "photo_edit"}],
        ]
    }


def ratio_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "1:1", "callback_data": "format_1_1"}],
            [{"text": "3:2", "callback_data": "format_3_2"}],
            [{"text": "2:3", "callback_data": "format_2_3"}],
            [{"text": "3:4", "callback_data": "format_3_4"}],
            [{"text": "9:16", "callback_data": "format_9_16"}],
            [{"text": "16:9", "callback_data": "format_16_9"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def confirm_generation_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "✅ Отправить на генерацию", "callback_data": "submit_generation"}],
            [{"text": "✖️ Заполнить заново", "callback_data": "restart_generation"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def make_result_keyboard(mode: str = MODE_PHOTO_GENERATE) -> dict:
    """Клавиатура, которую можно скопировать в Make для итогового ответа.

    Для генерации можно использовать callback_data: /genphoto.
    Для редактирования можно использовать callback_data: /editphoto.
    /start и main_menu оба поддерживаются ботом.
    """
    again_callback = "/editphoto" if mode == MODE_PHOTO_EDIT else "/genphoto"
    return {
        "inline_keyboard": [
            [{"text": "Сгенерировать еще🔥", "callback_data": again_callback}],
            [{"text": "В главное меню", "callback_data": "/start"}],
        ]
    }


def after_send_inline_keyboard(mode: str) -> dict:
    callback_data = "main_menu"
    button_text = "🔥 Сделать еще"
    if mode == MODE_PHOTO_GENERATE:
        callback_data = "photo_generate"
    elif mode == MODE_PHOTO_EDIT:
        callback_data = "photo_edit"
    elif mode == MODE_VOICE:
        callback_data = "voice_to_message"
        button_text = "🔥 Сделать еще расшифровку"
    return {
        "inline_keyboard": [
            [{"text": button_text, "callback_data": callback_data}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    }


def buy_inline_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": TARIFFS["tariff_1"]["button"], "callback_data": "buy_tariff_1"}],
            [{"text": TARIFFS["tariff_2"]["button"], "callback_data": "buy_tariff_2"}],
            [{"text": TARIFFS["tariff_3"]["button"], "callback_data": "buy_tariff_3"}],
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


def show_main_menu(chat_id: int) -> None:
    send_message(chat_id, build_main_menu_text(chat_id), reply_markup=main_menu_keyboard())


def show_help(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})


def show_tarif(chat_id: int) -> None:
    send_message(chat_id, TEXT_TARIF, reply_markup=buy_inline_keyboard())


def show_balance_result(chat_id: int) -> None:
    send_message(chat_id, f"🔑 Текущий баланс: {format_tokens(get_current_balance(chat_id))}", reply_markup={
        "inline_keyboard": [
            [{"text": "💎 Купить", "callback_data": "buy_tariffs"}],
            [{"text": "🏠 В главное меню", "callback_data": "main_menu"}],
        ]
    })


def show_voice_start(chat_id: int) -> None:
    send_message(chat_id, TEXT_VOICE_START, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})


def show_photo_menu(chat_id: int) -> None:
    send_message(chat_id, TEXT_PHOTO_MENU, reply_markup=photo_menu_keyboard())


def show_photo_generate_prompt(chat_id: int) -> None:
    send_message(chat_id, TEXT_PHOTO_GENERATE_PROMPT, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})


def show_ratio_prompt(chat_id: int) -> None:
    send_message(chat_id, TEXT_RATIO_PROMPT, reply_markup=ratio_keyboard(), parse_mode="HTML")


def show_photo_edit_start(chat_id: int) -> None:
    send_message(chat_id, TEXT_PHOTO_EDIT_START, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})


def show_generate_summary(chat_id: int, prompt: str, raz: str) -> None:
    send_message(chat_id, "Анализируем данные...⚙️")
    send_message(
        chat_id,
        f"🖼 Генерация нового изображения\n\n"
        f"Промпт: {prompt}\n"
        f"Формат: {raz}\n\n"
        f"ℹ️ Стоимость: {format_tokens(PHOTO_REQUEST_COST)} токенов\n\n"
        "✅ Отправить на генерацию или заполнить заявку заново?",
        reply_markup=confirm_generation_inline_keyboard(),
    )


def show_edit_summary(chat_id: int, session: Dict[str, Any]) -> None:
    send_message(chat_id, "Анализируем данные...⚙️")
    draft = session["draft"]
    prompt = draft.get("prompt") or ""
    photo1 = draft.get("photo_file_id")
    photo2 = draft.get("photo_file_id_2")
    if photo1 and photo2:
        media = [
            {"type": "photo", "media": photo1, "caption": f"✍️ Редактирование фото\nПромпт: {prompt}"},
            {"type": "photo", "media": photo2},
        ]
        send_media_group(chat_id, media)
    elif photo1:
        send_existing_photo(chat_id, photo1, caption=f"✍️ Редактирование фото\nПромпт: {prompt}")
    send_message(
        chat_id,
        f"ℹ️ Стоимость: {format_tokens(PHOTO_REQUEST_COST)} токенов\n\n"
        "✅ Отправить на генерацию или заполнить заявку заново?",
        reply_markup=confirm_generation_inline_keyboard(),
    )


def ask_for_email(chat_id: int, tariff_label: str, amount: float, generations_to_add: int) -> None:
    send_message(
        chat_id,
        f"Выбран тариф:\n{tariff_label} — {int(amount)}₽\n"
        f"Токенов будет начислено: {generations_to_add}\n\n"
        "Введите email для формирования ссылки на оплату.",
        reply_markup=email_inline_keyboard(),
    )


def show_payment_link(chat_id: int, payment_url: str, tariff_label: str) -> None:
    payment_msg = f"Отлично! Ссылка на оплату для тарифа «{tariff_label}» готова.\n\nСсылка:\n{payment_url}"
    send_message(chat_id, payment_msg, reply_markup=payment_link_keyboard(payment_url))


def begin_voice_mode(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    reset_draft(session)
    session["mode"] = MODE_VOICE
    session["state"] = WAIT_VOICE
    show_voice_start(chat_id)


def begin_photo_generate_mode(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    reset_draft(session)
    session["mode"] = MODE_PHOTO_GENERATE
    session["state"] = WAIT_GEN_PROMPT
    show_photo_generate_prompt(chat_id)


def begin_photo_edit_mode(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    reset_draft(session)
    session["mode"] = MODE_PHOTO_EDIT
    session["state"] = WAIT_EDIT_FIRST_PHOTO
    show_photo_edit_start(chat_id)


def store_uploaded_photo(chat_id: int, file_id: str, slot: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    file_bytes, _, _ = download_telegram_file(file_id)
    filename = f"{chat_id}_photo_{slot}_{int(datetime.now().timestamp())}.jpg"
    uploaded_url = save_file_to_public_uploads(file_bytes, filename)
    if slot == 1:
        session["draft"]["photo_file_id"] = file_id
        session["draft"]["photo_url"] = uploaded_url
    else:
        session["draft"]["photo_file_id_2"] = file_id
        session["draft"]["photo_url_2"] = uploaded_url
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)


def handle_voice_file(chat_id: int, from_user: dict, file_id: str, duration_sec: int = 0) -> None:
    session = ensure_session(chat_id, from_user)
    voice_cost = calc_voice_cost(duration_sec)

    balance_info = check_balance(chat_id, cost=voice_cost)
    if not balance_info:
        send_message(
            chat_id,
            "Не удалось проверить баланс. Попробуй ещё раз чуть позже.",
            reply_markup=low_balance_inline_keyboard(),
        )
        session["state"] = WAIT_MENU
        session["mode"] = MODE_NONE
        return

    allowed = balance_info.get("allowed", True)
    current_balance = extract_balance_value(balance_info)
    if (allowed is False) or current_balance < voice_cost:
        send_message(
            chat_id,
            f"Для обработки этого голосового нужно {format_tokens(voice_cost)} токена(ов).\n\n"
            f"Сейчас на балансе: {format_tokens(current_balance)}.\n"
            "Пополните баланс и попробуйте снова.",
            reply_markup=low_balance_inline_keyboard(),
        )
        session["state"] = WAIT_MENU
        session["mode"] = MODE_NONE
        return

    send_message(chat_id, TEXT_PROCESSING)

    file_bytes, _, file_path = download_telegram_file(file_id)
    ext = os.path.splitext(file_path)[1] or ".ogg"
    filename = f"{chat_id}_voice_{int(datetime.now().timestamp())}{ext}"
    gs_url = save_file_to_public_uploads(file_bytes, filename)

    session["draft"]["audio_file_id"] = file_id
    session["draft"]["audio_file_url"] = gs_url
    session["draft"]["audio_seconds"] = float(duration_sec or 0)
    session["draft"]["voice_cost"] = voice_cost

    log_message(chat_id, None, "in", "user", media_url=gs_url)
    create_request_log(chat_id, gs_url, "", cost=voice_cost)

    make_result = send_to_make_formdata(
        {
            "chat_id": str(chat_id),
            "gs": gs_url,
        },
        MAKE_WEBHOOK_URL_VOICE,
    )

    if not make_result.get("ok"):
        send_message(
            chat_id,
            "Не удалось отправить заявку на обработку голосового. Попробуйте ещё раз чуть позже.",
            reply_markup=after_send_inline_keyboard(MODE_VOICE),
        )
        session["state"] = WAIT_VOICE
        session["mode"] = MODE_VOICE
        reset_draft(session)
        return

    send_message(
        chat_id,
        f"🎙 Голосовое отправлено в обработку.\n"
        f"⏱ Длительность: {format_tokens(duration_sec)} сек.\n"
        f"💸 Будет списано: {format_tokens(voice_cost)} токена(ов).",
        reply_markup=after_send_inline_keyboard(MODE_VOICE),
    )
    send_message(chat_id, "Можете сразу отправить следующее голосовое 🎙")

    session["state"] = WAIT_VOICE
    session["mode"] = MODE_VOICE
    reset_draft(session)


def handle_generate_prompt(chat_id: int, prompt: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    session["draft"]["prompt"] = prompt.strip()
    session["state"] = WAIT_GEN_RAZ
    show_ratio_prompt(chat_id)


def handle_generate_ratio(chat_id: int, raz: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    session["draft"]["raz"] = raz.strip()
    session["state"] = WAIT_CONFIRM
    show_generate_summary(chat_id, session["draft"].get("prompt", ""), session["draft"].get("raz", ""))


def handle_edit_prompt(chat_id: int, prompt: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        return
    session["draft"]["prompt"] = prompt.strip()
    session["state"] = WAIT_CONFIRM
    show_edit_summary(chat_id, session)


def handle_confirm_yes(chat_id: int, callback_message: Optional[dict] = None) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return
    if session.get("submit_in_progress"):
        return
    if session.get("mode") not in {MODE_PHOTO_GENERATE, MODE_PHOTO_EDIT}:
        send_message(chat_id, "Сейчас нет активной заявки для отправки.")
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

        balance_info = check_balance(chat_id, cost=PHOTO_REQUEST_COST)
        balance_value = extract_balance_value(balance_info)
        if balance_info is None or balance_info.get("allowed") is False or balance_value < PHOTO_REQUEST_COST:
            send_message(
                chat_id,
                f"💎 Текущее количество токенов: {format_tokens(balance_value)}\n\n"
                f"Для этой операции нужно минимум {format_tokens(PHOTO_REQUEST_COST)} токенов.",
                reply_markup=low_balance_inline_keyboard(),
            )
            return

        # Важно: оставляем только сообщение «Готовлю ответ...» без клавиатуры и без «Заявка отправлена».
        send_message(chat_id, TEXT_PROCESSING)

        draft = session["draft"]
        user = session["user"]
        active_mode = session["mode"]

        if active_mode == MODE_PHOTO_GENERATE:
            fields = {
                "chat_id": str(user["chat_id"]),
                "prompt": draft.get("prompt", ""),
                "username": user.get("username", ""),
                "raz": draft.get("raz", ""),
            }
            webhook_url = MAKE_WEBHOOK_URL_GENERATE
            create_request_log(chat_id, "", "", cost=PHOTO_REQUEST_COST)
        else:
            fields = {
                "chat_id": str(user["chat_id"]),
                "prompt": draft.get("prompt", ""),
                "username": user.get("username", ""),
                "photo": draft.get("photo_url", "") or "",
                "photo2": draft.get("photo_url_2", "") or "",
            }
            webhook_url = MAKE_WEBHOOK_URL_EDIT
            create_request_log(
                chat_id,
                draft.get("photo_url", "") or "",
                draft.get("photo_url_2", "") or "",
                cost=PHOTO_REQUEST_COST,
            )

        make_result = send_to_make_formdata(fields, webhook_url)
        if not make_result.get("ok"):
            send_message(chat_id, "❌ Не удалось отправить заявку.", reply_markup=after_send_inline_keyboard(active_mode))
            return

        session["state"] = WAIT_MENU
        session["mode"] = MODE_NONE
        reset_draft(session)
    finally:
        session["submit_in_progress"] = False


def handle_confirm_no(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return
    mode = session.get("mode")
    reset_draft(session)
    if mode == MODE_PHOTO_GENERATE:
        begin_photo_generate_mode(chat_id)
    elif mode == MODE_PHOTO_EDIT:
        begin_photo_edit_mode(chat_id)
    else:
        show_main_menu(chat_id)


def begin_payment_flow(chat_id: int, tariff_id: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session or tariff_id not in TARIFFS:
        send_message(chat_id, "Не удалось определить тариф.")
        return
    tariff = TARIFFS[tariff_id]
    session["payment"]["selected_tariff_id"] = tariff_id
    session["state"] = WAIT_EMAIL
    ask_for_email(chat_id, tariff["label"], tariff["amount"], tariff["generations_to_add"])


def handle_email_input(chat_id: int, email: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start")
        return
    if not is_valid_email(email):
        send_message(chat_id, "Пожалуйста, введи корректный email.", reply_markup=email_inline_keyboard())
        return

    tariff_id = session["payment"].get("selected_tariff_id")
    if not tariff_id or tariff_id not in TARIFFS:
        send_message(chat_id, "Не удалось определить выбранный тариф.")
        session["state"] = WAIT_MENU
        reset_payment(session)
        return

    tariff = TARIFFS[tariff_id]
    payment_resp = create_payment_link(
        telegram_id=chat_id,
        amount=tariff["amount"],
        generations_to_add=tariff["generations_to_add"],
        description=tariff["description"],
    )
    if not payment_resp:
        send_message(chat_id, "Сервис оплаты временно недоступен. Попробуй ещё раз чуть позже.")
        session["state"] = WAIT_MENU
        return

    payment_url = payment_resp.get("payment_url")
    if not payment_url:
        send_message(chat_id, f"Backend не вернул ссылку на оплату.\nОтвет: {payment_resp}")
        session["state"] = WAIT_MENU
        return

    session["state"] = WAIT_MENU
    show_payment_link(chat_id, payment_url, tariff["label"])


def process_callback(chat_id: int, data: str):
    session = SESSIONS.get(chat_id)

    if data in {"main_menu", "/start"}:
        if session:
            session["state"] = WAIT_MENU
            session["mode"] = MODE_NONE
            reset_draft(session)
        show_main_menu(chat_id)
        return None

    if data == "voice_to_message":
        begin_voice_mode(chat_id)
        return None

    if data == "photo_menu":
        if session:
            session["state"] = WAIT_MENU
            session["mode"] = MODE_NONE
            reset_draft(session)
        show_photo_menu(chat_id)
        return None

    if data in {"photo_generate", "/genphoto"}:
        begin_photo_generate_mode(chat_id)
        return None

    if data in {"photo_edit", "/editphoto"}:
        begin_photo_edit_mode(chat_id)
        return None

    if data in {"format_1_1", "format_3_2", "format_2_3", "format_3_4", "format_9_16", "format_16_9"}:
        handle_generate_ratio(chat_id, data.split("format_")[1].replace("_", ":"))
        return None

    if data == "help":
        show_help(chat_id)
        return None

    if data == "tarif":
        show_tarif(chat_id)
        return None

    if data == "balance":
        show_balance_result(chat_id)
        return None

    if data == "buy_tariffs":
        show_tarif(chat_id)
        return None

    if data in {"buy_tariff_1", "pay_100"}:
        begin_payment_flow(chat_id, "tariff_1")
        return None
    if data in {"buy_tariff_2", "pay_200"}:
        begin_payment_flow(chat_id, "tariff_2")
        return None
    if data in {"buy_tariff_3", "pay_300"}:
        begin_payment_flow(chat_id, "tariff_3")
        return None

    if data == "fill_test_email":
        if session and session["state"] == WAIT_EMAIL:
            handle_email_input(chat_id, "mail_test@gmail.com")
        return None

    if data == "submit_generation":
        return "submit_generation"

    if data == "restart_generation":
        handle_confirm_no(chat_id)
        return None

    send_message(chat_id, "Неизвестное действие.")
    return None


@app.get("/")
async def root():
    return {"ok": True, "service": "horeca-bot"}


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
            try:
                result = process_callback(chat_id, data)
                if result == "submit_generation":
                    handle_confirm_yes(chat_id, callback_message=message)
            except Exception as e:
                log.exception("Callback processing failed")
                send_message(chat_id, f"Ошибка при обработке кнопки: {e}")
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
        sync_user(from_user, chat_id, session=session)
        session["state"] = WAIT_MENU
        session["mode"] = MODE_NONE
        reset_draft(session)
        reset_payment(session)
        log_message(chat_id, text, "in", "user")
        show_main_menu(chat_id)
        return {"ok": True}

    if text:
        log_message(chat_id, text, "in", "user")

    if text == "/cancel":
        session["state"] = WAIT_MENU
        session["mode"] = MODE_NONE
        reset_draft(session)
        reset_payment(session)
        show_main_menu(chat_id)
        return {"ok": True}

    if text == "/help":
        show_help(chat_id)
        return {"ok": True}

    if text == "/tarif":
        show_tarif(chat_id)
        return {"ok": True}

    if state == WAIT_EMAIL and text:
        handle_email_input(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_GEN_PROMPT and text:
        handle_generate_prompt(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_GEN_RAZ and text:
        handle_generate_ratio(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_EDIT_SECOND_OR_PROMPT and text:
        handle_edit_prompt(chat_id, text.strip())
        return {"ok": True}

    if state == WAIT_EDIT_PROMPT_AFTER_SECOND and text:
        handle_edit_prompt(chat_id, text.strip())
        return {"ok": True}

    if message.get("voice") or message.get("audio"):
        media_obj = message.get("voice") or message.get("audio")
        file_id = media_obj["file_id"]
        try:
            if state == WAIT_VOICE:
                handle_voice_file(chat_id, from_user, file_id, duration_sec=int(media_obj.get("duration", 0) or 0))
            else:
                show_main_menu(chat_id)
        except Exception as e:
            log.exception("Audio handling failed")
            send_message(chat_id, f"Ошибка при обработке аудио: {e}")
        return {"ok": True}

    if message.get("document"):
        doc = message["document"]
        mime = doc.get("mime_type", "")
        file_id = doc.get("file_id")
        try:
            if state == WAIT_VOICE and (mime.startswith("audio/") or doc.get("file_name", "").lower().endswith((".mp3", ".m4a", ".wav", ".ogg"))):
                handle_voice_file(chat_id, from_user, file_id, duration_sec=int(doc.get("duration", 0) or 0))
            else:
                send_message(chat_id, "Сейчас я жду другой тип файла.")
        except Exception as e:
            log.exception("Document handling failed")
            send_message(chat_id, f"Ошибка при обработке файла: {e}")
        return {"ok": True}

    if "photo" in message and message["photo"]:
        file_id = message["photo"][-1]["file_id"]
        try:
            if state == WAIT_EDIT_FIRST_PHOTO:
                store_uploaded_photo(chat_id, file_id, slot=1)
                session["state"] = WAIT_EDIT_SECOND_OR_PROMPT
                send_message(chat_id, TEXT_PHOTO_EDIT_NEXT, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})
            elif state == WAIT_EDIT_SECOND_OR_PROMPT:
                if session["draft"].get("photo_file_id_2"):
                    send_message(chat_id, "Можно добавить не более двух изображений. Теперь введите промпт.")
                else:
                    store_uploaded_photo(chat_id, file_id, slot=2)
                    session["state"] = WAIT_EDIT_PROMPT_AFTER_SECOND
                    send_message(chat_id, TEXT_PHOTO_EDIT_PROMPT_AFTER_SECOND, reply_markup={"inline_keyboard": [[{"text": "🏠 В главное меню", "callback_data": "main_menu"}]]})
            else:
                send_message(chat_id, "Сейчас я не жду фото. Выберите нужный пункт меню.")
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
    log.info("VOICE_TOKENS_PER_MINUTE=%s", VOICE_TOKENS_PER_MINUTE)
    log.info("PHOTO_REQUEST_COST=%s", PHOTO_REQUEST_COST)
    log.info("MAKE_WEBHOOK_URL_VOICE exists=%s", bool(MAKE_WEBHOOK_URL_VOICE))
    log.info("MAKE_WEBHOOK_URL_GENERATE exists=%s", bool(MAKE_WEBHOOK_URL_GENERATE))
    log.info("MAKE_WEBHOOK_URL_EDIT exists=%s", bool(MAKE_WEBHOOK_URL_EDIT))

    uvicorn.run(app, host="0.0.0.0", port=PORT)