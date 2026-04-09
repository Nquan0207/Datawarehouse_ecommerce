from __future__ import annotations

import os
from typing import Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()


st.set_page_config(
    page_title="Mainstream Products Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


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


def get_category_metrics(
    city_name: Optional[str] = None,
    sort_by: str = "total_revenue",
    ascending: bool = False,
) -> pd.DataFrame:
    allowed_sort = {
        "total_revenue": "total_revenue",
        "sold_quantity": "sold_quantity",
        "avg_review_score": "avg_review_score",
        "category": "product_category_name_english",
    }
    sort_column = allowed_sort.get(sort_by, "total_revenue")
    order_direction = "ASC" if ascending else "DESC"

    where_clauses = ["city_source = 'customer'"]
    params: dict[str, object] = {}
    if city_name and city_name != "All":
        where_clauses.append("city_name = :city_name")
        params["city_name"] = city_name

    query = text(
        f"""
        SELECT
            product_category_name,
            product_category_name_english,
            COUNT(*) AS product_count,
            SUM(sold_quantity)::BIGINT AS sold_quantity,
            CASE
                WHEN SUM(sold_quantity) = 0 THEN NULL
                ELSE SUM(avg_price * sold_quantity) / SUM(sold_quantity)
            END AS avg_price,
            CASE
                WHEN SUM(sold_quantity) = 0 THEN NULL
                ELSE SUM(avg_freight_value * sold_quantity) / SUM(sold_quantity)
            END AS avg_freight_value,
            CASE
                WHEN SUM(sold_quantity) = 0 THEN NULL
                ELSE (SUM(avg_price * sold_quantity) / SUM(sold_quantity))
                   + (SUM(avg_freight_value * sold_quantity) / SUM(sold_quantity))
            END AS total_revenue,
            CASE
                WHEN SUM(CASE WHEN avg_review_score IS NOT NULL THEN sold_quantity ELSE 0 END) = 0
                THEN NULL
                ELSE SUM(avg_review_score * sold_quantity)
                   / SUM(CASE WHEN avg_review_score IS NOT NULL THEN sold_quantity ELSE 0 END)
            END AS avg_review_score,
            MAX(refreshed_at) AS refreshed_at
        FROM analytics.city_product_metrics
        WHERE {' AND '.join(where_clauses)}
        GROUP BY product_category_name, product_category_name_english
        ORDER BY
            {sort_column} {order_direction} NULLS LAST,
            sold_quantity DESC,
            product_category_name_english ASC
        """
    )
    return pd.read_sql(query, get_engine(), params=params)


def get_mainstream_city_options() -> list[str]:
    query = text(
        """
        SELECT DISTINCT city_name
        FROM analytics.city_product_metrics
        WHERE city_source = 'customer'
          AND city_name IS NOT NULL
          AND city_name <> ''
        ORDER BY city_name
        """
    )
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]


def get_customer_policy_state_options() -> list[str]:
    query = text(
        """
        SELECT DISTINCT customer_state
        FROM analytics.customer_policy_metrics
        WHERE customer_state IS NOT NULL AND customer_state <> ''
        ORDER BY customer_state
        """
    )
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]


def get_customer_policy_city_options(customer_state: Optional[str]) -> list[str]:
    if customer_state and customer_state != "All":
        query = text(
            """
            SELECT DISTINCT customer_city
            FROM analytics.customer_policy_metrics
            WHERE customer_state = :customer_state
              AND customer_city IS NOT NULL AND customer_city <> ''
            ORDER BY customer_city
            """
        )
        params = {"customer_state": customer_state}
    else:
        query = text(
            """
            SELECT DISTINCT customer_city
            FROM analytics.customer_policy_metrics
            WHERE customer_city IS NOT NULL AND customer_city <> ''
            ORDER BY customer_city
            """
        )
        params = {}
    with get_engine().connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row[0] for row in rows]


def get_customer_policy_metrics(
    customer_state: Optional[str],
    customer_city: Optional[str],
    sort_by: str,
    ascending: bool = False,
) -> pd.DataFrame:
    allowed_sort = {
        "total_order_value": "total_order_value",
        "total_orders": "total_orders",
        "total_delivery_time_hours": "total_delivery_time_hours",
        "delivered_orders_count": "delivered_orders_count",
        "customer_unique_id": "customer_unique_id",
    }
    sort_column = allowed_sort.get(sort_by, "total_order_value")
    direction = "ASC" if ascending else "DESC"

    where = ["1=1"]
    params: dict[str, object] = {}
    if customer_state and customer_state != "All":
        where.append("customer_state = :customer_state")
        params["customer_state"] = customer_state
    if customer_city and customer_city != "All":
        where.append("customer_city = :customer_city")
        params["customer_city"] = customer_city

    query = text(
        f"""
        SELECT
            customer_unique_id,
            customer_city,
            customer_state,
            total_orders,
            total_order_value,
            total_delivery_time_hours,
            delivered_orders_count,
            refreshed_at
        FROM analytics.customer_policy_metrics
        WHERE {' AND '.join(where)}
        ORDER BY {sort_column} {direction} NULLS LAST, customer_unique_id ASC
        """
    )
    return pd.read_sql(query, get_engine(), params=params)


def get_free_ship_state_options() -> list[str]:
    query = text(
        """
        SELECT DISTINCT customer_state
        FROM analytics.free_ship_city_metrics
        WHERE customer_state IS NOT NULL AND customer_state <> ''
        ORDER BY customer_state
        """
    )
    with get_engine().connect() as conn:
        rows = conn.execute(query).fetchall()
    return [row[0] for row in rows]


def get_free_ship_city_options(customer_state: Optional[str]) -> list[str]:
    if customer_state and customer_state != "All":
        query = text(
            """
            SELECT DISTINCT customer_city
            FROM analytics.free_ship_city_metrics
            WHERE customer_state = :customer_state
              AND customer_city IS NOT NULL AND customer_city <> ''
            ORDER BY customer_city
            """
        )
        params = {"customer_state": customer_state}
    else:
        query = text(
            """
            SELECT DISTINCT customer_city
            FROM analytics.free_ship_city_metrics
            WHERE customer_city IS NOT NULL AND customer_city <> ''
            ORDER BY customer_city
            """
        )
        params = {}

    with get_engine().connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row[0] for row in rows]


def get_free_ship_metrics(
    customer_state: Optional[str],
    customer_city: Optional[str],
    sort_by: str,
    ascending: bool = False,
) -> pd.DataFrame:
    allowed_sort = {
        "total_revenue": "total_revenue",
        "total_orders": "total_orders",
        "total_customers": "total_customers",
        "customer_city": "customer_city",
    }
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

    query = text(
        f"""
        SELECT
            customer_city,
            customer_state,
            total_customers,
            total_orders,
            total_revenue,
            refreshed_at
        FROM analytics.free_ship_city_metrics
        WHERE {' AND '.join(where)}
        ORDER BY {sort_column} {direction} NULLS LAST, customer_city ASC, customer_state ASC
        """
    )
    return pd.read_sql(query, get_engine(), params=params)


def format_money(x) -> str:
    if pd.isna(x):
        return "-"
    return f"${x:,.2f}"


def format_score(x) -> str:
    if pd.isna(x):
        return "No review"
    return f"{x:.1f}/5.0"


def format_int(x) -> str:
    if pd.isna(x):
        return "-"
    return f"{int(x):,}"


def format_hours(x) -> str:
    if pd.isna(x):
        return "-"
    return f"{x:,.1f} h"


def normalize_label(value: str) -> str:
    if not value or value == "unknown":
        return "Unknown"
    return value.replace("_", " ").title()


st.markdown(
    """
    <style>
    .main-title { font-size: 2.2rem; font-weight: 800; margin-bottom: 1rem; }
    .brand-text { font-size: 2rem; font-weight: 900; color: #d0122c; letter-spacing: 0.35rem; margin-bottom: 1rem; }
    .side-section-title { margin-top: 1.2rem; margin-bottom: 0.6rem; font-weight: 700; color: #7a7a7a; }
    .side-link { color: #555555; margin: 0.65rem 0; }
    .user-card { margin-top: 1.2rem; border-top: 1px solid #e6e6e6; padding-top: 0.9rem; }
    .mini-note { color: #666666; margin: 0.4rem 0 1rem 0; }
    .summary-badge { background: #f3f4f6; border: 1px solid #e5e7eb; border-radius: 0.65rem; padding: 0.6rem 0.8rem; margin-bottom: 0.8rem; font-weight: 600; color: #4a4a4a; }
    .product-card { border: 1px solid #ececec; border-radius: 1rem; margin-bottom: 1rem; background: #fafafa; }
    .product-title { font-size: 2rem; font-weight: 700; color: #6f6f6f; line-height: 1.1; margin-bottom: 0.35rem; }
    .product-subtitle { font-size: 1.15rem; color: #8a8a8a; font-weight: 600; margin-bottom: 0.4rem; }
    .metric-line { font-size: 1.35rem; line-height: 1.8; color: #505050; font-weight: 500; margin-top: 0.55rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


with st.sidebar:
    st.markdown('<div class="brand-text">TESLA</div>', unsafe_allow_html=True)
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Mainstream Products"
    st.radio(
        "Menu",
        ["Mainstream Products", "Customer Policy", "Free Ship Managing"],
        key="active_page",
    )

    st.markdown('<div class="side-section-title">Support</div>', unsafe_allow_html=True)
    st.markdown('<div class="side-link">💡&nbsp;&nbsp;Get Started</div>', unsafe_allow_html=True)
    st.markdown('<div class="side-link">⚙️&nbsp;&nbsp;Settings</div>', unsafe_allow_html=True)

    st.markdown(
        """
        <div class="user-card">
            <div style="font-weight:800; font-size:1.05rem;">Sam Wheeler</div>
            <div style="color:#909090;">samwheeler@example.com</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


if st.session_state.active_page == "Mainstream Products":
    st.markdown('<div class="main-title">Mainstream Products</div>', unsafe_allow_html=True)

    sort_col, city_col, _ = st.columns([1, 1, 2])
    if "mainstream_city" not in st.session_state:
        st.session_state.mainstream_city = "All"
    if "sort_label" not in st.session_state:
        st.session_state.sort_label = "Total Revenue"

    sort_mapping = {
        "Total Revenue": "total_revenue",
        "Sold Quantity": "sold_quantity",
        "Average Review Score": "avg_review_score",
        "Category": "category",
    }
    with sort_col:
        st.selectbox("Sorting", list(sort_mapping.keys()), key="sort_label")
    with city_col:
        mainstream_cities = ["All"] + get_mainstream_city_options()
        if st.session_state.mainstream_city not in mainstream_cities:
            st.session_state.mainstream_city = "All"
        st.selectbox("City", mainstream_cities, key="mainstream_city")

    products_df = get_category_metrics(
        city_name=st.session_state.mainstream_city,
        sort_by=sort_mapping[st.session_state.sort_label],
        ascending=False,
    )

    st.markdown(
        f"""
        <div class="mini-note">
            Data source: <b>analytics.city_product_metrics</b>.
            Current flow: <b>customer</b> → <b>{st.session_state.mainstream_city}</b>
        </div>
        """,
        unsafe_allow_html=True,
    )

    summary1, summary2, summary3 = st.columns(3)
    with summary1:
        st.markdown(f'<div class="summary-badge">Rows: {len(products_df):,}</div>', unsafe_allow_html=True)
    with summary2:
        v = format_money(products_df["total_revenue"].max()) if not products_df.empty else "-"
        st.markdown(f'<div class="summary-badge">Top Revenue: {v}</div>', unsafe_allow_html=True)
    with summary3:
        v = format_score(products_df["avg_review_score"].mean()) if not products_df.empty else "-"
        st.markdown(f'<div class="summary-badge">Avg Score: {v}</div>', unsafe_allow_html=True)

    if products_df.empty:
        st.info("No products found for the selected filters.")
    else:
        for _, row in products_df.iterrows():
            st.markdown(
                f"""
                <div class="product-card" style="padding: 1.8rem;">
                    <div style="display:flex; gap:2rem; align-items:flex-start;">
                        <div style="flex:1;">
                            <div class="product-title">{normalize_label(row["product_category_name_english"])}</div>
                            <div class="product-subtitle">Summary ({format_int(row["product_count"])} products)</div>
                        </div>
                        <div style="flex:1; padding-top: 0.7rem;">
                            <div class="metric-line"><b>Total Revenue:</b> {format_money(row["total_revenue"])}</div>
                            <div class="metric-line"><b>Sold Quantity:</b> {format_int(row["sold_quantity"])}</div>
                            <div class="metric-line"><b>Average Review Score:</b> {format_score(row["avg_review_score"])}</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
elif st.session_state.active_page == "Customer Policy":
    st.markdown('<div class="main-title">Customer Policy</div>', unsafe_allow_html=True)
    if "policy_state" not in st.session_state:
        st.session_state.policy_state = "All"
    if "policy_city" not in st.session_state:
        st.session_state.policy_city = "All"
    if "policy_sort" not in st.session_state:
        st.session_state.policy_sort = "Total Order Value"

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        state_options = ["All"] + get_customer_policy_state_options()
        if st.session_state.policy_state not in state_options:
            st.session_state.policy_state = "All"
        st.selectbox("State", state_options, key="policy_state")
    with c2:
        city_options = ["All"] + get_customer_policy_city_options(st.session_state.policy_state)
        if st.session_state.policy_city not in city_options:
            st.session_state.policy_city = "All"
        st.selectbox("Customer City", city_options, key="policy_city")
    policy_sort_map = {
        "Total Order Value": "total_order_value",
        "Total Orders": "total_orders",
        "Total Delivery Time (Hours)": "total_delivery_time_hours",
        "Delivered Orders Count": "delivered_orders_count",
        "Customer Unique ID": "customer_unique_id",
    }
    with c3:
        st.selectbox("Sorting", list(policy_sort_map.keys()), key="policy_sort")

    try:
        policy_df = get_customer_policy_metrics(
            customer_state=st.session_state.policy_state,
            customer_city=st.session_state.policy_city,
            sort_by=policy_sort_map[st.session_state.policy_sort],
            ascending=False,
        )
    except Exception as exc:
        st.error(
            "Cannot read `analytics.customer_policy_metrics`. Run `python3 build_customer_policy.py` first."
            f"\n\nDetails: {exc}"
        )
        st.stop()

    st.markdown(
        f"""
        <div class="mini-note">
            Data source: <b>analytics.customer_policy_metrics</b>.
            Current filter: <b>{st.session_state.policy_state}</b> → <b>{st.session_state.policy_city}</b>
        </div>
        """,
        unsafe_allow_html=True,
    )

    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown(f'<div class="summary-badge">Users: {len(policy_df):,}</div>', unsafe_allow_html=True)
    with s2:
        st.markdown(
            f'<div class="summary-badge">Total Order Value: {format_money(policy_df["total_order_value"].sum())}</div>',
            unsafe_allow_html=True,
        )
    with s3:
        st.markdown(
            f'<div class="summary-badge">Total Delivery Time: {format_hours(policy_df["total_delivery_time_hours"].sum())}</div>',
            unsafe_allow_html=True,
        )

    st.dataframe(policy_df, use_container_width=True, height=560)
else:
    st.markdown('<div class="main-title">Free Ship Managing</div>', unsafe_allow_html=True)

    if "free_ship_state" not in st.session_state:
        st.session_state.free_ship_state = "All"
    if "free_ship_city" not in st.session_state:
        st.session_state.free_ship_city = "All"
    if "free_ship_sort" not in st.session_state:
        st.session_state.free_ship_sort = "Total Revenue"

    f1, f2, f3 = st.columns([1, 1, 1])
    with f1:
        try:
            state_options = ["All"] + get_free_ship_state_options()
        except Exception as exc:
            st.error(
                "Cannot read `analytics.free_ship_city_metrics`. "
                "Run `python3 build_free_ship.py` first.\n\n"
                f"Details: {exc}"
            )
            st.stop()
        if st.session_state.free_ship_state not in state_options:
            st.session_state.free_ship_state = "All"
        st.selectbox("State", state_options, key="free_ship_state")

    with f2:
        city_options = ["All"] + get_free_ship_city_options(st.session_state.free_ship_state)
        if st.session_state.free_ship_city not in city_options:
            st.session_state.free_ship_city = "All"
        st.selectbox("City", city_options, key="free_ship_city")

    free_ship_sort_map = {
        "Total Revenue": "total_revenue",
        "Total Orders": "total_orders",
        "Total Customers": "total_customers",
        "City": "customer_city",
    }
    with f3:
        st.selectbox("Sorting", list(free_ship_sort_map.keys()), key="free_ship_sort")

    free_ship_df = get_free_ship_metrics(
        customer_state=st.session_state.free_ship_state,
        customer_city=st.session_state.free_ship_city,
        sort_by=free_ship_sort_map[st.session_state.free_ship_sort],
        ascending=False,
    )

    st.markdown(
        f"""
        <div class="mini-note">
            Data source: <b>analytics.free_ship_city_metrics</b>.
            Current filter: <b>{st.session_state.free_ship_state}</b> → <b>{st.session_state.free_ship_city}</b>
        </div>
        """,
        unsafe_allow_html=True,
    )

    a1, a2, a3 = st.columns(3)
    with a1:
        st.markdown(f'<div class="summary-badge">City-State Rows: {len(free_ship_df):,}</div>', unsafe_allow_html=True)
    with a2:
        st.markdown(
            f'<div class="summary-badge">Total Customers: {format_int(free_ship_df["total_customers"].sum())}</div>',
            unsafe_allow_html=True,
        )
    with a3:
        st.markdown(
            f'<div class="summary-badge">Total Revenue: {format_money(free_ship_df["total_revenue"].sum())}</div>',
            unsafe_allow_html=True,
        )

    st.dataframe(free_ship_df, use_container_width=True, height=560)
