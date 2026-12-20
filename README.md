# HireFlow Data Pipeline

Пайплайн обработки сырых данных HR-сервиса HireFlow: профилирование, очистка,
дедупликация, загрузка в DuckDB и построение витрин для API.

## Быстрый старт

```bash
cd ~/hireflow
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py