import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {
    "employers": ["employer_id", "name", "industry", "region", "size_category"],
    "vacancies_batch1": ["vacancy_id", "employer_id", "title", "category", "region",
                         "salary_range", "status", "published_at", "closed_at"],
    "vacancies_batch2": ["vacancy_id", "employer_id", "title", "category", "region",
                         "salary.min", "salary.max", "salary.currency", "work_format",
                         "status", "published_at", "closed_at"],
    "candidates": ["candidate_id", "full_name", "phone", "email", "city",
                   "resume_text", "registered_at"],
    "applications": ["application_id", "candidate_id", "vacancy_id", "applied_at",
                     "stage", "stage_history", "source"],
}


def check_columns(name: str, df: pd.DataFrame) -> None:
    required = REQUIRED_COLUMNS.get(name, [])
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"В источнике '{name}' отсутствуют обязательные колонки: {missing}. "
            f"Есть: {list(df.columns)}"
        )

REQUIRED_FILES = {
    "employers": "employers.csv",
    "vacancies_batch1": "vacancies_batch1.csv",
    "vacancies_batch2": "vacancies_batch2.json",
    "candidates": "candidates.csv",
    "applications": "applications.jsonl",
}

def check_sources(cfg: dict) -> None:
    paths = cfg["paths"]
    missing = []
    for key, filename in REQUIRED_FILES.items():
        p = Path(paths[key])
        if not p.exists():
            missing.append(f"{p} ({filename})")
    if missing:
        raise FileNotFoundError(
            "Не найдены исходные файлы:\n  " + "\n  ".join(missing) +
            "\nПоложите их в data/raw/ или задайте HIREFLOW_RAW_DIR."
        )


def read_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    logger.info("Прочитан CSV %s: %d строк, %d колонок", path, len(df), len(df.columns))
    return df

def read_json_array(path: str) -> pd.DataFrame:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    df = pd.json_normalize(data)
    logger.info("Прочитан JSON %s: %d строк, %d колонок", path, len(df), len(df.columns))
    return df

def read_jsonl(path: str) -> pd.DataFrame:
    rows = []
    bad = 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                bad += 1
                logger.warning("Битая строка %d в %s: %s", i, path, e)
    if bad:
        logger.warning("Пропущено битых строк: %d", bad)
    df = pd.DataFrame(rows)
    logger.info("Прочитан JSONL %s: %d строк, %d колонок", path, len(df), len(df.columns))
    return df

def extract_all(cfg: dict) -> dict:
    check_sources(cfg)
    paths = cfg["paths"]
    raw = {
        "employers": read_csv(paths["employers"]),
        "vacancies_batch1": read_csv(paths["vacancies_batch1"]),
        "vacancies_batch2": read_json_array(paths["vacancies_batch2"]),
        "candidates": read_csv(paths["candidates"]),
        "applications": read_jsonl(paths["applications"]),
    }
    for name, df in raw.items():
        check_columns(name, df)
    return raw