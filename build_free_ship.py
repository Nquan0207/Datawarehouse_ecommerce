from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()


def get_db_url() -> str:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Missing environment variable: DATABASE_URL")
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def ensure_schema(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS analytics"))


def load_customer_policy(engine) -> pd.DataFrame:
    print("Loading analytics.customer_policy_metrics ...")
    return pd.read_sql("SELECT * FROM analytics.customer_policy_metrics", engine)


def normalize_text(series: pd.Series, unknown: str = "unknown") -> pd.Series:
    normalized = series.astype("string").fillna("").str.strip().str.lower()
    return normalized.mask(normalized == "", unknown)


def build_free_ship_city_metrics(customer_policy: pd.DataFrame) -> pd.DataFrame:
    print("Building city+state aggregate metrics...")
    df = customer_policy.copy()
    df["customer_city"] = normalize_text(df["customer_city"])
    df["customer_state"] = normalize_text(df["customer_state"])

    metrics = (
        df.groupby(["customer_city", "customer_state"], as_index=False)
        .agg(
            total_customers=("customer_unique_id", "nunique"),
            total_orders=("total_orders", "sum"),
            total_revenue=("total_order_value", "sum"),
            refreshed_at=("refreshed_at", "max"),
        )
    )

    metrics["total_customers"] = metrics["total_customers"].astype("int64")
    metrics["total_orders"] = metrics["total_orders"].astype("int64")
    metrics["total_revenue"] = metrics["total_revenue"].round(4)
    metrics["refreshed_at"] = metrics["refreshed_at"].fillna(datetime.now(timezone.utc))
    return metrics


def write_metrics(engine, metrics: pd.DataFrame) -> None:
    print("Writing analytics.free_ship_city_metrics ...")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS analytics.free_ship_city_metrics"))

    metrics.to_sql(
        "free_ship_city_metrics",
        engine,
        schema="analytics",
        if_exists="replace",
        index=False,
        method="multi",
        chunksize=5000,
    )

    print("Creating indexes...")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_free_ship_city_state
                ON analytics.free_ship_city_metrics (customer_city, customer_state)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_free_ship_total_revenue
                ON analytics.free_ship_city_metrics (total_revenue DESC)
                """
            )
        )
        conn.execute(text("ANALYZE analytics.free_ship_city_metrics"))


def main() -> None:
    try:
        engine = create_engine(get_db_url())
    except Exception as exc:
        print(f"Cannot create DB engine: {exc}", file=sys.stderr)
        sys.exit(1)

    ensure_schema(engine)
    try:
        customer_policy = load_customer_policy(engine)
    except Exception as exc:
        print(
            "Cannot read analytics.customer_policy_metrics. "
            "Run python3 build_customer_policy.py first.\n"
            f"Details: {exc}",
            file=sys.stderr,
        )
        sys.exit(1)

    metrics = build_free_ship_city_metrics(customer_policy)
    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)
    print("Done: analytics.free_ship_city_metrics created successfully.")


if __name__ == "__main__":
    main()
