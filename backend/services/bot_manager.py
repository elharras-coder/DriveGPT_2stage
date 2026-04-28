import os
import subprocess
import shutil
from config import BOT_PROJECTS_DIR

def get_project_dir(project_id: int) -> str:
    return os.path.join(BOT_PROJECTS_DIR, f"project-{project_id}")

def get_service_name(project_id: int) -> str:
    return f"drivegpt-bot-{project_id}"

def setup_bot_environment(project_id: int) -> dict:
    project_dir = get_project_dir(project_id)
    venv_dir = os.path.join(project_dir, "venv")
    req_file = None
    for root, dirs, files in os.walk(project_dir):
        if "venv" in root or "__MACOSX" in root: continue
        if "requirements.txt" in files:
            req_file = os.path.join(root, "requirements.txt")
            break
    if not os.path.exists(venv_dir):
        subprocess.run(["python3", "-m", "venv", venv_dir], check=True)
    if req_file:
        pip_path = os.path.join(venv_dir, "bin", "pip")
        try:
            subprocess.run([pip_path, "install", "-r", req_file], check=True, timeout=120)
        except Exception as e:
            return {"ok": False, "error": f"pip error: {str(e)}"}
    return {"ok": True}

def check_syntax(project_id: int) -> dict:
    project_dir = get_project_dir(project_id)
    errors = []
    for root, dirs, files in os.walk(project_dir):
        if "venv" in root or "__MACOSX" in root: continue
        for f in files:
            if f.endswith(".py") and not f.startswith("._"):
                filepath = os.path.join(root, f)
                try:
                    subprocess.run(["python3", "-m", "py_compile", filepath], check=True, capture_output=True)
                except subprocess.CalledProcessError as e:
                    errors.append({"file": f, "error": e.stderr.decode().strip()})
    return {"ok": len(errors) == 0, "errors": errors}

def find_main_file(project_id: int) -> str:
    project_dir = get_project_dir(project_id)
    for root, dirs, files in os.walk(project_dir):
        if "venv" in root or "__MACOSX" in root: continue
        for target in ["bot.py", "main.py", "app.py"]:
            if target in files and not target.startswith("._"):
                return os.path.join(root, target)
    return None

def create_systemd_service(project_id: int, internal_port: int, telegram_token: str = None) -> dict:
    project_dir = get_project_dir(project_id)
    service_name = get_service_name(project_id)
    main_path = find_main_file(project_id)
    if not main_path: return {"ok": False, "error": "bot.py not found"}
    working_dir = os.path.dirname(main_path)
    venv_python = os.path.join(project_dir, "venv", "bin", "python")
    service_content = f"""[Unit]
Description=DriveGPT Bot {project_id}
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory={working_dir}
Environment="PATH={project_dir}/venv/bin"
Environment="API_URL=https://api.drivegpt.pro/internal"
Environment="INTERNAL_API_URL=https://api.drivegpt.pro/internal"
Environment="PAYMENTS_API_URL=https://api.drivegpt.pro/payments"
Environment="DRIVEGPT_PROJECT_ID={project_id}"
Environment="PROJECT_ID={project_id}"
Environment="BOT_INTERNAL_PORT={internal_port}"
Environment="PORT={internal_port}"
Environment="TELEGRAM_TOKEN={telegram_token}"
ExecStart={venv_python} {main_path}
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
"""
    with open(f"/etc/systemd/system/{service_name}.service", "w") as f:
        f.write(service_content)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    return {"ok": True}

def start_bot(project_id: int):
    subprocess.run(["systemctl", "restart", get_service_name(project_id)])
    return {"ok": True}

def stop_bot(project_id: int):
    subprocess.run(["systemctl", "stop", get_service_name(project_id)])
    return {"ok": True}

def delete_systemd_service(project_id: int):
    # Останавливаем и отключаем сервис
    service_name = f"drivegpt-bot-{project_id}"
    subprocess.run(["systemctl", "stop", service_name], check=False)
    subprocess.run(["systemctl", "disable", service_name], check=False)
    
    # Удаляем файл сервиса
    service_file = f"/etc/systemd/system/{service_name}.service"
    if os.path.exists(service_file):
        os.remove(service_file)
    
    # Перезагружаем демона
    subprocess.run(["systemctl", "daemon-reload"], check=False)

def get_bot_status(project_id: int):
    res = subprocess.run(["systemctl", "is-active", get_service_name(project_id)], capture_output=True, text=True)
    return res.stdout.strip()

def get_bot_logs(project_id: int, lines: int = 50):
    res = subprocess.run(["journalctl", "-u", get_service_name(project_id), "-n", "50", "--no-pager"], capture_output=True, text=True)
    return res.stdout
