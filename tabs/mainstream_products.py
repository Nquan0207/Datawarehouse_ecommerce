import streamlit as st
from database import get_category_metrics, get_mainstream_city_options
from utils import format_money, format_score, format_int, normalize_label

def render():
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
        is_mainstream_only=False,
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
                            <div class="metric-line" style="color: #0b8a00;"><b>Total Profit:</b> {format_money(row["total_profit"])}</div>
                            <div class="metric-line"><b>Sold Quantity:</b> {format_int(row["sold_quantity"])}</div>
                            <div class="metric-line"><b>Average Review Score:</b> {format_score(row["avg_review_score"])}</div>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True
            )