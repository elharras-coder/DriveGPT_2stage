from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import TelegramUser, Tariff
from pydantic import BaseModel
from typing import Optional

router = APIRouter()

class UserRegister(BaseModel):
    chat_id: str
    username: Optional[str] = None
    first_name: Optional[str] = None

@router.post("/users")
async def register_user(user_data: UserRegister, db: Session = Depends(get_db)):
    user = db.query(TelegramUser).filter(TelegramUser.chat_id == user_data.chat_id).first()
    if not user:
        user = TelegramUser(chat_id=user_data.chat_id, username=user_data.username, first_name=user_data.first_name)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user

@router.get("/check-balance/{chat_id}")
async def check_balance(chat_id: str, db: Session = Depends(get_db)):
    user = db.query(TelegramUser).filter(TelegramUser.chat_id == chat_id).first()
    if not user: return {"allowed": False, "balance": 0}
    return {"allowed": user.balance > 0, "balance": user.balance}
