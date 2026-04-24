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
    st.markdown('<div class="brand-text">TESLA</div>', unsafe_allow_html=True)
    
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Mainstream Products"
        
    st.radio(
        "Menu",
        # Thêm "Customer Voucher" vào đây
        ["Mainstream Products", "Customer Policy", "Customer Voucher", "Free Ship Managing"],
        key="active_page",
    )

    st.markdown('<div class="side-section-title"><a href="https://github.com/Nquan0207/Datawarehouse_ecommerce" target="_blank">GitHub</a></div>', unsafe_allow_html=True)
    
# 4. Điều hướng Tab
if st.session_state.active_page == "Mainstream Products":
    mainstream_products.render()
elif st.session_state.active_page == "Customer Policy":
    customer_policy.render()
elif st.session_state.active_page == "Customer Voucher":
    # Thêm dòng điều hướng cho tab mới
    customer_voucher.render()
elif st.session_state.active_page == "Free Ship Managing":
    free_ship_managing.render()