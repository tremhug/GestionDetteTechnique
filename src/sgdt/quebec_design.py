"""Minimal Quebec government design-system styling for Streamlit.

The official design system is implemented mainly as reusable web components.
For Streamlit, this module applies the public visual language: Quebec blue,
high-contrast typography, restrained spacing, and clear action states.
"""

from __future__ import annotations


QUEBEC_BLUE = "#095797"
QUEBEC_DARK_BLUE = "#003C71"
QUEBEC_LIGHT_BLUE = "#E6F0F8"
QUEBEC_TEXT = "#1A1A1A"


def streamlit_css() -> str:
    """Return CSS injected by the Streamlit app."""

    return f"""
    <style>
    :root {{
        --qc-blue: {QUEBEC_BLUE};
        --qc-dark-blue: {QUEBEC_DARK_BLUE};
        --qc-light-blue: {QUEBEC_LIGHT_BLUE};
        --qc-text: {QUEBEC_TEXT};
    }}
    .main .block-container {{
        padding-top: 1.5rem;
        max-width: 1180px;
    }}
    h1, h2, h3, h4, h5, h6 {{
        color: var(--qc-dark-blue);
        font-weight: 700;
    }}
    .sgdt-header {{
        border-left: 8px solid var(--qc-blue);
        background: var(--qc-light-blue);
        padding: 1rem 1.25rem;
        margin-bottom: 1.25rem;
    }}
    .sgdt-header p {{
        color: var(--qc-text);
        margin-bottom: 0;
    }}
    div[data-testid="stMetric"] {{
        border-top: 4px solid var(--qc-blue);
        background: #ffffff;
        padding: 0.75rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.12);
    }}
    .stButton > button {{
        background-color: var(--qc-blue);
        color: #ffffff;
        border-radius: 0;
        border: 2px solid var(--qc-blue);
        font-weight: 700;
    }}
    .stButton > button:hover {{
        background-color: var(--qc-dark-blue);
        color: #ffffff;
        border-color: var(--qc-dark-blue);
    }}
    </style>
    """


QUEBEC_DESIGN_CSS = streamlit_css()
