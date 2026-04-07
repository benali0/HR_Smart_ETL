import logging

import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest

logger = logging.getLogger(__name__)


class DataCleaningModel:
    """
    Smart ETL cleaner for HR source data.

    Capabilities
    ------------
    - Missing-value imputation (mode for categoricals, median for numerics)
    - Duplicate removal (exact + on identifier column)
    - Categorical normalisation (Gender, Yes/No fields)
    - Business-rule validation (age, salary, scores)
    - Anomaly detection via IsolationForest
    - Correction journal for audit
    """

    def __init__(self, anomaly_contamination: float = 0.05):
        self.anomaly_contamination = anomaly_contamination
        self.correction_log: list = []
        self.anomaly_count: int = 0

    # ── Public API ─────────────────────────────────────────────────────────────

    def clean_employee_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardise the Employee source table."""
        logger.info("Cleaning Employee data ...")
        n_in = len(df)
        df = df.copy()
        df = self._drop_exact_duplicates(df, "Employee")
        df = self._deduplicate_by_id(df, "employeeid", "Employee")
        # Fill categoricals with mode before text fallback
        df = self._fill_cat_nulls(df, [
            "gender", "department", "jobrole", "maritalstatus",
            "businesstravel", "overtime", "attrition", "ethnicity",
            "state", "educationfield",
        ])
        df = self._fill_text_nulls(df)
        df = self._fill_numeric_nulls(df)
        df = self._normalize_gender(df)
        df = self._normalize_binary(df, ["overtime", "attrition"])
        df = self._convert_hiredate(df)
        df = self._validate_age(df)
        df = self._validate_salary(df)
        df = self._validate_non_negative(df, [
            "yearsatcompany", "yearsinmostrecentrole",
            "yearssincelastpromotion", "yearswithcurrmanager",
        ])
        logger.info(f"  Employee: {n_in} rows in -> {len(df)} rows out")
        return df

    def clean_performance_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardise the PerformanceRating source table."""
        logger.info("Cleaning PerformanceRating data ...")
        n_in = len(df)
        df = df.copy()
        df = self._drop_exact_duplicates(df, "PerformanceRating")
        df = self._fill_numeric_nulls(df)
        df = self._convert_reviewdate(df)
        df = self._validate_rating_scores(df)
        logger.info(f"  PerformanceRating: {n_in} rows in -> {len(df)} rows out")
        return df

    def detect_anomalies(self, df: pd.DataFrame, numeric_cols: list = None) -> pd.DataFrame:
        """
        Flag anomalous rows with IsolationForest.
        Adds a boolean column 'is_anomaly' (True = anomaly).
        """
        if numeric_cols is None:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        if not numeric_cols:
            df = df.copy()
            df["is_anomaly"] = False
            return df

        sub = df[numeric_cols].fillna(df[numeric_cols].median())
        clf = IsolationForest(
            contamination=self.anomaly_contamination,
            random_state=42,
            n_jobs=-1,
        )
        preds = clf.fit_predict(sub)
        df = df.copy()
        df["is_anomaly"] = (preds == -1)
        n_anomalies = int(df["is_anomaly"].sum())
        self.anomaly_count += n_anomalies
        logger.info(
            f"  Anomaly detection: {n_anomalies} rows flagged "
            f"(contamination={self.anomaly_contamination})"
        )
        self._log_correction("AnomalyDetection", f"{n_anomalies} anomalies flagged")
        return df

    def get_correction_log(self) -> pd.DataFrame:
        """Return the audit log of all corrections applied."""
        return pd.DataFrame(self.correction_log)

    # ── Private helpers ────────────────────────────────────────────────────────

    def _log_correction(self, step: str, detail: str):
        self.correction_log.append({"step": step, "detail": detail})

    def _drop_exact_duplicates(self, df: pd.DataFrame, name: str) -> pd.DataFrame:
        n_before = len(df)
        df = df.drop_duplicates()
        n_removed = n_before - len(df)
        if n_removed:
            logger.info(f"  {name}: dropped {n_removed} exact duplicate rows")
            self._log_correction(name, f"Dropped {n_removed} exact duplicates")
        return df

    def _deduplicate_by_id(self, df: pd.DataFrame, id_col: str, name: str) -> pd.DataFrame:
        if id_col not in df.columns:
            return df
        n_before = len(df)
        df = df.drop_duplicates(subset=[id_col], keep="first")
        n_removed = n_before - len(df)
        if n_removed:
            logger.info(f"  {name}: dropped {n_removed} duplicates on '{id_col}'")
            self._log_correction(name, f"Dropped {n_removed} duplicates on {id_col}")
        return df

    def _fill_cat_nulls(self, df: pd.DataFrame, columns: list) -> pd.DataFrame:
        """Fill listed categorical columns with their mode value."""
        for col in columns:
            if col not in df.columns:
                continue
            n = df[col].isna().sum()
            if n:
                mode_val = df[col].mode(dropna=True)
                fill = mode_val.iloc[0] if not mode_val.empty else "Unknown"
                df[col] = df[col].fillna(fill)
                self._log_correction("FillNull", f"{col}: {n} cat nulls -> mode '{fill}'")
        return df

    def _fill_text_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fill remaining text column nulls with 'Unknown'."""
        for col in df.select_dtypes(include=["object"]).columns:
            n = df[col].isna().sum()
            if n:
                df[col] = df[col].fillna("Unknown")
                self._log_correction("FillNull", f"{col}: {n} text nulls -> 'Unknown'")
        return df

    def _fill_numeric_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fill numeric column nulls with the column median."""
        for col in df.select_dtypes(include=[np.number]).columns:
            n = df[col].isna().sum()
            if n:
                median_val = df[col].median()
                df[col] = df[col].fillna(median_val)
                self._log_correction("FillNull", f"{col}: {n} numeric nulls -> median {median_val}")
        return df

    def _normalize_gender(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalise M/F aliases to Male/Female; leave other values unchanged."""
        if "gender" not in df.columns:
            return df
        alias_map = {
            "m": "Male", "male": "Male",
            "f": "Female", "female": "Female",
        }
        df["gender"] = df["gender"].apply(
            lambda x: alias_map.get(str(x).strip().lower(), x) if pd.notna(x) else x
        )
        return df

    def _normalize_binary(self, df: pd.DataFrame, columns: list) -> pd.DataFrame:
        """Normalise yes/no aliases to 'Yes'/'No'."""
        yes_vals = {"yes", "y", "true", "1"}
        no_vals  = {"no",  "n", "false", "0"}

        def _norm(v):
            if pd.isna(v):
                return v
            s = str(v).strip().lower()
            if s in yes_vals:
                return "Yes"
            if s in no_vals:
                return "No"
            return v

        for col in columns:
            if col in df.columns:
                df[col] = df[col].apply(_norm)
        return df

    def _convert_hiredate(self, df: pd.DataFrame) -> pd.DataFrame:
        if "hiredate" not in df.columns:
            return df
        df["hiredate"] = pd.to_datetime(df["hiredate"], errors="coerce")
        n_nat = df["hiredate"].isna().sum()
        if n_nat:
            self._log_correction("DateConvert", f"hiredate: {n_nat} unparsable -> NaT")
        return df

    def _convert_reviewdate(self, df: pd.DataFrame) -> pd.DataFrame:
        if "reviewdate" not in df.columns:
            return df
        # Source format is M/D/YYYY (e.g. '1/2/2013')
        df["reviewdate"] = pd.to_datetime(df["reviewdate"], dayfirst=False, errors="coerce")
        n_nat = df["reviewdate"].isna().sum()
        if n_nat:
            self._log_correction("DateConvert", f"reviewdate: {n_nat} unparsable -> NaT")
        return df

    def _validate_age(self, df: pd.DataFrame) -> pd.DataFrame:
        if "age" not in df.columns:
            return df
        invalid = (df["age"] < 16) | (df["age"] > 80)
        n = int(invalid.sum())
        if n:
            median_age = df.loc[~invalid, "age"].median()
            df.loc[invalid, "age"] = median_age
            logger.info(f"  Age: {n} out-of-range values replaced with median {median_age}")
            self._log_correction("Validate", f"age: {n} out-of-range -> median {median_age}")
        return df

    def _validate_salary(self, df: pd.DataFrame) -> pd.DataFrame:
        if "salary" not in df.columns:
            return df
        invalid = df["salary"] <= 0
        n = int(invalid.sum())
        if n:
            median_sal = df.loc[~invalid, "salary"].median()
            df.loc[invalid, "salary"] = median_sal
            logger.info(f"  Salary: {n} non-positive values replaced with median {median_sal}")
            self._log_correction("Validate", f"salary: {n} non-positive -> median {median_sal}")
        return df

    def _validate_non_negative(self, df: pd.DataFrame, columns: list) -> pd.DataFrame:
        for col in columns:
            if col not in df.columns:
                continue
            invalid = df[col] < 0
            n = int(invalid.sum())
            if n:
                df.loc[invalid, col] = 0
                self._log_correction("Validate", f"{col}: {n} negative values -> 0")
        return df

    def _validate_rating_scores(self, df: pd.DataFrame) -> pd.DataFrame:
        """Scores must be between 1 and 5."""
        score_cols = [
            "environmentsatisfaction", "jobsatisfaction",
            "relationshipsatisfaction", "worklifebalance",
            "selfrating", "managerrating",
        ]
        for col in score_cols:
            if col not in df.columns:
                continue
            invalid = (df[col] < 1) | (df[col] > 5)
            n = int(invalid.sum())
            if n:
                fill = df.loc[~invalid, col].median()
                df.loc[invalid, col] = fill
                self._log_correction("Validate", f"{col}: {n} out-of-range -> median {fill}")
        return df
