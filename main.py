import os
import logging

from dotenv import load_dotenv
from sqlalchemy import create_engine

from scripts.extract import extract_all_data
from scripts.transform import transform_to_dw
from scripts.load import load_all

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    load_dotenv()

    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:admin123@localhost:5432/hr_dw",
    )

    logger.info("=" * 60)
    logger.info("HR Smart ETL – pipeline start")
    logger.info("=" * 60)

    # ── 1. Extract ────────────────────────────────────────────────────────────
    raw_data = extract_all_data(data_dir="data")
    n_sources = len(raw_data)

    # ── 2. Transform ──────────────────────────────────────────────────────────
    transformed = transform_to_dw(raw_data)

    n_dims      = sum(1 for k in transformed if k.startswith("dim_"))
    n_fact_rows = len(transformed["fact_performance_rating"])
    n_emp_rows  = len(transformed["dim_employee"])

    # ── 3. Load ───────────────────────────────────────────────────────────────
    engine = create_engine(db_url, pool_pre_ping=True)
    load_all(engine, transformed, schema_path="dw/schema.sql")
    engine.dispose()

    # ── 4. Summary ────────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("PIPELINE SUMMARY")
    logger.info(f"  Source tables read   : {n_sources}")
    logger.info(f"  Employees cleaned    : {n_emp_rows}")
    logger.info(f"  Dimensions created   : {n_dims}")
    logger.info(f"  Facts loaded         : {n_fact_rows}")
    logger.info("=" * 60)
    logger.info("HR Smart ETL – pipeline complete")


if __name__ == "__main__":
    main()
