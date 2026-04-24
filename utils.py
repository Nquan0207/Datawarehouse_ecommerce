import pandas as pd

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

def get_custom_css():
    return """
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
    """