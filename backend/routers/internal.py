import os
import uuid
from datetime import datetime, timedelta
import zoneinfo
MSK = zoneinfo.ZoneInfo("Europe/Moscow")
from typing import Optional, Any
from fastapi import APIRouter, Depends, UploadFile, File
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session
from models import get_db, BotUser, Message, Request, UploadedFile
from config import UPLOAD_DIR, TEMP_FILE_DAYS

router = APIRouter(prefix="/internal", tags=["internal"])

class UserCreate(BaseModel):
    project_id: int
    telegram_id: Any # Lenient
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    
    @field_validator('telegram_id')
    @classmethod
    def cast_telegram_id(cls, v):
        return str(v)

class MessageCreate(BaseModel):
    project_id: int
    telegram_id: Any # Lenient
    direction: str
    text: Optional[str] = None
    sent_by: str = "bot"
    media_url: Optional[str] = None

    @field_validator('telegram_id')
    @classmethod
    def cast_telegram_id(cls, v):
        return str(v)

class RequestCreate(BaseModel):
    project_id: int
    telegram_id: Any # Lenient
    car_photo_url: Optional[str] = None
    wheel_photo_url: Optional[str] = None
    cost: float = 1.0  # Стоимость теперь дробная
    service_name: Optional[str] = None  # Название услуги

    @field_validator('telegram_id')
    @classmethod
    def cast_telegram_id(cls, v):
        return str(v)

class UserStatusUpdate(BaseModel):
    is_new_user: Optional[bool] = None
    generations_balance: Optional[float] = None
    positive_balance: Optional[bool] = None
    is_store: Optional[bool] = None

@router.post("/users")
def create_or_update_user(data: UserCreate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.project_id == data.project_id, BotUser.telegram_id == data.telegram_id).first()
    if user:
        if data.username: user.username = data.username
        if data.first_name: user.first_name = data.first_name
        if data.last_name: user.last_name = data.last_name
        db.commit()
        return {
            "id": user.id, 
            "action": "updated", 
            "is_new_user": bool(user.is_new_user),
            "balance": user.generations_balance,
            "positive_balance": bool(user.positive_balance),
            "is_store": bool(user.is_store)
        }
    else:
        user = BotUser(
            project_id=data.project_id, 
            telegram_id=data.telegram_id, 
            username=data.username, 
            first_name=data.first_name, 
            last_name=data.last_name,
            generations_balance=1.0, # 1 бонусная генерация
            is_new_user=True,
            positive_balance=True,
            is_store=False
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return {
            "id": user.id, 
            "action": "created", 
            "is_new_user": True,
            "balance": 1.0,
            "positive_balance": True,
            "is_store": False
        }

@router.get("/user-status/{project_id}/{telegram_id}")
def get_user_status(project_id: int, telegram_id: str, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == str(telegram_id)).first()
    if not user:
        return {"error": "user_not_found"}
    return {
        "is_new_user": bool(user.is_new_user),
        "balance": user.generations_balance,
        "positive_balance": bool(user.positive_balance),
        "is_store": bool(user.is_store)
    }

@router.patch("/user-status/{project_id}/{telegram_id}")
def update_user_status(project_id: int, telegram_id: str, data: UserStatusUpdate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == str(telegram_id)).first()
    if not user:
        return {"error": "user_not_found"}
        
    if data.is_new_user is not None:
        user.is_new_user = data.is_new_user
    if data.generations_balance is not None:
        user.generations_balance = data.generations_balance
        user.positive_balance = user.generations_balance > 0
    if data.positive_balance is not None:
        user.positive_balance = data.positive_balance
    if data.is_store is not None:
        user.is_store = data.is_store
        
    db.commit()
    return {
        "status": "ok", 
        "is_new_user": bool(user.is_new_user), 
        "balance": user.generations_balance,
        "is_store": bool(user.is_store)
    }

@router.post("/messages")
def save_message(data: MessageCreate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.project_id == data.project_id, BotUser.telegram_id == data.telegram_id).first()
    if not user:
        user = BotUser(project_id=data.project_id, telegram_id=data.telegram_id, generations_balance=1.0)
        db.add(user)
        db.commit()
        db.refresh(user)
        
    msg = Message(
        project_id=data.project_id, 
        bot_user_id=user.id, 
        direction=data.direction, 
        text=data.text, 
        sent_by=data.sent_by, 
        media_url=data.media_url
    )
    db.add(msg)
    
    # Обновляем время последней активности пользователя
    user.last_message = data.text[:100] if data.text else "[Медиа]"
    user.last_message_at = datetime.now(MSK)
    
    db.commit()
    return {"id": msg.id}

@router.get("/check-balance/{project_id}/{telegram_id}")
def check_balance(project_id: int, telegram_id: str, cost: float = 1.0, db: Session = Depends(get_db)):
    """Бот вызывает этот эндпоинт перед созданием заявки, чтобы проверить баланс."""
    user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == str(telegram_id)).first()
    if not user:
        return {"allowed": False, "reason": "user_not_found", "balance": 0}
    if user.generations_balance < cost:
        return {"allowed": False, "reason": "insufficient_balance", "balance": user.generations_balance}
    return {"allowed": True, "balance": user.generations_balance}

@router.post("/requests")
def create_request(data: RequestCreate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.project_id == data.project_id, BotUser.telegram_id == data.telegram_id).first()
    if not user:
        return {"error": "user not found"}
    
    # Проверка баланса: баланс не может уходить в минус!
    if user.generations_balance < data.cost:
        return {"error": "insufficient_balance", "balance": user.generations_balance, "cost": data.cost}
    
    req = Request(
        project_id=data.project_id, 
        bot_user_id=user.id, 
        car_photo_url=data.car_photo_url, 
        wheel_photo_url=data.wheel_photo_url,
        cost=data.cost,
        service_name=data.service_name
    )
    db.add(req)
    
    # Списываем генерации
    user.generations_balance -= data.cost
    user.generations_count += 1
    
    # Автоматически обновляем тег «Положительный баланс»
    user.positive_balance = user.generations_balance > 0
    
    db.commit()
    return {"id": req.id, "remaining_balance": user.generations_balance}

@router.post("/upload")
async def upload_file(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    ext = os.path.splitext(file.filename)[1] if file.filename else ".jpg"
    unique_name = f"{uuid.uuid4().hex}{ext}"
    if not os.path.exists(UPLOAD_DIR):
        os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, unique_name)
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)
    uploaded = UploadedFile(
        project_id=project_id, 
        original_name=file.filename, 
        file_path=file_path, 
        file_type="image" if ext.lower() in [".jpg", ".jpeg", ".png", ".webp"] else "document", 
        file_size=len(content), 
        expires_at=datetime.now(MSK) + timedelta(days=TEMP_FILE_DAYS)
    )
    db.add(uploaded)
    db.commit()
    return {"url": f"https://api.drivegpt.pro/files/{unique_name}", "expires_in_days": TEMP_FILE_DAYS}
