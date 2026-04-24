from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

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


def normalize_text(series: pd.Series, unknown: str = "unknown") -> pd.Series:
    s = series.astype("string").fillna("").str.strip().str.lower()
    s = s.mask(s == "", unknown)
    return s


def ensure_schema(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS analytics"))


def load_raw_tables(engine) -> dict[str, pd.DataFrame]:
    print("Loading raw tables into pandas...")

    tables = {
        "order_items": "raw.olist_order_items_dataset",
        "orders": "raw.olist_orders_dataset",
        "customers": "raw.olist_customers_dataset",
        "sellers": "raw.olist_sellers_dataset",
        "products": "raw.olist_products_dataset",
        "category_translation": "raw.product_category_name_translation",
        "reviews": "raw.olist_order_reviews_dataset",
    }

    dfs = {}
    for key, table_name in tables.items():
        print(f"  -> {table_name}")
        dfs[key] = pd.read_sql(f"SELECT * FROM {table_name}", engine)

    return dfs


def build_review_per_order(reviews: pd.DataFrame) -> pd.DataFrame:
    """
    Mỗi order chỉ đóng góp 1 review_score.
    Nếu 1 order có nhiều review rows thì lấy trung bình trước.
    """
    review_per_order = (
        reviews.groupby("order_id", as_index=False)["review_score"]
        .mean()
        .rename(columns={"review_score": "order_review_score"})
    )
    return review_per_order


def build_customer_side(
    order_items: pd.DataFrame,
    orders: pd.DataFrame,
    customers: pd.DataFrame,
    products: pd.DataFrame,
    category_translation: pd.DataFrame,
    review_per_order: pd.DataFrame,
) -> pd.DataFrame:
    df = order_items.merge(
        orders[["order_id", "customer_id"]],
        on="order_id",
        how="inner",
    )

    df = df.merge(
        customers[["customer_id", "customer_city"]],
        on="customer_id",
        how="inner",
    )

    df = df.merge(
        products[["product_id", "product_category_name"]],
        on="product_id",
        how="left",
    )

    df = df.merge(
        category_translation[
            ["product_category_name", "product_category_name_english"]
        ],
        on="product_category_name",
        how="left",
    )

    df = df.merge(
        review_per_order,
        on="order_id",
        how="left",
    )

    df["city_source"] = "customer"
    df["city_name"] = normalize_text(df["customer_city"])
    df["product_category_name"] = normalize_text(df["product_category_name"])
    df["product_category_name_english"] = normalize_text(
        df["product_category_name_english"]
    )

    # 1. Ước lượng chi phí (Giả sử Cost = 60% Price)
    df["estimated_cost"] = df["price"] * 0.60
    
    # 2. Tính Profit Proxy cho từng item
    df["profit_proxy"] = df["price"] - df["estimated_cost"] - df["freight_value"]
    
    # 3. Chuẩn bị số liệu cho Weighted Review (Trọng số = price)
    df["review_weight"] = df["price"].where(df["order_review_score"].notna(), 0)
    df["weighted_review_score"] = df["order_review_score"] * df["review_weight"]

    # TRẢ VỀ THÊM CÁC CỘT VỪA TẠO
    return df[
        [
            "city_source",
            "city_name",
            "product_category_name",
            "product_category_name_english",
            "product_id",
            "order_id",
            "price",
            "freight_value",
            "order_review_score",
            "profit_proxy",             # Cột mới
            "review_weight",            # Cột mới
            "weighted_review_score",    # Cột mới
        ]
    ].copy()


def build_seller_side(
    order_items: pd.DataFrame,
    sellers: pd.DataFrame,
    products: pd.DataFrame,
    category_translation: pd.DataFrame,
    review_per_order: pd.DataFrame,
) -> pd.DataFrame:
    df = order_items.merge(
        sellers[["seller_id", "seller_city"]],
        on="seller_id",
        how="inner",
    )

    df = df.merge(
        products[["product_id", "product_category_name"]],
        on="product_id",
        how="left",
    )

    df = df.merge(
        category_translation[
            ["product_category_name", "product_category_name_english"]
        ],
        on="product_category_name",
        how="left",
    )

    df = df.merge(
        review_per_order,
        on="order_id",
        how="left",
    )

    df["city_source"] = "seller"
    df["city_name"] = normalize_text(df["seller_city"])
    df["product_category_name"] = normalize_text(df["product_category_name"])
    df["product_category_name_english"] = normalize_text(
        df["product_category_name_english"]
    )

    # 1. Ước lượng chi phí (Giả sử Cost = 60% Price)
    df["estimated_cost"] = df["price"] * 0.60
    
    # 2. Tính Profit Proxy cho từng item
    df["profit_proxy"] = df["price"] - df["estimated_cost"] - df["freight_value"]
    
    # 3. Chuẩn bị số liệu cho Weighted Review (Trọng số = price)
    df["review_weight"] = df["price"].where(df["order_review_score"].notna(), 0)
    df["weighted_review_score"] = df["order_review_score"] * df["review_weight"]

    # TRẢ VỀ THÊM CÁC CỘT VỪA TẠO
    return df[
        [
            "city_source",
            "city_name",
            "product_category_name",
            "product_category_name_english",
            "product_id",
            "order_id",
            "price",
            "freight_value",
            "order_review_score",
            "profit_proxy",             # Cột mới
            "review_weight",            # Cột mới
            "weighted_review_score",    # Cột mới
        ]
    ].copy()


def build_metrics(unioned: pd.DataFrame) -> pd.DataFrame:
    dims = [
        "city_source",
        "city_name",
        "product_category_name",
        "product_category_name_english",
        "product_id",
    ]

    print("Building sales & review metrics...")
    # Tính tổng trực tiếp mọi thứ trong 1 lệnh
    metrics = unioned.groupby(dims, as_index=False).agg(
        sold_quantity=("product_id", "size"),
        total_revenue=("price", "sum"),
        total_profit=("profit_proxy", "sum"),
        review_count=("order_review_score", "count"),
        sum_weighted_score=("weighted_review_score", "sum"),
        sum_review_weight=("review_weight", "sum")
    )

    # Tính Weighted Average Review Score
    metrics["avg_review_score"] = (metrics["sum_weighted_score"] / metrics["sum_review_weight"]).fillna(0).round(2)
    metrics["avg_review_score"] = metrics["avg_review_score"].replace(0, pd.NA)

    print("Ranking products to find mainstream...")
    # Xếp hạng trong nội bộ từng thành phố
    metrics["rank_qty"] = metrics.groupby("city_name")["sold_quantity"].rank(method="min", ascending=False)
    metrics["rank_revenue"] = metrics.groupby("city_name")["total_revenue"].rank(method="min", ascending=False)
    metrics["rank_profit"] = metrics.groupby("city_name")["total_profit"].rank(method="min", ascending=False)

    # Điều kiện sản phẩm chủ đạo: 
    # Top 5 số lượng VÀ (Top 10 doanh thu HOẶC Top 10 lợi nhuận) VÀ (điểm >= 3.8 với ít nhất 10 lượt đánh giá)
    cond_qty = metrics["rank_qty"] <= 5
    cond_financial = (metrics["rank_revenue"] <= 10) | (metrics["rank_profit"] <= 10)
    cond_quality = (metrics["avg_review_score"] >= 3.8) & (metrics["review_count"] >= 10)

    # Tạo cột đánh dấu True/False
    metrics["is_mainstream"] = cond_qty & cond_financial & cond_quality
    
    # Dọn dẹp cột rác và format lại
    metrics = metrics.drop(columns=["sum_weighted_score", "sum_review_weight", "rank_qty", "rank_revenue", "rank_profit"])
    
    numeric_cols = ["total_revenue", "total_profit"]
    for col in numeric_cols:
        if col in metrics.columns:
            metrics[col] = metrics[col].round(4)

    metrics["refreshed_at"] = datetime.now(timezone.utc)

    return metrics


def write_metrics(engine, metrics: pd.DataFrame) -> None:
    print("Writing analytics.city_product_metrics ...")

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS analytics.city_product_metrics"))

    metrics.to_sql(
        "city_product_metrics",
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
                CREATE INDEX IF NOT EXISTS idx_city_product_metrics_city
                ON analytics.city_product_metrics (city_source, city_name)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_city_product_metrics_city_category
                ON analytics.city_product_metrics (
                    city_source,
                    city_name,
                    product_category_name_english
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_city_product_metrics_product
                ON analytics.city_product_metrics (product_id)
                """
            )
        )
        conn.execute(text("ANALYZE analytics.city_product_metrics"))


def main() -> None:
    try:
        engine = create_engine(get_db_url())
    except Exception as e:
        print(f"Cannot create DB engine: {e}", file=sys.stderr)
        sys.exit(1)

    ensure_schema(engine)

    dfs = load_raw_tables(engine)

    review_per_order = build_review_per_order(dfs["reviews"])

    customer_side = build_customer_side(
        order_items=dfs["order_items"],
        orders=dfs["orders"],
        customers=dfs["customers"],
        products=dfs["products"],
        category_translation=dfs["category_translation"],
        review_per_order=review_per_order,
    )

    seller_side = build_seller_side(
        order_items=dfs["order_items"],
        sellers=dfs["sellers"],
        products=dfs["products"],
        category_translation=dfs["category_translation"],
        review_per_order=review_per_order,
    )

    print("Union customer + seller views...")
    unioned = pd.concat([customer_side, seller_side], ignore_index=True)

    metrics = build_metrics(unioned)

    print(f"Final rows: {len(metrics):,}")
    write_metrics(engine, metrics)

    print("Done: analytics.city_product_metrics created successfully.")


if __name__ == "__main__":
    main()