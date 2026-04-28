import httpx

TELEGRAM_API = "https://api.telegram.org/bot{token}"

async def get_bot_info(token: str) -> dict:
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{TELEGRAM_API.format(token=token)}/getMe")
            data = resp.json()
            if data.get("ok"):
                bot = data["result"]
                return {"ok": True, "username": bot.get("username"), "first_name": bot.get("first_name"), "id": bot.get("id")}
            return {"ok": False, "error": data.get("description", "Unknown error")}
    except Exception as e:
        return {"ok": False, "error": str(e)}

async def set_webhook(token: str, webhook_url: str) -> dict:
    try:
        async with httpx.AsyncClient() as client:
            payload = {
                "url": webhook_url,
                "allowed_updates": ["message", "callback_query", "shipping_query", "pre_checkout_query"]
            }
            resp = await client.post(f"{TELEGRAM_API.format(token=token)}/setWebhook", json=payload)
            return resp.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}

async def delete_webhook(token: str) -> dict:
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{TELEGRAM_API.format(token=token)}/deleteWebhook")
            return resp.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}

async def send_message(token: str, chat_id: str, text: str) -> dict:
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{TELEGRAM_API.format(token=token)}/sendMessage", json={"chat_id": chat_id, "text": text})
            return resp.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}
