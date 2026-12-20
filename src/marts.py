import logging

import duckdb

logger = logging.getLogger(__name__)

FUNNEL_STAGES = ["response", "viewed", "interview", "offer", "hired"]


def build_mart_funnel(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE OR REPLACE TABLE mart_funnel AS
        WITH base AS (
            SELECT
                a.application_id,
                v.category,
                a.stage,
                a.stage_history
            FROM applications a
            JOIN vacancies v ON a.vacancy_id = v.vacancy_id
        ),
        stages AS (
            SELECT
                application_id,
                category,
                stage,
                unnest(stage_history) AS ev
            FROM base
        ),
        stage_flags AS (
            SELECT
                application_id,
                category,
                stage,
                ev.stage AS hist_stage
            FROM stages
        ),
        per_app AS (
            SELECT
                application_id,
                category,
                MAX(CASE WHEN hist_stage = 'response' THEN 1 ELSE 0 END) AS reached_response,
                MAX(CASE WHEN hist_stage = 'viewed'   THEN 1 ELSE 0 END) AS reached_viewed,
                MAX(CASE WHEN hist_stage = 'interview' THEN 1 ELSE 0 END) AS reached_interview,
                MAX(CASE WHEN hist_stage = 'offer'    THEN 1 ELSE 0 END) AS reached_offer,
                MAX(CASE WHEN hist_stage = 'hired'    THEN 1 ELSE 0 END) AS reached_hired
            FROM stage_flags
            GROUP BY application_id, category
        )
        SELECT
            category,
            COUNT(*) AS total_applications,
            ROUND(AVG(reached_response), 4)  AS conv_response,
            ROUND(AVG(reached_viewed), 4)    AS conv_viewed,
            ROUND(AVG(reached_interview), 4) AS conv_interview,
            ROUND(AVG(reached_offer), 4)     AS conv_offer,
            ROUND(AVG(reached_hired), 4)     AS conv_hired
        FROM per_app
        GROUP BY category
        ORDER BY category
    """)
    n = con.execute("SELECT COUNT(*) FROM mart_funnel").fetchone()[0]
    logger.info("mart_funnel: %d строк", n)


def build_mart_time_to_close(con: duckdb.DuckDBPyConnection) -> None:
    """Медиана и среднее дней от публикации до закрытия вакансии по категориям."""
    con.execute("""
        CREATE OR REPLACE TABLE mart_time_to_close AS
        WITH closed AS (
            SELECT
                category,
                DATE_DIFF('day', CAST(published_at AS DATE), CAST(closed_at AS DATE)) AS days_to_close
            FROM vacancies
            WHERE closed_at IS NOT NULL
              AND status IN ('closed', 'archived')
        )
        SELECT
            category,
            COUNT(*) AS closed_count,
            MEDIAN(days_to_close) AS median_days,
            AVG(days_to_close) AS avg_days
        FROM closed
        GROUP BY category
        ORDER BY category
    """)
    n = con.execute("SELECT COUNT(*) FROM mart_time_to_close").fetchone()[0]
    logger.info("mart_time_to_close: %d строк", n)


def build_mart_time_to_hire(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE OR REPLACE TABLE mart_time_to_hire AS
        WITH hired AS (
            SELECT
                a.application_id,
                v.category,
                CAST(a.applied_at AS DATE) AS applied_d,
                MIN(CAST(ev.changed_at AS DATE))
                    FILTER (WHERE ev.stage = 'hired') AS hired_d
            FROM applications a
            JOIN vacancies v ON a.vacancy_id = v.vacancy_id,
                 unnest(a.stage_history) AS t(ev)
            WHERE a.stage = 'hired'
            GROUP BY a.application_id, v.category, CAST(a.applied_at AS DATE)
        ),
        diffs AS (
            SELECT
                category,
                DATE_DIFF('day', applied_d, hired_d) AS days_to_hire
            FROM hired
            WHERE hired_d IS NOT NULL
        )
        SELECT
            category,
            COUNT(*) AS hired_count,
            MEDIAN(days_to_hire) AS median_days,
            AVG(days_to_hire) AS avg_days
        FROM diffs
        GROUP BY category
        ORDER BY category
    """)
    n = con.execute("SELECT COUNT(*) FROM mart_time_to_hire").fetchone()[0]
    logger.info("mart_time_to_hire: %d строк", n)

def build_mart_drop_points(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        CREATE OR REPLACE TABLE mart_drop_points AS
        WITH last_stage AS (
            SELECT
                a.application_id,
                v.category,
                v.region,
                a.stage,
                -- последняя стадия из истории (по changed_at)
                (SELECT ev.stage
                 FROM unnest(a.stage_history) AS t(ev)
                 ORDER BY ev.changed_at DESC
                 LIMIT 1) AS final_stage
            FROM applications a
            JOIN vacancies v ON a.vacancy_id = v.vacancy_id
        ),
        stuck AS (
            SELECT category, region, final_stage, COUNT(*) AS cnt
            FROM last_stage
            WHERE final_stage IN ('response', 'viewed', 'interview', 'offer')
            GROUP BY category, region, final_stage
        ),
        ranked AS (
            SELECT
                category, region, final_stage, cnt,
                ROW_NUMBER() OVER (PARTITION BY category, region ORDER BY cnt DESC) AS rn
            FROM stuck
        )
        SELECT
            category,
            region,
            final_stage AS drop_stage,
            cnt AS stuck_count
        FROM ranked
        WHERE rn = 1
        ORDER BY category, region
    """)
    n = con.execute("SELECT COUNT(*) FROM mart_drop_points").fetchone()[0]
    logger.info("mart_drop_points: %d строк", n)


def build_mart_stage_losses(con):
    con.execute("""
        CREATE OR REPLACE TABLE mart_stage_losses AS
        WITH per_app AS (
            SELECT
                a.application_id,
                v.category,
                a.stage,
                a.is_stale,
                MAX(CASE WHEN ev.stage = 'response'  THEN 1 ELSE 0 END) AS reached_response,
                MAX(CASE WHEN ev.stage = 'viewed'    THEN 1 ELSE 0 END) AS reached_viewed,
                MAX(CASE WHEN ev.stage = 'interview' THEN 1 ELSE 0 END) AS reached_interview,
                MAX(CASE WHEN ev.stage = 'offer'     THEN 1 ELSE 0 END) AS reached_offer,
                MAX(CASE WHEN ev.stage = 'hired'     THEN 1 ELSE 0 END) AS reached_hired
            FROM applications a
            JOIN vacancies v ON a.vacancy_id = v.vacancy_id
            LEFT JOIN unnest(a.stage_history) AS t(ev) ON TRUE
            GROUP BY a.application_id, v.category, a.stage, a.is_stale
        ),
        transitions AS (
            SELECT 'response -> viewed' AS transition, category, stage, is_stale,
                   CASE WHEN reached_response = 1 AND reached_viewed = 0 THEN 1 ELSE 0 END AS lost
            FROM per_app
            UNION ALL
            SELECT 'viewed -> interview', category, stage, is_stale,
                   CASE WHEN reached_viewed = 1 AND reached_interview = 0 THEN 1 ELSE 0 END
            FROM per_app
            UNION ALL
            SELECT 'interview -> offer', category, stage, is_stale,
                   CASE WHEN reached_interview = 1 AND reached_offer = 0 THEN 1 ELSE 0 END
            FROM per_app
            UNION ALL
            SELECT 'offer -> hired', category, stage, is_stale,
                   CASE WHEN reached_offer = 1 AND reached_hired = 0 THEN 1 ELSE 0 END
            FROM per_app
        )
        SELECT
            transition,
            category,
            SUM(lost) AS lost,
            SUM(CASE WHEN lost = 1 AND stage = 'rejected' THEN 1 ELSE 0 END) AS rejected,
            SUM(CASE WHEN lost = 1 AND is_stale THEN 1 ELSE 0 END) AS stale,
            SUM(CASE WHEN lost = 1 AND NOT is_stale AND stage <> 'rejected' THEN 1 ELSE 0 END) AS in_progress
        FROM transitions
        GROUP BY transition, category
        ORDER BY transition, category
    """)

def build_all_marts(cfg: dict) -> None:
    con = duckdb.connect(cfg["paths"]["duckdb"])
    build_mart_funnel(con)
    build_mart_time_to_hire(con)
    build_mart_time_to_close(con)
    build_mart_drop_points(con)
    build_mart_stage_losses(con)
    con.close()
    logger.info("Все витрины построены")