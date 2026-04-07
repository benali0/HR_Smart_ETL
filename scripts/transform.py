import logging

import pandas as pd
import numpy as np

from models.data_cleaning_model import DataCleaningModel
from utils.helpers import log_step

logger = logging.getLogger(__name__)


def transform_to_dw(raw_data: dict) -> dict:
    """
    Transform extracted raw DataFrames into DW dimension and fact tables.

    Parameters
    ----------
    raw_data : dict
        Output of extract_all_data() – keys:
        employee, performance_rating, education_level,
        rating_level, satisfied_level, dim_date

    Returns
    -------
    dict with keys:
        dim_employee, dim_education_level, dim_rating_level,
        dim_satisfied_level, dim_date, fact_performance_rating
    """
    log_step("=" * 60)
    log_step("TRANSFORM – building DW tables")
    log_step("=" * 60)

    cleaner = DataCleaningModel()

    # ── 1. Clean source tables ────────────────────────────────────────────────
    clean_emp  = cleaner.clean_employee_data(raw_data["employee"].copy())
    clean_perf = cleaner.clean_performance_data(raw_data["performance_rating"].copy())

    # Anomaly detection adds 'is_anomaly' column (flag only, rows are NOT removed)
    clean_emp  = cleaner.detect_anomalies(clean_emp)
    clean_perf = cleaner.detect_anomalies(clean_perf)

    # ── 2. dim_education_level ────────────────────────────────────────────────
    df_edu = raw_data["education_level"].copy()
    dim_education = pd.DataFrame({
        "education_level_id": df_edu["educationlevelid"].astype(int),
        "education_level":    df_edu["educationlevel"].str.strip(),
    }).reset_index(drop=True)
    dim_education.index += 1
    dim_education.insert(0, "education_level_key", dim_education.index)
    log_step(f"dim_education_level: {len(dim_education)} rows")

    # ── 3. dim_rating_level ───────────────────────────────────────────────────
    df_rating = raw_data["rating_level"].copy()
    dim_rating = pd.DataFrame({
        "rating_id":    df_rating["ratingid"].astype(int),
        "rating_level": df_rating["ratinglevel"].str.strip(),
    }).reset_index(drop=True)
    dim_rating.index += 1
    dim_rating.insert(0, "rating_level_key", dim_rating.index)
    log_step(f"dim_rating_level: {len(dim_rating)} rows")

    # ── 4. dim_satisfied_level ────────────────────────────────────────────────
    df_sat = raw_data["satisfied_level"].copy()
    dim_satisfied = pd.DataFrame({
        "satisfaction_id":    df_sat["satisfactionid"].astype(int),
        "satisfaction_level": df_sat["satisfactionlevel"].str.strip(),
    }).reset_index(drop=True)
    dim_satisfied.index += 1
    dim_satisfied.insert(0, "satisfied_level_key", dim_satisfied.index)
    log_step(f"dim_satisfied_level: {len(dim_satisfied)} rows")

    # ── 5. dim_date ───────────────────────────────────────────────────────────
    dim_date = raw_data["dim_date"].copy()
    # Keep full_date as datetime (SQLAlchemy maps datetime64 -> TIMESTAMP, compatible with DATE)
    log_step(f"dim_date: {len(dim_date)} rows")

    # ── 6. dim_employee ───────────────────────────────────────────────────────
    edu_key_map = dict(zip(
        dim_education["education_level_id"],
        dim_education["education_level_key"],
    ))

    dim_employee = clean_emp[[
        "employeeid", "firstname", "lastname", "gender", "age",
        "businesstravel", "department", "distancefromhome_km",
        "state", "ethnicity", "education", "educationfield",
        "jobrole", "maritalstatus", "salary", "stockoptionlevel",
        "overtime", "hiredate", "attrition",
        "yearsatcompany", "yearsinmostrecentrole",
        "yearssincelastpromotion", "yearswithcurrmanager",
    ]].copy().rename(columns={
        "employeeid":              "employee_id",
        "firstname":               "first_name",
        "lastname":                "last_name",
        "businesstravel":          "business_travel",
        "distancefromhome_km":     "distance_from_home_km",
        "educationfield":          "education_field",
        "jobrole":                 "job_role",
        "maritalstatus":           "marital_status",
        "stockoptionlevel":        "stock_option_level",
        "hiredate":                "hire_date",
        "yearsatcompany":          "years_at_company",
        "yearsinmostrecentrole":   "years_in_most_recent_role",
        "yearssincelastpromotion": "years_since_last_promotion",
        "yearswithcurrmanager":    "years_with_curr_manager",
    })

    dim_employee["education_level_key"] = (
        dim_employee["education"].astype(float).astype("Int64").map(edu_key_map)
    )
    dim_employee = dim_employee.drop(columns=["education"])

    # Convert hire_date to Python date objects for PostgreSQL DATE type
    dim_employee["hire_date"] = pd.to_datetime(dim_employee["hire_date"], errors="coerce").dt.date

    dim_employee = dim_employee.reset_index(drop=True)
    dim_employee.index += 1
    dim_employee.insert(0, "employee_key", dim_employee.index)
    log_step(f"dim_employee: {len(dim_employee)} rows")

    # ── 7. fact_performance_rating ────────────────────────────────────────────
    emp_key_map     = dict(zip(
        dim_employee["employee_id"].astype(str),
        dim_employee["employee_key"],
    ))
    rating_key_map  = dict(zip(dim_rating["rating_id"],       dim_rating["rating_level_key"]))
    sat_key_map     = dict(zip(dim_satisfied["satisfaction_id"], dim_satisfied["satisfied_level_key"]))
    date_key_set    = set(dim_date["date_key"])

    fact = clean_perf.copy()

    # Surrogate key: employee
    fact["employee_key"] = fact["employeeid"].astype(str).map(emp_key_map)

    # Surrogate key: review date (integer YYYYMMDD)
    review_dt = pd.to_datetime(fact["reviewdate"], dayfirst=False, errors="coerce")
    fact["review_date_key"] = (
        review_dt.dt.strftime("%Y%m%d")
        .pipe(lambda s: pd.to_numeric(s, errors="coerce"))
        .astype("Int64")
    )

    # Surrogate keys: satisfaction
    for src_col, dst_col in [
        ("environmentsatisfaction",  "environment_satisfaction_key"),
        ("jobsatisfaction",          "job_satisfaction_key"),
        ("relationshipsatisfaction", "relationship_satisfaction_key"),
        ("worklifebalance",          "work_life_balance_key"),
    ]:
        fact[dst_col] = (
            fact[src_col].astype(float).astype("Int64").map(sat_key_map)
        )

    # Surrogate keys: rating
    for src_col, dst_col in [
        ("selfrating",    "self_rating_key"),
        ("managerrating", "manager_rating_key"),
    ]:
        fact[dst_col] = (
            fact[src_col].astype(float).astype("Int64").map(rating_key_map)
        )

    # Build final fact DataFrame
    fact_df = fact[[
        "performanceid",
        "employee_key",
        "review_date_key",
        "environment_satisfaction_key",
        "job_satisfaction_key",
        "relationship_satisfaction_key",
        "work_life_balance_key",
        "self_rating_key",
        "manager_rating_key",
        "trainingopportunitieswithinyear",
        "trainingopportunitiestaken",
    ]].rename(columns={
        "performanceid":                   "performance_id",
        "trainingopportunitieswithinyear": "training_opportunities_within_year",
        "trainingopportunitiestaken":      "training_opportunities_taken",
    }).copy()

    # Referential integrity check
    n_null_emp = int(fact_df["employee_key"].isna().sum())
    if n_null_emp > 0:
        logger.warning(f"  {n_null_emp} fact rows have no matching employee_key – dropping")
        fact_df = fact_df.dropna(subset=["employee_key"])

    n_null_date = int(fact_df["review_date_key"].isna().sum())
    if n_null_date > 0:
        logger.warning(f"  {n_null_date} fact rows have no matching review_date_key")

    fact_df = fact_df.reset_index(drop=True)
    fact_df.index += 1
    fact_df.insert(0, "performance_key", fact_df.index)
    log_step(f"fact_performance_rating: {len(fact_df)} rows")

    log_step("TRANSFORM complete")
    return {
        "dim_employee":           dim_employee,
        "dim_education_level":    dim_education,
        "dim_rating_level":       dim_rating,
        "dim_satisfied_level":    dim_satisfied,
        "dim_date":               dim_date,
        "fact_performance_rating": fact_df,
    }
