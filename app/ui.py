import base64
from pathlib import Path

import streamlit as st

ASSETS_DIR = Path(__file__).parent / "assets"
FAVICON_PATH = ASSETS_DIR / "favicon.png"
ICON_PATH = ASSETS_DIR / "icon.svg"

_ICON_B64 = base64.b64encode(ICON_PATH.read_bytes()).decode("ascii")


def inject_sidebar_logo():
    """Pin the registry logo to the top of the sidebar, above the nav/filters."""
    st.markdown("""
    <style>
    [data-testid="stSidebarHeader"]::before {
        content: "";
        display: block;
        width: 36px;
        height: 36px;
        margin: 4px 0 4px 4px;
        background-image: url("data:image/svg+xml;base64, """ + _ICON_B64 + """");
        background-repeat: no-repeat;
        background-size: contain;
    }
    [data-testid="stSidebarCollapseButton"] {
        display: none;
    }
    </style>
    """, unsafe_allow_html=True)
