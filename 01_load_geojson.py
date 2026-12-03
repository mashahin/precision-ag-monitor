import os
import geopandas as gpd
from sqlalchemy import create_engine

# Read .env directly using built-in Python
with open(".env") as f:
    for line in f:
        if line.strip() and not line.startswith("#") and "=" in line:
            k, v = line.strip().split("=", 1)
            os.environ[k.strip()] = v.strip().strip('"').strip("'")

# Notice os.getenv("DATABASE_URL") with NO quotes around the whole function!
db_url = os.getenv("DATABASE_URL")

# Ensure SQLAlchemy uses psycopg3 if your .env starts with postgresql://
if db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(db_url)

# 1. Load your drawn GeoJSON
fields_gdf = gpd.read_file("data/manitoba_fields.geojson").to_crs("EPSG:32614")

# 2. Calculate exact acreage from UTM Zone 14N square meters
fields_gdf["acreage"] = (fields_gdf.geometry.area * 0.000247105).round(1)

# 3. Reproject back to WGS84 (Lat/Lon) for PostGIS and Power BI
fields_gdf = fields_gdf.to_crs("EPSG:4326")
fields_gdf.to_file("data/powerbi_fields.geojson", driver="GeoJSON")

# 4. Push to PostgreSQL / PostGIS
from sqlalchemy import text
# Clear existing fields (and any linked metrics) safely before reloading
with engine.begin() as conn:
    conn.execute(text("TRUNCATE TABLE dim_fields RESTART IDENTITY CASCADE;"))
# Now append the fresh GeoJSON records cleanly
fields_gdf[["field_id", "crop_type", "acreage", "geometry"]].rename(
    columns={"geometry": "geom"}
).set_geometry("geom").to_postgis("dim_fields", engine, if_exists="append", index=False)

print(f"Loaded {len(fields_gdf)} fields into dim_fields!")
