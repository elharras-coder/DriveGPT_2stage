import csv
import io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_, text, func, cast, String
from models import get_db, BotUser
from typing import Optional

router = APIRouter(prefix="/api/projects/{project_id}/users", tags=["users"])

@router.get("")
def list_users(
    project_id: int,
    search: Optional[str] = None,
    balance: Optional[str] = None,
    purchase: Optional[str] = None,
    generations: Optional[str] = None,
    sort_by: Optional[str] = "created_at",
    sort_order: Optional[str] = "desc",
    db: Session = Depends(get_db),
):
    print(f"DEBUG: list_users called for project_id={project_id}, search='{search}'")
    query = db.query(BotUser).filter(BotUser.project_id == project_id)
    
    if search:
        s = search.strip()
        print(f"DEBUG: Applying search filter for '{s}'")
        # Используем максимально надежный метод фильтрации для SQLite
        query = query.filter(
            or_(
                BotUser.first_name.contains(s),
                BotUser.username.contains(s),
                cast(BotUser.telegram_id, String).contains(s),
                BotUser.email.contains(s)
            )
        )
    if balance == "positive":
        query = query.filter(BotUser.generations_balance > 0)
    elif balance == "zero":
        query = query.filter(BotUser.generations_balance <= 0)
    if purchase == "yes":
        query = query.filter(BotUser.first_purchase == True)
    elif purchase == "no":
        query = query.filter(BotUser.first_purchase == False)
    if generations == "0":
        query = query.filter(BotUser.generations_count == 0)
    elif generations == "1-10":
        query = query.filter(BotUser.generations_count >= 1, BotUser.generations_count <= 10)
    elif generations == "10+":
        query = query.filter(BotUser.generations_count > 10)
    order_col = BotUser.created_at if sort_by != "generations_count" else BotUser.generations_count
    query = query.order_by(order_col.asc() if sort_order == "asc" else order_col.desc())
    users = query.all()
    return [{
        "id": u.id, "telegram_id": u.telegram_id, "username": u.username,
        "first_name": u.first_name, "email": u.email,
        "generations_count": u.generations_count,
        "positive_balance": bool(u.positive_balance),
        "first_purchase": u.first_purchase, "created_at": str(u.created_at),
    } for u in users]


@router.delete("/{user_id}")
def delete_user(project_id: int, user_id: int, db: Session = Depends(get_db)):
    user = db.query(BotUser).filter(BotUser.id == user_id, BotUser.project_id == project_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    
    # Удаляем связанные данные
    db.execute(text(f"DELETE FROM requests WHERE bot_user_id = {user_id}"))
    db.delete(user)
    db.commit()
    return {"status": "success"}


@router.get("/export/csv")
def export_csv(project_id: int, db: Session = Depends(get_db)):
    users = db.query(BotUser).filter(BotUser.project_id == project_id).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Имя", "Telegram ID", "Username", "Email", "Количество генераций"])
    for u in users:
        writer.writerow([u.first_name or "", u.telegram_id or "", u.username or "", u.email or "", u.generations_count or 0])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=users_export.csv"})


@router.get("/template/csv")
def template_csv():
    output = io.StringIO()
    csv.writer(output).writerow(["Имя", "Telegram ID", "Username", "Email", "Количество генераций"])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=drivegpt_import_template.csv"})


@router.post("/import/csv")
async def import_csv(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    imported, skipped, errors = 0, 0, []
    for i, row in enumerate(reader, start=2):
        try:
            tg_id = row.get("Telegram ID", "").strip()
            if tg_id:
                if db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == tg_id).first():
                    skipped += 1; continue
            db.add(BotUser(project_id=project_id, first_name=row.get("Имя", "").strip() or None,
                telegram_id=tg_id or None, username=row.get("Username", "").strip() or None,
                email=row.get("Email", "").strip() or None,
                generations_count=int(row.get("Количество генераций", 0) or 0)))
            imported += 1
        except Exception as e:
            errors.append(f"Строка {i}: {str(e)}")
    db.commit()
    return {"imported": imported, "skipped": skipped, "errors": errors}
