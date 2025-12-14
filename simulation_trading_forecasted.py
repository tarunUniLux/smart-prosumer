# simulation_trading_forecasted.py
"""
Centralized forecast-driven neighborhood energy optimizer (LP).

Input expectations:
- A folder "houses_data_forecast/" or "houses_data/" with per-house CSV files
  (created earlier). Each CSV must have columns:
    - consumption_kwh (hourly)
    - generation_kwh  (hourly)
    - pv_capacity_kw

- The CSV index is 'utc_time' (datetime) and should match across houses.

What this script does:
- Loads all households
- Builds an LP over the full time horizon (H hours)
- Decision variables per household & hour:
    grid_import[h,t] >= 0
    grid_export[h,t] >= 0
    l_import[h,t] >= 0   (local pool import)
    l_export[h,t] >= 0   (local pool export)
    batt_charge[h,t] >= 0
    batt_discharge[h,t] >= 0
    soc[h,t] (state-of-charge)
- Constraints: per-house energy balance, battery SOC dynamics, limits, pool balance:
    sum_h l_export[h,t] == sum_h l_import[h,t]  (local trades balanced)
- Objective: minimize neighborhood cost
    sum_{h,t} (grid_import * grid_buy_price - grid_export * grid_sell_price)
  (local trades are internal; they reduce grid flows and thus reduce cost)

Notes & assumptions:
- Linear model (no integer variables), continuous energy flows.
- Battery efficiencies modeled as charge_eff and discharge_eff.
- Battery charge/discharge power limits are set relative to capacity (can be changed).
- Local price is a policy parameter but does not appear in the neighborhood cost (it's internal);
  however you can compute household-level payments after the optimization using that price.
"""

import os
import glob
from pathlib import Path
import pandas as pd
import numpy as np
import cvxpy as cp

# --------------------------
# User-configurable params
# --------------------------
HOUSE_FOLDER = "houses_data"          # folder where per-house CSVs live (or houses_data_forecast)
HORIZON_HOURS = None                  # if None -> use full horizon from data
GRID_BUY_PRICE = 0.30                 # €/kWh: price to buy from grid
GRID_SELL_PRICE = 0.08                # €/kWh: price for exporting to grid
LOCAL_PRICE = 0.24                    # €/kWh: internal local trade price (for settlement only)
BATTERY_DEFAULT_CAP = 7.0             # kWh default battery capacity when not specified
BATTERY_DEFAULT_SOC0 = 0.2            # fraction (20%) initial SOC
MAX_CHARGE_RATE_PCT = 1.0             # max charge rate as fraction of capacity (kW ~= kWh per hour)
MAX_DISCHARGE_RATE_PCT = 1.0

# --------------------------
# Utilities: load households
# --------------------------
def load_households(folder=HOUSE_FOLDER):
    files = sorted(glob.glob(f"{folder}/house_*.csv"))
    if len(files) == 0:
        raise FileNotFoundError(f"No house_*.csv files found in folder: {folder}")
    households = {}
    for f in files:
        df = pd.read_csv(f, parse_dates=['utc_time'], index_col='utc_time')
        # Ensure columns exist
        for c in ['consumption_kwh', 'generation_kwh', 'pv_capacity_kw']:
            if c not in df.columns:
                raise ValueError(f"House file {f} missing column {c}")
        households[ Path(f).stem ] = df
    # ensure consistent index across households
    idxs = [h.index for h in households.values()]
    base_idx = idxs[0]
    for i, idx in enumerate(idxs[1:], start=1):
        if not base_idx.equals(idx):
            raise ValueError(f"Time index mismatch between households (house_0 vs house_{i})")
    print(f"Loaded {len(households)} households from {folder}")
    return households, base_idx

# --------------------------
# Build & solve LP
# --------------------------
def optimize_neighborhood(households, timeseries_index, grid_buy=GRID_BUY_PRICE, grid_sell=GRID_SELL_PRICE,
                          local_price=LOCAL_PRICE, battery_config=None):
    """
    households: dict {name: DataFrame indexed by timeseries_index with columns consumption_kwh, generation_kwh, pv_capacity_kw}
    timeseries_index: pandas.DatetimeIndex for horizon length H
    battery_config: dict {house: {'capacity': kWh, 'soc0': fraction, 'charge_eff':..., 'discharge_eff':...}} (optional)
    """
    H = len(timeseries_index)
    homes = list(households.keys())
    N = len(homes)

    # create numpy arrays for demands and generation (shape N x H)
    cons = np.vstack([households[h]['consumption_kwh'].values for h in homes])  # N x H
    gen  = np.vstack([households[h]['generation_kwh'].values for h in homes])    # N x H
    pv_cap = np.array([households[h]['pv_capacity_kw'].iloc[0] for h in homes])  # N

    # horizon
    if H == 0:
        raise ValueError("Empty horizon")

    # battery parameters per house
    batt_cap = np.array([ battery_config.get(h, {}).get('capacity', BATTERY_DEFAULT_CAP) if battery_config else BATTERY_DEFAULT_CAP for h in homes ])
    soc0 = np.array([ battery_config.get(h, {}).get('soc0', BATTERY_DEFAULT_SOC0) if battery_config else BATTERY_DEFAULT_SOC0 for h in homes ])
    charge_eff = np.array([ battery_config.get(h, {}).get('charge_eff', 0.95) if battery_config else 0.95 for h in homes ])
    discharge_eff = np.array([ battery_config.get(h, {}).get('discharge_eff', 0.95) if battery_config else 0.95 for h in homes ])
    max_charge = batt_cap * MAX_CHARGE_RATE_PCT
    max_discharge = batt_cap * MAX_DISCHARGE_RATE_PCT

    # Decision variables: each is shape (N,H)
    grid_imp = cp.Variable((N, H), nonneg=True)      # import from grid (kWh)
    grid_exp = cp.Variable((N, H), nonneg=True)      # export to grid (kWh)
    l_imp = cp.Variable((N, H), nonneg=True)        # import from local pool
    l_exp = cp.Variable((N, H), nonneg=True)        # export to local pool
    batt_ch = cp.Variable((N, H), nonneg=True)      # battery charge (kWh into battery)
    batt_dc = cp.Variable((N, H), nonneg=True)      # battery discharge (kWh out of battery)
    soc = cp.Variable((N, H+1))                     # state-of-charge at each step (kWh), soc[:,0] is initial

    # Constraints list
    constraints = []

    # Initial SOC constraints
    for i in range(N):
        constraints += [ soc[i,0] == soc0[i] * batt_cap[i] ]

    # Battery charge/discharge rate limits and soc dynamics
    for t in range(H):
        for i in range(N):
            # charge/discharge bounds
            constraints += [ batt_ch[i,t] <= max_charge[i] ]
            constraints += [ batt_dc[i,t] <= max_discharge[i] ]
            # soc update
            # soc_{t+1} = soc_t + charge*eff - discharge/eff
            constraints += [
                soc[i,t+1] == soc[i,t] + charge_eff[i] * batt_ch[i,t] - (1.0 / discharge_eff[i]) * batt_dc[i,t]
            ]
            # SOC limits
            constraints += [ soc[i,t+1] >= 0.0, soc[i,t+1] <= batt_cap[i] ]

    # Energy balance per house & per hour:
    # generation + grid_imp + l_imp + batt_dc = consumption + batt_ch + l_exp + grid_exp
    for t in range(H):
        for i in range(N):
            constraints += [
                gen[i,t] + grid_imp[i,t] + l_imp[i,t] + batt_dc[i,t]
                == cons[i,t] + batt_ch[i,t] + l_exp[i,t] + grid_exp[i,t]
            ]

    # Local pool balance for each time: sum exports == sum imports
    for t in range(H):
        constraints += [
            cp.sum(l_exp[:,t]) == cp.sum(l_imp[:,t])
        ]

    # Optionally enforce that grid export only happens if there is surplus after pool: (not strictly necessary)
    # but we don't add additional binary constraints; model will route to minimize grid purchases.

    # Objective: minimize total neighborhood cost over horizon
    # cost = sum(grid_import * grid_buy_price) - sum(grid_export * grid_sell_price)
    objective = cp.Minimize( cp.sum(grid_imp) * grid_buy - cp.sum(grid_exp) * grid_sell )

    prob = cp.Problem(objective, constraints)

    print("Solving LP ... (this may take a few seconds for larger horizons)")
    prob.solve(solver=cp.ECOS, verbose=False)  # try ECOS; SCS if ECOS fails

    if prob.status not in ["optimal", "optimal_inaccurate"]:
        print("Warning: solver status:", prob.status)

    # Extract variable values (convert to numpy arrays)
    grid_imp_v = np.maximum(0.0, grid_imp.value)  # N x H
    grid_exp_v = np.maximum(0.0, grid_exp.value)
    l_imp_v = np.maximum(0.0, l_imp.value)
    l_exp_v = np.maximum(0.0, l_exp.value)
    batt_ch_v = np.maximum(0.0, batt_ch.value)
    batt_dc_v = np.maximum(0.0, batt_dc.value)
    soc_v = np.maximum(0.0, soc.value)

    # Build ledger: For each t, record local trades (aggregate by who sells & who buys),
    # and grid trades
    ledger = []
    for t in range(H):
        ts = timeseries_index[t]
        # local trades: for each house, l_exp_v[i,t] sold at LOCAL_PRICE to pool; buyers pay LOCAL_PRICE via l_imp entries
        for i, h in enumerate(homes):
            if l_exp_v[i,t] > 1e-6:
                ledger.append({'ts': ts, 'seller': h, 'buyer': 'local_pool', 'qty_kwh': float(l_exp_v[i,t]), 'price': local_price, 'source': 'local_export'})
            if l_imp_v[i,t] > 1e-6:
                ledger.append({'ts': ts, 'seller': 'local_pool', 'buyer': h, 'qty_kwh': float(l_imp_v[i,t]), 'price': local_price, 'source': 'local_import'})
            if grid_imp_v[i,t] > 1e-6:
                ledger.append({'ts': ts, 'seller': 'grid', 'buyer': h, 'qty_kwh': float(grid_imp_v[i,t]), 'price': grid_buy, 'source': 'grid_buy'})
            if grid_exp_v[i,t] > 1e-6:
                ledger.append({'ts': ts, 'seller': h, 'buyer': 'grid', 'qty_kwh': float(grid_exp_v[i,t]), 'price': grid_sell, 'source': 'grid_sell'})

    ledger_df = pd.DataFrame(ledger)

    # Compute metrics per house
    metrics = { h: {'bought_kwh_local':0., 'bought_kwh_grid':0., 'sold_kwh_local':0., 'sold_kwh_grid':0., 'net_cost_eur':0.} for h in homes }
    for _, r in ledger_df.iterrows():
        seller = r['seller']
        buyer = r['buyer']
        qty = r['qty_kwh']
        price = r['price']
        if seller in homes and buyer == 'local_pool':
            metrics[seller]['sold_kwh_local'] += qty
            metrics[seller]['net_cost_eur'] -= qty * price
        elif seller == 'local_pool' and buyer in homes:
            metrics[buyer]['bought_kwh_local'] += qty
            metrics[buyer]['net_cost_eur'] += qty * price
        elif seller == 'grid' and buyer in homes:
            metrics[buyer]['bought_kwh_grid'] += qty
            metrics[buyer]['net_cost_eur'] += qty * price
        elif seller in homes and buyer == 'grid':
            metrics[seller]['sold_kwh_grid'] += qty
            metrics[seller]['net_cost_eur'] -= qty * price

    # Return ledger, metrics, and the numeric schedules for further analysis
    schedules = {
        'grid_imp': grid_imp_v,
        'grid_exp': grid_exp_v,
        'l_imp': l_imp_v,
        'l_exp': l_exp_v,
        'batt_ch': batt_ch_v,
        'batt_dc': batt_dc_v,
        'soc': soc_v
    }

    return ledger_df, pd.DataFrame(metrics).T, schedules, homes, timeseries_index

# --------------------------
# Example run (main)
# --------------------------
if __name__ == "__main__":
    # Load households (use forecast folder or regular houses_data)
    folder = HOUSE_FOLDER
    households, idx = load_households(folder)

    # If horizon shorter than full, you can trim; here we use full horizon
    H = len(idx)
    print(f"Optimization horizon H = {H} hours")

    # Optional: create battery_config (you can choose some houses to have batteries)
    # Example: give larger batteries to houses that have PV
    batt_cfg = {}
    for h, df in households.items():
        cap = BATTERY_DEFAULT_CAP
        if df['pv_capacity_kw'].iloc[0] > 0.1:
            cap = 10.0  # larger battery for PV owners
        batt_cfg[h] = {'capacity': cap, 'soc0': BATTERY_DEFAULT_SOC0, 'charge_eff': 0.95, 'discharge_eff': 0.95}

    ledger, metrics, schedules, homes, times = optimize_neighborhood(households, idx, battery_config=batt_cfg)

    print("\nLedger head:")
    print(ledger.head())

    print("\nPer-house metrics:")
    pd.set_option('display.float_format', '{:,.2f}'.format)
    print(metrics)

    # Aggregate summary
    total_local = ledger[ledger['source'].str.contains('local')]['qty_kwh'].sum()
    total_grid_buy = ledger[ledger['source']=='grid_buy']['qty_kwh'].sum()
    total_grid_sell = ledger[ledger['source']=='grid_sell']['qty_kwh'].sum()
    print(f"\nTotals: local traded = {total_local:,.2f} kWh, grid bought = {total_grid_buy:,.2f} kWh, grid sold = {total_grid_sell:,.2f} kWh")

    # Save ledger & metrics
    ledger.to_csv("ledger_optimized.csv", index=False)
    metrics.to_csv("metrics_optimized.csv")

    print("\nSaved ledger_optimized.csv and metrics_optimized.csv")
