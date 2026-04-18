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

# ĐỔI LẠI: Nạp trực tiếp dữ liệu thô thay vì dùng bảng Policy
def load_raw_tables(engine) -> dict[str, pd.DataFrame]:
    print("Loading raw tables for Free Ship Policy...")
    tables = {
        "customers": "raw.olist_customers_dataset",
        "orders": "raw.olist_orders_dataset",
        "items": "raw.olist_order_items_dataset",
    }
    dfs = {}
    for key, table_name in tables.items():
        print(f"  -> {table_name}")
        dfs[key] = pd.read_sql(f"SELECT * FROM {table_name}", engine)
    return dfs

def build_free_ship_city_metrics(
    customers: pd.DataFrame,
    orders: pd.DataFrame,
    items: pd.DataFrame,
) -> pd.DataFrame:
    print("1. Joining & Filtering data...")
    # Chỉ lấy đơn hàng thành công
    df_orders = orders[orders["order_status"] == "delivered"].copy()
    
    # Kết nối các bảng lại
    df = items.merge(df_orders[["order_id", "customer_id"]], on="order_id", how="inner")
    df = df.merge(customers[["customer_id", "customer_city", "customer_state"]], on="customer_id", how="inner")
    
    df["customer_city"] = df["customer_city"].astype("string").fillna("unknown").str.title()
    df["customer_state"] = df["customer_state"].astype("string").fillna("unknown").str.upper()

    print("2. TÍnh toán các chỉ số kinh doanh theo từng Thành phố...")
    metrics = df.groupby(["customer_city", "customer_state"], as_index=False).agg(
        total_orders=("order_id", "nunique"),
        total_revenue=("price", "sum"),
        total_freight=("freight_value", "sum")
    )

    print("3. Tính Lợi nhuận đóng góp (Contribution Margin)...")
    # Giá vốn ước lượng = 60% Doanh thu
    metrics["estimated_cost"] = metrics["total_revenue"] * 0.60
    # Lợi nhuận = Doanh thu - Giá vốn - Phí Ship
    metrics["contribution_margin"] = metrics["total_revenue"] - metrics["estimated_cost"] - metrics["total_freight"]
    
    # Tính tỷ lệ
    metrics["margin_ratio"] = (metrics["contribution_margin"] / metrics["total_revenue"]).fillna(0)
    metrics["freight_share"] = (metrics["total_freight"] / metrics["total_revenue"]).fillna(0)

    print("4. Chạy Rule Quyết định Chính sách Vận chuyển...")
    def decide_shipping_policy(row):
        margin = row["margin_ratio"]
        f_share = row["freight_share"]
        
        # Lãi cao (>15%) và Ship rẻ (<20% doanh thu) -> Quá ngon, tung Free Ship để chiếm thị trường
        if margin > 0.15 and f_share < 0.20:
            return "Free Shipping"
        # Vẫn có lãi (>5%) nhưng phí ship đắt -> Không free nổi, chỉ trợ giá một phần (Subsidy)
        elif margin > 0.05:
            return "Subsidy (Hỗ trợ ship)"
        # Lãi lèo tèo hoặc lỗ -> Tăng phí ship để bù lỗ
        else:
            return "Increase Fee (Tăng phí)"

    metrics["shipping_policy"] = metrics.apply(decide_shipping_policy, axis=1)
    
    # Làm tròn số liệu để ghi vào DB
    metrics["total_revenue"] = metrics["total_revenue"].round(2)
    metrics["total_freight"] = metrics["total_freight"].round(2)
    metrics["contribution_margin"] = metrics["contribution_margin"].round(2)
    metrics["margin_ratio"] = metrics["margin_ratio"].round(4)
    metrics["freight_share"] = metrics["freight_share"].round(4)
    metrics["refreshed_at"] = datetime.now(timezone.utc)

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
        conn.execute(text(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_free_ship_city_state
            ON analytics.free_ship_city_metrics (customer_city, customer_state)
            """
        ))
        conn.execute(text(
            """
            CREATE INDEX IF NOT EXISTS idx_free_ship_total_revenue
            ON analytics.free_ship_city_metrics (total_revenue DESC)
            """
        ))
        conn.execute(text("ANALYZE analytics.free_ship_city_metrics"))

def main() -> None:
    try:
        engine = create_engine(get_db_url())
    except Exception as exc:
        print(f"Cannot create DB engine: {exc}", file=sys.stderr)
        sys.exit(1)

    ensure_schema(engine)
    dfs = load_raw_tables(engine)
    
    metrics = build_free_ship_city_metrics(
        customers=dfs["customers"],
        orders=dfs["orders"],
        items=dfs["items"],
    )
    
    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)
    print("Done: analytics.free_ship_city_metrics created successfully.")

if __name__ == "__main__":
    main()