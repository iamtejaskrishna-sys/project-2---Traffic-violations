import streamlit as st
import pandas as pd
from sqlalchemy import create_engine

st.set_page_config(page_title="Traffic Violations", layout="wide")

# ---------------------------
# DB connection (edit only password & db)
# ---------------------------
DB_URL = "postgresql+psycopg2://postgres:Tejas%40123@127.0.0.1:5432/trafficDB"


@st.cache_data(show_spinner=True)
def load_data_from_db():
    engine = create_engine(DB_URL)

    query = """
    SELECT
        f.seqid,
        f.stop_timestamp,
        f.hour_of_day,
        f.time_bucket,
        f.latitude,
        f.longitude,
        f.violation_type,
        f.accident_severity,

        d.race,
        d.gender,
        d.driver_city,

        v.make,
        v.vehicletype,
        v.color,

        l.location
    FROM fact_traffic_stops f
    JOIN dim_driver d   ON f.driver_id = d.driver_id
    JOIN dim_vehicle v  ON f.vehicle_id = v.vehicle_id
    JOIN dim_location l ON f.location_id = l.location_id
    """

    df = pd.read_sql(query, engine)
    return df


st.title("Traffic Violations Dashboard")

df = load_data_from_db()

st.success(f"Loaded {len(df):,} records from PostgreSQL")

st.dataframe(df.head(100))

import streamlit as st
import pandas as pd

# ----------------------------
# Sidebar filters
# ----------------------------
st.sidebar.header("Filters")

# make sure stop_timestamp is datetime
df["stop_timestamp"] = pd.to_datetime(df["stop_timestamp"], errors="coerce")

# ---- Date range
min_date = df["stop_timestamp"].min().date()
max_date = df["stop_timestamp"].max().date()

date_range = st.sidebar.date_input(
    "Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

# ---- Location
locations = sorted(df["location"].dropna().unique())
sel_locations = st.sidebar.multiselect(
    "Location",
    locations
)

# ---- Vehicle type
vehicle_types = sorted(df["vehicletype"].dropna().unique())
sel_vehicle_types = st.sidebar.multiselect(
    "Vehicle type",
    vehicle_types
)

# ---- Gender
genders = sorted(df["gender"].dropna().unique())
sel_genders = st.sidebar.multiselect(
    "Gender",
    genders
)

# ---- Race
races = sorted(df["race"].dropna().unique())
sel_races = st.sidebar.multiselect(
    "Race",
    races
)

# ---- Violation category (violation_type)
violation_types = sorted(df["violation_type"].dropna().unique())
sel_violations = st.sidebar.multiselect(
    "Violation category",
    violation_types
)
df["stop_timestamp"] = pd.to_datetime(df["stop_timestamp"], errors="coerce")
df = df.dropna(subset=["stop_timestamp"])


# ----------------------------
# Apply filters
# ----------------------------
filtered_df = df.copy()

if filtered_df is None or filtered_df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# Date filter
if len(date_range) == 2:
    start_date, end_date = date_range
    filtered_df = filtered_df[
        (filtered_df["stop_timestamp"].dt.date >= start_date) &
        (filtered_df["stop_timestamp"].dt.date <= end_date)
    ]

# Location
if sel_locations:
    filtered_df = filtered_df[
        filtered_df["location"].isin(sel_locations)
    ]

# Vehicle type
if sel_vehicle_types:
    filtered_df = filtered_df[
        filtered_df["vehicletype"].isin(sel_vehicle_types)
    ]

# Gender
if sel_genders:
    filtered_df = filtered_df[
        filtered_df["gender"].isin(sel_genders)
    ]

# Race
if sel_races:
    filtered_df = filtered_df[
        filtered_df["race"].isin(sel_races)
    ]

# Violation category
if sel_violations:
    filtered_df = filtered_df[
        filtered_df["violation_type"].isin(sel_violations)
    ]


# ----------------------------
# Use filtered_df everywhere
# ----------------------------
st.subheader("Filtered data")
st.write(f"Rows after filters: {len(filtered_df):,}")
st.dataframe(filtered_df.head(200))

import streamlit as st
import pandas as pd

# --------------------------------
# Guard (in case filters remove all rows)
# --------------------------------
if filtered_df is None or filtered_df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# --------------------------------
# SUMMARY KPIs
# --------------------------------
total_violations = len(filtered_df)

accident_involved = (
    (filtered_df["accident_severity"] != "no_accident")
    .sum()
)

# High-risk zones = locations with highest accident rate
zone_risk = (
    filtered_df
    .assign(is_accident = filtered_df["accident_severity"] != "no_accident")
    .groupby("location")["is_accident"]
    .mean()
    .sort_values(ascending=False)
)

high_risk_zones_count = (zone_risk > 0).sum()

st.subheader("Summary KPIs")

k1, k2, k3 = st.columns(3)
k1.metric("Total violations", f"{total_violations:,}")
k2.metric("Accident involved", f"{accident_involved:,}")
k3.metric("High-risk zones (locations with accidents)", f"{high_risk_zones_count:,}")

# --------------------------------
# TREND CHARTS
# --------------------------------
st.subheader("Violation Trends")

trend_daily = (
    filtered_df
    .set_index("stop_timestamp")
    .resample("D")
    .size()
    .rename("violations")
)

st.line_chart(trend_daily)

# --------------------------------
# VIOLATION DISTRIBUTION CHARTS
# --------------------------------
st.subheader("Violation Distribution")

top_violations = (
    filtered_df["violation_type"]
    .value_counts()
    .head(15)
)

st.bar_chart(top_violations)

# --------------------------------
# HOTSPOT VIEW (Top locations)
# --------------------------------
st.subheader("Hotspot locations (Top 15)")

top_locations = (
    filtered_df["location"]
    .value_counts()
    .head(15)
)

st.bar_chart(top_locations)

# --------------------------------
# HIGH-RISK ZONES (accident rate by location)
# --------------------------------
st.subheader("High-risk zones (by accident rate)")

high_risk_table = (
    filtered_df
    .assign(is_accident = filtered_df["accident_severity"] != "no_accident")
    .groupby("location")
    .agg(
        total_violations=("is_accident", "size"),
        accident_rate=("is_accident", "mean")
    )
    .sort_values("accident_rate", ascending=False)
    .head(15)
    .reset_index()
)

st.dataframe(high_risk_table)

import streamlit as st
import pandas as pd
import pydeck as pdk

st.subheader("Incident Map")

# keep only valid coordinates
map_df = filtered_df[
    filtered_df["latitude"].notna() &
    filtered_df["longitude"].notna()
][["latitude", "longitude"]]

# prevent pydeck crash on very large sets
MAX_MAP_POINTS = 20000

if len(map_df) > MAX_MAP_POINTS:
    map_df = map_df.sample(MAX_MAP_POINTS, random_state=42)


# ------------------------------------
# OPTIONAL – HEATMAP
# ------------------------------------
st.subheader("Incident Density Heatmap")

if map_df.empty:
    st.warning("No valid coordinates for current filters.")
else:
    st.pydeck_chart(
        pdk.Deck(
            map_style=None,
            initial_view_state=pdk.ViewState(
                latitude=map_df["latitude"].mean(),
                longitude=map_df["longitude"].mean(),
                zoom=10,
                pitch=0,
            ),
            layers=[
                pdk.Layer(
                    "HeatmapLayer",
                    data=map_df,
                    get_position="[longitude, latitude]",
                    aggregation="SUM",
                )
            ],
        )
    )
