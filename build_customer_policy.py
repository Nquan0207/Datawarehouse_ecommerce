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
        "reviews": "raw.olist_order_reviews_dataset", # <-- THÊM DÒNG NÀY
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
    reviews: pd.DataFrame, # Thêm tham số reviews
) -> pd.DataFrame:
    print("1. Tính tổng giá trị đơn hàng (order_total)...")
    payment_per_order = payments.groupby("order_id", as_index=False).agg(
        order_total=("payment_value", "sum")
    )

    print("2. Lấy điểm review trung bình của đơn hàng...")
    review_per_order = reviews.groupby("order_id", as_index=False).agg(
        review_score=("review_score", "mean")
    )

    print("3. Cập nhật dữ liệu khách hàng (city/state)...")
    customer_map = customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]].copy()
    customer_map["customer_city"] = customer_map["customer_city"].astype("string").fillna("unknown").str.title()
    customer_map["customer_state"] = customer_map["customer_state"].astype("string").fillna("unknown").str.upper()

    print("4. Join dữ liệu ở cấp độ ĐƠN HÀNG (Order-level)...")
    # Lọc bỏ các đơn hàng bị hủy
    df = orders[orders["order_status"] != "canceled"].copy()
    df = df.merge(payment_per_order, on="order_id", how="left")
    df = df.merge(customer_map, on="customer_id", how="left")
    df = df.merge(review_per_order, on="order_id", how="left")

    df["order_total"] = df["order_total"].fillna(0.0)

    print("5. Tính Delivery Delay Days...")
    # Ép kiểu datetime
    df["order_delivered_customer_date"] = pd.to_datetime(df["order_delivered_customer_date"])
    df["order_estimated_delivery_date"] = pd.to_datetime(df["order_estimated_delivery_date"])
    df["order_purchase_timestamp"] = pd.to_datetime(df["order_purchase_timestamp"])
    
    # Tính số ngày trễ (delay > 0 là trễ, < 0 là giao sớm)
    delay_delta = df["order_delivered_customer_date"] - df["order_estimated_delivery_date"]
    df["delivery_delay_days"] = delay_delta.dt.total_seconds() / (24 * 3600.0)
    df["delivery_delay_days"] = df["delivery_delay_days"].fillna(0.0)

    print("6. Xác định First-time Customer (Đơn hàng đầu tiên)...")
    # Xếp hạng đơn hàng theo thời gian mua của từng unique customer
    df["order_rank"] = df.groupby("customer_unique_id")["order_purchase_timestamp"].rank(method="first")
    df["is_first_order"] = df["order_rank"] == 1

    print("7. Chạy Rule-based Engine phân loại Policy...")
    def apply_policy(row):
        delay = row["delivery_delay_days"]
        score = row["review_score"]
        total = row["order_total"]
        is_first = row["is_first_order"]

        # Bỏ qua nếu đơn hàng chưa có đánh giá hoặc giao đúng hạn và điểm cao (để tối ưu)
        if pd.isna(score):
            score = 5 # Giả định ổn nếu không có review
            
        # Rule D: Khách hàng mới, giá trị cao, bị trễ
        if is_first and total >= 100 and delay > 3:
            return "Rule D: Loyalty Voucher", 25.0
            
        # Rule C: Review tệ hoặc Trễ quá lâu + Đơn lớn
        if score <= 1 or (delay > 14 and total >= 200):
            return "Rule C: Manual Review / High Refund", total * 0.5
            
        # Rule B: Trễ vừa hoặc Review thấp
        if delay > 7 or score == 2:
            return "Rule B: Medium Voucher", min(0.20 * total, 50.0)
            
        # Rule A: Trễ ít và Review trung bình
        if delay > 2 and delay <= 7 and score in [3, 4]:
            return "Rule A: Small Voucher", min(0.10 * total, 15.0)

        return "No Action", 0.0

    # Áp dụng hàm cho từng dòng
    policy_results = df.apply(apply_policy, axis=1, result_type="expand")
    df["policy_action"] = policy_results[0]
    df["suggested_voucher_value"] = policy_results[1]

    # Dọn dẹp bảng kết quả
    result = df[
        [
            "order_id",
            "customer_unique_id",
            "customer_city",
            "customer_state",
            "order_total",
            "delivery_delay_days",
            "review_score",
            "is_first_order",
            "policy_action",
            "suggested_voucher_value",
        ]
    ].copy()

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
                ADD CONSTRAINT pk_customer_policy_metrics PRIMARY KEY (order_id)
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
                CREATE INDEX IF NOT EXISTS idx_customer_policy_order_total
                ON analytics.customer_policy_metrics (order_total DESC)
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
        reviews=dfs["reviews"],
    )
    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)
    print("Done: analytics.customer_policy_metrics created successfully.")


if __name__ == "__main__":
    main()
