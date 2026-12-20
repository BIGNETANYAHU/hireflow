import logging
import re

import pandas as pd

logger = logging.getLogger(__name__)

SALARY_RE = re.compile(r"^\s*(-?\d+)\s*-\s*(-?\d+)\s*$")


def parse_salary_range(value) -> tuple[float | None, float | None]:
    if pd.isna(value):
        return None, None
    m = SALARY_RE.match(str(value))
    if not m:
        return None, None
    return float(m.group(1)), float(m.group(2))


def normalize_vacancies_batch1(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    parsed = out["salary_range"].apply(parse_salary_range)
    out["salary_min"] = [p[0] for p in parsed]
    out["salary_max"] = [p[1] for p in parsed]
    out["salary_currency"] = "RUB"
    out["work_format"] = None  # в batch1 отсутствует
    out = out.drop(columns=["salary_range"])
    logger.info("batch1: распарсено salary_range %d из %d",
                out["salary_min"].notna().sum(), len(out))
    return out


def normalize_vacancies_batch2(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["salary_min"] = out["salary.min"]
    out["salary_max"] = out["salary.max"]
    out["salary_currency"] = out["salary.currency"].fillna("RUB")
    out = out.drop(columns=["salary.min", "salary.max", "salary.currency"])
    logger.info("batch2: приведено %d строк", len(out))
    return out


def clean_salary(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    neg = (out["salary_min"] < 0) | (out["salary_max"] < 0)
    if neg.any():
        logger.warning("Отрицательная зарплата: %d строк → salary_min/max = NULL", int(neg.sum()))
        out.loc[neg, ["salary_min", "salary_max"]] = None
    return out


def mark_future_published(df: pd.DataFrame, as_of: str | None = None) -> pd.DataFrame:
    out = df.copy()
    today = pd.Timestamp(as_of) if as_of else pd.Timestamp.today().normalize()
    pub = pd.to_datetime(out["published_at"], errors="coerce")
    out["is_future_published"] = pub > today
    n = int(out["is_future_published"].sum())
    if n:
        logger.warning("Дата публикации в будущем (относительно %s): %d строк", today.date(), n)
    return out

REGION_MAP = {
    "Москва": "Москва",
    "г. Москва": "Москва",
    "MSK": "Москва",
    "москва": "Москва",
    "Moscow": "Москва",
    "Санкт-Петербург": "Санкт-Петербург",
    "СПб": "Санкт-Петербург",
    "Питер": "Санкт-Петербург",
    "г. Санкт-Петербург": "Санкт-Петербург",
    "Санкт-петербург": "Санкт-Петербург",
    "SPB": "Санкт-Петербург",
    "Новосибирск": "Новосибирск",
    "г. Новосибирск": "Новосибирск",
    "Нск": "Новосибирск",
    "Екатеринбург": "Екатеринбург",
    "г. Екатеринбург": "Екатеринбург",
    "Екб": "Екатеринбург",
    "екатеринбург": "Екатеринбург",
    "Краснодар": "Краснодар",
    "Нижний Новгород": "Нижний Новгород",
    "Самара": "Самара",
    "Казань": "Казань",
}

def normalize_region(df: pd.DataFrame, column: str = "region") -> pd.DataFrame:
    out = df.copy()
    out[column] = out[column].astype(str).str.strip()
    out[column] = out[column].replace(REGION_MAP)
    out.loc[out[column].isin(["", "nan", "None"]), column] = "неизвестно"
    return out


def normalize_category(df: pd.DataFrame, column: str = "category") -> pd.DataFrame:
    out = df.copy()
    out[column] = out[column].astype(str).str.strip()
    out.loc[out[column].isin(["", "nan", "None"]), column] = "неизвестно"
    return out


def merge_vacancies(b1: pd.DataFrame, b2: pd.DataFrame) -> pd.DataFrame:
    # помечаем источник
    b1 = b1.copy()
    b2 = b2.copy()
    b1["source_batch"] = "batch1"
    b2["source_batch"] = "batch2"

    overlap = set(b1["vacancy_id"]) & set(b2["vacancy_id"])
    if overlap:
        logger.warning("Пересечение vacancy_id между партиями: %d (оставляем batch2)", len(overlap))
        b1 = b1[~b1["vacancy_id"].isin(overlap)]

    merged = pd.concat([b1, b2], ignore_index=True, sort=False)
    logger.info("Объединённые вакансии: %d строк", len(merged))
    return merged


def mark_stale(df, as_of, months=18):
    out = df.copy()
    cutoff = pd.Timestamp(as_of) - pd.DateOffset(months=months)
    pub = pd.to_datetime(out["published_at"], errors="coerce")
    out["is_stale"] = pub < cutoff
    return out


def transform_vacancies(raw: dict, cfg: dict | None = None) -> pd.DataFrame:
    as_of = cfg["pipeline"].get("as_of_date") if cfg else None
    b1 = normalize_vacancies_batch1(raw["vacancies_batch1"])
    b2 = normalize_vacancies_batch2(raw["vacancies_batch2"])

    b1 = normalize_region(normalize_category(b1))
    b2 = normalize_region(normalize_category(b2))

    merged = merge_vacancies(b1, b2)
    merged = clean_salary(merged)
    merged = mark_future_published(merged, as_of=as_of)

    # Приводим типы дат
    for col in ["published_at", "closed_at"]:
        if col in merged.columns:
            merged[col] = pd.to_datetime(merged[col], errors="coerce")

    return merged