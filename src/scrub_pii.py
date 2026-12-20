import logging
import re

import pandas as pd

logger = logging.getLogger(__name__)

PHONE_RE = re.compile(r"\+?[\d\s\-\(\)]{10,}")
EMAIL_RE = re.compile(r"[\w\.\-]+@[\w\.\-]+\.\w+")

def scrub_text(text: str) -> str:
    if not isinstance(text, str):
        return text
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = PHONE_RE.sub("[PHONE]", text)
    return text


def scrub_resume_text(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "resume_text" not in out.columns:
        return out

    before = out["resume_text"].astype(str)
    after = before.apply(scrub_text)
    changed = (before != after).sum()
    logger.info("scrub_pii: изменено resume_text в %d строках из %d", int(changed), len(out))
    out["resume_text"] = after
    return out

def build_candidates_clean(df: pd.DataFrame) -> pd.DataFrame:
    """Оставляет только безопасные поля (без ПДн)."""
    out = df.copy()
    out = scrub_resume_text(out)
    keep = ["candidate_id", "city", "resume_text", "registered_at"]
    out = out[[c for c in keep if c in out.columns]]
    logger.info("candidates_clean: %d строк, колонки %s", len(out), out.columns.tolist())
    return out