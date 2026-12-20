import logging
from src.config import load_config
from src.extract import extract_all
from src.dedup import dedup_applications

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = load_config()
raw = extract_all(cfg)
apps = dedup_applications(raw, cfg)

print("Откликов после дедупликации:", len(apps))
print("Колонки:", apps.columns.tolist())
print("Флаг stage_before_applied:", apps["has_stage_before_applied"].sum())
print("Уникальных (candidate_id, vacancy_id):",
      apps[["candidate_id", "vacancy_id"]].drop_duplicates().shape[0])