"""
verify_dw.py
============
Script de vérification complète du Data Warehouse HR.
Lance : python verify_dw.py
"""

import os
import sys
import logging
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/hr_dw")
PASS = "✅"
FAIL = "❌"


def section(title: str):
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


# ─────────────────────────────────────────────────────────────
# 1. CONNEXION
# ─────────────────────────────────────────────────────────────
def test_connection(engine):
    section("1. CONNEXION POSTGRESQL")
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"{PASS}  Connexion réussie : {DB_URL.split('@')[-1]}")
        return True
    except Exception as e:
        print(f"{FAIL}  Connexion échouée : {e}")
        return False


# ─────────────────────────────────────────────────────────────
# 2. EXISTENCE DES TABLES
# ─────────────────────────────────────────────────────────────
EXPECTED_TABLES = [
    "dim_education_level",
    "dim_rating_level",
    "dim_satisfied_level",
    "dim_date",
    "dim_employee",
    "fact_performance_rating",
]

def test_tables_exist(engine):
    section("2. EXISTENCE DES TABLES")
    all_ok = True
    with engine.connect() as conn:
        for table in EXPECTED_TABLES:
            row = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema='public' AND table_name=:t"
            ), {"t": table}).scalar()
            status = PASS if row else FAIL
            all_ok = all_ok and bool(row)
            print(f"  {status}  {table}")
    return all_ok


# ─────────────────────────────────────────────────────────────
# 3. COMPTAGE DES LIGNES
# ─────────────────────────────────────────────────────────────
EXPECTED_COUNTS = {
    "dim_education_level": 5,
    "dim_rating_level":    5,
    "dim_satisfied_level": 5,
    "dim_date":            None,   # variable
    "dim_employee":        1470,
    "fact_performance_rating": 6709,
}

def test_row_counts(engine):
    section("3. COMPTAGE DES LIGNES")
    all_ok = True
    with engine.connect() as conn:
        for table, expected in EXPECTED_COUNTS.items():
            count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            if expected is None:
                status = PASS if count > 0 else FAIL
                note  = f"{count} lignes (variable)"
            else:
                ok     = (count == expected)
                status = PASS if ok else FAIL
                note   = f"{count} / {expected} attendues"
                all_ok = all_ok and ok
            print(f"  {status}  {table:<30} {note}")
    return all_ok


# ─────────────────────────────────────────────────────────────
# 4. INTÉGRITÉ RÉFÉRENTIELLE
# ─────────────────────────────────────────────────────────────
FK_CHECKS = [
    ("employee_key",               "dim_employee",        "employee_key"),
    ("review_date_key",            "dim_date",            "date_key"),
    ("environment_satisfaction_key","dim_satisfied_level","satisfied_level_key"),
    ("job_satisfaction_key",       "dim_satisfied_level", "satisfied_level_key"),
    ("relationship_satisfaction_key","dim_satisfied_level","satisfied_level_key"),
    ("work_life_balance_key",      "dim_satisfied_level", "satisfied_level_key"),
    ("self_rating_key",            "dim_rating_level",    "rating_level_key"),
    ("manager_rating_key",         "dim_rating_level",    "rating_level_key"),
]

def test_referential_integrity(engine):
    section("4. INTÉGRITÉ RÉFÉRENTIELLE (clés étrangères)")
    all_ok = True
    with engine.connect() as conn:
        for fk_col, dim_table, dim_pk in FK_CHECKS:
            sql = text(f"""
                SELECT COUNT(*) FROM fact_performance_rating f
                LEFT JOIN {dim_table} d ON f.{fk_col} = d.{dim_pk}
                WHERE d.{dim_pk} IS NULL
            """)
            orphans = conn.execute(sql).scalar()
            ok     = (orphans == 0)
            status = PASS if ok else FAIL
            all_ok = all_ok and ok
            print(f"  {status}  fact.{fk_col:<38} → {orphans} orphelins")
    return all_ok


# ─────────────────────────────────────────────────────────────
# 5. QUALITÉ DES DONNÉES
# ─────────────────────────────────────────────────────────────
def test_data_quality(engine):
    section("5. QUALITÉ DES DONNÉES")
    checks = []
    with engine.connect() as conn:

        # Doublons employee_id dans dim_employee
        n = conn.execute(text(
            "SELECT COUNT(*) FROM (SELECT employee_id, COUNT(*) FROM dim_employee "
            "GROUP BY employee_id HAVING COUNT(*) > 1) x"
        )).scalar()
        checks.append(("Doublons employee_id",          n == 0, f"{n} doublon(s)"))

        # Doublons performance_id dans fact
        n = conn.execute(text(
            "SELECT COUNT(*) FROM (SELECT performance_id, COUNT(*) FROM fact_performance_rating "
            "GROUP BY performance_id HAVING COUNT(*) > 1) x"
        )).scalar()
        checks.append(("Doublons performance_id",       n == 0, f"{n} doublon(s)"))

        # Age hors borne [16,80]
        n = conn.execute(text(
            "SELECT COUNT(*) FROM dim_employee WHERE age < 16 OR age > 80"
        )).scalar()
        checks.append(("Age hors borne [16-80]",        n == 0, f"{n} ligne(s)"))

        # Salaire <= 0
        n = conn.execute(text(
            "SELECT COUNT(*) FROM dim_employee WHERE salary <= 0"
        )).scalar()
        checks.append(("Salaire <= 0",                  n == 0, f"{n} ligne(s)"))

        # Scores hors [1,5]
        for col in ["self_rating_key", "manager_rating_key"]:
            n = conn.execute(text(
                f"SELECT COUNT(*) FROM fact_performance_rating "
                f"WHERE {col} < 1 OR {col} > 5"
            )).scalar()
            checks.append((f"{col} hors [1-5]",         n == 0, f"{n} ligne(s)"))

        # NULL dans clés obligatoires
        n = conn.execute(text(
            "SELECT COUNT(*) FROM fact_performance_rating WHERE employee_key IS NULL"
        )).scalar()
        checks.append(("fact.employee_key NULL",        n == 0, f"{n} NULL"))

    all_ok = True
    for label, ok, detail in checks:
        status = PASS if ok else FAIL
        all_ok = all_ok and ok
        print(f"  {status}  {label:<40} {detail}")
    return all_ok


# ─────────────────────────────────────────────────────────────
# 6. APERÇU DES DONNÉES
# ─────────────────────────────────────────────────────────────
def show_data_preview(engine):
    section("6. APERÇU DES DONNÉES")

    queries = {
        "Top 5 employés (dim_employee)": """
            SELECT employee_key, employee_id, first_name, last_name,
                   gender, age, department, job_role, salary
            FROM dim_employee LIMIT 5
        """,
        "Distribution par département": """
            SELECT department, COUNT(*) AS nb_employes
            FROM dim_employee
            GROUP BY department
            ORDER BY nb_employes DESC
        """,
        "Distribution par genre": """
            SELECT gender, COUNT(*) AS nb
            FROM dim_employee
            GROUP BY gender ORDER BY nb DESC
        """,
        "Performances par année": """
            SELECT d.year, COUNT(*) AS nb_evaluations,
                   ROUND(AVG(r.rating_id)::numeric, 2) AS avg_manager_rating
            FROM fact_performance_rating f
            JOIN dim_date d       ON f.review_date_key = d.date_key
            JOIN dim_rating_level r ON f.manager_rating_key = r.rating_level_key
            GROUP BY d.year ORDER BY d.year
        """,
        "Niveaux satisfaction emploi": """
            SELECT s.satisfaction_level, COUNT(*) AS nb
            FROM fact_performance_rating f
            JOIN dim_satisfied_level s ON f.job_satisfaction_key = s.satisfied_level_key
            GROUP BY s.satisfaction_level ORDER BY nb DESC
        """,
        "Top 5 postes par salaire moyen": """
            SELECT job_role,
                   COUNT(*) AS nb,
                   ROUND(AVG(salary)::numeric, 0) AS avg_salary
            FROM dim_employee
            GROUP BY job_role
            ORDER BY avg_salary DESC LIMIT 5
        """,
        "Taux d'attrition par département": """
            SELECT department,
                   COUNT(*) AS total,
                   SUM(CASE WHEN attrition='Yes' THEN 1 ELSE 0 END) AS departs,
                   ROUND(
                     100.0 * SUM(CASE WHEN attrition='Yes' THEN 1 ELSE 0 END) / COUNT(*), 1
                   ) AS taux_pct
            FROM dim_employee
            GROUP BY department ORDER BY taux_pct DESC
        """,
    }

    with engine.connect() as conn:
        for title, sql in queries.items():
            print(f"\n--- {title} ---")
            df = pd.read_sql(text(sql), conn)
            print(df.to_string(index=False))


# ─────────────────────────────────────────────────────────────
# 7. RÉSUMÉ FINAL
# ─────────────────────────────────────────────────────────────
def main():
    print("\n" + "═" * 60)
    print("  VÉRIFICATION COMPLÈTE – HR Data Warehouse")
    print("═" * 60)

    engine = create_engine(DB_URL, pool_pre_ping=True)

    results = {}
    results["connexion"]      = test_connection(engine)
    if not results["connexion"]:
        print("\n❌  Arrêt : impossible de se connecter à PostgreSQL.")
        sys.exit(1)

    results["tables"]         = test_tables_exist(engine)
    results["comptage"]       = test_row_counts(engine)
    results["integrité"]      = test_referential_integrity(engine)
    results["qualité"]        = test_data_quality(engine)
    show_data_preview(engine)

    engine.dispose()

    section("RÉSUMÉ FINAL")
    all_passed = True
    for check, passed in results.items():
        status = PASS if passed else FAIL
        all_passed = all_passed and passed
        print(f"  {status}  {check}")

    if all_passed:
        print(f"\n{PASS}  Tous les tests sont passés — DW valide et prêt.\n")
    else:
        print(f"\n{FAIL}  Certains tests ont échoué — voir les détails ci-dessus.\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
