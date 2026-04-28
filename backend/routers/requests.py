from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from database import get_db
from models import Request, BotUser
from datetime import datetime
from typing import Optional
import math

router = APIRouter(prefix="/api/projects/{project_id}", tags=["requests"])

@router.get("/requests")
def get_requests(
    project_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Request).filter(Request.project_id == project_id)
    if date_from:
        try:
            query = query.filter(Request.created_at >= datetime.strptime(date_from, "%Y-%m-%d"))
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
            query = query.filter(Request.created_at <= dt_to)
        except ValueError:
            pass
    total = query.count()
    pages = max(1, math.ceil(total / per_page))
    items = query.order_by(desc(Request.created_at)).offset((page - 1) * per_page).limit(per_page).all()
    result = []
    for item in items:
        user = db.query(BotUser).filter(BotUser.id == item.bot_user_id).first()
        result.append({
            "id": item.id, "project_id": item.project_id, "bot_user_id": item.bot_user_id,
            "telegram_id": user.telegram_id if user else None,
            "username": user.username if user else None,
            "first_name": user.first_name if user else None,
            "last_name": user.last_name if user else None,
            "car_photo_url": item.car_photo_url, "wheel_photo_url": item.wheel_photo_url,
            "status": item.status,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        })
    return {"items": result, "total": total, "page": page, "per_page": per_page, "pages": pages}
