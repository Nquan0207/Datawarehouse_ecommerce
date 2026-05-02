import streamlit as st
from utils import format_money, format_int
import pandas as pd
import os
from sqlalchemy import create_engine

# Mapping đổi tên cột để dùng chung
COLUMN_NAMES = {
    "customer_unique_id": "User Id",
    "sum_order_total": "Sum Order Total",
    "avg_delivery_delay_days": "Average of Delay Days / Order",
    "avg_review_score": "Average Review Score"
}

# Hàm hỗ trợ lấy dữ liệu từ database
def get_data():
    db_url = os.getenv("DATABASE_URL")
    if db_url and db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(db_url)
    return pd.read_sql("SELECT * FROM analytics.customer_voucher_metrics", engine)

def loyal_voucher(df):
    """
    Nhóm khách hàng trung thành:
    - sum_order_total thuộc top 20%
    - avg_review_score thuộc top 20%
    """
    total_users = len(df)
    q_total = df['sum_order_total'].quantile(0.8)
    q_review = df['avg_review_score'].quantile(0.8)
    
    loyal_df = df[
        (df['sum_order_total'] >= q_total) & 
        (df['avg_review_score'] >= q_review)
    ].sort_values('avg_review_score', ascending=False)
    
    target_users = len(loyal_df)

    # Hiển thị badge thống kê
    st.markdown(
        f'<div class="summary-badge">Applied: {format_int(target_users)} / {format_int(total_users)} customers ({target_users/total_users:.1%})</div>', 
        unsafe_allow_html=True
    )
    
    st.subheader(f"List of Loyal Customers")
    
    # Xử lý format bảng hiển thị
    display_df = loyal_df.rename(columns=COLUMN_NAMES)
    display_df = display_df[list(COLUMN_NAMES.values())] # Chỉ giữ lại các cột đã đổi tên (bỏ refreshed_at)
    
    st.dataframe(display_df, use_container_width=True, hide_index=True) # hide_index=True để bỏ cột đánh số

def risk_voucher(df):
    """
    Nhóm khách hàng có rủi ro rời bỏ:
    - sum_order_total thuộc top 20%
    - avg_delivery_delay_days thuộc top 20% (trễ nhất)
    """
    total_users = len(df)
    q_total = df['sum_order_total'].quantile(0.8)
    q_delay = df['avg_delivery_delay_days'].quantile(0.8)
    
    risk_df = df[
        (df['sum_order_total'] >= q_total) & 
        (df['avg_delivery_delay_days'] >= q_delay)
    ].sort_values('avg_delivery_delay_days', ascending=False)
    
    target_users = len(risk_df)

    # Hiển thị badge thống kê
    st.markdown(
        f'<div class="summary-badge">Applied: {format_int(target_users)} / {format_int(total_users)} customers ({target_users/total_users:.1%})</div>', 
        unsafe_allow_html=True
    )
    
    st.subheader(f"List of At-Risk Customers")
    
    # Xử lý format bảng hiển thị
    display_df = risk_df.rename(columns=COLUMN_NAMES)
    display_df = display_df[list(COLUMN_NAMES.values())] # Chỉ giữ lại các cột đã đổi tên (bỏ refreshed_at)
    
    st.dataframe(display_df, use_container_width=True, hide_index=True) # hide_index=True để bỏ cột đánh số

def render():
    st.markdown('<div class="main-title">Voucher Decision on History</div>', unsafe_allow_html=True)
    
    try:
        df = get_data()
    except Exception as e:
        st.error(f"Không thể kết nối dữ liệu: {e}")
        return

    # Lựa chọn luồng voucher
    voucher_type = st.radio(
        "Choose target customer group:",
        ["Loyal Customers", "At-Risk Customers"],
        horizontal=True,
        index=0 
    )

    st.divider()

    if voucher_type == "Loyal Customers":
        loyal_voucher(df)
    else:
        risk_voucher(df)