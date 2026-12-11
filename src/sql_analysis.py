"""Run every query in /sql against the processed SQLite database and save results.

Run:  python -m src.sql_analysis
Also cross-checks SQL totals against pandas totals (QA).
"""
import sqlite3

import pandas as pd

from src import config as C


def run_all() -> dict[str, pd.DataFrame]:
    out = {}
    with sqlite3.connect(C.PROCESSED / "upstream.db") as con:
        for f in sorted(C.SQL_DIR.glob("*.sql")):
            df = pd.read_sql_query(f.read_text(), con)
            df.to_csv(C.TABLES / f"sql_{f.stem}.csv", index=False)
            out[f.stem] = df
            print(f"{f.name:<35} {len(df):>5} rows")
    return out


def cross_check(res: dict) -> pd.DataFrame:
    prod = pd.read_csv(C.PROCESSED / "daily_production.csv")
    loss = pd.read_csv(C.PROCESSED / "production_losses.csv")
    cost = pd.read_csv(C.PROCESSED / "maintenance_costs.csv")
    rows = [
        ("Total oil (SQL vs pandas)", res["01_field_month_attainment"].actual_oil_bbl.sum(), prod.oil_bbl.sum()),
        ("Total logged loss (SQL vs pandas)", res["02_loss_pareto"].lost_oil_bbl.sum(), loss.lost_oil_bbl.sum()),
        ("Total maintenance cost (SQL vs pandas)", res["04_maintenance_cost"].cost_usd.sum(), cost.amount_usd.sum()),
        ("Integrity violations (should be 0)", res["06_integrity_checks"].violations.sum(), 0),
    ]
    df = pd.DataFrame(rows, columns=["check", "sql_value", "pandas_value"])
    df["abs_diff_pct"] = (100 * (df.sql_value - df.pandas_value).abs() / df.pandas_value.replace(0, 1)).round(4)
    df["pass"] = df["abs_diff_pct"] < 0.01
    df.to_csv(C.TABLES / "sql_vs_pandas_crosscheck.csv", index=False)
    print(df.to_string())
    return df


if __name__ == "__main__":
    cross_check(run_all())
