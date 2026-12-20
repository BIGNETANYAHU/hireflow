import logging
from src.config import load_config
from src.marts import build_all_marts

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = load_config()
build_all_marts(cfg)