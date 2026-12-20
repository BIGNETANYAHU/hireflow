import logging
from pathlib import Path

import duckdb
import pandas as pd
from fastapi import FastAPI, HTTPException, Query

logger = logging.getLogger(__name__)

DB_PATH = Path("hireflow.duckdb")
app = FastAPI(title="HireFlow Metrics API", version="1.0.0")


def _connect() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        raise HTTPException(status_code=503, detail=f"База {DB_PATH} не найдена. Запустите пайплайн.")
    return duckdb.connect(str(DB_PATH), read_only=True)


def _check_category(con, category: str | None) -> None:
    if category is None:
        return
    cats = {r[0] for r in con.execute("SELECT DISTINCT category FROM vacancies").fetchall()}
    if category not in cats:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестная категория '{category}'. Доступные: {sorted(cats)}",
        )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics/funnel")
def funnel(category: str | None = Query(default=None, description="Фильтр по категории вакансии")):
    con = _connect()
    try:
        _check_category(con, category)
        if category:
            df = con.execute(
                "SELECT * FROM mart_funnel WHERE category = ?", [category]
            ).fetchdf()
        else:
            df = con.execute("SELECT * FROM mart_funnel ORDER BY category").fetchdf()
        if df.empty:
            raise HTTPException(status_code=404, detail="Нет данных по заданному фильтру")
        return df.to_dict(orient="records")
    finally:
        con.close()


@app.get("/metrics/time-to-hire")
def time_to_hire(category: str | None = Query(default=None)):
    con = _connect()
    try:
        _check_category(con, category)
        if category:
            df = con.execute(
                "SELECT * FROM mart_time_to_hire WHERE category = ?", [category]
            ).fetchdf()
        else:
            df = con.execute("SELECT * FROM mart_time_to_hire ORDER BY category").fetchdf()
        if df.empty:
            raise HTTPException(status_code=404, detail="Нет данных по заданному фильтру")
        return df.to_dict(orient="records")
    finally:
        con.close()


@app.get("/metrics/time-to-close")
def time_to_close(category: str | None = Query(default=None)):
    """Медиана дней от публикации до закрытия вакансии по категориям."""
    con = _connect()
    try:
        _check_category(con, category)
        if category:
            df = con.execute(
                "SELECT * FROM mart_time_to_close WHERE category = ?", [category]
            ).fetchdf()
        else:
            df = con.execute("SELECT * FROM mart_time_to_close ORDER BY category").fetchdf()
        if df.empty:
            raise HTTPException(status_code=404, detail="Нет данных по заданному фильтру")
        return df.to_dict(orient="records")
    finally:
        con.close()

@app.get("/metrics/stage-losses")
def stage_losses(category: str | None = Query(default=None)):
    con = _connect()
    try:
        _check_category(con, category)
        q = "SELECT * FROM mart_stage_losses WHERE 1=1"
        params = []
        if category:
            q += " AND category = ?"
            params.append(category)
        q += " ORDER BY transition, category"
        df = con.execute(q, params).fetchdf()
        if df.empty:
            raise HTTPException(status_code=404, detail="Нет данных по заданному фильтру")
        return df.to_dict(orient="records")
    finally:
        con.close()
        

@app.get("/metrics/drop-points")
def drop_points(
    category: str | None = Query(default=None),
    region: str | None = Query(default=None),
):
    con = _connect()
    try:
        _check_category(con, category)
        q = "SELECT * FROM mart_drop_points WHERE 1=1"
        params = []
        if category:
            q += " AND category = ?"
            params.append(category)
        if region:
            q += " AND region = ?"
            params.append(region)
        q += " ORDER BY category, region"
        df = con.execute(q, params).fetchdf()
        if df.empty:
            raise HTTPException(status_code=404, detail="Нет данных по заданному фильтру")
        return df.to_dict(orient="records")
    finally:
        con.close()