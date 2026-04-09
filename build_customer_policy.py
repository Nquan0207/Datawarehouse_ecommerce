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
        database_url = database_url.replace(
            "postgresql://",
            "postgresql+psycopg://",
            1,
        )

    return database_url


def ensure_schema(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS analytics"))


def load_raw_tables(engine) -> dict[str, pd.DataFrame]:
    print("Loading raw tables for customer policy...")

    tables = {
        "customers": "raw.olist_customers_dataset",
        "orders": "raw.olist_orders_dataset",
        "payments": "raw.olist_order_payments_dataset",
    }

    dfs: dict[str, pd.DataFrame] = {}
    for key, table_name in tables.items():
        print(f"  -> {table_name}")
        dfs[key] = pd.read_sql(f"SELECT * FROM {table_name}", engine)
    return dfs


def build_customer_policy_metrics(
    customers: pd.DataFrame,
    orders: pd.DataFrame,
    payments: pd.DataFrame,
) -> pd.DataFrame:
    print("Building order-level payment aggregate...")
    payment_per_order = (
        payments.groupby("order_id", as_index=False)
        .agg(order_payment_value=("payment_value", "sum"))
    )

    print("Preparing customer_id -> customer_unique_id mapping...")
    customer_map = customers[["customer_id", "customer_unique_id"]].drop_duplicates(
        subset=["customer_id"]
    )

    print("Joining orders with payment aggregate...")
    orders_enriched = orders.merge(
        payment_per_order,
        on="order_id",
        how="left",
    )
    orders_enriched = orders_enriched.merge(
        customer_map,
        on="customer_id",
        how="left",
    )
    orders_enriched["order_payment_value"] = orders_enriched["order_payment_value"].fillna(0.0)

    print("Computing delivery time in hours...")
    delivery_delta = (
        orders_enriched["order_delivered_customer_date"]
        - orders_enriched["order_purchase_timestamp"]
    )
    orders_enriched["delivery_hours"] = delivery_delta.dt.total_seconds() / 3600.0
    orders_enriched.loc[
        orders_enriched["order_delivered_customer_date"].isna()
        | orders_enriched["order_purchase_timestamp"].isna(),
        "delivery_hours",
    ] = pd.NA

    print("Aggregating metrics per customer_unique_id...")
    agg = (
        orders_enriched.groupby("customer_unique_id", as_index=False)
        .agg(
            total_orders=("order_id", "nunique"),
            total_order_value=("order_payment_value", "sum"),
            total_delivery_time_hours=("delivery_hours", "sum"),
            delivered_orders_count=("delivery_hours", lambda s: s.notna().sum()),
        )
    )

    agg["total_order_value"] = agg["total_order_value"].fillna(0.0)
    agg["total_delivery_time_hours"] = agg["total_delivery_time_hours"].fillna(0.0)

    print("Building unique customer dimension...")
    customer_dim = customers[
        ["customer_unique_id", "customer_city", "customer_state"]
    ].copy()
    customer_dim["customer_city"] = (
        customer_dim["customer_city"].astype("string").fillna("").str.strip().str.lower()
    )
    customer_dim["customer_state"] = (
        customer_dim["customer_state"].astype("string").fillna("").str.strip().str.lower()
    )
    customer_dim["customer_city"] = customer_dim["customer_city"].mask(
        customer_dim["customer_city"] == "", "unknown"
    )
    customer_dim["customer_state"] = customer_dim["customer_state"].mask(
        customer_dim["customer_state"] == "", "unknown"
    )

    # Pick most frequent city/state per unique customer.
    city_mode = (
        customer_dim.groupby("customer_unique_id")["customer_city"]
        .agg(lambda s: s.value_counts().idxmax())
        .rename("customer_city")
    )
    state_mode = (
        customer_dim.groupby("customer_unique_id")["customer_state"]
        .agg(lambda s: s.value_counts().idxmax())
        .rename("customer_state")
    )
    unique_users = (
        pd.concat([city_mode, state_mode], axis=1).reset_index()
    )

    print("Joining back to all unique customers...")
    result = unique_users.merge(
        agg,
        on="customer_unique_id",
        how="left",
    )

    result["total_orders"] = result["total_orders"].fillna(0).astype("int64")
    result["delivered_orders_count"] = result["delivered_orders_count"].fillna(0).astype("int64")
    result["total_order_value"] = result["total_order_value"].fillna(0.0).round(4)
    result["total_delivery_time_hours"] = result["total_delivery_time_hours"].fillna(0.0).round(4)
    result["refreshed_at"] = datetime.now(timezone.utc)

    return result


def write_metrics(engine, metrics: pd.DataFrame) -> None:
    print("Writing analytics.customer_policy_metrics ...")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS analytics.customer_policy_metrics"))

    metrics.to_sql(
        "customer_policy_metrics",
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
                ALTER TABLE analytics.customer_policy_metrics
                ADD CONSTRAINT pk_customer_policy_metrics PRIMARY KEY (customer_unique_id)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_customer_policy_city_state
                ON analytics.customer_policy_metrics (customer_city, customer_state)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_customer_policy_total_order_value
                ON analytics.customer_policy_metrics (total_order_value DESC)
                """
            )
        )
        conn.execute(text("ANALYZE analytics.customer_policy_metrics"))


def main() -> None:
    try:
        engine = create_engine(get_db_url())
    except Exception as exc:
        print(f"Cannot create DB engine: {exc}", file=sys.stderr)
        sys.exit(1)

    ensure_schema(engine)
    dfs = load_raw_tables(engine)
    metrics = build_customer_policy_metrics(
        customers=dfs["customers"],
        orders=dfs["orders"],
        payments=dfs["payments"],
    )
    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)
    print("Done: analytics.customer_policy_metrics created successfully.")


if __name__ == "__main__":
    main()
