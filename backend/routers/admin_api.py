from fastapi import APIRouter, Depends, HTTPException, Request as FastAPIRequest
from sqlalchemy.orm import Session
from sqlalchemy import text, or_
from database import get_db
from models import BotUser, Payment, Project
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/api/admin", tags=["admin"])

# Память для IP, чтобы понимать проект, если Referer обрезан
IP_TO_PROJECT = {}

def get_project_id_from_header(request: FastAPIRequest, db: Session) -> Optional[int]:
    client_ip = request.client.host if request.client else "unknown"
    referer = request.headers.get("referer", "")
    
    # ПРИОРИТЕТ 1: Разбор Referer (это то, что пользователь видит в глаза в браузере)
    referer_project_id = None
    if "/admin/" in referer:
        try:
            part = referer.split("/admin/")[1].split("/")[0]
            if part.isdigit():
                referer_project_id = int(part)
            else:
                from sqlalchemy import func
                project = db.query(Project).filter(or_(
                    func.lower(Project.bot_username) == part.lower(),
                    func.lower(Project.name) == part.lower()
                )).first()
                if project:
                    referer_project_id = project.id
            
            if referer_project_id:
                # Если видим новый проект в URL - СРАЗУ обновляем память
                IP_TO_PROJECT[client_ip] = referer_project_id
                print(f"DEBUG: Context switch to {referer_project_id} from Referer")
        except: pass

    # ПРИОРИТЕТ 2: Если ID есть в пути запроса (н-р: /api/projects/6)
    path_parts = request.url.path.split("/")
    for i, part in enumerate(path_parts):
        if part == "projects" and i + 1 < len(path_parts):
            val = path_parts[i+1]
            if val.isdigit():
                path_pid = int(val)
                # ВАЖНО: Если Referer говорит об одном проекте, а путь о другом - 
                # ПРИОРИТЕТ ИМЕЕТ REFERER (то, что видит пользователь)
                if referer_project_id and referer_project_id != path_pid:
                    print(f"DEBUG: FORCING sync: Path asked {path_pid}, but Referer is {referer_project_id}. Returning {referer_project_id}")
                    return referer_project_id
                
                IP_TO_PROJECT[client_ip] = path_pid
                return path_pid

    if "/admin/projects" in referer or referer.endswith("/hotels"):
        return None

    return referer_project_id or IP_TO_PROJECT.get(client_ip)

class BalanceUpdate(BaseModel):
    balance: float
class TariffCreate(BaseModel):
    name: str
    price: float
    generations: float

# --- ПОЛЬЗОВАТЕЛИ ---
@router.get("/bot-users")
def get_bot_users(request: FastAPIRequest, project_id: Optional[int] = None, db: Session = Depends(get_db)):
    if not project_id:
        project_id = get_project_id_from_header(request, db)
    
    if project_id and request.client:
        IP_TO_PROJECT[request.client.host] = project_id
    
    query = db.query(BotUser)
    if project_id:
        query = query.filter(BotUser.project_id == project_id)
        print(f"DEBUG: Filtering bot-users by project_id={project_id}")
    else:
        # Если проект не определен, возвращаем ничего (строгая изоляция)
        return []
    
    users = query.all()
    # Самый надежный способ отдать данные с нужным полем
    return [
        {
            "id": u.id,
            "username": u.username,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "generations_balance": u.generations_balance,
            "balance": u.generations_balance, # Это поле для Lovable
            "generations_count": u.generations_count,
            "project_id": u.project_id
        } for u in users
    ]

@router.delete("/bot-users/{user_id}")
def delete_bot_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    if not user: raise HTTPException(status_code=404, detail="User not found")
    
    # Удаляем зависимости
    db.execute(text(f"DELETE FROM requests WHERE bot_user_id={user_id}"))
    db.delete(user)
    db.commit()
    return {"status": "ok"}

class BulkDeleteReq(BaseModel):
    ids: List[int]

@router.post("/bot-users/bulk-delete")
def bulk_delete_bot_users(data: BulkDeleteReq, db: Session = Depends(get_db)):
    for uid in data.ids:
        db.execute(text(f"DELETE FROM requests WHERE bot_user_id={uid}"))
        db.execute(text(f"DELETE FROM bot_users WHERE id={uid}"))
    db.commit()
    return {"status": "ok"}

@router.patch("/bot-users/{user_id}/balance")
def update_balance(user_id: int, data: BalanceUpdate, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    if not user: raise HTTPException(status_code=404, detail="User not found")
    user.generations_balance = data.balance
    db.commit()
    return {"status": "ok", "new_balance": user.generations_balance}

# --- ПЛАТЕЖИ ---
@router.get("/payments")
def get_payments(request: FastAPIRequest, project_id: Optional[int] = None, db: Session = Depends(get_db)):
    if not project_id:
        project_id = get_project_id_from_header(request, db)
    
    print(f"DEBUG: get_payments called for project_id={project_id}")
    
    if not project_id:
        print("DEBUG: project_id not found, falling back to all payments")
        # Вместо возврата пустого списка, возвращаем ВСЕ оплаты (для глобального вида)
        payments = db.query(Payment).order_by(Payment.id.desc()).limit(100).all()
    else:
        # Загружаем оплаты только для конкретного проекта
        payments = db.query(Payment).filter(Payment.project_id == project_id).order_by(Payment.id.desc()).all()
        print(f"DEBUG: Found {len(payments)} payments for project {project_id}")
    
    result = []
    for p in payments:
        # Ищем проект для этой оплаты
        project = db.query(Project).filter(Project.id == p.project_id).first()
        proj_name = f"[{project.name}] " if project else ""
        
        # Ищем пользователя для этой оплаты, чтобы показать имя
        user = db.query(BotUser).filter(BotUser.id == p.bot_user_id).first()
        user_info = f" (@{user.username})" if user and user.username else ""
        user_name = f"{user.first_name or ''} {user.last_name or ''}".strip() if user else f"ID: {p.bot_user_id}"
        full_name = f"{user_name}{user_info}"
        
        result.append({
            "id": p.id,
            "date": p.created_at.isoformat() if p.created_at else None,
            "description": f"{proj_name}{p.tariff_name or 'Оплата'} — {full_name}",
            "amount": p.amount,
            "status": p.status, # 'success' or 'pending'
            "user_name": full_name
        })
    return result

# --- ТАРИФЫ (Заглушка для базы, которую мы создали) ---
@router.get("/tariffs")
def get_tariffs(db: Session = Depends(get_db)):
    # Пока возвращаем из базы напрямую через SQL, так как модель в SQLAlchemy может не обновиться на лету
    result = db.execute(text("SELECT id, name, price, generations, is_active FROM tariffs")).fetchall()
    return [{"id": r[0], "name": r[1], "price": r[2], "generations": r[3], "is_active": r[4]} for r in result]

@router.post("/tariffs")
def create_tariff(data: TariffCreate, db: Session = Depends(get_db)):
    # Используем именованные параметры для надежности
    query = text("INSERT INTO tariffs (name, price, generations, project_id, is_active) VALUES (:name, :price, :generations, :project_id, :is_active)")
    db.execute(query, {
        "name": data.name,
        "price": data.price,
        "generations": data.generations,
        "project_id": 1,
        "is_active": 1
    })
    db.commit()
    return {"status": "created"}

# --- ЗАЯВКИ (REQUESTS) ---
from models import Request

@router.get('/requests')
def get_admin_requests(request: FastAPIRequest, project_id: Optional[int] = None, db: Session = Depends(get_db)):
    if not project_id:
        project_id = get_project_id_from_header(request, db)
    
    query = db.query(Request)
    if project_id:
        query = query.join(BotUser).filter(BotUser.project_id == project_id)
    else:
        return []
    
    requests_list = query.order_by(Request.id.desc()).all()
    result = []
    for req in requests_list:
        user = db.query(BotUser).filter(BotUser.id == req.bot_user_id).first()
        result.append({
            'id': req.id,
            'car_photo_url': req.car_photo_url,
            'wheel_photo_url': req.wheel_photo_url,
            'status': req.status,
            'cost': req.cost if req.cost else 1.0,
            'service_name': req.service_name or '',
            'created_at': req.created_at.isoformat() if req.created_at else None,
            'user_id': user.id if user else None,
            'user_name': f"{user.first_name or ''} {user.last_name or ''}".strip() if user else f"User {req.bot_user_id}",
            'username': user.username if user else None
        })
    return result
