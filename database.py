from __future__ import annotations
import os
from typing import Optional
import pandas as pd
import streamlit as st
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

@st.cache_resource
def get_engine():
    return create_engine(get_db_url())

def get_category_metrics(city_name: Optional[str] = None, sort_by: str = "total_revenue", ascending: bool = False, is_mainstream_only: bool = False) -> pd.DataFrame:
    allowed_sort = {"total_revenue": "total_revenue", "sold_quantity": "sold_quantity", "avg_review_score": "avg_review_score", "category": "product_category_name_english"}
    sort_column = allowed_sort.get(sort_by, "total_revenue")
    order_direction = "ASC" if ascending else "DESC"

    where_clauses = ["city_source = 'customer'"]
    params: dict[str, object] = {}
    
    if city_name and city_name != "All":
        where_clauses.append("city_name = :city_name")
        params["city_name"] = city_name
        
    if is_mainstream_only:
        where_clauses.append("is_mainstream = true")

    query = text(f"""
        SELECT product_category_name, product_category_name_english, COUNT(DISTINCT product_id) AS product_count, SUM(sold_quantity)::BIGINT AS sold_quantity, SUM(total_revenue) AS total_revenue, SUM(total_profit) AS total_profit, CASE WHEN SUM(review_count) = 0 THEN NULL ELSE SUM(avg_review_score * review_count) / SUM(review_count) END AS avg_review_score, MAX(refreshed_at) AS refreshed_at
        FROM analytics.city_product_metrics
        WHERE {' AND '.join(where_clauses)}
        GROUP BY product_category_name, product_category_name_english
        ORDER BY {sort_column} {order_direction} NULLS LAST, sold_quantity DESC, product_category_name_english ASC
    """)
    return pd.read_sql(query, get_engine(), params=params)

def get_mainstream_city_options() -> list[str]:
    query = text("SELECT DISTINCT city_name FROM analytics.city_product_metrics WHERE city_source = 'customer' AND city_name IS NOT NULL AND city_name <> '' ORDER BY city_name")
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]

def get_customer_policy_state_options() -> list[str]:
    query = text("SELECT DISTINCT customer_state FROM analytics.customer_policy_metrics WHERE customer_state IS NOT NULL AND customer_state <> '' ORDER BY customer_state")
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]

def get_customer_policy_city_options(customer_state: Optional[str]) -> list[str]:
    if customer_state and customer_state != "All":
        query = text("SELECT DISTINCT customer_city FROM analytics.customer_policy_metrics WHERE customer_state = :customer_state AND customer_city IS NOT NULL AND customer_city <> '' ORDER BY customer_city")
        params = {"customer_state": customer_state}
    else:
        query = text("SELECT DISTINCT customer_city FROM analytics.customer_policy_metrics WHERE customer_city IS NOT NULL AND customer_city <> '' ORDER BY customer_city")
        params = {}
    with get_engine().connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row[0] for row in rows]

def get_customer_policy_metrics(customer_state: Optional[str], customer_city: Optional[str], sort_by: str, ascending: bool = False) -> pd.DataFrame:
    allowed_sort = {"order_total": "order_total", "delivery_delay_days": "delivery_delay_days", "review_score": "review_score", "suggested_voucher_value": "suggested_voucher_value"}
    sort_column = allowed_sort.get(sort_by, "order_total")
    direction = "ASC" if ascending else "DESC"

    where = ["1=1"]
    params: dict[str, object] = {}
    if customer_state and customer_state != "All":
        where.append("customer_state = :customer_state")
        params["customer_state"] = customer_state
    if customer_city and customer_city != "All":
        where.append("customer_city = :customer_city")
        params["customer_city"] = customer_city

    query = text(f"""
        SELECT order_id, customer_city, customer_state, order_total, delivery_delay_days, review_score, is_first_order, policy_action, suggested_voucher_value, refreshed_at
        FROM analytics.customer_policy_metrics
        WHERE {' AND '.join(where)}
        ORDER BY {sort_column} {direction} NULLS LAST, order_id ASC
    """)
    return pd.read_sql(query, get_engine(), params=params)

def get_free_ship_state_options() -> list[str]:
    query = text("SELECT DISTINCT customer_state FROM analytics.free_ship_city_metrics WHERE customer_state IS NOT NULL AND customer_state <> '' ORDER BY customer_state")
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]

def get_free_ship_city_options(customer_state: Optional[str]) -> list[str]:
    if customer_state and customer_state != "All":
        query = text("SELECT DISTINCT customer_city FROM analytics.free_ship_city_metrics WHERE customer_state = :customer_state AND customer_city IS NOT NULL AND customer_city <> '' ORDER BY customer_city")
        params = {"customer_state": customer_state}
    else:
        query = text("SELECT DISTINCT customer_city FROM analytics.free_ship_city_metrics WHERE customer_city IS NOT NULL AND customer_city <> '' ORDER BY customer_city")
        params = {}
    with get_engine().connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row[0] for row in rows]

def get_free_ship_metrics(customer_state: Optional[str], customer_city: Optional[str], sort_by: str, ascending: bool = False) -> pd.DataFrame:
    allowed_sort = {"total_revenue": "total_revenue", "contribution_margin": "contribution_margin", "total_orders": "total_orders", "freight_share": "freight_share"}
    sort_column = allowed_sort.get(sort_by, "total_revenue")
    direction = "ASC" if ascending else "DESC"

    where = ["1=1"]
    params: dict[str, object] = {}
    if customer_state and customer_state != "All":
        where.append("customer_state = :customer_state")
        params["customer_state"] = customer_state
    if customer_city and customer_city != "All":
        where.append("customer_city = :customer_city")
        params["customer_city"] = customer_city

    query = text(f"""
        SELECT customer_city, customer_state, total_orders, total_revenue, total_freight, contribution_margin, margin_ratio, freight_share, shipping_policy
        FROM analytics.free_ship_city_metrics
        WHERE {' AND '.join(where)}
        ORDER BY {sort_column} {direction} NULLS LAST, customer_city ASC
    """)
    return pd.read_sql(query, get_engine(), params=params)