#!/bin/bash
# Запуск бэкенда примери колес на порту 8001
cd /opt/drivegpt/wheel_fitting_api
source venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8001
