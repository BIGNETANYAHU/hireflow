# HireFlow Data Pipeline

Пайплайн обработки сырых данных HR-сервиса HireFlow: профилирование, очистка,
дедупликация, загрузка в DuckDB и построение витрин для API.

## Быстрый старт

cd ~/hireflow
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py

Запуск API:

uvicorn src.api:app --reload --host 0.0.0.0 --port 8000

Документация API: http://localhost:8000/docs

После запуска в reports/ появятся отчёты, в hireflow.duckdb — таблицы и витрины.

## Запуск API и документация

cd ~/hireflow
source .venv/bin/activate
uvicorn src.api:app --reload --host 0.0.0.0 --port 8000

После запуска:

- Swagger UI: http://localhost:8000/docs — интерактивная документация
- ReDoc: http://localhost:8000/redoc — альтернативная документация
- OpenAPI JSON: http://localhost:8000/openapi.json — схема для клиентов

Остановить: Ctrl+C в терминале, где запущен uvicorn.

Если порт 8000 занят:

uvicorn src.api:app --reload --host 0.0.0.0 --port 8001

Тогда документация — http://localhost:8001/docs.

## Важно: файл candidates.csv

data/raw/candidates.csv содержит персональные данные (ФИО, телефон, email)
и не коммитится в git (см. .gitignore). В чистом клоне его нужно положить
в data/raw/ вручную. Остальные 5 файлов (employers.csv, vacancies_batch1.csv,
vacancies_batch2.json, applications.jsonl, data-dictionary.md) в репозитории есть.

Если файла нет — пайплайн упадёт с сообщением, какие файлы отсутствуют и
куда их положить (проверка check_sources в extract.py).

## Структура

hireflow/
├── config.yaml              # пути и параметры пайплайна
├── requirements.txt
├── run.py                   # одна команда запуска
├── data/raw/                # исходные 5 файлов (+ data-dictionary.md)
├── docs/
│   ├── requirements.md      # этап 1: требования к данным
│   ├── model_and_sql.md     # этап 2: ER-модель + SQL на сырых данных
│   └── infrastructure.md    # этап 3: обоснование инфраструктуры
├── reports/
│   ├── profile_report.json  # профилирование до очистки + dedup + pii
│   ├── dedup_report.json    # поимённый список удалённых application_id
│   ├── orphans_report.json  # поимённый список удалённых application_id
│   └── pipeline.log         # лог пайплайна
├── src/
│   ├── config.py            # чтение config.yaml + env
│   ├── extract.py           # чтение 5 источников + проверка файлов
│   ├── profile.py           # профилирование до очистки
│   ├── transform.py         # объединение batch1+batch2, зарплата, регионы
│   ├── dedup.py             # дедупликация откликов, битые ссылки, is_stale
│   ├── scrub_pii.py         # вычистка ПДн из resume_text
│   ├── load.py              # загрузка в DuckDB (идемпотентно)
│   ├── marts.py             # 4 витрины
│   ├── api.py               # FastAPI
│   └── pipeline.py          # оркестрация
└── hireflow.duckdb          # результат

## Технические правила

- Объединение вакансий: batch1 salary_range → salary_min/max, batch2 salary.*
  → те же поля; work_format в batch1 = NULL; при пересечении vacancy_id
  оставляем batch2.
- Нормализация регионов: 22 варианта → 8 городов (REGION_MAP в transform.py).
- Отрицательная зарплата → NULL.
- Даты в будущем → флаг is_future_published (проверка относительно
  pipeline.as_of_date).
- Дедупликация откликов: ключ (candidate_id, vacancy_id), оставляем самый
  ранний applied_at.
- Битые ссылки (отклик → несуществующая вакансия/кандидат) — отбрасываются
  с логом, поимённый список — reports/orphans_report.json.
- Протухшие отклики: открытая стадия без изменений дольше pipeline.stale_days
  → флаг is_stale.
- ПДн: full_name, phone, email не загружаются в витрины; из resume_text
  вычищаются телефоны/email ([PHONE]/[EMAIL]).

Подробные правила, числа и критерии приёмки — в docs/requirements.md и
docs/model_and_sql.md.

## Витрины

- mart_funnel — конверсия по стадиям в разрезе категории.
- mart_time_to_hire — медиана дней от отклика до найма.
- mart_time_to_close — медиана дней от публикации до закрытия вакансии.
- mart_drop_points — стадия с максимумом зависших открытых откликов в разрезе
  категории и региона.

## API

- GET /health — проверка живости.
- GET /metrics/funnel?category=... — конверсия по стадиям.
- GET /metrics/time-to-hire?category=... — медиана от отклика до найма.
- GET /metrics/time-to-close?category=... — медиана от публикации до закрытия.
- GET /metrics/drop-points?category=...&region=... — зависшие открытые.

Примеры:

curl -s http://localhost:8000/metrics/funnel | python -m json.tool
curl -s "http://localhost:8000/metrics/time-to-close?category=Разработка" | python -m json.tool
curl -s -o /dev/null -w "%{http_code}\n" "http://localhost:8000/metrics/funnel?category=НетТакой"

Неизвестная категория → 400 с перечнем доступных. Нет БД → 503.
Пустой результат фильтра → 404.

## Конфигурация

Пути и параметры — в config.yaml:
- paths — пути к исходным файлам, DuckDB, отчётам;
- pipeline.dedup_key, pipeline.dedup_keep — правило дедупликации;
- pipeline.as_of_date — дата среза;
- pipeline.stale_days — порог «протухшего» отклика;
- pii.drop_fields, pii.scrub_patterns — правила защиты ПДн.

Переопределение через переменные окружения:
- HIREFLOW_DUCKDB — путь к DuckDB (читается и пайплайном, и API);
- HIREFLOW_RAW_DIR — папка с исходными файлами.

Пример:

HIREFLOW_DUCKDB=/tmp/test.duckdb python run.py

## Обработка ошибок

- Битые строки JSONL логируются и пропускаются (read_jsonl).
- Отклики с битыми ссылками отбрасываются с логом.
- Некорректные даты → NaT.
- Отсутствующие исходные файлы → понятная ошибка с перечнем (check_sources).
- API: неизвестная категория → 400, нет БД → 503, пустой фильтр → 404.

## Бэкап и восстановление

# бэкап
cp hireflow.duckdb hireflow_backup.duckdb

# восстановление
cp hireflow_backup.duckdb hireflow.duckdb

При сбое пайплайна перезапустите python run.py — таблицы перезаписываются
идемпотентно (CREATE OR REPLACE TABLE), данные не задваиваются.

Экспорт витрин в CSV:

python -c "import duckdb; con=duckdb.connect('hireflow.duckdb', read_only=True); con.execute(\"COPY mart_funnel TO 'reports/mart_funnel.csv' (HEADER, DELIMITER ',')\"); con.execute(\"COPY mart_time_to_hire TO 'reports/mart_time_to_hire.csv' (HEADER, DELIMITER ',')\"); con.execute(\"COPY mart_time_to_close TO 'reports/mart_time_to_close.csv' (HEADER, DELIMITER ',')\"); con.execute(\"COPY mart_drop_points TO 'reports/mart_drop_points.csv' (HEADER, DELIMITER ',')\")"

## Документация

- docs/requirements.md — требования к данным и критерии приёмки (этап 1)
- docs/model_and_sql.md — ER-модель и SQL на сырых данных (этап 2)
- docs/infrastructure.md — обоснование инфраструктуры (этап 3)