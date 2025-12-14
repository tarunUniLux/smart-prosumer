# simulation_trading.py
import pandas as pd
import numpy as np
import glob
import matplotlib.pyplot as plt
from pathlib import Path


# -------------------------------------------------------------------
# LOAD HOUSEHOLDS FROM REAL DATA (houses_data/*.csv)
# -------------------------------------------------------------------
def load_households_from_folder(folder="houses_data"):
    files = sorted(glob.glob(f"{folder}/house_*.csv"))
    data = {}
    for f in files:
        df = pd.read_csv(f, parse_dates=['utc_time'], index_col='utc_time')
        name = Path(f).stem
        data[name] = df
    print(f"Loaded {len(data)} households from {folder}")
    return data


# -------------------------------------------------------------------
# BATTERY CLASS
# -------------------------------------------------------------------
class Battery:
    def __init__(self, capacity_kwh=5.0, soc0=0.0, charge_eff=0.95, discharge_eff=0.95):
        self.capacity = capacity_kwh
        self.soc = soc0 * capacity_kwh
        self.charge_eff = charge_eff
        self.discharge_eff = discharge_eff

    def charge(self, energy_kwh):
        accepted = min(energy_kwh, self.capacity - self.soc)
        self.soc += accepted * self.charge_eff
        return accepted

    def discharge(self, needed_kwh):
        available = min(needed_kwh, self.soc * self.discharge_eff)
        self.soc -= available / self.discharge_eff
        return available


# -------------------------------------------------------------------
# MAIN SIMULATION FUNCTION
# -------------------------------------------------------------------
def run_simulation(
    neighborhood,
    grid_buy_price=0.30,
    grid_sell_price=0.08,
    local_price_factor=0.8,
    battery_config=None
):
    """
    neighborhood: dict {house_name: DataFrame(consumption_kwh, generation_kwh, pv_capacity_kw)}
    """
    tindex = next(iter(neighborhood.values())).index
    ledger = []

    # Initialize batteries
    batteries = (
        {h: battery_config.get(h, None) for h in neighborhood.keys()}
        if battery_config
        else {h: None for h in neighborhood.keys()}
    )

    # -------------------------------------------------------------------
    # SIMULATION LOOP (hour by hour)
    # -------------------------------------------------------------------
    for ts in tindex:
        offers = []
        bids = []

        for h, df in neighborhood.items():
            cons = df.loc[ts, 'consumption_kwh']
            gen = df.loc[ts, 'generation_kwh']
            batt = batteries.get(h)

            net = gen - cons  # positive → surplus

            # (Optional) Battery logic
            if batt:
                if net > 0:  # surplus
                    stored = batt.charge(net)
                    net -= stored
                elif net < 0:  # deficit
                    discharged = batt.discharge(-net)
                    net += discharged

            # Classify as buyer or seller
            if net > 0.0001:
                offers.append({
                    'house': h,
                    'qty': net,
                    'price': grid_buy_price * local_price_factor
                })
            elif net < -0.0001:
                bids.append({
                    'house': h,
                    'qty': -net,
                    'price': grid_buy_price * local_price_factor
                })

        # Sort sellers (cheapest first) & buyers (highest willingness first)
        offers = sorted(offers, key=lambda x: x['price'])
        bids = sorted(bids, key=lambda x: -x['price'])

        # Mutable copies for matching
        olist = offers.copy()
        blist = bids.copy()

        # -------------------------------------------------------------------
        # MATCHING ENGINE
        # -------------------------------------------------------------------
        for o in olist:
            if o['qty'] <= 0:
                continue

            for b in blist:
                if b['qty'] <= 0:
                    continue

                traded = min(o['qty'], b['qty'])
                price = o['price']

                ledger.append({
                    'ts': ts,
                    'seller': o['house'],
                    'buyer': b['house'],
                    'qty_kwh': traded,
                    'price': price,
                    'source': 'local'
                })

                o['qty'] -= traded
                b['qty'] -= traded

            # Sell remaining surplus to the grid
            if o['qty'] > 0:
                ledger.append({
                    'ts': ts,
                    'seller': o['house'],
                    'buyer': 'grid',
                    'qty_kwh': o['qty'],
                    'price': grid_sell_price,
                    'source': 'grid_sell'
                })
                o['qty'] = 0

        # Remaining deficits buy from grid
        for b in blist:
            if b['qty'] > 0:
                ledger.append({
                    'ts': ts,
                    'seller': 'grid',
                    'buyer': b['house'],
                    'qty_kwh': b['qty'],
                    'price': grid_buy_price,
                    'source': 'grid_buy'
                })
                b['qty'] = 0

    # -------------------------------------------------------------------
    # LEDGER → METRICS
    # -------------------------------------------------------------------
    ledger_df = pd.DataFrame(ledger)
    houses = list(neighborhood.keys())

    metrics = {
        h: {
            'bought_kwh_local': 0.,
            'bought_kwh_grid': 0.,
            'sold_kwh_local': 0.,
            'sold_kwh_grid': 0.,
            'net_cost_eur': 0.
        }
        for h in houses
    }

    for _, r in ledger_df.iterrows():
        seller, buyer, qty, price = r['seller'], r['buyer'], r['qty_kwh'], r['price']

        if seller in houses and buyer in houses:
            # Local P2P trade
            metrics[seller]['sold_kwh_local'] += qty
            metrics[seller]['net_cost_eur'] -= qty * price

            metrics[buyer]['bought_kwh_local'] += qty
            metrics[buyer]['net_cost_eur'] += qty * price

        elif seller in houses and buyer == 'grid':
            metrics[seller]['sold_kwh_grid'] += qty
            metrics[seller]['net_cost_eur'] -= qty * price

        elif seller == 'grid' and buyer in houses:
            metrics[buyer]['bought_kwh_grid'] += qty
            metrics[buyer]['net_cost_eur'] += qty * price

    return ledger_df, pd.DataFrame(metrics).T


# -------------------------------------------------------------------
# MAIN EXECUTION (PATH A)
# -------------------------------------------------------------------
if __name__ == "__main__":
    # Load REAL households (forecast-based)
    nb = load_households_from_folder("houses_data")

    # Optional batteries
    batteries = {
        'house_0': Battery(5.0, soc0=0.2),
        'house_3': Battery(10.0, soc0=0.5)
    }

    ledger, metrics = run_simulation(nb, battery_config=batteries)

    print("\nLedger head:")
    print(ledger.head())

    print("\nMetrics:")
    print(metrics)

    # Plot local traded kWh per hour
    if not ledger.empty:
        ledger_local = ledger[ledger['source'] == 'local']
        ts_series = ledger_local.groupby('ts')['qty_kwh'].sum()
        ts_series.plot(title='Local traded kWh per hour')
        plt.tight_layout()
        plt.show()
