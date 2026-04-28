import os
import shutil
import zipfile
from pydantic import BaseModel
from typing import Optional
from fastapi import Request as FastAPIReq, APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from models import get_db, Project, BotUser, Message, Request, Payment
from services import telegram_api, bot_manager
from config import BOT_PROJECTS_DIR

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    phone: Optional[str] = None
    logo: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    social_network: Optional[str] = None
    contact_person: Optional[str] = None

router = APIRouter(prefix="/api/projects", tags=["projects"])
BOT_PORT_START = 9001

@router.put("/{project_id}/info")
def update_project_info(project_id: int, data: ProjectUpdate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(project, key, value)
    
    db.commit()
    db.refresh(project)
    return project

@router.get("")
def list_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).all()
    result = []
    for p in projects:
        real_status = bot_manager.get_bot_status(p.id)
        result.append({"id": p.id, "name": p.name, "status": real_status if real_status != "unknown" else p.status, "bot_username": p.bot_username, "bot_name": p.bot_name, "messenger_type": p.messenger_type, "created_at": str(p.created_at)})
    return result

@router.post("")
def create_project(name: str, db: Session = Depends(get_db)):
    project = Project(name=name)
    db.add(project)
    db.commit()
    db.refresh(project)
    project_dir = bot_manager.get_project_dir(project.id)
    os.makedirs(project_dir, exist_ok=True)
    return {"id": project.id, "name": project.name, "status": project.status}

@router.get("/{project_id}")
def get_project(request: FastAPIReq, project_id: int, db: Session = Depends(get_db)):
    # Проверяем, не перешли ли мы на другой проект в браузере
    referer = request.headers.get("referer", "")
    if "/admin/" in referer:
        try:
            # Пытаемся понять, какой проект сейчас в адресной строке
            part = referer.split("/admin/")[1].split("/")[0]
            if part and not part.isdigit():
                from sqlalchemy import func, or_
                # Если в URL имя бота (слаг), находим его ID
                actual_proj = db.query(Project).filter(or_(
                    func.lower(Project.bot_username) == part.lower(),
                    func.lower(Project.name) == part.lower()
                )).first()
                if actual_proj:
                    print(f"DEBUG SYNC: Expected {project_id}, URL says {actual_proj.id}. Using {actual_proj.id}")
                    project_id = actual_proj.id
            elif part.isdigit() and int(part) != project_id:
                project_id = int(part)
        except Exception as e:
            print(f"DEBUG: Sync error {e}")

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Проект не найден")
    
    real_status = bot_manager.get_bot_status(project_id)
    return {
        "id": project.id, 
        "name": project.name,
        "description": project.description,
        "logo": project.logo,
        "phone": project.phone,
        "email": project.email,
        "website": project.website,
        "social_network": project.social_network,
        "contact_person": project.contact_person,
        "telegram_token": "***" + (project.telegram_token[-4:] if project.telegram_token else ""), 
        "bot_username": project.bot_username, 
        "bot_name": project.bot_name, 
        "status": real_status if real_status != "unknown" else project.status, 
        "messenger_type": project.messenger_type, 
        "error_message": project.error_message, 
        "created_at": str(project.created_at)
    }


@router.patch("/{project_id}")
def update_project_info(project_id: int, data: ProjectUpdate, db: Session = Depends(get_db)):
    """Обновить информацию о проекте"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Проект не найден")
    for field, value in data.dict(exclude_unset=True).items():
        if hasattr(project, field):
            setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return {
        "id": project.id, "name": project.name,
        "phone": getattr(project, 'phone', None), 
        "email": getattr(project, 'email', None),
        "status": "updated",
    }

@router.get("/{project_id}/status")
def get_project_status(project_id: int):
    status = bot_manager.get_bot_status(project_id)
    return {"status": status}

@router.get("/{project_id}/logs")
def get_project_logs(project_id: int):
    logs = bot_manager.get_bot_logs(project_id)
    return {"logs": logs}

@router.post("/{project_id}/start")
def start_project_bot(project_id: int):
    return bot_manager.start_bot(project_id)

@router.post("/{project_id}/stop")
def stop_project_bot(project_id: int):
    return bot_manager.stop_bot(project_id)

@router.get("/{project_id}/files")
def list_project_files(project_id: int):
    project_dir = bot_manager.get_project_dir(project_id)
    files_list = []
    if os.path.exists(project_dir):
        for root, dirs, files in os.walk(project_dir):
            if "venv" in root or "__pycache__" in root or ".git" in root or "__MACOSX" in root: continue
            for f in files:
                filepath = os.path.join(root, f)
                # Пропускаем системные файлы macOS
                if f.startswith("._") or f == ".DS_Store": continue
                
                rel_path = os.path.relpath(filepath, project_dir)
                size = os.path.getsize(filepath)
                files_list.append({"name": f, "path": rel_path, "size": size})
    return {"files": files_list}

@router.put("/{project_id}/token")
async def set_token(project_id: int, fast_req: FastAPIReq, db: Session = Depends(get_db)):
    try:
        data = await fast_req.json()
        token = data.get("token") or data.get("telegram_token")
    except:
        token = (await fast_req.body()).decode().strip('"\'')
        
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Проект не найден")
        
    if not token:
        # Отключаем бота
        if project.telegram_token:
            await telegram_api.delete_webhook(project.telegram_token)
        project.telegram_token = None
        project.bot_username = None
        project.bot_name = None
        bot_manager.stop_bot(project_id)
        db.commit()
        return {"status": "ok", "message": "Бот отключен"}

    bot_info = await telegram_api.get_bot_info(token)
    if not bot_info["ok"]:
        raise HTTPException(status_code=400, detail=f"Неверный токен: {bot_info['error']}")
    project.telegram_token = token
    project.bot_username = bot_info.get("username", "")
    project.bot_name = bot_info.get("first_name", "")
    
    internal_port = BOT_PORT_START + project.id
    webhook_url = f"https://api.drivegpt.pro/webhook/{project.id}"
    
    # Устанавливаем вебхук в любом случае
    await telegram_api.set_webhook(project.telegram_token, webhook_url)
    
    # Пытаемся создать и запустить сервис (если код уже загружен)
    svc_result = bot_manager.create_systemd_service(project_id, internal_port, project.telegram_token)
    bot_status = "inactive"
    if svc_result.get("ok"):
        bot_manager.start_bot(project_id)
        bot_status = bot_manager.get_bot_status(project_id)
    else:
        bot_status = "waiting_for_code"
    
    db.commit()
    db.refresh(project)
    
    return {
        "id": project.id,
        "name": project.name,
        "telegram_token": project.telegram_token,
        "bot_username": project.bot_username,
        "bot_name": project.bot_name,
        "status": bot_status
    }

@router.post("/{project_id}/upload")
async def upload_project_zip(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    project_dir = bot_manager.get_project_dir(project_id)
    os.makedirs(project_dir, exist_ok=True)
    
    zip_path = os.path.join(project_dir, "upload.zip")
    with open(zip_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
        
    # Unpack
    try:
        # Очищаем папку перед распаковкой (кроме venv)
        for item in os.listdir(project_dir):
            item_path = os.path.join(project_dir, item)
            if item != "venv" and item != "upload.zip":
                if os.path.isdir(item_path):
                    shutil.rmtree(item_path)
                else:
                    os.remove(item_path)

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(project_dir)
        os.remove(zip_path)
        
        # Setup env (pip install etc)
        bot_manager.setup_bot_environment(project_id)
        
        # РЕСТАРТ БОТА С НОВЫМ КОДОМ
        project = db.query(Project).filter(Project.id == project_id).first()
        if project and project.telegram_token:
            internal_port = BOT_PORT_START + project.id
            bot_manager.create_systemd_service(project_id, internal_port, project.telegram_token)
            bot_manager.start_bot(project_id)
        
        return {"status": "ok", "message": "Code uploaded and bot restarted"}
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return {"status": "error", "message": str(e)}




@router.post("/{project_id}/duplicate")
async def duplicate_project(project_id: int, db: Session = Depends(get_db)):
    from sqlalchemy import text
    import shutil
    import os
    import logging
    logger = logging.getLogger(__name__)
    
    # 1. Находим исходный проект
    original = db.query(Project).filter(Project.id == project_id).first()
    if not original:
        raise HTTPException(status_code=404, detail="Исходный проект не найден")
        
    # 2. Создаем копию базы проекта (О проекте)
    new_project = Project(
        name=f"{original.name} (Копия)",
        description=original.description,
        logo=original.logo,
        phone=original.phone,
        email=original.email,
        website=original.website,
        social_network=original.social_network,
        contact_person=original.contact_person,
        webhook_url=original.webhook_url,
        messenger_type=original.messenger_type,
        status="stopped"
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)
    
    new_id = new_project.id
    
    # 3. Копируем тарифы
    tariffs = db.execute(text("SELECT name, price, generations, is_active FROM tariffs WHERE project_id = :pid"), {"pid": project_id}).fetchall()
    if tariffs:
        for t in tariffs:
            db.execute(text("INSERT INTO tariffs (name, price, generations, project_id, is_active) VALUES (:n, :p, :g, :pid, :a)"), {
                "n": t[0], "p": t[1], "g": t[2], "pid": new_id, "a": t[3]
            })
        db.commit()
        
    # 4. Копируем Python-код
    try:
        old_dir = bot_manager.get_project_dir(project_id)
        new_dir = bot_manager.get_project_dir(new_id)
        
        if os.path.exists(old_dir):
            os.makedirs(new_dir, exist_ok=True)
            shutil.copytree(old_dir, new_dir, dirs_exist_ok=True, ignore=shutil.ignore_patterns("venv", "__pycache__", "*.pyc", "upload.zip"))
            bot_manager.setup_bot_environment(new_id)
    except Exception as e:
        logger.error(f"Error copying project code: {e}")
        pass

    return {"status": "ok", "new_project_id": new_id}

@router.delete("/{project_id}")
async def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # 1. Останавливаем и удаляем сервис бота
    try:
        bot_manager.delete_systemd_service(project_id)
    except Exception as e:
        print(f"Warning: Failed to delete bot service for project {project_id}: {e}")

    # 2. Удаляем все связанные данные в базе (каскадно)
    db.query(Message).filter(Message.project_id == project_id).delete()
    db.query(Request).filter(Request.project_id == project_id).delete()
    db.query(Payment).filter(Payment.project_id == project_id).delete()
    db.query(BotUser).filter(BotUser.project_id == project_id).delete()
    
    # 3. Удаляем сам проект
    db.delete(project)
    db.commit()
    
    return {"status": "success", "message": f"Project {project_id} deleted"}

@router.delete("/{project_id}/users/bulk")
async def bulk_delete_project_users(project_id: int, fast_req: FastAPIReq, db: Session = Depends(get_db)):
    from models import BotUser, Request
    try:
        # Пытаемся понять, в каком формате Lovable прислал список ID
        data = await fast_req.json()
        user_ids = data if isinstance(data, list) else data.get("user_ids", data.get("ids", []))
    except:
        user_ids = []
        
    users = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.id.in_(user_ids)).all()
    for user in users:
        # Аккуратно удаляем связанные заявки, чтобы БД не ругалась, а потом пользователя
        db.query(Request).filter(Request.bot_user_id == user.id).delete()
        db.delete(user)
    db.commit()
    return {"status": "success", "deleted": len(users)}

@router.delete("/{project_id}/users/{user_id}")
def delete_single_project_user(project_id: int, user_id: int, db: Session = Depends(get_db)):
    from models import BotUser, Request
    user = db.query(BotUser).filter(BotUser.project_id == project_id, BotUser.id == user_id).first()
    if user:
        db.query(Request).filter(Request.bot_user_id == user.id).delete()
        db.delete(user)
        db.commit()
    return {"status": "success"}
