from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Float, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
import zoneinfo

MSK = zoneinfo.ZoneInfo("Europe/Moscow")
from database import engine, SessionLocal, Base, get_db

class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    logo = Column(Text, nullable=True)
    
    # Контакты
    phone = Column(String(50), nullable=True)
    email = Column(String(255), nullable=True)
    website = Column(String(255), nullable=True)
    social_network = Column(String(255), nullable=True)
    contact_person = Column(String(255), nullable=True)
    
    telegram_token = Column(String(255), nullable=True)
    bot_username = Column(String(255), nullable=True)
    bot_name = Column(String(255), nullable=True)
    status = Column(String(50), default="stopped")
    webhook_url = Column(String(500), nullable=True)
    messenger_type = Column(String(50), default="telegram")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))
    updated_at = Column(DateTime, onupdate=lambda: datetime.now(MSK))

class BotUser(Base):
    __tablename__ = "bot_users"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    telegram_id = Column(String(50))
    username = Column(String(255))
    first_name = Column(String(255))
    last_name = Column(String(255))
    email = Column(String(255))
    phone = Column(String(50))
    generations_count = Column(Integer, default=0)
    generations_balance = Column(Float, default=0)
    first_purchase = Column(Boolean, default=False)
    positive_balance = Column(Boolean, default=False)
    is_store = Column(Boolean, default=False)  # Тег "Магазин"
    is_new_user = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))
    last_message = Column(Text)
    last_message_at = Column(DateTime)

class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    bot_user_id = Column(Integer, ForeignKey("bot_users.id"))
    direction = Column(String(10)) # in/out
    text = Column(Text)
    sent_by = Column(String(20), default="bot")
    media_url = Column(String(500)) # Missing column
    is_read = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))

class Request(Base):
    __tablename__ = "requests"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    bot_user_id = Column(Integer, ForeignKey("bot_users.id"))
    car_photo_url = Column(String(500))
    wheel_photo_url = Column(String(500))
    status = Column(String(50), default="pending")
    cost = Column(Float, default=1.0)
    service_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))

class UploadedFile(Base):
    __tablename__ = "uploaded_files"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id")) # Missing column
    file_path = Column(String(500))
    original_name = Column(String(255)) # Missing column
    file_type = Column(String(100)) # Missing column
    file_size = Column(Integer) # Missing column
    expires_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))

class Payment(Base): # <--- Обязательно "Base", а не "BaseModel"
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    bot_user_id = Column(Integer, ForeignKey("bot_users.id"))
    amount = Column(Float)
    currency = Column(String(10), default="RUB")
    status = Column(String(50), default="pending") # pending, success, canceled
    provider_payment_id = Column(String(255))
    tariff_name = Column(String(255))
    created_at = Column(DateTime, default=lambda: datetime.now(MSK))

def init_db(engine):
    Base.metadata.create_all(bind=engine)
