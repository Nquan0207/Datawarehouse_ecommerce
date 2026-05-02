import streamlit as st
from database import get_customer_policy_state_options, get_customer_policy_city_options, get_customer_policy_metrics
from utils import format_money, format_int

def render():
    st.markdown('<div class="main-title">Voucher Decision on each Order</div>', unsafe_allow_html=True)
    
    if "policy_state" not in st.session_state:
        st.session_state.policy_state = "All"
    if "policy_city" not in st.session_state:
        st.session_state.policy_city = "All"
    if "policy_sort" not in st.session_state:
        st.session_state.policy_sort = "Order Total Value"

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
        "Order Total Value": "order_total",
        "Delivery Delay (Days)": "delivery_delay_days",
        "Review Score": "review_score",
        "Voucher Value": "suggested_voucher_value",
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
        st.error(f"Cannot read `analytics.customer_policy_metrics`. Run `python3 build_customer_policy.py` first.\n\nDetails: {exc}")
        st.stop()

    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown(f'<div class="summary-badge">Orders Checked: {len(policy_df):,}</div>', unsafe_allow_html=True)
    with s2:
        total_voucher = policy_df["suggested_voucher_value"].sum()
        st.markdown(f'<div class="summary-badge" style="color:#d0122c;">Est. Voucher Cost: {format_money(total_voucher)}</div>', unsafe_allow_html=True)
    with s3:
        delayed_orders = len(policy_df[policy_df["delivery_delay_days"] > 0])
        st.markdown(f'<div class="summary-badge">Delayed Orders: {format_int(delayed_orders)}</div>', unsafe_allow_html=True)

    # --- BẮT ĐẦU PHẦN CHỈNH SỬA ---
    # Bỏ các cột order_id, customer_unique_id, customer_state, refreshed_at
    columns_to_drop = ["customer_state", "refreshed_at"]
    display_df = policy_df.drop(columns=columns_to_drop, errors="ignore")

    column_mapping = {
        "order_id": "Order ID",
        "customer_city": "City Name",
        "order_total": "Price of each order",
        "delivery_delay_days": "Delivery Delay (Days)",
        "review_score": "Review Score",
        "suggested_voucher_value": "Voucher Value",
        "is_first_order": "First Order?",
        "policy_action": "Policy Action",
        "suggested_voucher_value": "Suggested Voucher Value"
    }
    display_df = display_df.rename(columns=column_mapping)
    
    # Hiển thị bảng và thêm tham số hide_index=True để ẩn cột ID số thứ tự ở đầu
    st.dataframe(display_df, use_container_width=True, height=560, hide_index=True)
    # --- KẾT THÚC PHẦN CHỈNH SỬA ---