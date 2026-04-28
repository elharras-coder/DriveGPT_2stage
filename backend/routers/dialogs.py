from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from typing import Optional
from models import get_db, BotUser, Message, Project
from services import telegram_api

router = APIRouter(prefix="/api/projects/{project_id}", tags=["dialogs"])

@router.get("/dialogs")
def list_dialogs(project_id: int, limit: int = 20, offset: int = 0, search: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Пагинация диалогов: limit=20, offset=0 по умолчанию.
    Фронтенд подгружает следующую порцию при скролле вниз.
    """
    # Базовый запрос — пользователи проекта
    query = db.query(BotUser).filter(BotUser.project_id == project_id)
    
    # Поиск (если есть)
    if search:
        s = search.strip()
        from sqlalchemy import or_, cast, String
        query = query.filter(or_(
            BotUser.first_name.contains(s),
            BotUser.username.contains(s),
            cast(BotUser.telegram_id, String).contains(s),
        ))
    
    # Общее количество (для фронтенда, чтобы знать есть ли ещё)
    total = query.count()
    
    # Сортировка: сначала те, у кого есть сообщения (по дате последнего), потом остальные
    users = (query
             .order_by(desc(BotUser.last_message_at))
             .offset(offset)
             .limit(limit)
             .all())
    
    dialogs = []
    for user in users:
        # Используем данные из таблицы пользователя (уже обновляются при каждом сообщении)
        # Подсчет сообщений — единственный дополнительный запрос
        msg_count = db.query(func.count(Message.id)).filter(Message.bot_user_id == user.id).scalar()
        
        # Если last_message пустой — берём из таблицы сообщений (для старых данных)
        last_msg_text = user.last_message
        last_msg_at = str(user.last_message_at) if user.last_message_at else None
        
        if not last_msg_text and msg_count > 0:
            last_msg = (db.query(Message)
                       .filter(Message.bot_user_id == user.id)
                       .order_by(Message.created_at.desc()).first())
            if last_msg:
                last_msg_text = last_msg.text
                last_msg_at = str(last_msg.created_at)
        
        dialogs.append({
            "user_id": user.id,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "message_count": msg_count,
            "last_message": last_msg_text,
            "last_message_at": last_msg_at,
        })
    
    return {
        "dialogs": dialogs,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + limit) < total
    }

@router.get("/dialogs/{user_id}")
def get_dialog(project_id: int, user_id: int, db: Session = Depends(get_db)):
    messages = (db.query(Message).filter(Message.project_id == project_id, Message.bot_user_id == user_id)
                .order_by(Message.created_at.asc()).all())
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    if not user: raise HTTPException(status_code=404, detail="User not found")
    return {
        "user": {"id": user.id, "username": user.username, "first_name": user.first_name, "telegram_id": user.telegram_id},
        "messages": [{"id": m.id, "direction": m.direction, "text": m.text, "media_url": m.media_url, "sent_by": m.sent_by, "created_at": str(m.created_at)} for m in messages]
    }

@router.post("/dialogs/{user_id}/send")
async def send_operator_message(project_id: int, user_id: int, text: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    user = db.query(BotUser).filter(BotUser.id == user_id).first()
    if not project or not project.telegram_token: raise HTTPException(status_code=400, detail="Токен не указан")
    result = await telegram_api.send_message(project.telegram_token, user.telegram_id, text)
    if not result.get("ok"): raise HTTPException(status_code=500, detail="Ошибка отправки")
    msg = Message(project_id=project_id, bot_user_id=user_id, direction="out", text=text, sent_by="operator")
    db.add(msg); db.commit()
    return {"status": "sent", "message_id": result.get("result", {}).get("message_id")}
