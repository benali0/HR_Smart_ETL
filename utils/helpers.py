import os
import re
import logging
import unicodedata

import pandas as pd
import numpy as np
from sqlalchemy import text

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def log_step(message: str):
    logger.info(message)


def log_shape(name: str, df_before: pd.DataFrame, df_after: pd.DataFrame = None):
    if df_after is None:
        logger.info(f"  {name}: {df_before.shape[0]} rows x {df_before.shape[1]} cols")
    else:
        logger.info(
            f"  {name}: {df_before.shape[0]} rows -> {df_after.shape[0]} rows "
            f"({df_before.shape[0] - df_after.shape[0]} removed)"
        )


# ── File Reading ───────────────────────────────────────────────────────────────
def read_csv(filepath: str, sep: str = ",", encoding: str = "utf-8") -> pd.DataFrame:
    """Read a CSV file into a DataFrame."""
    validate_file_exists(filepath)
    df = pd.read_csv(filepath, sep=sep, encoding=encoding)
    log_step(f"Loaded {filepath}: {df.shape[0]} rows, {df.shape[1]} cols")
    return df


def read_txt(filepath: str, sep: str = "\t", encoding: str = "utf-8") -> pd.DataFrame:
    """Read a TXT file as a delimited table; falls back to comma-sep."""
    validate_file_exists(filepath)
    try:
        df = pd.read_csv(filepath, sep=sep, encoding=encoding)
        if df.shape[1] == 1:
            df = pd.read_csv(filepath, sep=",", encoding=encoding)
    except Exception:
        df = pd.read_csv(filepath, sep=",", encoding=encoding)
    log_step(f"Loaded {filepath}: {df.shape[0]} rows, {df.shape[1]} cols")
    return df


# ── Column Normalisation ───────────────────────────────────────────────────────
def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Lowercase, trim, replace spaces/special chars with _, collapse underscores."""
    new_cols = {}
    for col in df.columns:
        c = col.strip().lower()
        c = re.sub(r"[\s\(\)\/\-]+", "_", c)
        c = re.sub(r"[^a-z0-9_]", "", c)
        c = re.sub(r"_+", "_", c).strip("_")
        new_cols[col] = c
    return df.rename(columns=new_cols)


def _normalize_text_for_hr_detection(value: str) -> str:
    """Normalize a text fragment for HR keyword matching across languages."""
    text = unicodedata.normalize("NFKD", str(value)).lower()
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE)
    return text


HR_KEYWORDS = {
    # English
    "employee", "emp", "staff", "worker", "personnel", "name", "firstname", "lastname",
    "age", "gender", "sex", "salary", "wage", "income", "compensation",
    "department", "dept", "division", "unit",
    "job", "role", "position", "title",
    "hiredate", "joindate", "startdate",
    "termination", "attrition", "exit",
    "performance", "rating", "score", "evaluation",
    "satisfaction", "engagement", "feedback",
    "experience", "years", "tenure",
    "education", "degree", "qualification",
    "bonus", "payroll", "attendance", "absence", "leave",
    # French
    "employe", "salarie", "personnel", "nom", "prenom",
    "age", "sexe", "salaire", "remuneration",
    "departement", "service",
    "poste", "fonction",
    "dateembauche", "daterecrutement",
    "depart", "attrition",
    "performance", "evaluation", "note",
    "satisfaction", "engagement",
    "experience", "anciennete",
    "education", "diplome",
    "presence", "absence", "conge",
    # Arabic
    "موظف", "موظفين", "اسم", "عمر", "جنس",
    "راتب", "اجر",
    "قسم", "ادارة",
    "وظيفة", "منصب",
    "تاريخالتوظيف", "تاريخالانضمام",
    "مغادرة", "استقالة",
    "تقييم", "اداء",
    "رضا",
    "خبرة",
    "تعليم",
    "حضور", "غياب",
    # Abbreviations
    "empid", "empname", "deptid", "sal", "perfscore", "expyrs",
}


def is_hr_dataset(columns: list) -> bool:
    """
    Heuristically detect whether a dataset belongs to the HR domain.

    The decision is based on the share of columns whose names match a rich set
    of HR keywords across English, French, Arabic, and common abbreviations.
    """
    if not columns:
        logger.info("HR dataset detection: empty column list -> non-HR")
        return False

    total_columns = len(columns)
    detected_columns = 0
    matched_details = []

    for column in columns:
        normalized = _normalize_text_for_hr_detection(column)
        if not normalized:
            continue

        is_match = any(
            keyword in normalized or normalized in keyword
            for keyword in HR_KEYWORDS
        )
        if is_match:
            detected_columns += 1
            matched_details.append(column)

    ratio = detected_columns / total_columns
    logger.info(
        "HR dataset detection: %s/%s columns matched (ratio=%.2f)",
        detected_columns,
        total_columns,
        ratio,
    )
    if matched_details:
        logger.info("HR dataset detection matches: %s", matched_details)

    return ratio >= 0.3


# ── Validation ─────────────────────────────────────────────────────────────────
def validate_file_exists(filepath: str):
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"Required file not found: {filepath}")


def validate_not_empty(df: pd.DataFrame, name: str = "DataFrame"):
    if df is None or df.empty:
        raise ValueError(f"{name} is empty after loading – check source file.")


def validate_required_columns(df: pd.DataFrame, required: list, name: str = "DataFrame"):
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"{name} is missing columns: {missing}. Available: {df.columns.tolist()}"
        )


# ── Type Conversion ────────────────────────────────────────────────────────────
def convert_dates(df: pd.DataFrame, columns: list, fmt: str = None) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format=fmt, errors="coerce")
    return df


def convert_numeric(df: pd.DataFrame, columns: list) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# ── Database ───────────────────────────────────────────────────────────────────
def get_engine(db_url: str):
    """Create and return a SQLAlchemy engine."""
    from sqlalchemy import create_engine
    engine = create_engine(db_url, pool_pre_ping=True)
    log_step(f"DB engine created for: {db_url.split('@')[-1]}")
    return engine


def execute_sql_file(engine, sql_path: str):
    """Execute a SQL script file (split on ';') against the connected engine."""
    validate_file_exists(sql_path)
    with open(sql_path, "r", encoding="utf-8") as f:
        sql_script = f.read()
    with engine.begin() as conn:
        for statement in sql_script.split(";"):
            # Strip comment lines before checking whether the block is empty
            lines = [l for l in statement.splitlines() if not l.strip().startswith("--")]
            stmt = "\n".join(lines).strip()
            if stmt:
                conn.execute(text(stmt))
    log_step(f"SQL script executed: {sql_path}")


def load_dataframe_to_table(
    df: pd.DataFrame,
    table_name: str,
    engine,
    if_exists: str = "append",
    index: bool = False,
):
    """Load a DataFrame into an existing SQL table."""
    df.to_sql(table_name, engine, if_exists=if_exists, index=index, method="multi")
    log_step(f"  -> {len(df)} rows loaded into '{table_name}'")
