import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def profile_missing(df: pd.DataFrame) -> dict:
    total = len(df)
    result = {}
    for col in df.columns:
        n_missing = int(df[col].isna().sum())
        result[col] = {
            "missing": n_missing,
            "missing_share": round(n_missing / total, 4) if total else 0.0,
        }
    return result


def profile_duplicates(df: pd.DataFrame, key: str) -> dict:
    n_dup = int(df.duplicated(subset=[key]).sum())
    return {"key": key, "duplicates": n_dup, "total": len(df)}


def profile_fk(child: pd.DataFrame, child_col: str,
               parent: pd.DataFrame, parent_col: str) -> dict:
    parent_set = set(parent[parent_col].dropna().unique())
    orphan = child[~child[child_col].isin(parent_set)]
    return {
        "child": child_col,
        "parent": parent_col,
        "orphan_rows": int(len(orphan)),
        "orphan_share": round(len(orphan) / len(child), 4) if len(child) else 0.0,
        "sample_ids": orphan[child_col].dropna().head(5).tolist(),
    }


def profile_anomalies(vacancies_b1: pd.DataFrame,
                      vacancies_b2: pd.DataFrame,
                      applications: pd.DataFrame,
                      as_of: str | None = None) -> dict:
    anomalies = {}

    # 1. Зарплата в batch1: "min-max"
    if "salary_range" in vacancies_b1.columns:
        parsed = vacancies_b1["salary_range"].astype(str).str.extract(r"(-?\d+)\s*-\s*(-?\d+)")
        parsed = parsed.apply(pd.to_numeric, errors="coerce")
        neg = (parsed[0] < 0) | (parsed[1] < 0)
        swapped = parsed[0] > parsed[1]
        anomalies["batch1_negative_salary"] = int(neg.sum())
        anomalies["batch1_swapped_salary"] = int(swapped.sum())

    # 2. Зарплата в batch2: объект salary.min / salary.max
    if "salary.min" in vacancies_b2.columns:
        neg2 = (vacancies_b2["salary.min"] < 0) | (vacancies_b2["salary.max"] < 0)
        swapped2 = vacancies_b2["salary.min"] > vacancies_b2["salary.max"]
        anomalies["batch2_negative_salary"] = int(neg2.sum())
        anomalies["batch2_swapped_salary"] = int(swapped2.sum())

    # 3. Даты в будущем (относительно сегодня)
    today = pd.Timestamp(as_of) if as_of else pd.Timestamp.today().normalize()
    for name, df, col in [
        ("batch1_published_future", vacancies_b1, "published_at"),
        ("batch2_published_future", vacancies_b2, "published_at"),
        ("applications_applied_future", applications, "applied_at"),
    ]:  
        if col in df.columns:
            dates = pd.to_datetime(df[col], errors="coerce")
            anomalies[name] = int((dates > today).sum())

    # 4. status_changed_at раньше applied_at (по stage_history)
    if "stage_history" in applications.columns:
        bad = 0
        for _, row in applications.iterrows():
            applied = pd.to_datetime(row.get("applied_at"), errors="coerce")
            hist = row.get("stage_history") or []
            for ev in hist:
                changed = pd.to_datetime(ev.get("changed_at"), errors="coerce")
                if pd.notna(applied) and pd.notna(changed) and changed < applied:
                    bad += 1
                    break
        anomalies["stage_before_applied"] = bad

    return anomalies

def profile_source(name: str, df: pd.DataFrame, key: str) -> dict:
    return {
        "source": name,
        "rows": int(len(df)),
        "columns": list(df.columns),
        "missing": profile_missing(df),
        "duplicates": profile_duplicates(df, key),
    }

def profile_all(raw: dict, cfg: dict) -> dict:
    report = {
        "sources": {},
        "referential_integrity": {},
        "anomalies": {},
    }

    report["sources"]["employers"] = profile_source("employers", raw["employers"], "employer_id")
    report["sources"]["vacancies_batch1"] = profile_source("vacancies_batch1", raw["vacancies_batch1"], "vacancy_id")
    report["sources"]["vacancies_batch2"] = profile_source("vacancies_batch2", raw["vacancies_batch2"], "vacancy_id")
    report["sources"]["candidates"] = profile_source("candidates", raw["candidates"], "candidate_id")
    report["sources"]["applications"] = profile_source("applications", raw["applications"], "application_id")

    # Ссылочная целостность
    ri = report["referential_integrity"]
    ri["vacancies_b1_employer"] = profile_fk(
        raw["vacancies_batch1"], "employer_id", raw["employers"], "employer_id")
    ri["vacancies_b2_employer"] = profile_fk(
        raw["vacancies_batch2"], "employer_id", raw["employers"], "employer_id")

    # applications ссылается на объединённые вакансии
    all_vac_ids = pd.concat([
        raw["vacancies_batch1"][["vacancy_id"]],
        raw["vacancies_batch2"][["vacancy_id"]],
    ], ignore_index=True)
    ri["applications_vacancy"] = profile_fk(
        raw["applications"], "vacancy_id", all_vac_ids, "vacancy_id")
    ri["applications_candidate"] = profile_fk(
        raw["applications"], "candidate_id", raw["candidates"], "candidate_id")

    # Пересечение vacancy_id между партиями
    ids1 = set(raw["vacancies_batch1"]["vacancy_id"].dropna())
    ids2 = set(raw["vacancies_batch2"]["vacancy_id"].dropna())
    overlap = ids1 & ids2
    report["referential_integrity"]["vacancy_id_overlap_between_batches"] = {
        "overlap_count": len(overlap),
        "sample_ids": sorted(list(overlap))[:10],
    }

    apps = raw["applications"]
    dup_key = ["candidate_id", "vacancy_id"]
    dup_groups = apps[apps.duplicated(subset=dup_key, keep=False)]
    n_dup_rows = int(len(dup_groups))
    n_dup_removed = int(apps.duplicated(subset=dup_key).sum())
    report["dedup"] = {
    "key": dup_key,
    "rows_in_duplicate_groups": n_dup_rows,
    "rows_to_remove": n_dup_removed,
    "sample_application_ids": dup_groups["application_id"].head(10).tolist(),
    }

    # ПДн в resume_text
    cand = raw["candidates"]
    if "resume_text" in cand.columns:
        from src.scrub_pii import scrub_text
        before = cand["resume_text"].astype(str)
        after = before.apply(scrub_text)
        changed = int((before != after).sum())
        report["pii"] = {
            "resume_text_rows_with_pii": changed,
            "sample_candidate_ids": cand.loc[before != after, "candidate_id"].head(10).tolist(),
        }

    # Аномалии
    report["anomalies"] = profile_anomalies(
        raw["vacancies_batch1"], raw["vacancies_batch2"], raw["applications"],
        as_of=cfg["pipeline"].get("as_of_date"),
    )

    return report

def save_profile_report(report: dict, cfg: dict) -> None:
    path = Path(cfg["paths"]["profile_report"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    logger.info("Отчёт профилирования сохранён: %s", path)