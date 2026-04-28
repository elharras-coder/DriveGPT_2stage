import os
import re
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

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN / TELEGRAM_TOKEN not set")

app = FastAPI()

WAIT_CAR = "WAIT_CAR"
WAIT_WHEEL = "WAIT_WHEEL"
WAIT_CONFIRM = "WAIT_CONFIRM"
WAIT_EMAIL = "WAIT_EMAIL"

SESSIONS: Dict[int, Dict[str, Any]] = {}

TARIFFS = {
    "1 генерация — 399₽": {
        "amount": 399.0,
        "generations_to_add": 1,
        "label": "1 генерация",
        "description": "1 генерация",
    },
    "3 генерации — 499₽ 💎 TOP": {
        "amount": 499.0,
        "generations_to_add": 3,
        "label": "3 генерации",
        "description": "3 генерации",
    },
    "5 генераций — 599₽": {
        "amount": 599.0,
        "generations_to_add": 5,
        "label": "5 генераций",
        "description": "5 генераций",
    },
    "10 генераций — 699₽": {
        "amount": 699.0,
        "generations_to_add": 10,
        "label": "10 генераций",
        "description": "10 генераций",
    },
}

TEXT_START = (
    "🤖 Я - ИИ-редактор для внешнего вида твоего автомобиля.\n\n"
    "Выбери, что ты хочешь сделать:"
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


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def telegram_api_url(method: str) -> str:
    return f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"


def telegram_file_url(file_path: str) -> str:
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"


def make_keyboard(button_rows: list[list[str]], resize: bool = True, one_time: bool = False) -> dict:
    return {
        "keyboard": [[{"text": text} for text in row] for row in button_rows],
        "resize_keyboard": resize,
        "one_time_keyboard": one_time,
    }


def main_menu_keyboard() -> dict:
    return make_keyboard([
        ["⚙️ Примерить диск"],
        ["📦 Примеры", "🔑 Узнать баланс"],
        ["💳 Тарифы", "🆘 Поддержка"],
        ["ℹ️ Инфо"],
    ])


def uslugi_keyboard() -> dict:
    return make_keyboard([
        ["⚙️ Примерить диск"],
        ["🏠 В главное меню"],
    ])


def tarif_keyboard() -> dict:
    return make_keyboard([
        ["💎 Купить"],
        ["🔑 Узнать баланс"],
        ["🏠 В главное меню"],
    ])


def buy_keyboard() -> dict:
    return make_keyboard([
        ["1 генерация — 399₽"],
        ["3 генерации — 499₽ 💎 TOP"],
        ["5 генераций — 599₽"],
        ["10 генераций — 699₽"],
        ["🔑 Узнать баланс"],
        ["🏠 В главное меню"],
    ])


def info_keyboard() -> dict:
    return make_keyboard([
        ["🏠 В главное меню"],
    ])


def help_keyboard() -> dict:
    return make_keyboard([
        ["Неточная отрисовка дисков"],
        ["Неточная отрисовка автомобиля"],
        ["🏠 В главное меню"],
    ])


def back_help_keyboard() -> dict:
    return make_keyboard([
        ["⬅️ Назад", "🏠 В главное меню"],
    ])


def prompt_back_keyboard() -> dict:
    return make_keyboard([
        ["🏠 В главное меню"],
    ])


def confirm_generation_keyboard() -> dict:
    return make_keyboard([
        ["✅ Отправить загруженные →"],
        ["✖️ Заполнить заново"],
        ["🏠 В главное меню"],
    ])


def after_send_keyboard() -> dict:
    return make_keyboard([
        ["🔥 Сделать еще генерацию"],
        ["🏠 В главное меню"],
    ])


def email_keyboard() -> dict:
    return make_keyboard([
        ["🏠 В главное меню"],
    ])


def payment_link_keyboard(payment_url: str) -> dict:
    return {
        "inline_keyboard": [
            [{"text": "💳 Оплатить", "url": payment_url}]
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
                "disk_url": None,
                "car_file_id": None,
                "disk_file_id": None,
            },
            "payment": {
                "selected_tariff_key": None,
                "email": None,
                "payment_id": None,
                "payment_url": None,
            },
        }
    return SESSIONS[chat_id]


def reset_draft(session: Dict[str, Any]) -> None:
    session["draft"] = {
        "car_url": None,
        "disk_url": None,
        "car_file_id": None,
        "disk_file_id": None,
    }


def reset_payment(session: Dict[str, Any]) -> None:
    session["payment"] = {
        "selected_tariff_key": None,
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
        else:
            log.info("sync_user response did not include bot_user_id-like field: %s", resp)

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
    payload = {"chat_id": chat_id, "text": text}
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
        import json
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
        import json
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
        return {
            "ok": True,
            "status": resp.status_code,
            "text": resp.text,
        }
    except Exception as e:
        log.exception("MAKE POST failed")
        return {"ok": False, "error": str(e)}


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def show_main_menu(chat_id: int) -> None:
    send_message(chat_id, TEXT_START, reply_markup=main_menu_keyboard())


def show_uslugi(chat_id: int) -> None:
    send_message(chat_id, TEXT_USLUGI, reply_markup=uslugi_keyboard())


def show_tarif(chat_id: int) -> None:
    send_message(chat_id, TEXT_TARIF, reply_markup=tarif_keyboard())


def show_info(chat_id: int) -> None:
    send_message(chat_id, TEXT_INFO, reply_markup=info_keyboard())


def show_help(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP, reply_markup=help_keyboard())


def show_help_disk(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_DISK, reply_markup=back_help_keyboard())


def show_help_car(chat_id: int) -> None:
    send_message(chat_id, TEXT_HELP_CAR, reply_markup=back_help_keyboard())


def show_fit_disk_prompt(chat_id: int) -> None:
    send_message(chat_id, "🤖 Выбрано: примерить диск.", reply_markup=prompt_back_keyboard())
    sent = send_local_photo(chat_id, CAR_PROMPT_IMAGE)
    if not sent:
        log.warning("Failed to send car prompt image, fallback to text only")
    send_message(chat_id, TEXT_FIT_SELECTED, reply_markup=prompt_back_keyboard())


def show_disk_prompt(chat_id: int) -> None:
    sent = send_local_photo(chat_id, DISK_PROMPT_IMAGE)
    if not sent:
        log.warning("Failed to send disk prompt image, fallback to text only")
    send_message(chat_id, TEXT_DISK_PROMPT, reply_markup=prompt_back_keyboard())


def show_buy_placeholder(chat_id: int) -> None:
    send_message(chat_id, TEXT_TARIF_PICK, reply_markup=buy_keyboard())


def show_examples_placeholder(chat_id: int) -> None:
    send_message(
        chat_id,
        "📦 Примеры — заглушка пока что.\n\nПозже сюда добавим реальные примеры генераций.",
        reply_markup=prompt_back_keyboard(),
    )


def show_balance_result(chat_id: int, balance_info: Optional[dict]) -> None:
    if not balance_info:
        send_message(
            chat_id,
            "Не удалось получить баланс. Попробуй ещё раз чуть позже.",
            reply_markup=prompt_back_keyboard(),
        )
        return

    if "balance" in balance_info:
        send_message(
            chat_id,
            f"🔑 Текущий баланс: {balance_info['balance']}",
            reply_markup=prompt_back_keyboard(),
        )
        return

    send_message(
        chat_id,
        f"Ответ по балансу: {balance_info}",
        reply_markup=prompt_back_keyboard(),
    )


def ask_for_email(chat_id: int, tariff_label: str, amount: float, generations_to_add: int) -> None:
    send_message(
        chat_id,
        f"Выбран тариф:\n{tariff_label} — {int(amount)}₽\n"
        f"Генераций будет начислено: {generations_to_add}\n\n"
        "Введите email для формирования ссылки на оплату.",
        reply_markup=email_keyboard(),
    )


def show_payment_link(chat_id: int, payment_url: str, tariff_label: str) -> None:
    send_message(
        chat_id,
        f"Отлично! Ссылка на оплату для тарифа «{tariff_label}» готова:",
        reply_markup=payment_link_keyboard(payment_url),
    )
    send_message(
        chat_id,
        "После оплаты зачисление произойдет автоматически. Если что-то пошло не так — напишите в поддержку.",
        reply_markup=main_menu_keyboard(),
    )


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
    session["state"] = WAIT_WHEEL
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)
    show_disk_prompt(chat_id)


def handle_wheel_photo(chat_id: int, from_user: dict, file_id: str) -> None:
    session = ensure_session(chat_id, from_user)
    file_bytes, _ = download_telegram_file(file_id)
    filename = f"{chat_id}_disk_{int(datetime.now().timestamp())}.jpg"
    uploaded_url = save_file_to_public_uploads(file_bytes, filename)
    session["draft"]["disk_url"] = uploaded_url
    session["draft"]["disk_file_id"] = file_id
    session["state"] = WAIT_CONFIRM
    log_message(chat_id, None, "in", "user", media_url=uploaded_url)

    draft = session["draft"]
    send_message(chat_id, "Анализируем данные...⚙️", reply_markup=confirm_generation_keyboard())

    if draft.get("car_file_id"):
        send_existing_photo(chat_id, draft["car_file_id"], caption="📷 Фото авто")
    if draft.get("disk_file_id"):
        send_existing_photo(chat_id, draft["disk_file_id"], caption="🛞 Фото диска")

    send_message(chat_id, TEXT_CONFIRM, reply_markup=confirm_generation_keyboard())


def handle_confirm_yes(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start", reply_markup=main_menu_keyboard())
        return

    user = session["user"]
    draft = session["draft"]
    car_url = draft.get("car_url")
    disk_url = draft.get("disk_url")

    if not car_url or not disk_url:
        send_message(chat_id, "Не хватает данных заявки. Нажми /start и попробуй заново.", reply_markup=main_menu_keyboard())
        return

    send_message(chat_id, TEXT_AFTER_SEND, reply_markup=after_send_keyboard())
    log.info("Creating request log: chat_id=%s car=%s disk=%s", chat_id, car_url, disk_url)
    create_request_log(chat_id, car_url, disk_url, cost=1)

    if MAKE_WEBHOOK_URL:
        fields = {
            "chat_id": str(user["chat_id"]),
            "photo": car_url,
            "disk": disk_url,
            "username": user["username"] or "",
        }
        log.info("Sending to Make with fields: %s", fields)
        make_result = send_to_make_formdata(fields)
        send_message(
            chat_id,
            "✅ Заявка отправлена в Make.\n\n"
            f"Ответ Make:\n{make_result}",
            reply_markup=after_send_keyboard(),
        )
    else:
        send_message(
            chat_id,
            "✅ Заявка сохранена в сервисе.\n\n"
            "MAKE_WEBHOOK_URL не задан, поэтому во внешний сценарий Make я её пока не отправлял.",
            reply_markup=after_send_keyboard(),
        )

    session["state"] = WAIT_CAR
    reset_draft(session)


def handle_confirm_no(chat_id: int) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start", reply_markup=main_menu_keyboard())
        return

    reset_draft(session)
    session["state"] = WAIT_CAR
    show_fit_disk_prompt(chat_id)


def begin_payment_flow(chat_id: int, tariff_key: str) -> None:
    session = SESSIONS.get(chat_id)
    if not session:
        send_message(chat_id, "Сессия не найдена. Нажми /start", reply_markup=main_menu_keyboard())
        return

    tariff = TARIFFS[tariff_key]
    session["payment"]["selected_tariff_key"] = tariff_key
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
        send_message(chat_id, "Сессия не найдена. Нажми /start", reply_markup=main_menu_keyboard())
        return

    if not is_valid_email(email):
        send_message(
            chat_id,
            "Пожалуйста, введи корректный email.\n\nПример: example@mail.ru",
            reply_markup=email_keyboard(),
        )
        return

    tariff_key = session["payment"].get("selected_tariff_key")
    if not tariff_key or tariff_key not in TARIFFS:
        send_message(
            chat_id,
            "Не удалось определить выбранный тариф. Попробуй ещё раз из меню тарифов.",
            reply_markup=main_menu_keyboard(),
        )
        session["state"] = WAIT_CAR
        reset_payment(session)
        return

    tariff = TARIFFS[tariff_key]
    session["payment"]["email"] = email

    send_message(chat_id, "Формирую ссылку на оплату...", reply_markup=email_keyboard())

    payment_resp = create_payment_link(
        telegram_id=chat_id,
        amount=tariff["amount"],
        generations_to_add=tariff["generations_to_add"],
        description=tariff["description"],
    )

    if not payment_resp:
        send_message(
            chat_id,
            "Сервис оплаты временно недоступен. Попробуй ещё раз чуть позже.",
            reply_markup=main_menu_keyboard(),
        )
        session["state"] = WAIT_CAR
        return

    payment_url = payment_resp.get("payment_url")
    payment_id = payment_resp.get("payment_id")

    if not payment_url:
        send_message(
            chat_id,
            f"Backend не вернул ссылку на оплату.\nОтвет: {payment_resp}",
            reply_markup=main_menu_keyboard(),
        )
        session["state"] = WAIT_CAR
        return

    session["payment"]["payment_url"] = payment_url
    session["payment"]["payment_id"] = payment_id
    session["state"] = WAIT_CAR

    show_payment_link(chat_id, payment_url=payment_url, tariff_label=tariff["label"])


def normalize_text(text: str) -> str:
    return (text or "").strip().lower()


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

    if "message" not in update:
        log.info("Update without message received, skipping")
        return {"ok": True}

    message = update["message"]
    chat_id = message["chat"]["id"]
    from_user = message.get("from", {})
    text = message.get("text", "")

    session = ensure_session(chat_id, from_user)
    sync_user(from_user, chat_id, session=session)

    state = session["state"]

    if text:
        log_message(chat_id, text, "in", "user")

    if text == "/start":
        handle_start(chat_id, from_user)
        return {"ok": True}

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
        if text == "🏠 В главное меню":
            session["state"] = WAIT_CAR
            reset_payment(session)
            show_main_menu(chat_id)
            return {"ok": True}

        handle_email_input(chat_id, text.strip())
        return {"ok": True}

    if text == "🏠 В главное меню":
        show_main_menu(chat_id)
        return {"ok": True}

    if text == "⚙️ Примерить диск":
        session["state"] = WAIT_CAR
        reset_draft(session)
        show_fit_disk_prompt(chat_id)
        return {"ok": True}

    if text == "📦 Примеры":
        show_examples_placeholder(chat_id)
        return {"ok": True}

    if text == "🔑 Узнать баланс":
        balance_info = check_balance(chat_id, cost=1)
        show_balance_result(chat_id, balance_info)
        return {"ok": True}

    if text == "💳 Тарифы":
        show_tarif(chat_id)
        return {"ok": True}

    if text == "💎 Купить":
        show_buy_placeholder(chat_id)
        return {"ok": True}

    if text in TARIFFS:
        begin_payment_flow(chat_id, text)
        return {"ok": True}

    if text == "🆘 Поддержка":
        show_help(chat_id)
        return {"ok": True}

    if text == "ℹ️ Инфо":
        show_info(chat_id)
        return {"ok": True}

    if text == "Неточная отрисовка дисков":
        show_help_disk(chat_id)
        return {"ok": True}

    if text == "Неточная отрисовка автомобиля":
        show_help_car(chat_id)
        return {"ok": True}

    if text == "⬅️ Назад":
        show_help(chat_id)
        return {"ok": True}

    if text == "🔥 Сделать еще генерацию":
        session["state"] = WAIT_CAR
        reset_draft(session)
        show_fit_disk_prompt(chat_id)
        return {"ok": True}

    if text == "✅ Отправить загруженные →":
        try:
            handle_confirm_yes(chat_id)
        except Exception as e:
            log.exception("Confirm YES failed")
            send_message(chat_id, f"Ошибка при отправке заявки: {e}", reply_markup=main_menu_keyboard())
        return {"ok": True}

    if text == "✖️ Заполнить заново":
        try:
            handle_confirm_no(chat_id)
        except Exception as e:
            log.exception("Confirm NO failed")
            send_message(chat_id, f"Ошибка при сбросе заявки: {e}", reply_markup=main_menu_keyboard())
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
                send_message(chat_id, "Используй кнопки ниже: отправить или заполнить заново.", reply_markup=confirm_generation_keyboard())
            else:
                show_main_menu(chat_id)
        except Exception as e:
            log.exception("Photo handling failed")
            send_message(chat_id, f"Ошибка при обработке фото: {e}", reply_markup=main_menu_keyboard())

        return {"ok": True}

    normalized = normalize_text(text)

    if state == WAIT_CONFIRM:
        if normalized in {"да", "yes", "y", "отправить", "подтверждаю"}:
            try:
                handle_confirm_yes(chat_id)
            except Exception as e:
                log.exception("Confirm YES failed")
                send_message(chat_id, f"Ошибка при отправке заявки: {e}", reply_markup=main_menu_keyboard())
            return {"ok": True}

        if normalized in {"нет", "no", "n", "заново", "отмена"}:
            try:
                handle_confirm_no(chat_id)
            except Exception as e:
                log.exception("Confirm NO failed")
                send_message(chat_id, f"Ошибка при сбросе заявки: {e}", reply_markup=main_menu_keyboard())
            return {"ok": True}

        send_message(chat_id, "Используй кнопки ниже для продолжения.", reply_markup=confirm_generation_keyboard())
        return {"ok": True}

    if state == WAIT_CAR:
        send_message(chat_id, "Нужно именно фото автомобиля. Отправь фото авто ещё раз.", reply_markup=prompt_back_keyboard())
        return {"ok": True}

    if state == WAIT_WHEEL:
        send_message(chat_id, "Нужно именно фото диска. Отправь фото диска ещё раз.", reply_markup=prompt_back_keyboard())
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

    uvicorn.run(app, host="0.0.0.0", port=PORT)