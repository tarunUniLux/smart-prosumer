# train_price_forecast.py

import pandas as pd
import numpy as np
import glob
from datetime import timedelta
from xgboost import XGBRegressor
import xml.etree.ElementTree as ET

OUTPUT_MERGED = "lux_prices_merged.csv"
OUTPUT_FORECAST = "price_forecast_24h.csv"

# -----------------------------------------------------------------------
# CORRECT PARSER FOR LUXEMBOURG XML STRUCTURE
# -----------------------------------------------------------------------
def parse_xml_price_file(path):
    tree = ET.parse(path)
    root = tree.getroot()

    ns = {"ns": "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"}

    records = []

    # Loop over each TimeSeries element
    for ts in root.findall("ns:TimeSeries", ns):

        period = ts.find("ns:Period", ns)
        if period is None:
            continue

        # Time interval
        ti = period.find("ns:timeInterval", ns)
        if ti is None:
            continue

        start_text = ti.find("ns:start", ns).text
        start_ts = pd.to_datetime(start_text)

        # Resolution
        res_text = period.find("ns:resolution", ns).text
        if res_text == "PT15M":
            step = pd.Timedelta(minutes=15)
        elif res_text == "PT60M":
            step = pd.Timedelta(hours=1)
        else:
            step = pd.Timedelta(minutes=15)

        # Points
        for p in period.findall("ns:Point", ns):
            pos = int(p.find("ns:position", ns).text)
            price = float(p.find("ns:price.amount", ns).text)

            timestamp = start_ts + (pos - 1) * step
            records.append((timestamp, price))

    return pd.DataFrame(records, columns=["timestamp", "price_EUR_MWh"])


# -----------------------------------------------------------------------
# Load ALL XML files
# -----------------------------------------------------------------------
def load_all_xml(folder="lux_price_xml/*.xml"):
    files = glob.glob(folder)
    if not files:
        print("❌ No XML files found in lux_price_xml/")
        return pd.DataFrame()

    dfs = []
    for f in files:
        df = parse_xml_price_file(f)
        print(f"Parsed {f} ({len(df)} records)")
        if len(df) > 0:
            dfs.append(df)

    if not dfs:
        return pd.DataFrame()

    df_all = pd.concat(dfs).drop_duplicates().sort_values("timestamp")
    df_all["price_EUR_kWh"] = df_all["price_EUR_MWh"] / 1000.0
    return df_all


# -----------------------------------------------------------------------
# Train ML model
# -----------------------------------------------------------------------
def train_price_forecaster(df):
    df = df.copy()
    df["hour"] = df["timestamp"].dt.hour
    df["dow"] = df["timestamp"].dt.weekday
    df["minute"] = df["timestamp"].dt.minute

    X = df[["hour", "dow", "minute"]]
    y = df["price_EUR_kWh"]

    model = XGBRegressor(
        n_estimators=250,
        learning_rate=0.08,
        max_depth=6,
        subsample=0.9,
        colsample_bytree=0.9,
    )
    model.fit(X, y)
    return model


# -----------------------------------------------------------------------
# Forecast next 24 hours (96 points at 15-minute resolution)
# -----------------------------------------------------------------------
def make_forecast_horizon(df):
    last_ts = df["timestamp"].max()
    future_times = [last_ts + timedelta(minutes=15) * (i+1) for i in range(96)]

    fc = pd.DataFrame({"timestamp": future_times})
    fc["hour"] = fc["timestamp"].dt.hour
    fc["dow"] = fc["timestamp"].dt.weekday
    fc["minute"] = fc["timestamp"].dt.minute

    return fc


# -----------------------------------------------------------------------
# MAIN
# -----------------------------------------------------------------------
if __name__ == "__main__":
    print("📥 Loading Luxembourg XML price files...")
    df = load_all_xml()

    if df.empty:
        print("❌ No price data found. Exiting.")
        exit()

    print(f"Loaded {len(df)} price points.")
    df.to_csv(OUTPUT_MERGED, index=False)
    print(f"Saved → {OUTPUT_MERGED}")

    # Train ML model
    print("Training model...")
    model = train_price_forecaster(df)

    # Forecast
    df_fc = make_forecast_horizon(df)
    df_fc["pred_price_kWh"] = model.predict(df_fc[["hour", "dow", "minute"]])

    df_fc.to_csv(OUTPUT_FORECAST, index=False)
    print(f"Saved → {OUTPUT_FORECAST}")

    print("\n🎉 Done — Streamlit Price Analysis page will now work.")
