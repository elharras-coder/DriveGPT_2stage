import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from routers import auth, projects, dialogs, bot_users, users, requests, payments, internal, webhooks, users_csv
from fastapi.middleware.cors import CORSMiddleware
import os
from routers import admin_api

app = FastAPI(title="DriveGPT Backend")

# Разрешаем доступ для Lovable
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Можно заменить на конкретный адрес Lovable для безопасности
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Все роутеры
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(users_csv.router)  # CSV import/export ПЕРЕД bot_users, чтобы /users/import не конфликтовал с /users/{user_id}
app.include_router(bot_users.router)
app.include_router(users.router)
app.include_router(requests.router)
app.include_router(dialogs.router)
app.include_router(payments.router)
app.include_router(internal.router)
app.include_router(webhooks.router)
app.include_router(admin_api.router)

# Раздача файлов
if not os.path.exists("/opt/drivegpt/uploads"):
    os.makedirs("/opt/drivegpt/uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="/opt/drivegpt/uploads"), name="uploads")
app.mount("/files", StaticFiles(directory="/opt/drivegpt/uploads"), name="files")

@app.get("/")
def read_root():
    return {"message": "DriveGPT API is running correctly"}
@app.get("/api/admin/check")
def admin_check():
    return {"status": "ok", "message": "Admin route is working inside main.py"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
