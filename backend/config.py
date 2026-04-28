import os

DATABASE_URL = "sqlite:////opt/drivegpt/data/drivegpt.db"
SECRET_KEY = os.environ.get("SECRET_KEY", "drivegpt-secret-key-change-me-2026")

YOOKASSA_SHOP_ID = "1201994"
YOOKASSA_SECRET_KEY = "live_sk4e4TspGiifSJhX5uMqgrsIXvr2nGi1ggM3bxxEooU"

ADMIN_EMAIL = "admin@drivegpt.pro"
ADMIN_PASSWORD = "DriveGPT2026!"
UPLOAD_DIR = "/opt/drivegpt/uploads"
BOT_PROJECTS_DIR = "/opt/drivegpt/bot-projects"
MAX_UPLOAD_SIZE = 50 * 1024 * 1024
TEMP_FILE_DAYS = 7
