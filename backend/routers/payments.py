from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import BotUser, Project, Payment as PaymentModel
import config
import logging
from yookassa import Configuration, Payment
from pydantic import BaseModel
from typing import Optional, Any
import uuid
import httpx
from datetime import datetime
import zoneinfo
MSK = zoneinfo.ZoneInfo("Europe/Moscow")

router = APIRouter(prefix="/payments", tags=["payments"])
logger = logging.getLogger(__name__)

Configuration.account_id = config.YOOKASSA_SHOP_ID
Configuration.secret_key = config.YOOKASSA_SECRET_KEY

class PaymentCreateRequest(BaseModel):
    project_id: int
    bot_user_id: Optional[int] = None
    telegram_id: Optional[Any] = None
    amount: float
    description: str = "Оплата генераций"
    generations_to_add: int
    email: Optional[str] = None

@router.post("/create")
async def create_payment(req: PaymentCreateRequest, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == req.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if req.bot_user_id:
        user = db.query(BotUser).filter(BotUser.id == req.bot_user_id, BotUser.project_id == req.project_id).first()
    elif req.telegram_id:
        user = db.query(BotUser).filter(BotUser.telegram_id == str(req.telegram_id), BotUser.project_id == req.project_id).first()
    else:
        raise HTTPException(status_code=400, detail="bot_user_id or telegram_id required")
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Формируем красивое описание для ЮKassa
    yoo_description = f"{project.name}: {req.description}"

    payment_data = {
        "amount": {"value": str(req.amount), "currency": "RUB"},
        "confirmation": {"type": "redirect", "return_url": "https://t.me/"},
        "capture": True,
        "description": yoo_description,
        "receipt": {
            "customer": {
                "email": req.email or user.email or "client@drivegpt.pro"
            },
            "items": [
                {
                    "description": req.description,
                    "quantity": "1.00",
                    "amount": {
                        "value": str(req.amount),
                        "currency": "RUB"
                    },
                    "vat_code": 1,
                    "payment_mode": "full_prepayment",
                    "payment_subject": "service"
                }
            ]
        },
        "metadata": {
            "project_id": str(req.project_id),
            "bot_user_id": str(user.id),
            "generations_to_add": str(req.generations_to_add),
            "email": req.email or "",
            "telegram_id": user.telegram_id or ""
        }
    }
    
    project = db.query(Project).filter(Project.id == req.project_id).first()
    if project and project.bot_username:
        payment_data["confirmation"]["return_url"] = f"https://t.me/{project.bot_username}"

    try:
        yoo_payment = Payment.create(payment_data, str(uuid.uuid4()))
        
        # СОХРАНЯЕМ В НАШУ БАЗУ
        new_payment = PaymentModel(
            project_id=req.project_id,
            bot_user_id=user.id,
            amount=req.amount,
            status="pending",
            provider_payment_id=yoo_payment.id,
            tariff_name=req.description
        )
        db.add(new_payment)
        db.commit()
        
        return {"payment_url": yoo_payment.confirmation.confirmation_url, "payment_id": yoo_payment.id}
    except Exception as e:
        logger.error(f"Failed to create payment: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/webhook")
async def yookassa_webhook(request: Request, db: Session = Depends(get_db)):
    try:
        data = await request.json()
    except Exception:
        return {"status": "error", "message": "Invalid JSON"}
        
    event = data.get("event")
    if event == "payment.succeeded":
        payment_object = data.get("object", {})
        metadata = payment_object.get("metadata", {})
        yoo_payment_id = payment_object.get("id")
        
        bot_user_id = metadata.get("bot_user_id")
        project_id = metadata.get("project_id")
        generations_to_add = metadata.get("generations_to_add")
        telegram_id = metadata.get("telegram_id", "")
        
        if not bot_user_id or not generations_to_add:
            return {"status": "ignored", "reason": "No metadata"}

        # Находим платеж в нашей базе
        local_payment = db.query(PaymentModel).filter(PaymentModel.provider_payment_id == yoo_payment_id).first()
        if local_payment and local_payment.status == "success":
            return {"status": "ok", "message": "Already processed"}

        user = db.query(BotUser).filter(BotUser.id == int(bot_user_id)).first()
        if user:
            user.generations_balance += int(generations_to_add)
            user.positive_balance = True
            user.is_new_user = False
            
            if local_payment:
                local_payment.status = "success"
            
            # Текст уведомления
            msg_text = f"Оплата прошла успешно!\n\nВам начислено {generations_to_add} генераций.\nТекущий баланс: {user.generations_balance}"
            
            # СОХРАНЯЕМ В ИСТОРИЮ (чтобы было видно в Диалогах)
            from models import Message
            new_msg = Message(
                project_id=project_id,
                bot_user_id=user.id,
                direction="out",
                text=msg_text,
                sent_by="bot"
            )
            db.add(new_msg)
            
            # Обновляем время активности
            user.last_message = msg_text[:100]
            user.last_message_at = datetime.now(MSK)
            
            db.commit()
            logger.info(f"Payment SUCCESS: user {user.id}, +{generations_to_add} generations")
            
            # Уведомляем бота в Телеграм
            if project_id:
                project = db.query(Project).filter(Project.id == int(project_id)).first()
                if project and project.telegram_token:
                    tg_id = telegram_id or user.telegram_id
                    if tg_id:
                        try:
                            async with httpx.AsyncClient() as client:
                                await client.post(
                                    f"https://api.telegram.org/bot{project.telegram_token}/sendMessage",
                                    json={"chat_id": int(tg_id), "text": msg_text},
                                    timeout=5.0
                                )
                        except Exception as e:
                            logger.error(f"Failed to send payment notification: {e}")
                            
    return {"status": "ok"}
