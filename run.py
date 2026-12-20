import logging
from src.config import load_config
from src.pipeline import run_pipeline
from pathlib import Path

Path("reports").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("reports/pipeline.log", encoding="utf-8", mode="w"),
    ],
)

if __name__ == "__main__":
    cfg = load_config()
    result = run_pipeline(cfg)
    print("Пайплайн завершён:", result)