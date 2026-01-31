import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import altair as alt

from simulation_trading_15min import (
    resample_households_to_15min,
    load_price_series,
    optimize_neighborhood_15min
)

# -------------------------------------------------
# Page config
# -------------------------------------------------
st.set_page_config(
    page_title="Smart Energy Trading – Neighborhood Story",
    layout="wide"
)

st.title("Smart Energy Trading in a Neighborhood")

st.markdown("""
This interactive simulation shows how a neighborhood uses electricity today,
and how smarter coordination can reduce costs and grid stress.
""")

st.markdown("---")

# -------------------------------------------------
# CHAPTER 1 — Meet the Neighborhood
# -------------------------------------------------
st.header("1. Meet the Neighborhood")

folder = st.sidebar.text_input("Household data folder", "houses_data")

try:
    with st.spinner("Loading household data..."):
        households_all, times_full = resample_households_to_15min(folder)
except Exception as e:
    st.error(f"Failed to load household data: {e}")
    st.stop()

st.success(f"{len(households_all)} households loaded")

st.write(
    f"""
    **Data period:**  
    {times_full.min()} → {times_full.max()}  
    ({len(times_full)} 15-minute intervals)
    """
)

# Aggregate demand vs generation
total_cons = sum(df["consumption_kwh"] for df in households_all.values())
total_gen = sum(df["generation_kwh"] for df in households_all.values())

df_neigh = pd.DataFrame({
    "timestamp": times_full,
    "Consumption": total_cons.values,
    "Generation": total_gen.values,
})

chart_neigh = (
    alt.Chart(df_neigh)
    .transform_fold(["Consumption", "Generation"])
    .mark_line()
    .encode(
        x="timestamp:T",
        y="value:Q",
        color="key:N"
    )
    .properties(height=300)
)

st.altair_chart(chart_neigh, use_container_width=True)

st.markdown("---")

# -------------------------------------------------
# CHAPTER 2 — The Energy Market
# -------------------------------------------------
st.header("2. The Energy Market")

use_real_prices = st.sidebar.checkbox(
    "Use real Luxembourg day-ahead prices",
    value=True
)

if use_real_prices:
    try:
        with st.spinner("Loading price data..."):
            prices_full = load_price_series("lux_prices_merged.csv")
        st.success(
            f"Price data loaded ({prices_full.index.min()} → {prices_full.index.max()})"
        )
    except Exception as e:
        st.error(f"Could not load price data: {e}")
        st.stop()
else:
    fixed_buy = st.sidebar.number_input("Fixed grid buy price (€/kWh)", value=0.30)
    fixed_sell = st.sidebar.number_input("Fixed grid sell price (€/kWh)", value=0.08)
    prices_full = None

if prices_full is not None:
    df_prices = prices_full.reset_index()
    df_prices.columns = ["timestamp", "price_EUR_kWh"]

    chart_prices = (
        alt.Chart(df_prices)
        .mark_line()
        .encode(
            x="timestamp:T",
            y="price_EUR_kWh:Q"
        )
        .properties(height=300)
    )
    st.altair_chart(chart_prices, use_container_width=True)

st.markdown("---")

# -------------------------------------------------
# CHAPTER 3 — Choose the Situation
# -------------------------------------------------
st.header("3. Choose the Situation")

horizon_choice = st.sidebar.selectbox(
    "Simulation horizon",
    ["24h", "48h", "72h", "Full period"]
)

H_map = {"24h": 96, "48h": 192, "72h": 288, "Full period": len(times_full)}
H = H_map[horizon_choice]

st.markdown("---")

# -------------------------------------------------
# CHAPTER 4 — How Homes Can Respond
# -------------------------------------------------
st.header("4. How Homes Can Respond")

local_price_factor = st.sidebar.slider(
    "Local trading price (fraction of grid buy price)",
    0.1, 1.0, 0.8
)

battery_cap = st.sidebar.number_input(
    "Battery capacity per household (kWh)",
    value=7.0, min_value=0.0
)

battery_eff = st.sidebar.slider(
    "Battery efficiency",
    0.7, 1.0, 0.95
)

st.markdown("---")

# -------------------------------------------------
# CHAPTER 5 — Run the Experiment
# -------------------------------------------------
st.header("5. Run the Experiment")

run_button = st.button("Run Optimization")

if run_button:

    # Select time window
    if prices_full is not None:
        overlap = times_full[
            (times_full >= prices_full.index.min()) &
            (times_full <= prices_full.index.max())
        ]
        times = overlap[:H]
        price_buy = prices_full.reindex(times).ffill().bfill()
        st.session_state["price_buy"] = price_buy
        price_sell = None
    else:
        times = times_full[:H]
        price_buy = pd.Series([fixed_buy] * len(times), index=times)
        st.session_state["price_buy"] = price_buy
        price_sell = pd.Series([fixed_sell] * len(times), index=times)

    

    households = {
        h: df.reindex(times).ffill().bfill()
        for h, df in households_all.items()
    }
    st.session_state["households_opt"] = households

    battery_cfg = {
        h: {
            "capacity": battery_cap,
            "soc0": 0.2,
            "charge_eff": battery_eff,
            "discharge_eff": battery_eff,
        }
        for h in households
    }

    st.info("Solving neighborhood energy optimization…")

    try:
        with st.spinner("Optimizing energy flows…"):
            ledger, metrics, schedules, homes, times_out = optimize_neighborhood_15min(
                households=households,
                times=times,
                price_buy_series=price_buy,
                price_sell_series=price_sell,
                local_price_factor=local_price_factor,
                battery_config=battery_cfg,
            )

        # -------------------------------------------------
        # BASELINE (NO OPTIMIZATION)
        # -------------------------------------------------
        baseline_costs = {}
        for h, df in households.items():
            net_grid = df["consumption_kwh"] - df["generation_kwh"]
            net_grid = net_grid.clip(lower=0)
            baseline_costs[h] = (net_grid * price_buy).sum()

        baseline_total = sum(baseline_costs.values())
        optimized_total = metrics["net_cost_eur"].sum()

        st.session_state["results"] = {
            "ledger": ledger,
            "metrics": metrics,
            "schedules": schedules,
            "times": times_out,
            "baseline_costs": baseline_costs,
            "baseline_total": baseline_total,
            "optimized_total": optimized_total
        }

        st.success("Optimization completed")

    except Exception as e:
        st.error(f"Optimization failed: {e}")
        st.stop()

st.markdown("---")

# -------------------------------------------------
# CHAPTER 6 — What Happened in the Neighborhood?
# -------------------------------------------------
st.header("6. What Happened in the Neighborhood?")
price_buy = st.session_state["price_buy"]

if "results" not in st.session_state:
    st.info("Run the optimization to see results.")
    st.stop()

ledger = st.session_state["results"]["ledger"]
metrics = st.session_state["results"]["metrics"]
schedules = st.session_state["results"]["schedules"]
times = st.session_state["results"]["times"]

# -----------------------------
# BASELINE COST (do nothing)
# -----------------------------
baseline_costs = {}
households = st.session_state["households_opt"]
for h, df in households.items():
    net_load = df["consumption_kwh"] - df["generation_kwh"]
    net_load = net_load.clip(lower=0)  # only grid imports
    baseline_costs[h] = float((net_load * price_buy).sum())

total_baseline = sum(baseline_costs.values())
total_optimized = metrics["net_cost_eur"].sum()
total_savings = total_baseline - total_optimized
pct_savings = 100 * total_savings / max(1e-6, total_baseline)

# -----------------------------
# HIGH-LEVEL SUMMARY
# -----------------------------
c1, c2, c3 = st.columns(3)

c1.metric(
    "Do nothing cost (€)",
    f"{total_baseline:,.0f}"
)

c2.metric(
    "Optimized cost (€)",
    f"{total_optimized:,.0f}",
    delta=f"-{total_savings:,.0f}"
)

c3.metric(
    "Neighborhood savings",
    f"{pct_savings:.1f} %",
)

st.markdown("---")

# -----------------------------
# LEADERBOARD
# -----------------------------
st.subheader("🏆 Who helped the neighborhood most?")

leaderboard = []
for h in metrics.index:
    saved = baseline_costs[h] - metrics.loc[h, "net_cost_eur"]
    leaderboard.append({
        "Household": h,
        "Savings (€)": saved
    })

df_leader = (
    pd.DataFrame(leaderboard)
    .sort_values("Savings (€)", ascending=False)
)

st.altair_chart(
    alt.Chart(df_leader)
    .mark_bar()
    .encode(
        x=alt.X("Savings (€):Q", title="Contribution (€ saved)"),
        y=alt.Y("Household:N", sort="-x"),
        color=alt.condition(
            alt.datum["Savings (€)"] > 0,
            alt.value("#2ecc71"),
            alt.value("#e74c3c")
        ),
        tooltip=["Household", "Savings (€)"]
    )
    .properties(height=300),
    use_container_width=True
)

st.caption("Positive values mean the household reduced neighborhood costs.")

st.markdown("---")

# -----------------------------
# TIMELINE SLIDER
# -----------------------------
st.subheader("🕒 Move through the day")

t_idx = st.slider(
    "Time of day",
    0,
    len(times) - 1,
    value=0
)

current_time = times[t_idx]
st.markdown(f"**Snapshot at:** {current_time}")

# -----------------------------
# NEIGHBORHOOD MAP
# -----------------------------
houses = list(metrics.index)

coords = pd.DataFrame({
    "house": houses,
    "x": np.tile(np.arange(5), 4),
    "y": np.repeat(np.arange(4), 5)
})

ledger_t = ledger[ledger["ts"] == current_time]

coords["net_energy"] = [
    ledger_t[ledger_t["seller"] == h]["qty_kwh"].sum()
    - ledger_t[ledger_t["buyer"] == h]["qty_kwh"].sum()
    for h in houses
]

coords["soc"] = schedules["soc"][:, t_idx + 1]

coords["state"] = pd.cut(
    coords["net_energy"],
    bins=[-1e9, -0.01, 0.01, 1e9],
    labels=["Importing", "Balanced", "Exporting"]
)

names = [
    "Alice", "Bob", "Charlie", "Diana", "Ethan",
    "Fatima", "George", "Hannah", "Ibrahim", "Julia",
    "Karl", "Lina", "Mateo", "Nina", "Omar",
    "Priya", "Quentin", "Rita", "Sam", "Tina"
]
coords["name"] = names[:len(coords)]

st.subheader("🏘️ Neighborhood Map")

map_chart = (
    alt.Chart(coords)
    .mark_circle(stroke="black", strokeWidth=1)
    .encode(
        x=alt.X("x:Q", axis=None),
        y=alt.Y("y:Q", axis=None),
        size=alt.Size("soc:Q", scale=alt.Scale(range=[300, 1200]), legend=None),
        color=alt.Color(
            "state:N",
            scale=alt.Scale(
                domain=["Importing", "Balanced", "Exporting"],
                range=["#e74c3c", "#95a5a6", "#2ecc71"]
            )
        ),
        tooltip=["name", "state", "soc"]
    )
    .properties(height=400)
)

st.altair_chart(map_chart, use_container_width=True)

# -----------------------------
# HOUSEHOLD STORY
# -----------------------------
st.markdown("---")
st.subheader("🏠 Household story")

selected_name = st.selectbox(
    "Select a household",
    coords["name"].tolist()
)

row = coords[coords["name"] == selected_name].iloc[0]
house_id = row["house"]

saved = baseline_costs[house_id] - metrics.loc[house_id, "net_cost_eur"]

if saved > 1:
    story = f"{selected_name} saved €{saved:.2f} by using energy smartly today."
elif saved < -1:
    story = f"{selected_name} spent €{-saved:.2f} more than usual today."
else:
    story = f"{selected_name}'s energy use was similar to doing nothing."

st.info(story)

st.progress(
    min(1.0, row["soc"] / schedules["soc"].max()),
    text="Battery level"
)

# -------------------------------------------------
# DOWNLOADS
# -------------------------------------------------
st.subheader("Download Results")
st.download_button("Download ledger CSV", ledger.to_csv(index=False), "ledger.csv")
st.download_button("Download metrics CSV", metrics.to_csv(), "metrics.csv")

