import logging

import duckdb
import pandas as pd

logger = logging.getLogger(__name__)


def load_table(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> None:
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df")
    logger.info("Загружена таблица %s: %d строк", name, len(df))

def load_all(cfg: dict,
             employers: pd.DataFrame,
             vacancies: pd.DataFrame,
             candidates_clean: pd.DataFrame,
             applications: pd.DataFrame) -> None:
    db_path = cfg["paths"]["duckdb"]
    con = duckdb.connect(db_path)

    load_table(con, "employers", employers)
    load_table(con, "vacancies", vacancies)
    load_table(con, "candidates_clean", candidates_clean)
    load_table(con, "applications", applications)

    con.close()
    logger.info("Все таблицы загружены в %s", db_path)