-- =============================================================================
-- HR Smart ETL – Data Warehouse Schema
-- Database: hr_dw (PostgreSQL)
-- =============================================================================

-- Drop tables in reverse FK dependency order
DROP TABLE IF EXISTS fact_performance_rating;
DROP TABLE IF EXISTS dim_employee;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_education_level;
DROP TABLE IF EXISTS dim_rating_level;
DROP TABLE IF EXISTS dim_satisfied_level;

-- =============================================================================
-- Lookup dimensions (no FK dependencies)
-- =============================================================================

CREATE TABLE dim_education_level (
    education_level_key  INTEGER      PRIMARY KEY,
    education_level_id   INTEGER      NOT NULL UNIQUE,
    education_level      VARCHAR(100) NOT NULL
);

CREATE TABLE dim_rating_level (
    rating_level_key  INTEGER      PRIMARY KEY,
    rating_id         INTEGER      NOT NULL UNIQUE,
    rating_level      VARCHAR(100) NOT NULL
);

CREATE TABLE dim_satisfied_level (
    satisfied_level_key  INTEGER      PRIMARY KEY,
    satisfaction_id      INTEGER      NOT NULL UNIQUE,
    satisfaction_level   VARCHAR(100) NOT NULL
);

-- =============================================================================
-- Date dimension
-- =============================================================================

CREATE TABLE dim_date (
    date_key             INTEGER  PRIMARY KEY,
    full_date            DATE     NOT NULL,
    year                 SMALLINT NOT NULL,
    month_number         SMALLINT NOT NULL,
    month_name           VARCHAR(20) NOT NULL,
    month_name_short     VARCHAR(5)  NOT NULL,
    day_number           SMALLINT NOT NULL,
    day_name             VARCHAR(15) NOT NULL,
    day_name_short       VARCHAR(5)  NOT NULL,
    day_of_week          SMALLINT NOT NULL,
    quarter              SMALLINT NOT NULL,
    quarter_name         VARCHAR(5)  NOT NULL,
    year_month_number    INTEGER  NOT NULL,
    year_month_name      VARCHAR(15) NOT NULL,
    year_quarter_number  INTEGER  NOT NULL,
    year_quarter_name    VARCHAR(15) NOT NULL,
    week_number          SMALLINT NOT NULL,
    fiscal_year          SMALLINT NOT NULL,
    fiscal_month         SMALLINT NOT NULL,
    fiscal_quarter       SMALLINT NOT NULL
);

-- =============================================================================
-- Employee dimension (depends on dim_education_level)
-- =============================================================================

CREATE TABLE dim_employee (
    employee_key                INTEGER      PRIMARY KEY,
    employee_id                 VARCHAR(50)  NOT NULL UNIQUE,
    first_name                  VARCHAR(100),
    last_name                   VARCHAR(100),
    gender                      VARCHAR(50),
    age                         SMALLINT,
    business_travel             VARCHAR(50),
    department                  VARCHAR(100),
    distance_from_home_km       INTEGER,
    state                       VARCHAR(100),
    ethnicity                   VARCHAR(100),
    education_level_key         INTEGER      REFERENCES dim_education_level(education_level_key),
    education_field             VARCHAR(100),
    job_role                    VARCHAR(100),
    marital_status              VARCHAR(50),
    salary                      INTEGER,
    stock_option_level          SMALLINT,
    overtime                    VARCHAR(5),
    hire_date                   DATE,
    attrition                   VARCHAR(5),
    years_at_company            SMALLINT,
    years_in_most_recent_role   SMALLINT,
    years_since_last_promotion  SMALLINT,
    years_with_curr_manager     SMALLINT
);

-- =============================================================================
-- Fact table (depends on all dimensions)
-- =============================================================================

CREATE TABLE fact_performance_rating (
    performance_key                     INTEGER     PRIMARY KEY,
    performance_id                      VARCHAR(50) NOT NULL UNIQUE,
    employee_key                        INTEGER     NOT NULL REFERENCES dim_employee(employee_key),
    review_date_key                     INTEGER     REFERENCES dim_date(date_key),
    environment_satisfaction_key        INTEGER     REFERENCES dim_satisfied_level(satisfied_level_key),
    job_satisfaction_key                INTEGER     REFERENCES dim_satisfied_level(satisfied_level_key),
    relationship_satisfaction_key       INTEGER     REFERENCES dim_satisfied_level(satisfied_level_key),
    work_life_balance_key               INTEGER     REFERENCES dim_satisfied_level(satisfied_level_key),
    self_rating_key                     INTEGER     REFERENCES dim_rating_level(rating_level_key),
    manager_rating_key                  INTEGER     REFERENCES dim_rating_level(rating_level_key),
    training_opportunities_within_year  SMALLINT,
    training_opportunities_taken        SMALLINT
);
