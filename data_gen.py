# data_gen.py
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

def generate_time_index(start='2025-01-01', days=7, freq='H'):
    start_dt = pd.to_datetime(start)
    periods = int(days * 24)
    return pd.date_range(start_dt, periods=periods, freq=freq)

def generate_household_consumption(tindex, base_kwh=0.5, daily_variation=1.0, evening_peak=1.5, seed=None):
    # base_kwh is average hourly base load (kWh)
    rng = np.random.default_rng(seed)
    hours = tindex.hour.values
    # daily pattern: lower at night, peak morning and evening
    day_profile = 0.5 + 0.5*np.sin((hours-7)/24*2*np.pi)  # gentle daily variation
    evening_boost = (hours >= 18) & (hours <= 22)
    profile = base_kwh * (day_profile * daily_variation + evening_boost * evening_peak)
    # add stochastic noise
    noise = rng.normal(0, 0.15*base_kwh, size=len(tindex))
    consumption = np.clip(profile + noise, 0.05, None)
    return consumption

def generate_pv_generation(tindex, pv_capacity_kw=3.0, tilt_factor=1.0, seed=None):
    rng = np.random.default_rng(seed)
    # simplified solar profile: bell shaped during daylight hours
    hours = tindex.hour.values
    day_of_year = tindex.dayofyear.values
    # daylight approx between 6 and 18, peak at 13
    gen = np.zeros(len(tindex))
    for i, h in enumerate(hours):
        # simple gaussian around 13h
        daylight = max(0, np.exp(-0.5*((h-13)/3.0)**2))
        # modest seasonal factor
        season = 0.9 + 0.2*np.cos(2*np.pi*(day_of_year[i]/365.0))
        gen[i] = pv_capacity_kw * tilt_factor * daylight * season
    # add some cloudiness noise
    gen *= rng.uniform(0.7, 1.0, size=len(tindex))
    return gen  # kWh per hour approximated

def create_neighborhood(num_households=10, days=7, start='2025-01-01', seed=0):
    tindex = generate_time_index(start=start, days=days)
    data = {}
    rng = np.random.default_rng(seed)
    for h in range(num_households):
        base = rng.uniform(0.3, 0.9)  # base kWh
        pv_cap = rng.choice([0.0, 1.5, 3.0, 5.0])  # some homes without PV
        cons = generate_household_consumption(tindex, base_kwh=base, seed=seed+h)
        pv = generate_pv_generation(tindex, pv_capacity_kw=pv_cap, seed=seed+h)
        data[f'house_{h}'] = pd.DataFrame({'consumption_kwh': cons, 'generation_kwh': pv}, index=tindex)
        data[f'house_{h}']['pv_capacity_kw'] = pv_cap
    return data

if __name__ == "__main__":
    nb = create_neighborhood(num_households=10, days=7, seed=1)
    # save to CSV per household
    for name, df in nb.items():
        df.to_csv(f'{name}.csv')
    print("Generated sample neighborhood CSV files.")
