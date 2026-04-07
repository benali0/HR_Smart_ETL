import os
import pandas as pd

from utils.helpers import (
    read_csv,
    log_step,
    log_shape,
    normalize_column_names,
    validate_file_exists,
    validate_not_empty,
)


def extract_all_data(data_dir: str = "data") -> dict:
    """
    Load all source files from data_dir and return a dict of normalised DataFrames.

    Returns
    -------
    dict with keys:
        employee, performance_rating, education_level,
        rating_level, satisfied_level, dim_date
    """
    log_step("=" * 60)
    log_step("EXTRACT – loading source files")
    log_step("=" * 60)

    required_files = {
        "employee":          "Employee.csv",
        "performance_rating": "PerformanceRating.csv",
        "education_level":   "EducationLevel.csv",
        "rating_level":      "RatingLevel.csv",
        "satisfied_level":   "SatisfiedLevel.csv",
    }

    # Verify all required files exist before loading anything
    for key, filename in required_files.items():
        path = os.path.join(data_dir, filename)
        validate_file_exists(path)

    result = {}
    for key, filename in required_files.items():
        path = os.path.join(data_dir, filename)
        df = read_csv(path)
        df = normalize_column_names(df)
        validate_not_empty(df, key)
        log_shape(key, df)
        result[key] = df

    # DimDate.txt is a DAX script – generate dim_date programmatically
    log_step("Generating dim_date from Employee.HireDate + PerformanceRating.ReviewDate ...")
    result["dim_date"] = _generate_dim_date(
        result["employee"], result["performance_rating"]
    )
    log_shape("dim_date", result["dim_date"])

    log_step(f"EXTRACT complete – {len(result)} tables loaded")
    return result


def _generate_dim_date(df_emp: pd.DataFrame, df_perf: pd.DataFrame) -> pd.DataFrame:
    """
    Generate a full date dimension that covers every date from
    min(HireDate, ReviewDate) to max(HireDate, ReviewDate).
    Replicates the logic described in DimDate.txt (DAX).
    """
    hire_dates   = pd.to_datetime(df_emp.get("hiredate",   pd.Series(dtype="object")), errors="coerce")
    review_dates = pd.to_datetime(df_perf.get("reviewdate", pd.Series(dtype="object")), errors="coerce")

    all_dates = pd.concat([hire_dates, review_dates]).dropna()
    if all_dates.empty:
        min_date = pd.Timestamp("2000-01-01")
        max_date = pd.Timestamp("2025-12-31")
    else:
        min_date = all_dates.min().replace(month=1, day=1)
        max_date = all_dates.max().replace(month=12, day=31)

    fiscal_start = 4  # April – same as DAX script
    dates = pd.date_range(start=min_date, end=max_date, freq="D")

    df = pd.DataFrame({"full_date": dates})
    df["date_key"]          = df["full_date"].dt.strftime("%Y%m%d").astype(int)
    df["year"]              = df["full_date"].dt.year
    df["month_number"]      = df["full_date"].dt.month
    df["month_name"]        = df["full_date"].dt.strftime("%B")
    df["month_name_short"]  = df["full_date"].dt.strftime("%b")
    df["day_number"]        = df["full_date"].dt.day
    df["day_name"]          = df["full_date"].dt.strftime("%A")
    df["day_name_short"]    = df["full_date"].dt.strftime("%a")
    df["day_of_week"]       = df["full_date"].dt.dayofweek + 1   # 1 = Monday
    df["quarter"]           = df["full_date"].dt.quarter
    df["quarter_name"]      = "Q" + df["full_date"].dt.quarter.astype(str)
    df["year_month_number"] = df["full_date"].dt.strftime("%Y%m").astype(int)
    df["year_month_name"]   = df["full_date"].dt.strftime("%Y-%b")
    df["year_quarter_number"] = (
        df["full_date"].dt.year.astype(str) + df["full_date"].dt.quarter.astype(str)
    ).astype(int)
    df["year_quarter_name"] = (
        df["full_date"].dt.year.astype(str) + " Q" + df["full_date"].dt.quarter.astype(str)
    )
    df["week_number"] = df["full_date"].dt.isocalendar().week.astype(int)

    # Fiscal year: months >= fiscal_start belong to current year, else prior year
    df["fiscal_year"]    = df.apply(
        lambda r: r["year"] if r["month_number"] >= fiscal_start else r["year"] - 1,
        axis=1,
    )
    df["fiscal_month"]   = ((df["month_number"] - fiscal_start) % 12) + 1
    df["fiscal_quarter"] = ((df["fiscal_month"] - 1) // 3) + 1

    return df
