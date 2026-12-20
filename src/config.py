import os
from pathlib import Path
import yaml


def load_config(path: str = "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    if os.getenv("HIREFLOW_DUCKDB"):
        cfg["paths"]["duckdb"] = os.getenv("HIREFLOW_DUCKDB")
    if os.getenv("HIREFLOW_RAW_DIR"):
        raw = Path(os.getenv("HIREFLOW_RAW_DIR"))
        cfg["paths"]["raw_dir"] = str(raw)
        cfg["paths"]["employers"] = str(raw / "employers.csv")
        cfg["paths"]["vacancies_batch1"] = str(raw / "vacancies_batch1.csv")
        cfg["paths"]["vacancies_batch2"] = str(raw / "vacancies_batch2.json")
        cfg["paths"]["candidates"] = str(raw / "candidates.csv")
        cfg["paths"]["applications"] = str(raw / "applications.jsonl")

    return cfg