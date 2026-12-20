import logging
from src.config import load_config
from src.extract import extract_all
from src.scrub_pii import scrub_resume_text

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

cfg = load_config()
raw = extract_all(cfg)
cand = scrub_resume_text(raw["candidates"])

# примеры
masked = cand[cand["resume_text"].str.contains(r"\[PHONE\]|\[EMAIL\]", regex=True)]
print("Строк с замаскированными ПДн:", len(masked))
for _, row in masked.head(3).iterrows():
    print(row["candidate_id"], "→", row["resume_text"][:200])