from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = "web_users"
    id = Column(Integer, primary_key=True, index=True)
    login = Column(String, unique=True, index=True)
    password_hash = Column(String)
    name = Column(String, nullable=True)
    balance = Column(Integer, default=0)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    generations = relationship("Generation", back_populates="user")

class TelegramUser(Base):
    __tablename__ = "telegram_users"
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, unique=True, index=True)
    username = Column(String, nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    balance = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    requests = relationship("GenerationRequest", back_populates="telegram_user")

class GenerationRequest(Base):
    __tablename__ = "telegram_requests"
    id = Column(Integer, primary_key=True, index=True)
    telegram_user_id = Column(Integer, ForeignKey("telegram_users.id"))
    car_image_url = Column(String)
    wheel_image_url = Column(String)
    status = Column(String, default="pending")
    created_at = Column(DateTime, default=datetime.utcnow)
    telegram_user = relationship("TelegramUser", back_populates="requests")

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    telegram_user_id = Column(Integer, ForeignKey("telegram_users.id"))
    amount = Column(Float)
    generations_added = Column(Integer)
    status = Column(String)
    yookassa_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Tariff(Base):
    __tablename__ = "tariffs"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    generations_count = Column(Integer)
    price = Column(Float)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Generation(Base):
    __tablename__ = "generations"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("web_users.id"))
    car_image_url = Column(String, nullable=True)
    wheel_image_url = Column(String, nullable=True)
    result_image_url = Column(String, nullable=True)
    fitting_type = Column(String)
    aspect_ratio = Column(String)
    status = Column(String, default="pending")
    kie_job_id = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    user = relationship("User", back_populates="generations")
