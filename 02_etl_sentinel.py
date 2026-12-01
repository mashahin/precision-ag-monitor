import os
import geopandas as gpd
import pystac_client
import stackstac
import pandas as pd
from sqlalchemy import create_engine, URL, text
import rioxarray  # <-- Add this line to activate .rio on xarray!
import warnings
import numpy as np

# Silence background Dask math warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)

# 1. Load .env credentials safely
with open(".env") as f:
    for line in f:
        if line.strip() and not line.startswith("#") and "=" in line:
            k, v = line.strip().split("=", 1)
            os.environ[k.strip()] = v.strip().strip('"').strip("'")

engine = create_engine(URL.create(
    "postgresql+psycopg",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASS"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT")),
    database=os.getenv("DB_NAME"),
))

# 2. Load your 14 field boundaries from PostGIS
fields = gpd.read_postgis("SELECT field_id, geom FROM dim_fields", engine, geom_col="geom")
bbox = fields.total_bounds
print(f"Loaded {len(fields)} fields. Bounding box: {bbox}")

# 3. Query AWS Earth Search STAC API (No token signing required)
catalog = pystac_client.Client.open("https://earth-search.aws.element84.com/v1")

search = catalog.search(
    collections=["sentinel-2-l2a"],
    bbox=bbox,
    datetime="2026-05-15/2026-09-15",  # Full 2026 Manitoba growing season
    query={"eo:cloud_cover": {"lt": 10}}  # Clear skies (<10% cloud cover)
)

items = search.item_collection()
print(f"Found {len(items)} clear satellite passes.")


# 4. Stream Red, NIR, and SWIR bands with automatic STAC metadata rescaling
stack = stackstac.stack(
    items,
    assets=["red", "nir", "swir16"],
    bounds_latlon=bbox,
    epsg=32614,  # UTM Zone 14N (Southern Manitoba)
    resolution=10,
    rescale=True  # Automatically applies exact Sentinel-2 scale & offset metadata
)

nir = stack.sel(band="nir").clip(min=0)
red = stack.sel(band="red").clip(min=0)
swir = stack.sel(band="swir16").clip(min=0)

ndvi = (nir - red) / (nir + red).where((nir + red) > 0)
ndwi = (nir - swir) / (nir + swir).where((nir + swir) > 0)

# 5. Extract Zonal Means per Field
fields_utm = fields.to_crs("EPSG:32614")
records = []

for i in range(len(ndvi.time)):
    capture_date = str(ndvi.time.values[i])[:10]
    ndvi_slice = ndvi.isel(time=i).rio.write_crs("EPSG:32614")
    ndwi_slice = ndwi.isel(time=i).rio.write_crs("EPSG:32614")
    
    for _, row in fields_utm.iterrows():
        try:
            f_ndvi = float(ndvi_slice.rio.clip([row.geom], drop=True).mean().values)
            f_ndwi = float(ndwi_slice.rio.clip([row.geom], drop=True).mean().values)
            
            if not pd.isna(f_ndvi) and -1.0 <= f_ndvi <= 1.0:
                records.append({
                    "field_id": row["field_id"],
                    "capture_date": capture_date,
                    "mean_ndvi": round(f_ndvi, 4),
                    "mean_ndwi": round(f_ndwi, 4) if not pd.isna(f_ndwi) and -1.0 <= f_ndwi <= 1.0 else None
                })
        except Exception:
            continue

# 6. Guard against empty results, convert capture_date to true date, & insert into PostGIS
if not records:
    raise RuntimeError("No valid NDVI observations extracted. Check bounding box or band values.")

df_metrics = pd.DataFrame(records).groupby(["field_id", "capture_date"], as_index=False).mean()
df_metrics["capture_date"] = pd.to_datetime(df_metrics["capture_date"]).dt.date

with engine.begin() as conn:
    conn.execute(text("TRUNCATE TABLE fact_satellite_metrics RESTART IDENTITY;"))

df_metrics.to_sql("fact_satellite_metrics", engine, if_exists="append", index=False)

print(f"Success! Inserted {len(df_metrics)} calibrated satellite observations into fact_satellite_metrics.")
