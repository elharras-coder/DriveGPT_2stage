from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text, or_, cast, String
from models import get_db, BotUser
from pydantic import BaseModel
from typing import Optional

class UserUpdate(BaseModel):
    generations_count: Optional[int] = None
    generations_balance: Optional[float] = None
    positive_balance: Optional[bool] = None
    is_store: Optional[bool] = None
    is_new_user: Optional[bool] = None
    email: Optional[str] = None
    phone: Optional[str] = None

router = APIRouter(prefix="/api/projects/{project_id}", tags=["bot_users"])

def _format_user(u):
    is_store_active = True if u.is_store in [1, True, "1"] else False
    return {
        "id": u.id,
        "telegram_id": u.telegram_id,
        "username": u.username,
        "first_name": u.first_name,
        "last_name": u.last_name,
        "email": u.email,
        "phone": u.phone,
        "generations_count": u.generations_count,
        "generations_balance": u.generations_balance,
        "positive_balance": True if u.positive_balance in [1, True, "1"] else False,
        "is_store": is_store_active,
        "isStore": is_store_active,
        "tags": ["Магазин"] if is_store_active else [],
        "is_new_user": True if u.is_new_user in [1, True, "1"] else False,
        "first_purchase": bool(u.first_purchase),
        "created_at": str(u.created_at),
    }

@router.get("/users")
def list_users(
    project_id: int, 
    search: Optional[str] = None, 
    has_generations: Optional[bool] = None,
    positive_balance: Optional[bool] = None,
    is_store: Optional[bool] = None,
    is_new_user: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    query = db.query(BotUser).filter(BotUser.project_id == project_id)
    
    if search:
        s = search.strip()
        query = query.filter(or_(BotUser.first_name.contains(s), BotUser.username.contains(s), cast(BotUser.telegram_id, String).contains(s), BotUser.email.contains(s)))
        
    if has_generations is not None:
        if has_generations:
            query = query.filter(BotUser.generations_count > 0)
        else:
            query = query.filter(or_(BotUser.generations_count == 0, BotUser.generations_count == None))
            
    if positive_balance is not None:
        val = 1 if positive_balance else 0
        if positive_balance:
            query = query.filter(BotUser.positive_balance == val)
        else:
            query = query.filter(or_(BotUser.positive_balance == 0, BotUser.positive_balance == None))
            
    if is_store is not None:
        val = 1 if is_store else 0
        if is_store:
            query = query.filter(BotUser.is_store == val)
        else:
            query = query.filter(or_(BotUser.is_store == 0, BotUser.is_store == None))
            
    if is_new_user is not None:
        val = 1 if is_new_user else 0
        if is_new_user:
            query = query.filter(BotUser.is_new_user == val)
        else:
            query = query.filter(or_(BotUser.is_new_user == 0, BotUser.is_new_user == None))
            
    return [_format_user(u) for u in query.all()]

@router.get("/users/{user_id}")
def get_user(project_id: int, user_id: int, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    return _format_user(user) if user else {}

@router.put("/users/{user_id}")
@router.post("/users/{user_id}")
def update_user(project_id: int, user_id: int, data: UserUpdate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if data.generations_count is not None: user.generations_count = data.generations_count
    if data.generations_balance is not None: user.generations_balance = data.generations_balance
    if data.positive_balance is not None: user.positive_balance = 1 if data.positive_balance else 0
    if data.is_store is not None: user.is_store = 1 if data.is_store else 0
    if data.is_new_user is not None:
        user.is_new_user = 1 if data.is_new_user else 0
        user.first_purchase = 0 if data.is_new_user else 1
    if data.email is not None: user.email = data.email
    if data.phone is not None: user.phone = data.phone
    
    db.commit()
    db.expire_all()
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    return _format_user(user)

@router.delete("/users/{user_id}")
def delete_user(project_id: int, user_id: int, db: Session = Depends(get_db)):
    from models import Request
    user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.id == user_id).first()
    if not user: raise HTTPException(status_code=404, detail="Пользователь не найден")
    db.query(Request).filter(Request.bot_user_id == user.id).delete()
    db.delete(user)
    db.commit()
    return {"status": "success"}

# --- ПЛАТЕЖИ (надёжный эндпоинт с явным project_id) ---
@router.get("/payments")
def get_project_payments(project_id: int, db: Session = Depends(get_db)):
    from models import Payment, Project
    payments = db.query(Payment).filter(Payment.project_id == project_id).order_by(Payment.id.desc()).all()
    result = []
    for p in payments:
        project = db.query(Project).filter(Project.id == p.project_id).first()
        proj_name = f"[{project.name}] " if project else ""
        user = db.query(BotUser).filter(BotUser.id == p.bot_user_id).first()
        user_info = f" (@{user.username})" if user and user.username else ""
        user_name = f"{user.first_name or ''} {user.last_name or ''}".strip() if user else f"ID: {p.bot_user_id}"
        full_name = f"{user_name}{user_info}"
        result.append({
            "id": p.id,
            "date": p.created_at.isoformat() if p.created_at else None,
            "description": f"{proj_name}{p.tariff_name or 'Оплата'} — {full_name}",
            "amount": p.amount,
            "status": p.status,
            "user_name": full_name
        })
    return result

# --- ЗАЯВКИ (надёжный эндпоинт с явным project_id) ---
@router.get("/requests")
def get_project_requests(project_id: int, db: Session = Depends(get_db)):
    from models import Request
    requests_list = (db.query(Request)
                     .join(BotUser)
                     .filter(BotUser.project_id == project_id)
                     .order_by(Request.id.desc()).all())
    result = []
    for req in requests_list:
        user = db.query(BotUser).filter(BotUser.id == req.bot_user_id).first()
        result.append({
            'id': req.id,
            'car_photo_url': req.car_photo_url,
            'wheel_photo_url': req.wheel_photo_url,
            'status': req.status,
            'cost': req.cost if req.cost else 1.0,
            'service_name': req.service_name if hasattr(req, 'service_name') else '',
            'created_at': req.created_at.isoformat() if req.created_at else None,
            'user_id': user.id if user else None,
            'user_name': f"{user.first_name or ''} {user.last_name or ''}".strip() if user else f"User {req.bot_user_id}",
            'username': user.username if user else None
        })
    return result
