import streamlit as st
from utils import get_custom_css
# Thêm customer_voucher vào danh sách import từ tabs
from tabs import mainstream_products, customer_policy, customer_voucher, free_ship_managing

# 1. Cấu hình trang
st.set_page_config(
    page_title="E-commerce Analytics Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 2. Inject CSS dùng chung
st.markdown(get_custom_css(), unsafe_allow_html=True)

# 3. Setup Sidebar
with st.sidebar:
    st.markdown('<div class="brand-text" style="font-size: 20px; margin-bottom: 0px; white-space: nowrap;">Olist E-commerce</div>', unsafe_allow_html=True)
    st.markdown('<div class="brand-text" style="font-size: 16px; white-space: nowrap;">Analytics Dashboard</div>', unsafe_allow_html=True)
    
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Mainstream Products"
        
    st.radio(
        "Menu",
        # Thêm "Customer Voucher" vào đây
        ["Mainstream Products", "Voucher on Order", "Voucher on History", "Free Ship Managing"],
        key="active_page",
    )

    st.markdown('<div class="side-section-title"><a href="https://github.com/Nquan0207/Datawarehouse_ecommerce" target="_blank">GitHub</a></div>', unsafe_allow_html=True)
    
# 4. Điều hướng Tab
if st.session_state.active_page == "Mainstream Products":
    mainstream_products.render()
elif st.session_state.active_page == "Voucher on Order":
    customer_policy.render()
elif st.session_state.active_page == "Voucher on History":
    customer_voucher.render()
elif st.session_state.active_page == "Free Ship Managing":
    free_ship_managing.render()