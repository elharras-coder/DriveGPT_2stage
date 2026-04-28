from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import secrets
import string
from app.database import get_db
from app.models.models import User, Generation

router = APIRouter()

@router.get("/stats")
async def get_stats(db: Session = Depends(get_db)):
    """Общая статистика для админ-панели"""
    return {
        "total_users": db.query(User).count(),
        "total_generations": db.query(Generation).count(),
        "active_today": 12, # Пример
    }

@router.post("/users/create")
async def create_user(name: str, login: str, db: Session = Depends(get_db)):
    """
    Ручное создание пользователя админом.
    Генерирует случайный пароль.
    """
    # Генерация пароля (8 знаков: буквы и цифры)
    alphabet = string.ascii_letters + string.digits
    password = ''.join(secrets.choice(alphabet) for i in range(8))
    
    # В реальности тут нужно хешировать пароль
    new_user = User(
        login=login,
        name=name,
        password_hash=password, # Плейсхолдер
        balance=10 # Начальный баланс
    )
    
    try:
        db.add(new_user)
        db.commit()
    except Exception:
        raise HTTPException(status_code=400, detail="Login already exists")
        
    return {
        "status": "created",
        "login": login,
        "password": password # Показываем один раз админу
    }

@router.get("/history")
async def get_history(db: Session = Depends(get_db)):
    """Полная история для админа (с ID и именем пользователя)"""
    history = db.query(Generation, User).join(User).all()
    
    results = []
    for gen, user in history:
        results.append({
            "id": gen.id,
            "user_id": user.id,
            "user_name": user.name,
            "car_url": gen.car_image_url,
            "result_url": gen.result_image_url,
            "status": gen.status,
            "date": gen.created_at
        })
    return results

@router.post("/users/{user_id}/balance")
async def update_balance(user_id: int, amount: int, db: Session = Depends(get_db)):
    """
    Ручное начисление или списание баланса админом.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.balance += amount
    db.commit()
    return {"status": "success", "new_balance": user.balance}
