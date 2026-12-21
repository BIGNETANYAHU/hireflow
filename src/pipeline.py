import logging
import json
import shutil
from pathlib import Path

from src.config import load_config
from src.extract import extract_all
from src.profile import profile_all, save_profile_report
from src.transform import transform_vacancies
from src.dedup import (
    drop_orphan_applications,
    deduplicate_applications,
    mark_stage_before_applied,
    mark_stale_applications,
)
from src.scrub_pii import build_candidates_clean
from src.load import load_all
from src.marts import build_all_marts

logger = logging.getLogger(__name__)


def run_pipeline(cfg: dict | None = None) -> dict:
    if cfg is None:
        cfg = load_config()

    reports_dir = Path(cfg["paths"].get("reports_dir", "reports"))
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Бэкап БД перед запуском (если существует)
    db_path = Path(cfg["paths"]["duckdb"])
    if db_path.exists():
        backup_path = db_path.with_suffix(".duckdb.bak")
        shutil.copy(db_path, backup_path)
        logger.info("Бэкап БД: %s", backup_path)

    logger.info("=== Шаг 1: Extract ===")
    raw = extract_all(cfg)

    logger.info("=== Шаг 2: Profile (до очистки) ===")
    profile = profile_all(raw, cfg)
    save_profile_report(profile, cfg)

    logger.info("=== Шаг 3: Transform vacancies ===")
    vacancies = transform_vacancies(raw, cfg)

    logger.info("=== Шаг 4: Dedup applications ===")
    apps = raw["applications"].copy()
    apps = drop_orphan_applications(apps, vacancies, raw["candidates"])

    orphan_ids = sorted(
        set(raw["applications"]["application_id"]) - set(apps["application_id"])
    )
    orphans_path = Path(cfg["paths"].get("orphans_report", str(reports_dir / "orphans_report.json")))
    with open(orphans_path, "w", encoding="utf-8") as f:
        json.dump(
            {"orphan_application_ids": orphan_ids, "count": len(orphan_ids)},
            f, ensure_ascii=False, indent=2,
        )
    logger.info("Отчёт по битым ссылкам: %s (%d)", orphans_path, len(orphan_ids))

    before_ids = set(apps["application_id"])
    apps = deduplicate_applications(
        apps,
        key=cfg["pipeline"]["dedup_key"],
        keep=cfg["pipeline"]["dedup_keep"],
    )
    after_ids = set(apps["application_id"])
    dropped_ids = sorted(before_ids - after_ids)

    dedup_path = Path(cfg["paths"].get("dedup_report", str(reports_dir / "dedup_report.json")))
    with open(dedup_path, "w", encoding="utf-8") as f:
        json.dump(
            {"dropped_application_ids": dropped_ids, "count": len(dropped_ids)},
            f, ensure_ascii=False, indent=2,
        )
    logger.info("Отчёт по дедупликации: %s (%d удалённых)", dedup_path, len(dropped_ids))

    apps = mark_stage_before_applied(apps)
    apps = mark_stale_applications(
        apps,
        as_of=cfg["pipeline"].get("as_of_date"),
        threshold_days=cfg["pipeline"].get("stale_days", 30),
    )

    logger.info("=== Шаг 5: Scrub PII ===")
    candidates_clean = build_candidates_clean(raw["candidates"])

    logger.info("=== Шаг 6: Load в DuckDB ===")
    load_all(cfg, raw["employers"], vacancies, candidates_clean, apps)

    logger.info("=== Шаг 7: Витрины ===")
    build_all_marts(cfg)

    logger.info("=== Пайплайн завершён ===")
    return {
        "vacancies": len(vacancies),
        "applications": len(apps),
        "candidates": len(candidates_clean),
        "profile_report": cfg["paths"]["profile_report"],
    }