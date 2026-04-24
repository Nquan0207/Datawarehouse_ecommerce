import streamlit as st
from database import get_free_ship_state_options, get_free_ship_city_options, get_free_ship_metrics
from utils import format_money, format_int

def render():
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
            st.error(f"Cannot read table. Run `python3 build_free_ship.py` first.\n\nDetails: {exc}")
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
        "Contribution Margin": "contribution_margin",
        "Total Orders": "total_orders",
        "Freight Share Ratio": "freight_share",
    }
    with f3:
        st.selectbox("Sorting", list(free_ship_sort_map.keys()), key="free_ship_sort")

    free_ship_df = get_free_ship_metrics(
        customer_state=st.session_state.free_ship_state,
        customer_city=st.session_state.free_ship_city,
        sort_by=free_ship_sort_map[st.session_state.free_ship_sort],
        ascending=False,
    )

    a1, a2, a3 = st.columns(3)
    with a1:
        st.markdown(f'<div class="summary-badge">Cities Evaluated: {len(free_ship_df):,}</div>', unsafe_allow_html=True)
    with a2:
        free_count = len(free_ship_df[free_ship_df["shipping_policy"] == "Free Shipping"])
        st.markdown(f'<div class="summary-badge" style="color:#0b8a00;">Cities Granted Free Ship: {format_int(free_count)}</div>', unsafe_allow_html=True)
    with a3:
        st.markdown(f'<div class="summary-badge">Total Net Margin: {format_money(free_ship_df["contribution_margin"].sum())}</div>', unsafe_allow_html=True)

    # Bỏ cột customer_state
    display_df = free_ship_df.drop(columns=["customer_state"], errors="ignore")

    column_mapping = {
        "customer_city": "City Name",
        "total_orders": "Sum of Orders",
        "total_revenue": "Total Revenue",
        "total_freight": "Total Freight",
        "contribution_margin": "Contribution Margin",
        "margin_ratio": "Contribution Ratio", 
        "contribution_ratio": "Contribution Ratio", 
        "freight_share": "Freight Share Ratio",
        "shipping_policy": "Shipping Policy"
    }
    display_df = display_df.rename(columns=column_mapping)
    
    # Hiển thị bảng và thêm tham số hide_index=True để ẩn cột ID ở đầu
    st.dataframe(display_df, use_container_width=True, height=560, hide_index=True)