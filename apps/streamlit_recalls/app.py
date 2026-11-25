import os

import pandas as pd
import streamlit as st
from databricks import sql
from databricks.sdk.core import Config
import plotly.express as px

cfg = Config()
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID")

st.set_page_config(page_title="Recall explorer", layout="wide")

# ---------- style ----------
st.markdown("""
<style>
[data-testid="stMetric"] {
    background-color: #1f2a37;
    padding: 16px 20px;
    border-radius: 10px;
}
[data-testid="stMetric"] * {
    color: white !important;
}
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=600)
def run_query(query: str) -> pd.DataFrame:
    with sql.connect(
        server_hostname=cfg.host.replace("https://", ""),
        http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
        credentials_provider=lambda: cfg.authenticate,
    ) as conn:
        with conn.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall_arrow().to_pandas()


# ---------- data: read once, cached ----------
campaigns = run_query("""
    SELECT *
    FROM nhtsa.gold.recall_campaigns
    WHERE company_group IS NOT NULL
""")

# ---------- filters in the sidebar ----------
st.sidebar.header("Filters")

group = st.sidebar.radio("Company group", ["Volvo Group", "Volvo Cars"])
in_group = campaigns[campaigns["company_group"] == group]

brands = sorted(in_group["manufacturer_std"].unique())
chosen_brands = st.sidebar.pills(
    "Brand", brands, selection_mode="multi", default=brands
)

min_year = int(in_group["report_year"].min())
max_year = int(in_group["report_year"].max())
year_from, year_to = st.sidebar.slider(
    "Report year", min_year, max_year, (min_year, max_year)
)

filtered = in_group[
    in_group["manufacturer_std"].isin(chosen_brands)
    & in_group["report_year"].between(year_from, year_to)
]

# ---------- page ----------
st.title("Recall explorer")
st.caption(f"{group} · {year_from}–{year_to} · {len(filtered)} campaigns")
# ---------- KPI cards ----------
if filtered.empty:
    st.warning("No campaigns match the filters.")
    st.stop()


def kpi(col, label, value):
    col.metric(label, value)


n_campaigns = filtered["campaign_no"].nunique()
n_vehicles = filtered["potentially_affected"].sum()
median_days = filtered["days_to_notify"].median()
top_brand = filtered["manufacturer_std"].value_counts().idxmax()

k1, k2, k3, k4 = st.columns(4)
kpi(k1, "Campaigns", f"{n_campaigns:,}")
kpi(k2, "Vehicles affected", f"{n_vehicles:,.0f}")
kpi(k3, "Median days to notify", f"{median_days:.0f}")
kpi(k4, "Most campaigns", top_brand)
# ---------- charts ----------
by_year = (
    filtered.groupby("report_year")
    .agg(campaigns=("campaign_no", "nunique"))
    .reset_index()
)

by_brand = (
    filtered.groupby("manufacturer_std")
    .agg(campaigns=("campaign_no", "nunique"))
    .reset_index()
    .sort_values("campaigns")
)

c1, c2 = st.columns(2)

fig_year = px.bar(
    by_year, x="report_year", y="campaigns",
    title="Campaigns per year", template="plotly_white",
)
fig_year.update_xaxes(title=None, dtick=1)
fig_year.update_yaxes(title=None)
fig_year.update_traces(marker_color="#1f3a5f")
c1.plotly_chart(fig_year, use_container_width=True)
c1.caption("The last year is partial: data so far.")

fig_brand = px.bar(
    by_brand, x="campaigns", y="manufacturer_std", orientation="h",
    title="Campaigns per brand", template="plotly_white",
)
fig_brand.update_xaxes(title=None)
fig_brand.update_yaxes(title=None)
fig_brand.update_traces(marker_color="#b8c2cc")
c2.plotly_chart(fig_brand, use_container_width=True)

st.subheader("Campaign details")
st.dataframe(filtered, hide_index=True)