import os
import glob
import numpy as np
import rasterio
from rasterio.mask import mask
import geopandas as gpd
from sqlalchemy import create_engine, URL, text

# 1. Load .env credentials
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

# 2. Official AAFC Annual Crop Inventory Classification Codes
AAFC_CLASSES = {
    122: "Pasture / Forages",
    131: "Fallow",
    133: "Barley",
    136: "Oats",
    137: "Rye",
    140: "Wheat (General)",
    145: "Winter Wheat",
    146: "Spring Wheat",
    147: "Corn",
    153: "Canola",
    154: "Flaxseed",
    155: "Mustard",
    156: "Sunflower",
    158: "Soybeans",
    162: "Peas",
    167: "Beans",
    177: "Potatoes",
}

# 3. Locate the unzipped AAFC Manitoba .tif file in data/
tif_files = glob.glob("data/aci_2025_mb_v*.tif")
if not tif_files:
    raise FileNotFoundError("Could not find data/aci_2025_mb_v1.tif. Please unzip aci_2025_mb_v1.zip into data/.")

tif_path = tif_files[0]
print(f"Reading AAFC Crop Inventory raster: {tif_path}")

# 4. Load your 14 fields from PostGIS and reproject to match the AAFC raster CRS
fields = gpd.read_postgis("SELECT field_id, geom FROM dim_fields", engine, geom_col="geom")

with rasterio.open(tif_path) as src:
    fields_proj = fields.to_crs(src.crs)
    updates = []

    for _, row in fields_proj.iterrows():
        out_image, _ = mask(src, [row.geom], crop=True)
        pixels = out_image[0].flatten()
        # Exclude nodata / background pixels
        valid_pixels = pixels[(pixels > 0) & (pixels != src.nodata)]

        if len(valid_pixels) > 0:
            # Find the dominant (mode) crop code inside the field boundary
            vals, counts = np.unique(valid_pixels, return_counts=True)
            dominant_code = int(vals[np.argmax(counts)])
            crop_name = AAFC_CLASSES.get(dominant_code, f"Other Crop (Code {dominant_code})")
        else:
            crop_name = "Unclassified"

        updates.append({"field_id": row["field_id"], "real_crop": crop_name})
        print(f"{row['field_id']} -> {crop_name}")

# 5. Update dim_fields in PostgreSQL
with engine.begin() as conn:
    for item in updates:
        conn.execute(
            text("UPDATE dim_fields SET crop_type = :crop WHERE field_id = :fid"),
            {"crop": item["real_crop"], "fid": item["field_id"]}
        )

print("\nSuccess! Updated dim_fields with verified AAFC crop classifications.")
