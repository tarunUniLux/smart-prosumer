# # app_streamlit.py
# import streamlit as st
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import altair as alt
# from datetime import timedelta

# from simulation_trading_15min import (
#     resample_households_to_15min,
#     load_price_series,
#     optimize_neighborhood_15min
# )

# # -------------------------
# # Page config
# # -------------------------
# st.set_page_config(page_title="Smart Energy Trading Optimizer", layout="wide")
# st.title("⚡ Smart Energy & Sustainability — Dashboard")

# # -------------------------
# # Sidebar: navigation
# # -------------------------
# st.sidebar.title("Navigation")
# page = st.sidebar.radio("Go to:", ["Optimization Dashboard", "Price Analysis"])

# # -------------------------
# # Helper: format large numbers
# # -------------------------
# def fmt(n):
#     try:
#         return f"{n:,.2f}"
#     except Exception:
#         return str(n)

# # -------------------------
# # Price Analysis Page
# # -------------------------
# def page_price_analysis():
#     st.header("📈 Luxembourg Day-Ahead Prices & Forecasts")

#     try:
#         df_prices = pd.read_csv("lux_prices_merged.csv", parse_dates=["timestamp"])
#         df_prices = df_prices.sort_values("timestamp")
#     except Exception as e:
#         st.error(f"Could not load lux_prices_merged.csv: {e}")
#         return

#     st.subheader("Price file preview")
#     st.dataframe(df_prices.head(10))

#     st.markdown("---")
#     st.subheader("Historical prices (€/kWh)")

#     chart = (
#         alt.Chart(df_prices)
#         .mark_line()
#         .encode(x="timestamp:T", y="price_EUR_kWh:Q", tooltip=["timestamp", "price_EUR_kWh"])
#         .properties(height=400)
#     )
#     st.altair_chart(chart, use_container_width=True)

#     st.markdown("---")
#     st.subheader("Forecast (if available)")
#     try:
#         df_fc = pd.read_csv("price_forecast_24h.csv", parse_dates=["timestamp"])
#         st.dataframe(df_fc)
#         chart_fc = (
#             alt.Chart(df_fc)
#             .mark_line(color="red")
#             .encode(x="timestamp:T", y="pred_price_kWh:Q", tooltip=["timestamp", "pred_price_kWh"])
#             .properties(height=300)
#         )
#         st.altair_chart(chart_fc, use_container_width=True)
#     except Exception:
#         st.info("No forecast file found (price_forecast_24h.csv). Run train_price_forecast.py if you want a forecast.")

# # -------------------------
# # Optimization Page
# # -------------------------
# def page_optimization():
#     st.header("🏘️ Optimization Dashboard (15-minute resolution)")

#     st.sidebar.header("Simulation inputs")

#     # household folder input
#     folder = st.sidebar.text_input("Household data folder", "houses_data")

#     # load households (resample to 15min)
#     try:
#         with st.spinner("Loading and resampling household CSVs to 15-min grid..."):
#             households_all, times_full = resample_households_to_15min(folder)
#     except Exception as e:
#         st.sidebar.error(f"Failed to load/resample households: {e}")
#         return

#     st.sidebar.success(f"Loaded {len(households_all)} households.")
#     st.write(f"Household data time span: {times_full.min()} → {times_full.max()} ({len(times_full)} timesteps)")

#     # load price series
#     use_real_prices = st.sidebar.checkbox("Use real Luxembourg prices (lux_prices_merged.csv)", value=True)
#     price_series = None
#     price_range_text = "No price series loaded"
#     if use_real_prices:
#         try:
#             with st.spinner("Loading price series..."):
#                 prices_full = load_price_series("lux_prices_merged.csv")
#             price_range_text = f"Price data: {prices_full.index.min()} → {prices_full.index.max()} ({len(prices_full)} timesteps)"
#             st.sidebar.success(price_range_text)
#         except Exception as e:
#             st.sidebar.error(f"Failed to load price series: {e}")
#             return
#     else:
#         # user provides fixed grid buy/sell
#         grid_buy_fixed = st.sidebar.number_input("Fixed grid buy price (€/kWh)", value=0.30)
#         grid_sell_fixed = st.sidebar.number_input("Fixed grid sell price (€/kWh)", value=0.08)
#         # will create series later after times chosen
#         prices_full = None
#         price_range_text = f"Using fixed prices (buy={grid_buy_fixed}, sell={grid_sell_fixed})"
#         st.sidebar.info(price_range_text)

#     # horizon selection
#     st.sidebar.markdown("---")
#     horizon_choice = st.sidebar.selectbox("Optimization horizon", ["24h", "48h", "72h", "Full (all times)"], index=0)
#     mapping = {"24h": 96, "48h": 192, "72h": 288, "Full (all times)": len(times_full)}
#     # if Full selected, H_full
#     if horizon_choice == "Full (all times)":
#         H_requested = len(times_full)
#     else:
#         H_requested = mapping[horizon_choice]

#     # local price factor, battery defaults
#     st.sidebar.markdown("---")
#     local_price_factor = st.sidebar.slider("Local market price factor (fraction of buy price)", 0.1, 1.0, 0.8)
#     battery_cap = st.sidebar.number_input("Default battery capacity (kWh)", min_value=0.0, value=7.0)
#     battery_eff = st.sidebar.slider("Battery efficiency (charge & discharge)", 0.7, 1.0, 0.95)

#     # OSQP solver tuning
#     st.sidebar.markdown("---")
#     st.sidebar.subheader("Solver (OSQP) options")
#     eps_abs = st.sidebar.number_input("eps_abs", value=5e-4, format="%.1e")
#     eps_rel = st.sidebar.number_input("eps_rel", value=5e-4, format="%.1e")
#     max_iter = st.sidebar.number_input("max_iter", value=100000, step=1000)

#     osqp_opts = dict(
#         warm_start=True,
#         eps_abs=float(eps_abs),
#         eps_rel=float(eps_rel),
#         max_iter=int(max_iter),
#         scaling=10,
#         adaptive_rho=True,
#         verbose=False
#     )

#     st.sidebar.markdown("---")
#     run_button = st.sidebar.button("🚀 Run Optimization")

#     # If user deselected real prices but provided fixed prices, create series later
#     if run_button:
#         # Determine times window to use: first clip by price coverage (if real prices), then apply horizon H_requested
#         if prices_full is not None:
#             # price data exists: clip household times to price coverage
#             price_start = prices_full.index.min()
#             price_end = prices_full.index.max()

#             # intersect times_full with price coverage
#             times_overlap = times_full[(times_full >= price_start) & (times_full <= price_end)]
#             if len(times_overlap) == 0:
#                 st.error("No overlap between household timestamps and price data. Please ensure price data covers household period.")
#                 return
#             # apply horizon limit
#             times = times_overlap[:min(len(times_overlap), H_requested)]
#             # reindex price series to times
#             price_series = prices_full.reindex(times).interpolate(method="time").ffill().bfill()
#             price_sell_series = None  # let optimizer compute p_sell = p_buy*0.25 (or clamped)
#         else:
#             # using fixed prices
#             times = times_full[:min(len(times_full), H_requested)]
#             gb = grid_buy_fixed
#             gs = grid_sell_fixed
#             price_series = pd.Series([gb] * len(times), index=times)
#             price_sell_series = pd.Series([gs] * len(times), index=times)

#         st.write(f"Using optimization horizon: {times.min()} → {times.max()} ({len(times)} timesteps)")

#         # Clip/resample households to the chosen times (safe reindex & interpolate)
#         households = {}
#         for h, df in households_all.items():
#             df2 = df.reindex(times)
#             # interpolate and fill
#             df2[["consumption_kwh", "generation_kwh"]] = df2[["consumption_kwh", "generation_kwh"]].interpolate(method="time").ffill().bfill()
#             df2["pv_capacity_kw"] = df2["pv_capacity_kw"].fillna(method="ffill").fillna(0.0)
#             households[h] = df2

#         # Quick sanity checks
#         if price_series.isna().any():
#             st.error("Price series contains NaN after reindexing. Aborting. (This should not happen after clipping.)")
#             return
#         if not np.all(np.isfinite(price_series.values)):
#             st.error("Price series contains non-finite values. Aborting.")
#             return

#         # Build battery configuration
#         batt_cfg = {
#             h: {
#                 "capacity": float(battery_cap),
#                 "soc0": 0.2,
#                 "charge_eff": float(battery_eff),
#                 "discharge_eff": float(battery_eff),
#             }
#             for h in households
#         }

#         # Run optimizer inside spinner and show progress
#         st.info("Running optimization (vectorized LP) — this may take a few seconds.")
#         try:
#             with st.spinner("Solving LP..."):
#                 ledger, metrics, schedules, homes, times_out = optimize_neighborhood_15min(
#                     households=households,
#                     times=times,
#                     price_buy_series=price_series,
#                     price_sell_series=price_sell_series,
#                     local_price_factor=float(local_price_factor),
#                     battery_config=batt_cfg,
#                     osqp_options=osqp_opts
#                 )
#             st.success("Optimization finished successfully.")
#         except Exception as e:
#             st.error(f"Optimization failed: {e}")
#             return

#         # Show results
#         st.subheader("📊 Per-House Metrics")
#         st.dataframe(metrics.style.format("{:,.2f}"))

#         # Grid interactions
#         st.subheader("⚡ Neighborhood Grid Interaction")
#         if ledger.empty or not any(ledger["source"].isin(["grid_buy", "grid_sell"])):
#             st.info("No grid trades to plot yet.")
#         else:
#             grid_imp = ledger[ledger["source"] == "grid_buy"].groupby("ts")["qty_kwh"].sum()
#             grid_exp = ledger[ledger["source"] == "grid_sell"].groupby("ts")["qty_kwh"].sum()

#             fig, ax = plt.subplots(figsize=(12, 4))
#             if not grid_imp.empty:
#                 ax.plot(grid_imp.index, grid_imp.values, label="Grid import")
#             if not grid_exp.empty:
#                 ax.plot(grid_exp.index, grid_exp.values, label="Grid export")
#             ax.set_title("Grid Imports/Exports")
#             ax.legend()
#             st.pyplot(fig)

#         # Local trade volume
#         st.subheader("Local trade volume")
#         local_trades = ledger[ledger["source"].str.contains("local")]
#         if local_trades.empty:
#             st.info("No local trades recorded.")
#         else:
#             lt = local_trades.groupby("ts")["qty_kwh"].sum()
#             fig2, ax2 = plt.subplots(figsize=(12, 4))
#             ax2.plot(lt.index, lt.values, label="Local trade volume")
#             ax2.set_title("Local trade volume over time")
#             st.pyplot(fig2)

#         # Battery SOC: schedules['soc'] is shape (N, H+1)
#         st.subheader("🔋 Battery SOC (aggregate)")
#         soc = schedules.get("soc")  # numpy array (N x H+1)
#         if soc is None:
#             st.info("No SOC data available.")
#         else:
#             # sum SOC over houses and plot the H values aligned with times (use soc[:,1:] which is end-of-step SOC)
#             soc_end = soc[:, 1:].sum(axis=0)  # length H
#             fig3, ax3 = plt.subplots(figsize=(12, 4))
#             ax3.plot(times, soc_end, label="Aggregate SOC (kWh)")
#             ax3.set_title("Aggregate Battery SOC (end of interval)")
#             st.pyplot(fig3)

#         # Downloads
#         st.subheader("⬇️ Download results")
#         st.download_button("Download ledger (CSV)", ledger.to_csv(index=False), file_name="ledger_15min.csv")
#         st.download_button("Download metrics (CSV)", metrics.to_csv(), file_name="metrics_15min.csv")

# # -------------------------
# # Route pages
# # -------------------------
# if page == "Price Analysis":
#     page_price_analysis()
# else:
#     page_optimization()












# import streamlit as st
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import altair as alt

# from simulation_trading_15min import (
#     resample_households_to_15min,
#     load_price_series,
#     optimize_neighborhood_15min
# )
# def compute_baseline_cost(households, times, price_buy, price_sell):
#     total_cost = 0.0

#     for _, df in households.items():
#         cons = df["consumption_kwh"].values
#         gen = df["generation_kwh"].values

#         for t in range(len(times)):
#             net = gen[t] - cons[t]
#             if net >= 0:
#                 total_cost -= net * price_sell[t]
#             else:
#                 total_cost += (-net) * price_buy[t]

#     return total_cost


# # -------------------------------------------------
# # Page config
# # -------------------------------------------------
# st.set_page_config(
#     page_title="Smart Energy Trading – Neighborhood Story",
#     layout="wide"
# )

# st.title("Smart Energy Trading in a Neighborhood")

# st.markdown(
#     """
#     This interactive simulation explores how a neighborhood produces,
#     consumes, shares, and trades electricity — and how smarter coordination
#     can reduce costs and stress on the grid.
#     """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 1 — Meet the Neighborhood
# # -------------------------------------------------
# st.header("1. Meet the Neighborhood")

# folder = st.sidebar.text_input("Household data folder", "houses_data")

# try:
#     with st.spinner("Loading household data..."):
#         households_all, times_full = resample_households_to_15min(folder)
# except Exception as e:
#     st.error(f"Failed to load household data: {e}")
#     st.stop()

# st.success(f"{len(households_all)} households loaded")

# st.write(
#     f"""
#     **Data period:**  
#     {times_full.min()} → {times_full.max()}  
#     ({len(times_full)} 15-minute intervals)
#     """
# )

# # Aggregate demand vs generation
# total_cons = sum(df["consumption_kwh"] for df in households_all.values())
# total_gen = sum(df["generation_kwh"] for df in households_all.values())

# df_neigh = pd.DataFrame(
#     {
#         "timestamp": times_full,
#         "Consumption": total_cons.values,
#         "Generation": total_gen.values,
#     }
# )

# chart_neigh = (
#     alt.Chart(df_neigh)
#     .transform_fold(["Consumption", "Generation"])
#     .mark_line()
#     .encode(
#         x="timestamp:T",
#         y="value:Q",
#         color="key:N"
#     )
#     .properties(height=300)
# )

# st.altair_chart(chart_neigh, use_container_width=True)

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 2 — The Energy Market
# # -------------------------------------------------
# st.header("2. The Energy Market")

# use_real_prices = st.sidebar.checkbox(
#     "Use real Luxembourg day-ahead prices",
#     value=True
# )

# if use_real_prices:
#     try:
#         with st.spinner("Loading price data..."):
#             prices_full = load_price_series("lux_prices_merged.csv")
#         st.success(
#             f"Price data loaded ({prices_full.index.min()} → {prices_full.index.max()})"
#         )
#     except Exception as e:
#         st.error(f"Could not load price data: {e}")
#         st.stop()
# else:
#     fixed_buy = st.sidebar.number_input("Fixed grid buy price (€/kWh)", value=0.30)
#     fixed_sell = st.sidebar.number_input("Fixed grid sell price (€/kWh)", value=0.08)
#     prices_full = None

# if prices_full is not None:
#     df_prices = prices_full.reset_index()
#     df_prices.columns = ["timestamp", "price_EUR_kWh"]

#     chart_prices = (
#         alt.Chart(df_prices)
#         .mark_line()
#         .encode(
#             x="timestamp:T",
#             y="price_EUR_kWh:Q",
#             tooltip=["timestamp", "price_EUR_kWh"]
#         )
#         .properties(height=300)
#     )
#     st.altair_chart(chart_prices, use_container_width=True)

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 3 — Choose the Situation
# # -------------------------------------------------
# st.header("3. Choose the Situation")

# horizon_choice = st.sidebar.selectbox(
#     "Simulation horizon",
#     ["24h", "48h", "72h", "Full period"]
# )

# H_map = {"24h": 96, "48h": 192, "72h": 288, "Full period": len(times_full)}
# H = H_map[horizon_choice]

# st.write(
#     """
#     Different weeks lead to different outcomes.
#     Short horizons show daily behavior, longer horizons show systemic effects.
#     """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 4 — How Homes Can Respond
# # -------------------------------------------------
# st.header("4. How Homes Can Respond")

# local_price_factor = st.sidebar.slider(
#     "Local trading price (fraction of grid buy price)",
#     0.1, 1.0, 0.8
# )

# battery_cap = st.sidebar.number_input(
#     "Battery capacity per household (kWh)",
#     value=7.0, min_value=0.0
# )

# battery_eff = st.sidebar.slider(
#     "Battery efficiency",
#     0.7, 1.0, 0.95
# )

# st.write(
#     """
#     Homes can store energy in batteries and trade surplus locally.
#     These choices strongly affect both cost and grid dependence.
#     """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 5 — Run the Experiment
# # -------------------------------------------------
# st.header("5. Run the Experiment")

# run_button = st.button("Run Optimization")

# if run_button:

#     # Select time window
#     if prices_full is not None:
#         overlap = times_full[
#             (times_full >= prices_full.index.min()) &
#             (times_full <= prices_full.index.max())
#         ]
#         times = overlap[:H]
#         price_buy = prices_full.reindex(times).ffill().bfill()
#         price_sell = None
#     else:
#         times = times_full[:H]
#         price_buy = pd.Series([fixed_buy] * len(times), index=times)
#         price_sell = pd.Series([fixed_sell] * len(times), index=times)

#     households = {
#         h: df.reindex(times).ffill().bfill()
#         for h, df in households_all.items()
#     }

#     battery_cfg = {
#         h: {
#             "capacity": battery_cap,
#             "soc0": 0.2,
#             "charge_eff": battery_eff,
#             "discharge_eff": battery_eff,
#         }
#         for h in households
#     }

#     st.info("Solving neighborhood energy optimization…")

#     try:
#         with st.spinner("Optimizing energy flows…"):
#             ledger, metrics, schedules, homes, times_out = optimize_neighborhood_15min(
#                 households=households,
#                 times=times,
#                 price_buy_series=price_buy,
#                 price_sell_series=price_sell,
#                 local_price_factor=local_price_factor,
#                 battery_config=battery_cfg,
#             )
#         st.success("Optimization completed")
#     except Exception as e:
#         st.error(f"Optimization failed: {e}")
#         st.stop()

#     st.markdown("---")

#     # -------------------------------------------------
#     # CHAPTER 6 — What Happened?
#     # -------------------------------------------------
#     st.header("6. What Happened in the Neighborhood?")

#     # -------------------------------------------------
#     # Baseline vs Optimized comparison
#     # -------------------------------------------------
#     st.subheader("Baseline vs Smart Coordination")

#     # Prepare price arrays
#     price_buy_arr = price_buy.values if isinstance(price_buy, pd.Series) else np.array(price_buy)
#     price_sell_arr = (
#         price_sell.values if isinstance(price_sell, pd.Series)
#         else price_buy_arr * 0.25
#     )

#     baseline_cost = compute_baseline_cost(
#         households=households,
#         times=times,
#         price_buy=price_buy_arr,
#         price_sell=price_sell_arr
#     )

#     optimized_cost = metrics["net_cost_eur"].sum()

#     savings_pct = 0.0
#     if baseline_cost > 0:
#         savings_pct = 100 * (baseline_cost - optimized_cost) / baseline_cost


#     col1, col2 = st.columns(2)

#     with col1:
#         st.metric(
#             label="What if we do nothing?",
#             value=f"€ {baseline_cost:,.2f}",
#             help="No batteries, no local trading. Homes buy/sell directly from the grid."
#         )

#     with col2:
#         st.metric(
#             label="With smart coordination",
#             value=f"€ {optimized_cost:,.2f}",
#             delta=f"-{savings_pct:.1f}%",
#             help="Savings compared to doing nothing"
#         )
#     import time

#     st.markdown("### How savings appear over time")

#     placeholder = st.empty()

#     steps = 30
#     for i in range(steps + 1):
#         interp_cost = baseline_cost - (baseline_cost - optimized_cost) * (i / steps)
#         placeholder.metric(
#             label="Neighborhood total cost (€)",
#             value=f"€ {interp_cost:,.2f}",
#             delta=f"€ {baseline_cost - interp_cost:,.2f} saved"
#         )
#         time.sleep(0.03)



#     st.subheader("Costs per Household")
#     st.dataframe(metrics.style.format("{:,.2f}"))

#     st.subheader("Grid Interaction")
#     grid_imp = ledger[ledger["source"] == "grid_buy"].groupby("ts")["qty_kwh"].sum()
#     grid_exp = ledger[ledger["source"] == "grid_sell"].groupby("ts")["qty_kwh"].sum()

#     fig, ax = plt.subplots(figsize=(12, 4))
#     if not grid_imp.empty:
#         ax.plot(grid_imp.index, grid_imp.values, label="Grid import")
#     if not grid_exp.empty:
#         ax.plot(grid_exp.index, grid_exp.values, label="Grid export")
#     ax.legend()
#     st.pyplot(fig)

#     st.subheader("Local Energy Sharing")
#     local_trades = ledger[ledger["source"].str.contains("local")]
#     if not local_trades.empty:
#         lt = local_trades.groupby("ts")["qty_kwh"].sum()
#         fig2, ax2 = plt.subplots(figsize=(12, 4))
#         ax2.plot(lt.index, lt.values)
#         st.pyplot(fig2)
#     else:
#         st.info("No local trading occurred.")

#     st.subheader("Battery Behavior")
#     soc = schedules["soc"][:, 1:].sum(axis=0)
#     fig3, ax3 = plt.subplots(figsize=(12, 4))
#     ax3.plot(times, soc)
#     ax3.set_ylabel("kWh")
#     st.pyplot(fig3)

#     st.markdown("---")

#     st.subheader("Download Results")
#     st.download_button("Download ledger CSV", ledger.to_csv(index=False), "ledger.csv")
#     st.download_button("Download metrics CSV", metrics.to_csv(), "metrics.csv")





# # app_streamlit.py
# import streamlit as st
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import altair as alt
# import time

# from simulation_trading_15min import (
#     resample_households_to_15min,
#     load_price_series,
#     optimize_neighborhood_15min
# )

# # -------------------------------------------------
# # Page configuration
# # -------------------------------------------------
# st.set_page_config(
#     page_title="Smart Energy Trading — A Neighborhood Story",
#     layout="wide"
# )

# # -------------------------------------------------
# # TITLE & INTRO
# # -------------------------------------------------
# st.title("🏘️ What If Your Neighborhood Shared Energy Smarter?")

# st.markdown(
# """
# Every day, homes consume electricity, solar panels generate power,
# and prices change hour by hour.

# Most neighborhoods **do nothing** —
# each home buys from the grid on its own.

# This interactive story shows what happens when neighbors  
# **coordinate, store energy, and trade locally.**
# """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 1 — MEET THE NEIGHBORHOOD
# # -------------------------------------------------
# st.header("1️⃣ Meet the Neighborhood")

# folder = st.sidebar.text_input("📂 Household data folder", "houses_data")

# try:
#     with st.spinner("Loading household energy data…"):
#         households_all, times_full = resample_households_to_15min(folder)
# except Exception as e:
#     st.error(f"Failed to load household data: {e}")
#     st.stop()

# st.success(f"🏠 {len(households_all)} households loaded")

# st.write(
#     f"""
#     **Time period:**  
#     {times_full.min()} → {times_full.max()}  
#     ({len(times_full)} 15-minute intervals)
#     """
# )

# # Aggregate consumption & generation
# total_cons = sum(df["consumption_kwh"] for df in households_all.values())
# total_gen = sum(df["generation_kwh"] for df in households_all.values())

# df_neigh = pd.DataFrame(
#     {
#         "timestamp": times_full,
#         "Electricity use": total_cons.values,
#         "Solar generation": total_gen.values,
#     }
# )

# st.subheader("🔌 How the neighborhood behaves")

# chart_neigh = (
#     alt.Chart(df_neigh)
#     .transform_fold(["Electricity use", "Solar generation"])
#     .mark_line()
#     .encode(
#         x="timestamp:T",
#         y="value:Q",
#         color="key:N"
#     )
#     .properties(height=300)
# )

# st.altair_chart(chart_neigh, use_container_width=True)

# st.caption(
# """
# This is the **raw reality**:
# homes consume energy, solar produces energy —
# but no coordination yet.
# """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 2 — THE ENERGY MARKET
# # -------------------------------------------------
# st.header("2️⃣ The Energy Market")

# use_real_prices = st.sidebar.checkbox(
#     "📈 Use real Luxembourg day-ahead prices",
#     value=True
# )

# if use_real_prices:
#     try:
#         with st.spinner("Loading real electricity prices…"):
#             prices_full = load_price_series("lux_prices_merged.csv")
#         st.success("💶 Real price data loaded")
#     except Exception as e:
#         st.error(f"Could not load price data: {e}")
#         st.stop()
# else:
#     fixed_buy = st.sidebar.number_input("Grid buy price (€/kWh)", value=0.30)
#     fixed_sell = st.sidebar.number_input("Grid sell price (€/kWh)", value=0.08)
#     prices_full = None

# if prices_full is not None:
#     df_prices = prices_full.reset_index()
#     df_prices.columns = ["timestamp", "price_EUR_kWh"]

#     st.subheader("💸 How electricity prices change")

#     chart_prices = (
#         alt.Chart(df_prices)
#         .mark_line(color="#e4572e")
#         .encode(
#             x="timestamp:T",
#             y="price_EUR_kWh:Q",
#             tooltip=["timestamp", "price_EUR_kWh"]
#         )
#         .properties(height=300)
#     )

#     st.altair_chart(chart_prices, use_container_width=True)

#     st.caption(
#         "Prices rise and fall — this is why timing and coordination matter."
#     )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 3 — CHOOSE THE SITUATION
# # -------------------------------------------------
# st.header("3️⃣ Choose the Situation")

# horizon_choice = st.sidebar.selectbox(
#     "⏱️ How long should we observe the neighborhood?",
#     ["One day", "Two days", "Three days", "Entire period"]
# )

# H_map = {
#     "One day": 96,
#     "Two days": 192,
#     "Three days": 288,
#     "Entire period": len(times_full)
# }

# H = H_map[horizon_choice]

# st.info(
# """
# Short periods show daily behavior.  
# Longer periods reveal system-level effects.
# """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 4 — HOW HOMES CAN RESPOND
# # -------------------------------------------------
# st.header("4️⃣ How Homes Can Respond")

# local_price_factor = st.sidebar.slider(
#     "🤝 How cheap is local energy vs grid?",
#     0.1, 1.0, 0.8
# )

# battery_cap = st.sidebar.number_input(
#     "🔋 Battery size per home (kWh)",
#     value=7.0, min_value=0.0
# )

# battery_eff = st.sidebar.slider(
#     "⚙️ Battery efficiency",
#     0.7, 1.0, 0.95
# )

# st.caption(
# """
# Homes can store cheap energy, avoid expensive hours,
# and share surplus with neighbors.
# """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 5 — RUN THE EXPERIMENT
# # -------------------------------------------------
# st.header("5️⃣ Run the Experiment")

# st.warning(
# """
# ### What happens if we do nothing?

# • Each home buys electricity alone  
# • Solar surplus is under-used  
# • Batteries sit idle  
# • The grid does all the work  

# This is the **default reality** today.
# """
# )

# run_button = st.button("🚀 Run the neighborhood experiment")

# if run_button:

#     # Select time window
#     if prices_full is not None:
#         overlap = times_full[
#             (times_full >= prices_full.index.min()) &
#             (times_full <= prices_full.index.max())
#         ]
#         times = overlap[:H]
#         price_buy = prices_full.reindex(times).ffill().bfill()
#         price_sell = None
#     else:
#         times = times_full[:H]
#         price_buy = pd.Series([fixed_buy] * len(times), index=times)
#         price_sell = pd.Series([fixed_sell] * len(times), index=times)

#     households = {
#         h: df.reindex(times).ffill().bfill()
#         for h, df in households_all.items()
#     }

#     battery_cfg = {
#         h: {
#             "capacity": battery_cap,
#             "soc0": 0.2,
#             "charge_eff": battery_eff,
#             "discharge_eff": battery_eff,
#         }
#         for h in households
#     }

#     st.info("🧠 Optimizing how the neighborhood uses energy…")

#     try:
#         with st.spinner("Solving the energy puzzle…"):
#             ledger, metrics, schedules, homes, times_out = optimize_neighborhood_15min(
#                 households=households,
#                 times=times,
#                 price_buy_series=price_buy,
#                 price_sell_series=price_sell,
#                 local_price_factor=local_price_factor,
#                 battery_config=battery_cfg,
#             )
#         st.success("✅ Optimization complete")
#     except Exception as e:
#         st.error(f"Optimization failed: {e}")
#         st.stop()

#     st.markdown("---")

#     # -------------------------------------------------
#     # CHAPTER 6 — WHAT CHANGED?
#     # -------------------------------------------------
#     st.header("6️⃣ What Changed in the Neighborhood?")

#     baseline_cost = (
#         price_buy.values @
#         sum(df["consumption_kwh"].values for df in households.values())
#     )
#     optimized_cost = metrics["net_cost_eur"].sum()

#     col1, col2 = st.columns(2)

#     with col1:
#         st.subheader("😐 If We Do Nothing")
#         st.metric("Total cost", f"€ {baseline_cost:,.0f}")
#         st.caption("Homes act alone")

#     with col2:
#         st.subheader("🤝 With Smart Coordination")
#         st.metric(
#             "Total cost",
#             f"€ {optimized_cost:,.0f}",
#             delta=f"-€ {baseline_cost - optimized_cost:,.0f}"
#         )
#         st.caption("Homes share & store energy")

#     savings_pct = 100 * (baseline_cost - optimized_cost) / baseline_cost

#     st.success(
#         f"💡 **The neighborhood saves {savings_pct:.1f}% by working together**"
#     )

#     st.markdown("### ⏳ How savings appear over time")
#     placeholder = st.empty()

#     for i in range(30):
#         interp = baseline_cost - (baseline_cost - optimized_cost) * (i / 30)
#         placeholder.metric(
#             "Neighborhood cost (€)",
#             f"€ {interp:,.0f}",
#             delta=f"€ {baseline_cost - interp:,.0f} saved"
#         )
#         time.sleep(0.03)

#     st.markdown("---")

#     st.header("📥 Download Results")
#     st.download_button("Download ledger (CSV)", ledger.to_csv(index=False))
#     st.download_button("Download metrics (CSV)", metrics.to_csv())





# import streamlit as st
# import pandas as pd
# import numpy as np
# import matplotlib.pyplot as plt
# import altair as alt

# from simulation_trading_15min import (
#     resample_households_to_15min,
#     load_price_series,
#     optimize_neighborhood_15min
# )

# # -------------------------------------------------
# # Page config
# # -------------------------------------------------
# st.set_page_config(
#     page_title="Smart Energy Trading – Neighborhood Story",
#     layout="wide"
# )

# st.title("Smart Energy Trading in a Neighborhood")

# st.markdown(
#     """
#     This interactive simulation shows how a neighborhood uses electricity today,
#     and how smarter coordination can reduce costs and grid stress.
#     """
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 1 — Meet the Neighborhood
# # -------------------------------------------------
# st.header("1. Meet the Neighborhood")

# folder = st.sidebar.text_input("Household data folder", "houses_data")

# try:
#     with st.spinner("Loading household data..."):
#         households_all, times_full = resample_households_to_15min(folder)
# except Exception as e:
#     st.error(f"Failed to load household data: {e}")
#     st.stop()

# st.success(f"{len(households_all)} households loaded")

# st.write(
#     f"""
#     **Data period:**  
#     {times_full.min()} → {times_full.max()}  
#     ({len(times_full)} 15-minute intervals)
#     """
# )

# # Aggregate demand vs generation
# total_cons = sum(df["consumption_kwh"] for df in households_all.values())
# total_gen = sum(df["generation_kwh"] for df in households_all.values())

# df_neigh = pd.DataFrame(
#     {
#         "timestamp": times_full,
#         "Consumption": total_cons.values,
#         "Generation": total_gen.values,
#     }
# )

# chart_neigh = (
#     alt.Chart(df_neigh)
#     .transform_fold(["Consumption", "Generation"])
#     .mark_line()
#     .encode(
#         x="timestamp:T",
#         y="value:Q",
#         color="key:N"
#     )
#     .properties(height=300)
# )

# st.altair_chart(chart_neigh, use_container_width=True)

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 2 — The Energy Market
# # -------------------------------------------------
# st.header("2. The Energy Market")

# use_real_prices = st.sidebar.checkbox(
#     "Use real Luxembourg day-ahead prices",
#     value=True
# )

# if use_real_prices:
#     try:
#         with st.spinner("Loading price data..."):
#             prices_full = load_price_series("lux_prices_merged.csv")
#         st.success(
#             f"Price data loaded ({prices_full.index.min()} → {prices_full.index.max()})"
#         )
#     except Exception as e:
#         st.error(f"Could not load price data: {e}")
#         st.stop()
# else:
#     fixed_buy = st.sidebar.number_input("Fixed grid buy price (€/kWh)", value=0.30)
#     fixed_sell = st.sidebar.number_input("Fixed grid sell price (€/kWh)", value=0.08)
#     prices_full = None

# if prices_full is not None:
#     df_prices = prices_full.reset_index()
#     df_prices.columns = ["timestamp", "price_EUR_kWh"]

#     chart_prices = (
#         alt.Chart(df_prices)
#         .mark_line()
#         .encode(
#             x="timestamp:T",
#             y="price_EUR_kWh:Q"
#         )
#         .properties(height=300)
#     )
#     st.altair_chart(chart_prices, use_container_width=True)

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 3 — Choose the Situation
# # -------------------------------------------------
# st.header("3. Choose the Situation")

# horizon_choice = st.sidebar.selectbox(
#     "Simulation horizon",
#     ["24h", "48h", "72h", "Full period"]
# )

# H_map = {"24h": 96, "48h": 192, "72h": 288, "Full period": len(times_full)}
# H = H_map[horizon_choice]

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 4 — How Homes Can Respond
# # -------------------------------------------------
# st.header("4. How Homes Can Respond")

# local_price_factor = st.sidebar.slider(
#     "Local trading price (fraction of grid buy price)",
#     0.1, 1.0, 0.8
# )

# battery_cap = st.sidebar.number_input(
#     "Battery capacity per household (kWh)",
#     value=7.0, min_value=0.0
# )

# battery_eff = st.sidebar.slider(
#     "Battery efficiency",
#     0.7, 1.0, 0.95
# )

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 5 — Run the Experiment
# # -------------------------------------------------
# st.header("5. Run the Experiment")

# run_button = st.button("Run Optimization")

# if run_button:

#     # Select time window
#     if prices_full is not None:
#         overlap = times_full[
#             (times_full >= prices_full.index.min()) &
#             (times_full <= prices_full.index.max())
#         ]
#         times = overlap[:H]
#         price_buy = prices_full.reindex(times).ffill().bfill()
#         price_sell = None
#     else:
#         times = times_full[:H]
#         price_buy = pd.Series([fixed_buy] * len(times), index=times)
#         price_sell = pd.Series([fixed_sell] * len(times), index=times)

#     households = {
#         h: df.reindex(times).ffill().bfill()
#         for h, df in households_all.items()
#     }

#     battery_cfg = {
#         h: {
#             "capacity": battery_cap,
#             "soc0": 0.2,
#             "charge_eff": battery_eff,
#             "discharge_eff": battery_eff,
#         }
#         for h in households
#     }

#     st.info("Solving neighborhood energy optimization…")

#     try:
#         with st.spinner("Optimizing energy flows…"):
#             ledger, metrics, schedules, homes, times_out = optimize_neighborhood_15min(
#                 households=households,
#                 times=times,
#                 price_buy_series=price_buy,
#                 price_sell_series=price_sell,
#                 local_price_factor=local_price_factor,
#                 battery_config=battery_cfg,
#             )

#         # ✅ STORE RESULTS ONCE
#         st.session_state["results"] = {
#             "ledger": ledger,
#             "metrics": metrics,
#             "schedules": schedules,
#             "times": times_out
#         }

#         st.success("Optimization completed")

#     except Exception as e:
#         st.error(f"Optimization failed: {e}")
#         st.stop()

# st.markdown("---")

# # -------------------------------------------------
# # CHAPTER 6 — What Happened? (Visual Neighborhood)
# # -------------------------------------------------
# st.header("6. What Happened in the Neighborhood?")
# st.markdown("### Compare scenarios")

# scenario = st.radio(
#     "View scenario:",
#     ["Optimized neighborhood", "What if we do nothing?"],
#     horizontal=True
# )


# if "results" not in st.session_state:
#     st.info("Run the optimization to see results.")
#     st.stop()

# ledger = st.session_state["results"]["ledger"]
# metrics = st.session_state["results"]["metrics"]
# schedules = st.session_state["results"]["schedules"]
# times = st.session_state["results"]["times"]

# # -------------------------------------------------
# # Timeline slider (NO re-optimization)
# # -------------------------------------------------
# t_idx = st.slider(
#     "Move through the day",
#     0,
#     len(times) - 1,
#     value=0,
#     help="Slide through the day to see how the neighborhood behaves"
# )

# current_time = times[t_idx]
# st.markdown(f"### Snapshot at {current_time}")

# # -------------------------------------------------
# # Create neighborhood layout (fixed positions)
# # -------------------------------------------------
# houses = list(metrics.index)

# np.random.seed(42)
# coords = pd.DataFrame({
#     "house": houses,
#     "x": np.tile(np.arange(5), 4),   # 5 columns
#     "y": np.repeat(np.arange(4), 5)  # 4 rows
# })

# # -------------------------------------------------
# # Compute per-house status at this timestep
# # -------------------------------------------------
# ledger_t = ledger[ledger["ts"] == current_time]

# status = []
# for h in houses:
#     bought = ledger_t[(ledger_t["buyer"] == h)]["qty_kwh"].sum()
#     sold = ledger_t[(ledger_t["seller"] == h)]["qty_kwh"].sum()
#     net = sold - bought
#     status.append(net)

# coords["net_energy"] = status

# # Battery SOC (end of step)
# soc_now = schedules["soc"][:, t_idx + 1]
# coords["soc"] = soc_now

# # Color categories
# coords["state"] = pd.cut(
#     coords["net_energy"],
#     bins=[-1e9, -0.01, 0.01, 1e9],
#     labels=["Importing", "Balanced", "Exporting"]
# )

# # -------------------------------------------------
# # House names (human-friendly)
# # -------------------------------------------------
# names = [
#     "Alice", "Bob", "Charlie", "Diana", "Ethan",
#     "Fatima", "George", "Hannah", "Ibrahim", "Julia",
#     "Karl", "Lina", "Mateo", "Nina", "Omar",
#     "Priya", "Quentin", "Rita", "Sam", "Tina"
# ]
# coords["name"] = names[:len(coords)]

# # -------------------------------------------------
# # Select household (click simulation via dropdown)
# # -------------------------------------------------
# st.markdown("### Click a home to see its story")
# selected_name = st.selectbox(
#     "Select a household",
#     coords["name"].tolist()
# )

# selected_house = coords[coords["name"] == selected_name].iloc[0]

# # -------------------------------------------------
# # Neighborhood Map (Clickable-style)
# # -------------------------------------------------
# st.subheader("🏘️ Neighborhood Map")

# map_chart = (
#     alt.Chart(coords)
#     .mark_circle(stroke="black", strokeWidth=1)
#     .encode(
#         x=alt.X("x:Q", axis=None),
#         y=alt.Y("y:Q", axis=None),
#         size=alt.Size("soc:Q", scale=alt.Scale(range=[200, 1200]), legend=None),
#         color=alt.Color(
#             "state:N",
#             scale=alt.Scale(
#                 domain=["Importing", "Balanced", "Exporting"],
#                 range=["#e74c3c", "#95a5a6", "#2ecc71"]
#             ),
#             legend=alt.Legend(title="Energy status")
#         ),
#         tooltip=["name", "state", "soc"]
#     )
#     .properties(width=600, height=400)
# )

# st.altair_chart(map_chart, use_container_width=True)

# # -------------------------------------------------
# # Household Story Card
# # -------------------------------------------------
# st.markdown("---")
# st.subheader(f"🏠 {selected_house['name']}'s Story")

# net = selected_house["net_energy"]
# soc_pct = (selected_house["soc"] / schedules["soc"].max()) * 100

# if net > 0:
#     story = (
#         f"{selected_house['name']} is producing more energy than needed right now. "
#         "The excess electricity is shared with neighbors or sold to the grid."
#     )
# elif net < 0:
#     story = (
#         f"{selected_house['name']} needs extra electricity at this moment. "
#         "Energy is being drawn from the grid or nearby homes."
#     )
# else:
#     story = (
#         f"{selected_house['name']} is perfectly balanced — producing and consuming "
#         "roughly the same amount of energy."
#     )

# st.info(story)

# # Battery bar
# st.markdown("**Battery level**")
# st.progress(min(1.0, selected_house["soc"] / max(1e-6, schedules["soc"].max())))

# # -------------------------------------------------
# # Simple before/after feel (no tables)
# # -------------------------------------------------
# cost = metrics.loc[selected_house["house"], "net_cost_eur"]
# st.metric(
#     label="Total energy cost so far (€)",
#     value=f"{cost:,.0f}"
# )


# st.markdown("---")

# st.subheader("Download Results")
# st.download_button("Download ledger CSV", ledger.to_csv(index=False), "ledger.csv")
# st.download_button("Download metrics CSV", metrics.to_csv(), "metrics.csv")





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

