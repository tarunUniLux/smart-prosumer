# simulation_trading_15min.py
"""
Optimized 15-minute simulation & optimizer for neighborhood energy trading.

Functions:
 - resample_households_to_15min(folder) -> (households_dict, times_index)
 - load_price_series(csv_file="lux_prices_merged.csv") -> pd.Series (index=DatetimeIndex, name="price_EUR_kWh")
 - optimize_neighborhood_15min(households, times, price_buy_series, price_sell_series=None, local_price_factor=0.8, battery_config=None)
"""

import os
import pandas as pd
import numpy as np
import cvxpy as cp


# ----------------------------
# 1) Resample households to 15-min
# ----------------------------
def resample_households_to_15min(folder):
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"Folder not found: {folder}")

    files = sorted([f for f in os.listdir(folder) if f.endswith(".csv")])
    if not files:
        raise FileNotFoundError(f"No CSV files found in folder: {folder}")

    raw_houses = {}
    time_indices = []

    for fname in files:
        path = os.path.join(folder, fname)
        df = pd.read_csv(path)

        ts_candidates = ["utc_time", "timestamp", "time", "ts", "datetime"]
        ts_col = next((c for c in ts_candidates if c in df.columns), None)
        if ts_col is None:
            ts_col = df.columns[0]
            df = df.rename(columns={ts_col: "utc_time"})
            ts_col = "utc_time"

        df[ts_col] = pd.to_datetime(df[ts_col], errors="coerce")
        df = df.dropna(subset=[ts_col])
        if df.empty:
            continue

        df = df.sort_values(ts_col).set_index(ts_col)

        for col in ["consumption_kwh", "generation_kwh", "pv_capacity_kw"]:
            if col not in df.columns:
                df[col] = 0.0

        df_15 = df.resample("15min").interpolate(method="time").ffill().bfill()
        house_name = os.path.splitext(fname)[0]
        # raw_houses[house_name] = df_15[["consumption_kwh", "generation_kwh", "pv_capacity_kw"]].copy()
        
        SCALE = 0.001  # 🔧 convert building-scale → household-scale

        df_15[["consumption_kwh", "generation_kwh"]] *= SCALE

        raw_houses[house_name] = df_15[
            ["consumption_kwh", "generation_kwh", "pv_capacity_kw"]
        ].copy()





        time_indices.append(df_15.index)

    if not time_indices:
        raise ValueError("No valid household CSVs found or all files empty.")

    start = min(idx.min() for idx in time_indices)
    end = max(idx.max() for idx in time_indices)
    full_idx = pd.date_range(start=start, end=end, freq="15min")

    houses_15 = {}
    for h, df in raw_houses.items():
        df2 = df.reindex(full_idx)
        df2[["consumption_kwh", "generation_kwh"]] = df2[["consumption_kwh", "generation_kwh"]].interpolate(method="time").ffill().bfill()
        df2["pv_capacity_kw"] = df2["pv_capacity_kw"].fillna(method="ffill").fillna(0.0)
        houses_15[h] = df2

    return houses_15, full_idx


# ----------------------------
# 2) Load price series robustly
# ----------------------------
def load_price_series(csv_file="lux_prices_merged.csv"):
    if not os.path.isfile(csv_file):
        raise FileNotFoundError(f"Price CSV not found: {csv_file}")

    df = pd.read_csv(csv_file)

    ts_candidates = ["timestamp", "utc_time", "time", "ts", "datetime"]
    ts_col = next((c for c in ts_candidates if c in df.columns), None)
    if ts_col is None:
        raise ValueError("No timestamp column found in price CSV.")

    df[ts_col] = pd.to_datetime(df[ts_col], errors="coerce")
    df = df.dropna(subset=[ts_col])
    if df.empty:
        raise ValueError("Price CSV has no valid timestamps.")

    df = df.sort_values(ts_col)
    df = df.drop_duplicates(subset=[ts_col], keep="first")

    price_candidates = ["price_EUR_MWh", "price_EUR_kWh", "price_kwh", "price", "amount"]
    p_col = next((c for c in price_candidates if c in df.columns), None)
    if p_col is None:
        raise ValueError("No price column found in price CSV.")

    if "mwh" in p_col.lower():
        df["price_EUR_kWh"] = df[p_col] / 1000.0
    else:
        df["price_EUR_kWh"] = df[p_col]

    ser = df[[ts_col, "price_EUR_kWh"]].set_index(ts_col)["price_EUR_kWh"].sort_index()
    ser.index.name = "timestamp"

    full_idx = pd.date_range(start=ser.index.min(), end=ser.index.max(), freq="15min")
    ser = ser.reindex(full_idx)
    ser = ser.interpolate(method="time").ffill().bfill()
    ser.name = "price_EUR_kWh"
    return ser


# ----------------------------
# 3) Optimized vectorized LP (battery model A) — patched for numerical safety
# ----------------------------
def optimize_neighborhood_15min(households, times, price_buy_series,
                                price_sell_series=None, local_price_factor=0.8,
                                battery_config=None,
                                osqp_options=None):
    homes = list(households.keys())
    if len(homes) == 0:
        raise ValueError("No households provided.")
    N = len(homes)
    H = len(times)

    # Build numpy arrays for cons/gen (N x H)
    cons = np.vstack([households[h]["consumption_kwh"].reindex(times).values for h in homes])
    gen = np.vstack([households[h]["generation_kwh"].reindex(times).values for h in homes])

    # Price vectors aligned to times
    if isinstance(price_buy_series, pd.Series):
        p_buy = price_buy_series.reindex(times).interpolate(method="time").ffill().bfill().values
    else:
        p_buy = np.asarray(price_buy_series)
        if p_buy.shape[0] != H:
            raise ValueError("price_buy_series length must equal number of time steps")

    if price_sell_series is None:
        p_sell = p_buy * 0.25
    else:
        if isinstance(price_sell_series, pd.Series):
            p_sell = price_sell_series.reindex(times).interpolate(method="time").ffill().bfill().values
        else:
            p_sell = np.asarray(price_sell_series)
            if p_sell.shape[0] != H:
                raise ValueError("price_sell_series length must equal number of time steps")

    # Safety checks & clamps to avoid arbitrage / unbounded behavior
    # ensure numeric finite
    if not np.all(np.isfinite(p_buy)):
        raise ValueError("price_buy_series contains non-finite values.")
    if not np.all(np.isfinite(p_sell)):
        raise ValueError("price_sell_series contains non-finite values.")

    # clamp p_sell <= p_buy (no sell-higher-than-buy)
    p_sell = np.minimum(p_sell, p_buy)

    # local price (fraction of buy price) — ensure <= p_buy
    p_local = np.minimum(p_buy * float(local_price_factor), p_buy)

    # Battery parameters per house
    caps = np.zeros(N, dtype=float)
    soc0 = np.zeros(N, dtype=float)
    eta_c = np.ones(N, dtype=float)
    eta_d = np.ones(N, dtype=float)
    if battery_config is None:
        battery_config = {}
    for i, h in enumerate(homes):
        cfg = battery_config.get(h, {})
        caps[i] = max(0.0, float(cfg.get("capacity", 0.0)))
        soc0[i] = max(0.0, float(cfg.get("soc0", 0.0))) * caps[i]
        eta_c[i] = float(cfg.get("charge_eff", 0.95))
        eta_d[i] = float(cfg.get("discharge_eff", 0.95))
        # avoid zero efficiencies
        if eta_c[i] <= 0:
            eta_c[i] = 1e-3
        if eta_d[i] <= 0:
            eta_d[i] = 1e-3

    # CVXPY variables (vectorized shapes)
    b_c = cp.Variable((N, H), nonneg=True)       # charge energy (kWh)
    b_d = cp.Variable((N, H), nonneg=True)       # discharge energy (kWh)
    soc = cp.Variable((N, H + 1), nonneg=True)   # SOC across H+1 points (soc[:,0] initial)
    g_buy = cp.Variable((N, H), nonneg=True)     # grid import
    g_sell = cp.Variable((N, H), nonneg=True)    # grid export
    sell_pool = cp.Variable((N, H), nonneg=True)
    buy_pool = cp.Variable((N, H), nonneg=True)

    # reshape params for broadcasting
    caps_col = caps.reshape((N, 1))
    eta_c_col = eta_c.reshape((N, 1))
    eta_d_col = eta_d.reshape((N, 1))

    constraints = []

    # initial SOC
    constraints.append(soc[:, 0] == soc0)

    # SOC dynamics (vectorized)
    constraints.append(
        soc[:, 1:] == soc[:, :-1] + cp.multiply(b_c, eta_c_col) - cp.multiply(b_d, 1.0 / eta_d_col)
    )

    # SOC bounds
    constraints.append(soc[:, 1:] >= 0)
    constraints.append(soc[:, 1:] <= caps_col)

    # Charging/discharging limits (DCP-safe - linear)
    constraints.append(b_c <= caps_col - soc[:, :-1])         # if RHS negative, b_c -> 0
    constraints.append(b_d <= cp.multiply(soc[:, :-1], eta_d_col))

    # Energy balance (vectorized across houses & times)
    constraints.append(
        cp.Constant(gen) + g_buy + buy_pool + cp.multiply(b_d, eta_d_col)
        == cp.Constant(cons) + g_sell + sell_pool + cp.multiply(b_c, 1.0 / eta_c_col)
    )

    # Pool matching per timestep (vectorized)
    constraints.append(cp.sum(buy_pool, axis=0) == cp.sum(sell_pool, axis=0))

    # Numerical stability simple non-neg constraints already present

    # Objective (vectorized)
    p_buy_c = cp.Constant(p_buy)     # shape (H,)
    p_sell_c = cp.Constant(p_sell)
    p_local_c = cp.Constant(p_local)

    sum_g_buy = cp.sum(g_buy, axis=0)    # (H,)
    sum_g_sell = cp.sum(g_sell, axis=0)
    sum_buy_pool = cp.sum(buy_pool, axis=0)
    sum_sell_pool = cp.sum(sell_pool, axis=0)

    cost_grid_buy = cp.sum(cp.multiply(p_buy_c, sum_g_buy))
    revenue_grid_sell = cp.sum(cp.multiply(p_sell_c, sum_g_sell))
    cost_local_buy = cp.sum(cp.multiply(p_local_c, sum_buy_pool))
    revenue_local_sell = cp.sum(cp.multiply(p_local_c, sum_sell_pool))

    # tiny regularizer to avoid numerical directions (keeps objective strictly coercive)
    reg_eps = 1e-6
    reg_term = reg_eps * (cp.sum(sum_g_buy) + cp.sum(sum_g_sell) + cp.sum(sum_buy_pool) + cp.sum(sum_sell_pool))

    total_cost = cost_grid_buy - revenue_grid_sell + cost_local_buy - revenue_local_sell + reg_term
    objective = cp.Minimize(total_cost)

    problem = cp.Problem(objective, constraints)

    # OSQP solver options: slightly more generous defaults if none provided
    if osqp_options is None:
        osqp_options = dict(warm_start=True, eps_abs=5e-4, eps_rel=5e-4, max_iter=100000, verbose=False, scaling=10, adaptive_rho=True)

    # Solve: prefer OSQP (fast for large QP/LP), fallback to ECOS
    try:
        problem.solve(solver=cp.OSQP, verbose=False, **osqp_options)
    except Exception as e:
        # fallback
        try:
            problem.solve(solver=cp.ECOS, verbose=False)
        except Exception as e2:
            raise RuntimeError(f"Both OSQP and ECOS failed: {e} / {e2}")

    # Check result status
    if problem.status not in ["optimal", "optimal_inaccurate"]:
        # include helpful diagnostic info
        raise RuntimeError(f"Optimization finished with status '{problem.status}'. "
                           f"Try relaxing tolerances or reducing horizon. p_buy range [{np.min(p_buy):.4g},{np.max(p_buy):.4g}] caps range [{np.min(caps):.4g},{np.max(caps):.4g}]")

    # Extract results (convert to numpy arrays)
    g_buy_val = np.array(g_buy.value) if g_buy.value is not None else np.zeros((N, H))
    g_sell_val = np.array(g_sell.value) if g_sell.value is not None else np.zeros((N, H))
    buy_pool_val = np.array(buy_pool.value) if buy_pool.value is not None else np.zeros((N, H))
    sell_pool_val = np.array(sell_pool.value) if sell_pool.value is not None else np.zeros((N, H))
    soc_val = np.array(soc.value) if soc.value is not None else np.zeros((N, H+1))
    b_c_val = np.array(b_c.value) if b_c.value is not None else np.zeros((N, H))
    b_d_val = np.array(b_d.value) if b_d.value is not None else np.zeros((N, H))

    # Build ledger and metrics
    ledger_rows = []
    metrics = {h: {'bought_kwh_local': 0., 'bought_kwh_grid': 0., 'sold_kwh_local': 0., 'sold_kwh_grid': 0., 'net_cost_eur': 0.}
               for h in homes}

    for t_idx, ts in enumerate(times):
        p_b = float(p_buy[t_idx])
        p_s = float(p_sell[t_idx])
        p_l = float(p_local[t_idx])
        for i, h in enumerate(homes):
            gb = float(g_buy_val[i, t_idx])
            gs = float(g_sell_val[i, t_idx])
            bp = float(buy_pool_val[i, t_idx])
            sp = float(sell_pool_val[i, t_idx])

            if bp > 1e-9:
                ledger_rows.append({'ts': ts, 'seller': 'local_pool', 'buyer': h, 'qty_kwh': bp, 'price': p_l, 'source': 'local_import'})
                metrics[h]['bought_kwh_local'] += bp
                metrics[h]['net_cost_eur'] += bp * p_l
            if sp > 1e-9:
                ledger_rows.append({'ts': ts, 'seller': h, 'buyer': 'local_pool', 'qty_kwh': sp, 'price': p_l, 'source': 'local_export'})
                metrics[h]['sold_kwh_local'] += sp
                metrics[h]['net_cost_eur'] -= sp * p_l
            if gb > 1e-9:
                ledger_rows.append({'ts': ts, 'seller': 'grid', 'buyer': h, 'qty_kwh': gb, 'price': p_b, 'source': 'grid_buy'})
                metrics[h]['bought_kwh_grid'] += gb
                metrics[h]['net_cost_eur'] += gb * p_b
            if gs > 1e-9:
                ledger_rows.append({'ts': ts, 'seller': h, 'buyer': 'grid', 'qty_kwh': gs, 'price': p_s, 'source': 'grid_sell'})
                metrics[h]['sold_kwh_grid'] += gs
                metrics[h]['net_cost_eur'] -= gs * p_s

    ledger_df = pd.DataFrame(ledger_rows)
    metrics_df = pd.DataFrame(metrics).T

    schedules = {'soc': soc_val, 'charge': b_c_val, 'discharge': b_d_val}

    return ledger_df, metrics_df, schedules, homes, times
