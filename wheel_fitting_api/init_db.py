from app.database import init_db, SessionLocal
from app.models.models import User

def create_initial_admin():
    db = SessionLocal()
    # Проверяем есть ли админ
    admin = db.query(User).filter(User.login == "admin").first()
    if not admin:
        new_admin = User(
            login="admin",
            password_hash="admin123", # ВНИМАНИЕ: сменить после запуска!
            name="Главный Админ",
            is_admin=True,
            balance=9999
        )
        db.add(new_admin)
        db.commit()
        print("Initial admin created (login: admin, pass: admin123)")
    db.close()

if __name__ == "__main__":
    print("Initializing Database...")
    init_db()
    create_initial_admin()
    print("Database initialized successfully!")
