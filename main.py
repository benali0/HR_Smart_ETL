import os
import logging
import sys

import pandas as pd

from dotenv import load_dotenv
from sqlalchemy import create_engine

from scripts.extract import extract_all_data
from scripts.transform import transform_to_dw
from scripts.load import load_all
from utils.helpers import is_hr_dataset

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

    # ── HR domain validation ────────────────────────────────────────────────  
    employee_source_path = os.getenv(
      "HR_VALIDATION_SOURCE",
os.path.join("data", "Employee.csv"),
)
    print(f"DEBUG: employee_source_path = {employee_source_path}")
    if not os.path.isfile(employee_source_path):
        print("❌ Ce n'est pas un data set RH — Model non applicable")
        sys.exit(1)

    source_df = pd.read_csv(employee_source_path)
    if not is_hr_dataset(source_df.columns.tolist()):
        print("❌ Ce n'est pas un data set RH — Model non applicable")
        logger.info("Non HR dataset detected - stopping pipeline")
        sys.exit(1)

    print("✅ Dataset RH détecté — lancement ETL")
    logger.info("HR dataset detected - continuing ETL")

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
