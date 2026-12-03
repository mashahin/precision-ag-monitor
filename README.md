# Automated Crop Health & Yield Risk Monitor (Red River Valley, MB)

An end-to-end geospatial analytics pipeline that automates weekly satellite crop monitoring, moisture-stress detection, and peer-benchmark yield risk scoring across commercial farmland—eliminating manual GIS workflows and costly mid-season drone surveys.

---

## Business Problem & ROI

Large-scale farms, independent agronomists, and crop insurers manage thousands of acres where localized drainage issues, pest outbreaks, or moisture deficits can silently erode yield weeks before damage becomes visible from the road. 

* **The Challenge:** Manual satellite downloads, inconsistent spreadsheet tracking, and comparing crops without regional peer baselines lead to late field interventions and reactive input spending.
* **The Solution:** A fully automated **Python -> PostGIS -> Power BI** pipeline that ingests cloud-free Sentinel-2 imagery, ground-truths crop classifications against federal agricultural data, integrates local weather/heat accumulation, and flags underperforming acreage in an executive dashboard.
* **Commercial Impact:**
  * **100% Automated Ingestion:** Replaces manual GIS desktop clipping with repeatable Python ETL pipelines.
  * **Early Yield-Risk Detection:** Identifies fields trailing same-crop regional peers by `>10%` NDVI, creating a 2–3 week window for targeted scouting or variable-rate intervention.
  * **Actionable Field Dispatch:** Generates a prioritized, exportable scouting list sorted by acreage at risk.

---

## System Architecture

```text
┌─────────────────────────────┐      ┌──────────────────────────────┐
│  AWS Earth Search (STAC)    │      │  AAFC Annual Crop Inventory  │
│  Sentinel-2 L2A (10m Bands) │      │  Verified Crop Types (30m)   │
└──────────────┬──────────────┘      └──────────────┬───────────────┘
               │                                    │
               ▼                                    ▼
┌───────────────────────────────────────────────────────────────────┐
│                 Python Geospatial ETL (`geopandas`, `stackstac`)  │
│  • Cloud filtering (<10% cover) & radiometric reflectance scaling │
│  • Zonal statistics per parcel: NDVI (vigor) & NDWI (moisture)    │
│  • Local weather & Base-5°C Growing Degree Day (GDD) integration  │
└─────────────────────────────────┬─────────────────────────────────┘
                                  │
                                  ▼
┌───────────────────────────────────────────────────────────────────┐
│              PostgreSQL 14 + PostGIS Spatial Warehouse            │
│  • `dim_fields` (GIST-indexed parcel polygons, acreage, crop)     │
│  • `fact_satellite_metrics` & `fact_weather_daily`                │
│  • `vw_field_health_status` (SQL peer-benchmark variance view)    │
└─────────────────────────────────┬─────────────────────────────────┘
                                  │
                                  ▼
┌───────────────────────────────────────────────────────────────────┐
│                 Power BI Executive Decision Dashboard             │
│  • Interactive Red/Amber/Green parcel map (`Shape Map` / TopoJSON |
|    calibrated from 0.50 to 0.95 NDVI)                             │
│  • Field growth trajectory vs. regional same-crop benchmark       │
│  • 14-day rainfall correlation & exportable scouting action table │
└───────────────────────────────────────────────────────────────────┘
```

---

## Key Analytical Features

* **Normalized Difference Vegetation Index (NDVI):** Tracks canopy greenness and biomass vigor across the Prairie growing season (`May–September`) at 10-meter spatial resolution.
* **Normalized Difference Water Index (NDWI):** Measures canopy water content using Short-Wave Infrared (`SWIR16`) reflectance to separate moisture stress from nutrient deficiency.
* **Same-Crop Peer Benchmarking (SQL Window/CTE Logic):** Evaluates every field against the regional average of neighboring fields growing the **exact same crop** (`Canola`, `Spring Wheat`, `Soybeans`) on the same capture date—preventing false alarms during natural late-season ripening.
* **Agronomic Heat & Moisture Context:** Pairs satellite passes with cumulative **Base-5°C Growing Degree Days (GDD)** and trailing 14-day precipitation totals.

---

## Repository Structure

```text
precision-ag-monitor/
├── data/
│   ├── manitoba_fields.geojson         # Source farm parcel boundaries (WGS84)
│   └── powerbi_fields.geojson          # Simplified geometry for fast BI rendering
├── dashboard/
│   └── Red_River_Valley_Crop_Health_Monitor.pbix
├── 01_load_geojson.py                  # Calculates acreage & loads parcels to PostGIS
├── 02_etl_sentinel.py                  # Streams Sentinel-2 bands & computes NDVI/NDWI
├── 03_etl_weather.py                   # Ingests daily weather & computes Base-5°C GDD
├── 04_update_real_crops.py             # Ground-truths parcels via AAFC Crop Inventory
├── schema.sql                          # PostGIS tables, spatial indexes & analytical view
├── .env.example                        # Template for database connection variables
└── README.md
```

---

## Setup & Reproduction

### 1. Prerequisites
* **Python 3.10+** (`geopandas`, `rasterio`, `rioxarray`, `pystac-client`, `stackstac`, `sqlalchemy`, `psycopg[binary]`, `geoalchemy2`)
* **PostgreSQL 14+ with PostGIS 3.6**
* **Power BI Desktop**

### 2. Database Initialization
Create a PostgreSQL database named `ag_monitor_db`, enable PostGIS (`CREATE EXTENSION postgis;`), and execute `schema.sql` to build `dim_fields`, `fact_satellite_metrics`, `fact_weather_daily`, and `vw_field_health_status`.

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and add your local PostgreSQL credentials:
```env
DB_USER=postgres
DB_PASS=your_password
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=ag_monitor_db
```

### 4. Execute the ETL Pipeline
```bash
python 01_load_geojson.py       # Load parcel polygons & compute UTM Zone 14N acreage
python 02_etl_sentinel.py       # Stream Sentinel-2 imagery & calculate NDVI/NDWI
python 03_etl_weather.py        # Load growing-season weather & Base-5°C GDD
python 04_update_real_crops.py  # Assign verified AAFC crop labels
```

### 5. Open the Power BI Report
Open `dashboard/Red_River_Valley_Crop_Health_Monitor.pbix` in Power BI Desktop and click **Refresh** to pull the latest warehouse metrics.

---

## Data Sources & Attribution
* **Satellite Imagery:** Copernicus Sentinel-2 Level-2A surface reflectance accessed via [AWS Earth Search STAC API](https://element84.com).
* **Crop Classification:** [Agriculture and Agri-Food Canada (AAFC) Annual Crop Inventory](https://canada.ca) (30m resolution).
* **Coordinate Reference Systems:** Stored in `EPSG:4326` (WGS84) for interoperability; projected to `EPSG:32614` (WGS84 / UTM Zone 14N) for accurate area and zonal pixel calculations.
