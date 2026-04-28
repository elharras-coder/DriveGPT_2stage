from fastapi import APIRouter, Depends, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from database import get_db
from models import BotUser
from typing import Optional
import csv
import io
import json

router = APIRouter(prefix='/api/projects/{project_id}', tags=['users-csv'])

EXPORT_FIELDS = [
    'id', 'telegram_id', 'username', 'first_name', 'last_name',
    'email', 'generations_count', 'generations_balance', 'first_purchase', 'created_at'
]

@router.get('/users/export')
def export_users_csv(project_id: int, db: Session = Depends(get_db)):
    users = db.query(BotUser).filter(BotUser.project_id == project_id).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(EXPORT_FIELDS)
    for u in users:
        writer.writerow([getattr(u, f, '') or '' for f in EXPORT_FIELDS])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename=users_project_{project_id}.csv'}
    )

@router.get('/users/template')
def get_users_template(project_id: int):
    output = io.StringIO()
    writer = csv.writer(output)
    headers = ['telegram_id', 'username', 'first_name', 'last_name', 'email', 'generations_count', 'generations_balance']
    writer.writerow(headers)
    writer.writerow(['123456789', 'user_nick', 'Иван', 'Иванов', 'ivan@example.com', '10', '0'])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type='text/csv',
        headers={'Content-Disposition': 'attachment; filename=users_template.csv'}
    )

@router.post('/users/import')
async def import_users_csv(
    project_id: int,
    file: UploadFile = File(...),
    mapping: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    content = await file.read()
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        try:
            text = content.decode('cp1251')
        except UnicodeDecodeError:
            text = content.decode('latin-1')

    # Если разделитель точка с запятой (в русских Excel CSV), делаем замену или используем ;
    dialect = csv.Sniffer().sniff(text[:1024]) if len(text) > 0 else csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    field_map = json.loads(mapping) if mapping else {}
    added = 0
    updated = 0
    errors = []
    for i, row in enumerate(reader, 1):
        try:
            # Нормализация заголовков: убираем пробелы и переводим в нижний регистр
            norm_row = {str(k).strip().lower(): v for k, v in row.items() if k}
            
            # Извлекаем Telegram ID (обязательно)
            tg_id = (norm_row.get('telegram_id') or norm_row.get('telegram id') or 
                     norm_row.get('tg_id') or norm_row.get('id') or 
                     norm_row.get('tg id') or norm_row.get('телеграм id'))
                     
            if not tg_id:
                errors.append(f'Row {i}: no telegram_id found in headers {list(norm_row.keys())}')
                continue
            
            # Извлекаем остальные поля через алиасы
            first_name = norm_row.get('first_name') or norm_row.get('имя') or norm_row.get('name') or norm_row.get('имя пользователя')
            username = norm_row.get('username') or norm_row.get('юзернейм') or norm_row.get('логин')
            email = norm_row.get('email') or norm_row.get('почта') or norm_row.get('e-mail')
            
            gen_count_val = (norm_row.get('generations_count') or norm_row.get('количество генераций') or 
                             norm_row.get('generations') or norm_row.get('генерации'))
            
            gen_bal_val = (norm_row.get('generations_balance') or norm_row.get('баланс') or 
                           norm_row.get('balance'))

            # Обработка числовых значений
            gc = 0
            if gen_count_val:
                try:
                    gc = int(str(gen_count_val).strip())
                except: pass
                
            gb = 0.0
            if gen_bal_val:
                try:
                    gb = float(str(gen_bal_val).strip().replace(',', '.'))
                except: pass

            existing = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.telegram_id == str(tg_id)).first()
            if existing:
                if first_name: existing.first_name = str(first_name).strip()
                if username: existing.username = str(username).strip()
                if email: existing.email = str(email).strip()
                if gen_count_val is not None: existing.generations_count = gc
                if gen_bal_val is not None: 
                    existing.generations_balance = gb
                    existing.positive_balance = gb > 0
                updated += 1
            else:
                user = BotUser(
                    project_id=project_id, 
                    telegram_id=str(tg_id), 
                    username=str(username).strip() if username else None,
                    first_name=str(first_name).strip() if first_name else None,
                    email=str(email).strip() if email else None,
                    generations_count=gc,
                    generations_balance=gb,
                    is_new_user=False, # Импортированные пользователи — не новые
                    positive_balance=gb > 0
                )
                db.add(user)
                added += 1
        except Exception as e:
            errors.append(f'Row {i}: {str(e)}')
    db.commit()
    return {
        'added': added, 
        'updated': updated, 
        'imported': added + updated,  # для фронтенда
        'skipped': len(errors),       # для фронтенда
        'errors': errors, 
        'total_processed': added + updated
    }
