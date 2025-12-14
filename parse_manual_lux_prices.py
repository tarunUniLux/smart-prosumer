import os
import pandas as pd
import xml.etree.ElementTree as ET

FOLDER = "lux_price_xml"

def parse_price_xml(path):
    ns = {"ns": "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"}

    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except Exception:
        print("Failed to parse:", path)
        return pd.DataFrame()

    records = []

    for ts in root.findall(".//ns:TimeSeries", ns):
        period = ts.find(".//ns:Period", ns)
        if period is None:
            continue

        start = pd.to_datetime(period.find("ns:timeInterval/ns:start", ns).text)
        resolution = period.find("ns:resolution", ns).text

        step = pd.Timedelta(minutes=15 if resolution == "PT15M" else 60)

        for p in period.findall("ns:Point", ns):
            pos = int(p.find("ns:position", ns).text)
            price_mwh = float(p.find("ns:price.amount", ns).text)

            records.append({
                "timestamp": start + (pos - 1) * step,
                "price_EUR_MWh": price_mwh,
                "price_EUR_kWh": price_mwh / 1000.0
            })

    return pd.DataFrame(records)

def parse_all_files(folder):
    dfs = []
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".xml"):
            path = os.path.join(folder, fname)
            print("Parsing:", fname)
            df = parse_price_xml(path)
            if not df.empty:
                dfs.append(df)

    if not dfs:
        print("No valid XML files parsed.")
        return

    df_all = pd.concat(dfs).sort_values("timestamp").drop_duplicates()
    df_all.to_csv("lux_prices_merged.csv", index=False)

    print("\nSaved lux_prices_merged.csv")
    print("Rows:", len(df_all))

if __name__ == "__main__":
    parse_all_files(FOLDER)
