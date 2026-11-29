"""Presentation-only Streamlit theme for the dedicated USR-DR164 dashboard.

No meter, database, networking or collector logic belongs in this module.
"""
import streamlit as st


CSS = """
<style>
:root {
  --dash-bg: #0a1424;
  --dash-side: #101e30;
  --dash-panel: #14243a;
  --dash-panel-raised: #192b43;
  --dash-border: #2a405b;
  --dash-text: #eef5ff;
  --dash-muted: #acc0d9;
  --dash-accent: #35d0bc;
}
html, body, [data-testid="stAppViewContainer"], .stApp {
  background-color: var(--dash-bg) !important;
  color: var(--dash-text) !important;
}
[data-testid="stHeader"] {
  background-color: var(--dash-bg) !important;
  border-bottom: 1px solid rgba(180,205,232,.08);
}
[data-testid="stAppViewBlockContainer"], .block-container {
  max-width: 1440px !important;
  padding-top: 2.15rem !important;
  padding-bottom: 3.5rem !important;
}
[data-testid="stSidebar"] {
  background: var(--dash-side) !important;
  border-right: 1px solid var(--dash-border);
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] small,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
  color: #c5d5e8 !important;
}
[data-testid="stSidebar"] [role="radiogroup"] {
  gap: .3rem !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label {
  border: 1px solid transparent !important;
  padding: .62rem .72rem !important;
  border-radius: 11px !important;
  background: transparent;
  transition: background .12s ease, border-color .12s ease;
  margin-bottom: .08rem;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {
  background: #1b3049 !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background: #1b3d48 !important;
  border-color: #2d817e !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
  color: #f0fffc !important;
  font-weight: 650 !important;
}
[data-testid="stSidebar"] [data-testid="stExpander"] {
  background: #15283e !important;
  border: 1px solid #2a405b;
  border-radius: 10px;
}
[data-testid="stSidebar"] pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: .72rem;
}
[data-testid="stSidebar"] [data-testid="stAlert"] {
  background: #2e281b !important;
  border: 1px solid #66552e !important;
}
[data-testid="stSidebar"] [data-testid="stAlert"] p {
  color: #f7df9d !important;
}
[data-testid="stDeployButton"] { display: none !important; }
#MainMenu, footer { visibility: hidden; }
h1, h2, h3, h4, [data-testid="stHeadingWithActionElements"] {
  color: var(--dash-text) !important;
}
h2 {
  font-size: 1.52rem !important;
  font-weight: 680 !important;
  letter-spacing: -.025em;
}
h3 {
  font-size: 1.2rem !important;
  font-weight: 640 !important;
}
[data-testid="stCaptionContainer"] {
  color: var(--dash-muted) !important;
}
[data-testid="stMetric"] {
  background: linear-gradient(145deg, #182a42, #112137) !important;
  border: 1px solid var(--dash-border) !important;
  border-radius: 15px !important;
  padding: 1.05rem 1.15rem !important;
  min-height: 128px;
  box-shadow: 0 8px 24px rgba(0,0,0,.08);
}
[data-testid="stMetric"] [data-testid="stMetricLabel"] p {
  color: var(--dash-muted) !important;
  font-size: .85rem !important;
  font-weight: 550 !important;
}
[data-testid="stMetric"] [data-testid="stMetricValue"] {
  color: #f6fbff !important;
  font-weight: 700 !important;
}
[data-testid="stForm"] {
  border: 1px solid var(--dash-border) !important;
  border-radius: 15px !important;
  background: #111e31 !important;
  padding: 1rem !important;
}
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid var(--dash-border);
}
[data-testid="stAlert"] { border-radius: 12px !important; }
[data-testid="stButton"] button[kind="primary"],
[data-testid="stFormSubmitButton"] button[kind="primary"] {
  border-radius: 10px;
  font-weight: 650;
}
[data-testid="stHorizontalBlock"] { row-gap: 1rem; }
hr { border-color: var(--dash-border) !important; }
.nav-brand {
  border: 1px solid #2b485a;
  background: linear-gradient(135deg,#1b3348 0%,#13273c 100%);
  padding: 17px 16px 16px;
  border-radius: 14px;
  margin: .3rem 0 1.45rem;
}
.nav-brand__mark {
  display: inline-block;
  width: 9px; height: 9px;
  border-radius: 50%;
  background: var(--dash-accent);
  box-shadow: 0 0 0 5px rgba(53,208,188,.12);
  margin-right: 8px;
}
.nav-brand__name {
  color: #f5faff;
  font-weight: 760;
  font-size: 1.13rem;
  letter-spacing: .02em;
}
.nav-brand__detail {
  margin-top: 7px;
  color: #aec3d8;
  font-size: .81rem;
  line-height: 1.35;
}
.dash-hero {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1.4rem;
  border-radius: 18px;
  border: 1px solid #2a4259;
  background: linear-gradient(116deg, #162d41 0%, #101f33 58%, #102c36 100%);
  padding: 27px 31px;
  margin-bottom: 1.4rem;
}
.dash-eyebrow {
  color: #64e3cc;
  font-size: .74rem;
  font-weight: 720;
  letter-spacing: .16em;
  text-transform: uppercase;
  margin-bottom: 9px;
}
.dash-title {
  color: #f4f9ff;
  font-size: clamp(1.65rem, 2.7vw, 2.3rem);
  line-height: 1.15;
  font-weight: 760;
  letter-spacing: -.035em;
  margin: 0 0 10px;
}
.dash-subtitle {
  color: #b8cce1;
  font-size: .9rem;
  line-height: 1.55;
  margin: 0;
  max-width: 58ch;
}
.dash-edition {
  white-space: nowrap;
  border: 1px solid #367774;
  background: #17423f;
  color: #a8fae9;
  font-size: .76rem;
  font-weight: 720;
  letter-spacing: .08em;
  border-radius: 999px;
  padding: 9px 14px;
}
.section-intro {
  color: #b1c6dc;
  font-size: .9rem;
  margin-top: -.3rem;
  margin-bottom: 1.1rem;
}
@media (max-width: 740px) {
  [data-testid="stAppViewBlockContainer"], .block-container {
    padding-top: 1rem !important;
  }
  .dash-hero {
    padding: 20px;
    align-items: flex-start;
    flex-direction: column;
  }
  .dash-title { font-size: 1.65rem; }
  .dash-edition { align-self: flex-start; }
  [data-testid="stMetric"] { min-height: 108px; }
}
</style>
"""


def apply_theme():
    """Inject contrast-safe styling, including the radio navigation sidebar."""
    st.markdown(CSS, unsafe_allow_html=True)


def render_header():
    st.markdown(
        """<div class="dash-hero">
          <div>
            <div class="dash-eyebrow">Wireless energy monitoring</div>
            <h1 class="dash-title">Monitoring Energi Tenant</h1>
            <p class="dash-subtitle">Pembacaan meter Acrel melalui Wi-Fi &middot;
              Gateway Modbus TCP / RTU &middot; Data hasil meter saja</p>
          </div>
          <div class="dash-edition">USR-DR164 EDITION</div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_sidebar_brand():
    st.sidebar.markdown(
        """<div class="nav-brand">
          <span class="nav-brand__mark"></span>
          <span class="nav-brand__name">USR-DR164</span>
          <div class="nav-brand__detail">Acrel meter monitoring<br>Local dashboard &middot; Wi-Fi gateway</div>
        </div>""",
        unsafe_allow_html=True,
    )
