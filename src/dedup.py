import logging

import pandas as pd

logger = logging.getLogger(__name__)

def drop_orphan_applications(apps: pd.DataFrame,
                             vacancies: pd.DataFrame,
                             candidates: pd.DataFrame) -> pd.DataFrame:
    out = apps.copy()

    valid_vac = set(vacancies["vacancy_id"].dropna().unique())
    valid_cand = set(candidates["candidate_id"].dropna().unique())

    bad_vac = ~out["vacancy_id"].isin(valid_vac)
    bad_cand = ~out["candidate_id"].isin(valid_cand)

    n_vac = int(bad_vac.sum())
    n_cand = int(bad_cand.sum())
    n_both = int((bad_vac & bad_cand).sum())

    if n_vac:
        logger.warning("Отклики на несуществующую вакансию: %d", n_vac)
    if n_cand:
        logger.warning("Отклики на несуществующего кандидата: %d", n_cand)
    if n_both:
        logger.warning("Из них с обеими битыми ссылками: %d", n_both)

    out = out[~(bad_vac | bad_cand)].copy()
    logger.info("После удаления битых ссылок: %d откликов", len(out))
    return out


def deduplicate_applications(apps: pd.DataFrame,
                             key: list[str] | None = None,
                             keep: str = "earliest") -> pd.DataFrame:
    if key is None:
        key = ["candidate_id", "vacancy_id"]

    out = apps.copy()
    out["applied_at"] = pd.to_datetime(out["applied_at"], errors="coerce")

    n_before = len(out)
    n_dup_groups = int(out.duplicated(subset=key, keep=False).sum())

    if keep == "earliest":
        out = out.sort_values(["applied_at", "application_id"], ascending=[True, True])
        out = out.drop_duplicates(subset=key, keep="first")
    elif keep == "latest":
        out = out.sort_values(["applied_at", "application_id"], ascending=[False, False])
        out = out.drop_duplicates(subset=key, keep="first")
    else:
        raise ValueError(f"Неизвестное keep={keep}")

    n_after = len(out)
    n_dropped = n_before - n_after
    logger.info("Дедупликация по %s (keep=%s): было %d, стало %d, отброшено %d (строк в группах-дублях: %d)",
                key, keep, n_before, n_after, n_dropped, n_dup_groups)
    return out


def mark_stage_before_applied(apps: pd.DataFrame) -> pd.DataFrame:
    out = apps.copy()
    flags = []
    for _, row in out.iterrows():
        applied = pd.to_datetime(row.get("applied_at"), errors="coerce")
        hist = row.get("stage_history") or []
        bad = False
        for ev in hist:
            changed = pd.to_datetime(ev.get("changed_at"), errors="coerce")
            if pd.notna(applied) and pd.notna(changed) and changed < applied:
                bad = True
                break
        flags.append(bad)
    out["has_stage_before_applied"] = flags
    n = int(sum(flags))
    if n:
        logger.warning("Отклики с stage_changed_at < applied_at: %d", n)
    return out


def mark_stale_applications(apps, as_of, threshold_days=30):
    out = apps.copy()
    cutoff = pd.Timestamp(as_of) - pd.Timedelta(days=threshold_days)
    last_changed = out["stage_history"].apply(
        lambda h: max((pd.Timestamp(e["changed_at"]) for e in (h or [])), default=pd.NaT)
    )
    out["last_stage_changed_at"] = last_changed
    out["is_stale"] = (
        out["stage"].isin(["response", "viewed", "interview", "offer"])
        & (last_changed < cutoff)
    )
    return out


def dedup_applications(raw: dict, cfg: dict) -> pd.DataFrame:
    apps = raw["applications"].copy()
    vacancies = raw["vacancies_batch1"]  # только для валидации FK
    candidates = raw["candidates"]

    # 1. Убираем битые ссылки (используем объединённые вакансии через transform)
    from src.transform import transform_vacancies
    vac_all = transform_vacancies(raw)

    apps = drop_orphan_applications(apps, vac_all, candidates)

    # 2. Дедупликация по ключу из конфига
    key = cfg["pipeline"]["dedup_key"]
    keep = cfg["pipeline"]["dedup_keep"]
    apps = deduplicate_applications(apps, key=key, keep=keep)

    # 3. Помечаем аномалию stage_before_applied
    apps = mark_stage_before_applied(apps)

    return apps