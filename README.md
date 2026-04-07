# HR Smart ETL

An automated ETL pipeline that reads HR source files, cleans and standardises the data, builds a dimensional model, and loads it into a PostgreSQL Data Warehouse.

---

## Architecture

```
HR_Smart_ETL/
├── data/                  # Source files (CSV / TXT)
│   ├── Employee.csv
│   ├── PerformanceRating.csv
│   ├── EducationLevel.csv
│   ├── RatingLevel.csv
│   ├── SatisfiedLevel.csv
│   └── DimDate.txt        # DAX script – date dim is generated in Python
├── dw/
│   └── schema.sql         # DDL for all DW tables
├── models/
│   └── data_cleaning_model.py   # Smart cleaner + anomaly detection
├── scripts/
│   ├── extract.py         # Load source files + generate dim_date
│   ├── transform.py       # Build dimensions & fact table
│   └── load.py            # Write to PostgreSQL
├── utils/
│   └── helpers.py         # Shared utilities (IO, logging, DB)
├── main.py                # Pipeline orchestrator
└── requirements.txt
```

---

## DW Model

### Dimensions
| Table | Source | Rows |
|---|---|---|
| `dim_education_level` | EducationLevel.csv | 5 |
| `dim_rating_level` | RatingLevel.csv | 5 |
| `dim_satisfied_level` | SatisfiedLevel.csv | 5 |
| `dim_date` | Generated from HireDate + ReviewDate | ~4 000 |
| `dim_employee` | Employee.csv | 1 470 |

### Fact Table
| Table | Source | Rows |
|---|---|---|
| `fact_performance_rating` | PerformanceRating.csv | 6 709 |

FK references: `employee_key`, `review_date_key`, `*_satisfaction_key` (x4), `*_rating_key` (x2).

---

## Prerequisites

- Python 3.10+
- PostgreSQL running locally with a database named `hr_dw`

---

## Setup

```bash
pip install -r requirements.txt
```

Configure the database URL (optional – defaults to `postgresql://postgres:admin123@localhost:5432/hr_dw`):

```bash
# .env (create in project root)
DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/hr_dw
```

---

## Run

```bash
python main.py
```

The pipeline executes in four steps:

1. **Extract** – loads all CSV source files from `data/`, normalises column names, and generates `dim_date` from the actual date range in the data.
2. **Transform** – cleans Employee and PerformanceRating tables via `DataCleaningModel`, builds all 5 dimensions and `fact_performance_rating` with surrogate keys.
3. **Load** – executes `dw/schema.sql` (drops + recreates all tables) then bulk-inserts every table.
4. **Summary** – logs source count, cleaned employee count, dimensions built, and facts loaded.

---

## Smart Cleaning Features (`DataCleaningModel`)

| Feature | Logic |
|---|---|
| Missing values – categoricals | Filled with column **mode** |
| Missing values – text | Filled with `"Unknown"` |
| Missing values – numerics | Filled with column **median** |
| Duplicate rows | Exact duplicates removed; then deduplicated on `employee_id` |
| Gender normalisation | M / m / male → `Male`; F / f / female → `Female`; other values preserved |
| Yes/No normalisation | yes / y / Y / true / 1 → `Yes`; no / n / N / false / 0 → `No` |
| Age validation | Values outside [16, 80] replaced with median |
| Salary validation | Non-positive values replaced with median |
| Year/tenure validation | Negative values set to 0 |
| Rating score validation | Scores outside [1, 5] replaced with median |
| **Anomaly detection** | **IsolationForest** with contamination=5 % flags outlier rows (`is_anomaly` column) |

---

## Verification queries (PostgreSQL)

```sql
SELECT COUNT(*) FROM dim_employee;           -- 1470
SELECT COUNT(*) FROM fact_performance_rating; -- 6709

-- Check referential integrity
SELECT COUNT(*) FROM fact_performance_rating
WHERE employee_key IS NULL;  -- 0
```
