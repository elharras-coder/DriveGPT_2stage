from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
from database import get_db
from models import Message, BotUser
from datetime import datetime
import httpx
import logging

router = APIRouter(prefix="/webhook", tags=["webhooks"])
logger = logging.getLogger(__name__)

BOT_PORT_START = 9001

@router.post("/{project_id}")
async def telegram_webhook(project_id: int, request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    logger.info(f"Incoming webhook for project {project_id}: {data}")
    
    if "message" in data:
        msg = data["message"]
        tg_id = str(msg["from"]["id"])
        text = msg.get("text", "")
        
        # Находим или создаем пользователя
        user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == tg_id).first()
        if not user:
            user = BotUser(
                project_id=project_id,
                telegram_id=tg_id,
                username=msg["from"].get("username"),
                first_name=msg["from"].get("first_name"),
                last_name=msg["from"].get("last_name"),
                generations_balance=1.0
            )
            db.add(user)
            db.flush() # Получаем user.id
        
        user.last_message = text
        user.last_message_at = datetime.utcnow()
        
        # Сохраняем сообщение как НЕПРОЧИТАННОЕ
        new_msg = Message(
            project_id=project_id,
            bot_user_id=user.id,
            text=text,
            direction="in",
            is_read=False
        )
        db.add(new_msg)
        db.commit()

    # Forwarding - пересылка в процесс бота (ДЛЯ ВСЕХ ТИПОВ ОБНОВЛЕНИЙ)
    bot_port = BOT_PORT_START + project_id
    bot_url = f"http://127.0.0.1:{bot_port}/webhook"
    
    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            # Отправляем весь JSON целиком
            await client.post(bot_url, json=data, timeout=10.0)
    except Exception as e:
        logger.error(f"Error forwarding to bot project {project_id} on port {bot_port}: {e}")
    
    return {"status": "ok"}
