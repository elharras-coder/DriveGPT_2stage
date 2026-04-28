from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import User

router = APIRouter()

@router.patch("/profile/{user_id}")
async def update_profile(user_id: int, name: str = None, password: str = None, db: Session = Depends(get_db)):
    """
    Пользователь может редактировать свой профиль (имя, пароль).
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if name:
        user.name = name
    if password:
        user.password = password
        
    db.commit()
    return {"status": "success", "message": "Profile updated"}

from pydantic import BaseModel

class LoginRequest(BaseModel):
    username: str
    password: str

@router.post("/login")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """
    Авторизация пользователя.
    """
    user = db.query(User).filter(
        User.login == request.username, 
        User.password_hash == request.password
    ).first()
    
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    
    return {
        "status": "success", 
        "user_id": user.id, 
        "username": user.login,
        "name": user.name, 
        "balance": user.balance,
        "is_admin": user.is_admin
    }
