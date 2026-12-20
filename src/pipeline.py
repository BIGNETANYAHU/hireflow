import logging

from src.config import load_config
from src.extract import extract_all
from src.profile import profile_all, save_profile_report
from src.transform import transform_vacancies
from src.dedup import drop_orphan_applications, deduplicate_applications, mark_stage_before_applied, mark_stale_applications
from src.scrub_pii import build_candidates_clean
from src.load import load_all
from src.marts import build_all_marts

logger = logging.getLogger(__name__)


def run_pipeline(cfg: dict | None = None) -> dict:
    if cfg is None:
        cfg = load_config()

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
    apps = deduplicate_applications(
        apps,
        key=cfg["pipeline"]["dedup_key"],
        keep=cfg["pipeline"]["dedup_keep"],
    )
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