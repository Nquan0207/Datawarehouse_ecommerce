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
    print("Loading raw tables for customer voucher metrics...")

    tables = {
        "customers": "raw.olist_customers_dataset",
        "orders": "raw.olist_orders_dataset",
        "payments": "raw.olist_order_payments_dataset",
        "reviews": "raw.olist_order_reviews_dataset",
    }

    dfs: dict[str, pd.DataFrame] = {}
    for key, table_name in tables.items():
        print(f"  -> {table_name}")
        dfs[key] = pd.read_sql(f"SELECT * FROM {table_name}", engine)
    return dfs


def build_customer_voucher_metrics(
    customers: pd.DataFrame,
    orders: pd.DataFrame,
    payments: pd.DataFrame,
    reviews: pd.DataFrame,
) -> pd.DataFrame:
    print("1. Lọc các đơn hàng đã giao thành công (delivered)...")
    delivered_orders = orders[orders["order_status"] == "delivered"].copy()

    print("2. Tính tổng giá trị của mỗi đơn hàng (order_total)...")
    payment_per_order = payments.groupby("order_id", as_index=False).agg(
        order_total=("payment_value", "sum")
    )

    print("3. Tính điểm đánh giá trung bình của mỗi đơn hàng...")
    review_per_order = reviews.groupby("order_id", as_index=False).agg(
        review_score=("review_score", "mean")
    )

    print("4. Join dữ liệu ở cấp độ ĐƠN HÀNG (Order-level)...")
    df = delivered_orders.merge(customers[["customer_id", "customer_unique_id"]], on="customer_id", how="inner")
    df = df.merge(payment_per_order, on="order_id", how="left")
    df = df.merge(review_per_order, on="order_id", how="left")
    
    # Fill giá trị thanh toán bị thiếu (nếu có) bằng 0
    df["order_total"] = df["order_total"].fillna(0.0)

    print("5. Tính số ngày giao hàng trễ (Delivery Delay Days)...")
    # Ép kiểu datetime
    df["order_delivered_customer_date"] = pd.to_datetime(df["order_delivered_customer_date"])
    df["order_estimated_delivery_date"] = pd.to_datetime(df["order_estimated_delivery_date"])
    
    # Số ngày trễ: lớn hơn 0 là trễ, nhỏ hơn 0 là giao sớm
    delay_delta = df["order_delivered_customer_date"] - df["order_estimated_delivery_date"]
    df["delivery_delay_days"] = delay_delta.dt.total_seconds() / (24 * 3600.0)

    print("6. Tổng hợp các metrics theo customer_unique_id...")
    result = df.groupby("customer_unique_id", as_index=False).agg(
        sum_order_total=("order_total", "sum"),
        avg_delivery_delay_days=("delivery_delay_days", "mean"),
        avg_review_score=("review_score", "mean")
    )

    result["refreshed_at"] = datetime.now(timezone.utc)
    return result


def write_metrics(engine, metrics: pd.DataFrame) -> None:
    print("Writing analytics.customer_voucher_metrics ...")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS analytics.customer_voucher_metrics"))

    metrics.to_sql(
        "customer_voucher_metrics",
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
                ALTER TABLE analytics.customer_voucher_metrics
                ADD CONSTRAINT pk_customer_voucher_metrics PRIMARY KEY (customer_unique_id)
                """
            )
        )
        # Thêm index cho sum_order_total để phục vụ các truy vấn phân tích khách hàng VIP
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_customer_voucher_metrics_total
                ON analytics.customer_voucher_metrics (sum_order_total DESC)
                """
            )
        )
        conn.execute(text("ANALYZE analytics.customer_voucher_metrics"))


def main() -> None:
    try:
        engine = create_engine(get_db_url())
    except Exception as exc:
        print(f"Cannot create DB engine: {exc}", file=sys.stderr)
        sys.exit(1)

    ensure_schema(engine)
    dfs = load_raw_tables(engine)
    metrics = build_customer_voucher_metrics(
        customers=dfs["customers"],
        orders=dfs["orders"],
        payments=dfs["payments"],
        reviews=dfs["reviews"],
    )
    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)
    print("Done: analytics.customer_voucher_metrics created successfully.")


if __name__ == "__main__":
    main()