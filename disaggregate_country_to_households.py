# disaggregate_country_to_households.py
import pandas as pd
import numpy as np
from pathlib import Path

def create_households_from_country(country_csv="lux_forecast_7d.csv",
                                   n_households=20,
                                   pv_penetration=0.5,
                                   seed=42,
                                   out_folder="houses_data"):
    """
    Create per-household consumption and generation time series by splitting country-level load.
    pv_penetration: fraction of households owning PV (0..1)
    """
    rng = np.random.default_rng(seed)
    Path(out_folder).mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(country_csv, parse_dates=['utc_time'], index_col='utc_time')
    T = len(df)
    # get country load and solar
    country_load = df['load_kwh'].values  # kWh/hour
    country_solar = df['solar_kwh'].values

    # create household baseline shares that sum to 1
    shares = rng.dirichlet(alpha=np.ones(n_households), size=1).flatten()
    # create per-household consumption = shares * country_load * household_scalar(t) noise
    households = {}
    for i in range(n_households):
        # allow each household share to vary with daily pattern modulation
        day_mod = 1.0 + 0.2 * np.sin(2 * np.pi * (df.index.hour + rng.uniform(-1,1)) / 24.0)
        hh_consumption = shares[i] * country_load * day_mod
        # add small noise
        hh_consumption *= rng.normal(1.0, 0.05, size=T)
        hh_consumption = np.clip(hh_consumption, 0.01, None)
        households[f'house_{i}'] = pd.DataFrame({
            'consumption_kwh': hh_consumption
        }, index=df.index)

    # allocate solar generation to subset of houses
    n_pv = int(round(pv_penetration * n_households))
    pv_houses = rng.choice(list(households.keys()), size=n_pv, replace=False).tolist()
    # create pv capacity shares among pv owners (they get a share of total country solar)
    if n_pv > 0:
        pv_shares = rng.dirichlet(alpha=np.ones(n_pv), size=1).flatten()
        for idx, h in enumerate(pv_houses):
            hh_pv = pv_shares[idx] * country_solar
            # add cloud noise
            hh_pv *= rng.uniform(0.7, 1.0, size=T)
            households[h]['generation_kwh'] = hh_pv
            households[h]['pv_capacity_kw'] = (hh_pv.max())  # rough proxy
    # for non PV households
    for h in households.keys():
        if 'generation_kwh' not in households[h].columns:
            households[h]['generation_kwh'] = 0.0
            households[h]['pv_capacity_kw'] = 0.0

    # save per-household CSVs
    for name, hdf in households.items():
        hdf.to_csv(f"{out_folder}/{name}.csv")
    print(f"Saved {len(households)} households to {out_folder}. PV owners: {n_pv}")
    return households

if __name__ == "__main__":
    create_households_from_country()
