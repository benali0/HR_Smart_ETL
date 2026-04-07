import logging

from sqlalchemy.exc import SQLAlchemyError

from utils.helpers import (
    log_step,
    execute_sql_file,
    load_dataframe_to_table,
)

logger = logging.getLogger(__name__)


def create_schema(engine, schema_path: str = "dw/schema.sql"):
    """Create (or re-create) the DW schema by executing the DDL script."""
    log_step("Creating DW schema ...")
    execute_sql_file(engine, schema_path)
    log_step("Schema created successfully")


def load_dimensions(engine, transformed_data: dict):
    """
    Load all dimension tables in FK-safe order:
    lookup dims -> dim_date -> dim_employee
    """
    log_step("Loading dimension tables ...")
    load_order = [
        ("dim_education_level", "dim_education_level"),
        ("dim_rating_level",    "dim_rating_level"),
        ("dim_satisfied_level", "dim_satisfied_level"),
        ("dim_date",            "dim_date"),
        ("dim_employee",        "dim_employee"),
    ]
    for key, table in load_order:
        df = transformed_data[key]
        load_dataframe_to_table(df, table, engine)


def load_fact_table(engine, transformed_data: dict):
    """Load the fact table (must be called after all dimensions are loaded)."""
    log_step("Loading fact table ...")
    load_dataframe_to_table(
        transformed_data["fact_performance_rating"],
        "fact_performance_rating",
        engine,
    )


def load_all(engine, transformed_data: dict, schema_path: str = "dw/schema.sql"):
    """
    Full load sequence:
    1. Execute DDL (drop + create tables)
    2. Load dimensions in FK-safe order
    3. Load fact table
    """
    log_step("=" * 60)
    log_step("LOAD – writing to Data Warehouse")
    log_step("=" * 60)
    try:
        create_schema(engine, schema_path)
        load_dimensions(engine, transformed_data)
        load_fact_table(engine, transformed_data)
        log_step("LOAD complete – all tables written to PostgreSQL")
    except SQLAlchemyError as exc:
        logger.error(f"DB error during load: {exc}")
        raise
