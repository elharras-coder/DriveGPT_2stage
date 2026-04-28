from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, Form
from sqlalchemy.orm import Session
import uuid
import datetime
from app.database import get_db
from app.models.models import User, Generation
from app.core.kie_client import kie_client

router = APIRouter()

@router.post("/generate")
async def start_generation(
    car_photo: UploadFile = File(...),
    user_id: int = Form(1),
    fitting_type: str = Form("90deg"),
    wheel_photo: UploadFile = File(None),
    prompt: str = Form(""),
    db: Session = Depends(get_db)
):
    """
    1. Получает фото авто и диска
    2. Сохраняет их локально (для 152-ФЗ)
    3. Отправляет запрос в Kie.ai
    """
    import os
    import shutil
    
    # Создаем папку для загрузок
    UPLOAD_DIR = "static/uploads"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    
    # Сохраняем файл
    file_extension = car_photo.filename.split(".")[-1]
    file_name = f"{uuid.uuid4()}.{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, file_name)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(car_photo.file, buffer)
        
    # Формируем публичную ссылку через домен (для Kie.ai)
    public_url = f"https://wheels.drivegpt.pro/static/uploads/{file_name}"

    # 1. Проверяем баланс пользователя
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.balance <= 0:
        raise HTTPException(status_code=403, detail="Insufficient balance or user not found")

    # Callback URL на нашем домене
    callback_url = "https://wheels.drivegpt.pro/api/v1/fitting/callback"
    
    job_id = await kie_client.create_fitting_task(public_url, fitting_type, callback_url, prompt=prompt)
    
    if not job_id:
        # Логируем для отладки
        print(f"DEBUG: Kie.ai task creation failed for URL: {public_url}")
        raise HTTPException(status_code=502, detail="Kie.ai rejected the request. Check your API key or image URL.")
    
    # Списываем баланс только при успехе
    user.balance -= 1
    
    # Создаем запись в истории
    new_gen = Generation(
        user_id=user_id,
        car_image_url=public_url,
        fitting_type=fitting_type,
        kie_job_id=job_id,
        status="processing"
    )
    db.add(new_gen)
    db.commit()
    
    return {"status": "processing", "job_id": job_id}

@router.post("/callback")
@router.post("/webhook/result")
async def kie_callback(request: Request, db: Session = Depends(get_db)):
    """
    Сюда Kie.ai или Make пришлют результат генерации.
    Поддерживает формат из ТЗ:
    {
      "task_id": "123",
      "status": "success",
      "result_url": "https://...",
      "job_id": "abc123"
    }
    """
    data = await request.json()
    
    # Пытаемся достать ID задачи (может прийти как id, task_id или job_id)
    job_id = data.get("job_id") or data.get("task_id") or data.get("id")
    
    # Ссылка на результат
    result_url = data.get("result_url")
    if not result_url and "output" in data:
        output = data.get("output", [])
        if isinstance(output, list) and len(output) > 0:
            result_url = output[0]
            
    if not job_id or not result_url:
        return {"status": "ignored", "reason": "missing job_id or result_url"}
    
    # Ищем запись в базе
    generation = db.query(Generation).filter(Generation.kie_job_id == job_id).first()
    if generation:
        generation.result_image_url = result_url
        generation.status = "completed"
        generation.completed_at = datetime.datetime.utcnow()
        db.commit()
        return {"status": "ok", "message": "Generation updated"}
        
    return {"status": "error", "message": "Generation not found"}

@router.get("/status/{job_id}")
async def get_status(job_id: str, db: Session = Depends(get_db)):
    """Lovable будет опрашивать этот эндпоинт, пока статус не станет 'completed'"""
    gen = db.query(Generation).filter(Generation.kie_job_id == job_id).first()
    if not gen:
        raise HTTPException(status_code=404, detail="Task not found")
        
    return {
        "status": gen.status,
        "result_url": gen.result_image_url
    }
