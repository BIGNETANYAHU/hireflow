import logging
from src.config import load_config
from src.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

if __name__ == "__main__":
    cfg = load_config()
    result = run_pipeline(cfg)
    print("Пайплайн завершён:", result)