import requests
from datetime import datetime

META_URL = "https://data.public.lu/api/1/datasets/electricity-in-luxembourg-day-ahead-prices/"

meta = requests.get(META_URL).json()
files = meta["resources"]

dates = []

for f in files:
    title = f["title"]
    if title.endswith(".xml") and "day-ahead-prices-" in title:
        try:
            d = title.replace("day-ahead-prices-", "").replace(".xml", "")
            dt = datetime.strptime(d, "%Y%m%d").date()
            dates.append(dt)
        except:
            pass

dates.sort()

print("Available date range:")
print("From:", dates[0])
print("To:  ", dates[-1])
print("Total days:", len(dates))
