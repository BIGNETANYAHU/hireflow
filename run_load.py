import logging
from src.config import load_config
from src.extract import extract_all
from src.transform import transform_vacancies
from src.dedup import dedup_applications
from src.scrub_pii import build_candidates_clean
from src.load import load_all

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = load_config()
raw = extract_all(cfg)

vac = transform_vacancies(raw)
apps = dedup_applications(raw, cfg)
cand_clean = build_candidates_clean(raw["candidates"])

load_all(cfg, raw["employers"], vac, cand_clean, apps)
print("Загружено в", cfg["paths"]["duckdb"])