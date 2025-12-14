# fetch_opds_lu.py (final working version)
import os
import pandas as pd
import urllib.request

OPSD_60CSV = "https://data.open-power-system-data.org/time_series/2020-10-06/time_series_60min_singleindex.csv"
OUT_CSV = "opsd_time_series_60min_singleindex.csv"
LU_EXTRACT = "luxembourg_timeseries.csv"

def download_opsd(out_path=OUT_CSV, force=False):
    if os.path.exists(out_path) and not force:
        print(f"{out_path} already exists.")
        return out_path
    print("Downloading OPSD time series...")
    urllib.request.urlretrieve(OPSD_60CSV, out_path)
    print("Downloaded.")
    return out_path

def extract_luxembourg(in_csv=OUT_CSV, out_csv=LU_EXTRACT):
    usecols = [
        "utc_timestamp",
        "LU_load_actual_entsoe_transparency",
        "BE_solar_generation_actual"  # Belgium solar used as proxy
    ]

    print("Reading OPSD CSV...")
    df = pd.read_csv(in_csv, usecols=usecols, parse_dates=["utc_timestamp"])

    df = df.rename(columns={
        "utc_timestamp": "utc_time",
        "LU_load_actual_entsoe_transparency": "load_mw",
        "BE_solar_generation_actual": "solar_mw"
    })

    df = df.set_index("utc_time").sort_index()

    # Convert MW → kWh
    df["load_kwh"]  = df["load_mw"]  * 1000
    df["solar_kwh"] = df["solar_mw"] * 1000

    df[["load_kwh", "solar_kwh"]].to_csv(out_csv)

    print(f"Saved Luxembourg (load + solar proxy) to {out_csv}")
    return out_csv

if __name__ == "__main__":
    download_opsd()
    extract_luxembourg()
