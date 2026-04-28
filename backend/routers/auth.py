import jwt
import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth", tags=["auth"])

SECRET_KEY = "drivegpt-secret-key-2026"
ADMIN_EMAIL = "admin@drivegpt.pro"
ADMIN_PASSWORD = "admin123"
TOKEN_EXPIRE_DAYS = 7


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/login")
def login(data: LoginRequest):
    if data.email != ADMIN_EMAIL or data.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    token = jwt.encode(
        {
            "email": data.email,
            "exp": datetime.datetime.utcnow() + datetime.timedelta(days=TOKEN_EXPIRE_DAYS),
        },
        SECRET_KEY,
        algorithm="HS256",
    )
    return {"token": token, "email": data.email}
