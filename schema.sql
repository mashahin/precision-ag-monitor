-- 1. Dimension Table: Farm Field Boundaries & Verified Crop Metadata
CREATE TABLE IF NOT EXISTS dim_fields (
    field_id VARCHAR(20) PRIMARY KEY,
    crop_type VARCHAR(50),
    acreage NUMERIC(10, 2),
    geom GEOMETRY(Polygon, 4326)
);

CREATE INDEX IF NOT EXISTS idx_dim_fields_geom 
ON dim_fields USING GIST (geom);

-- 2. Fact Table: Sentinel-2 Satellite Vegetation & Moisture Metrics
CREATE TABLE IF NOT EXISTS fact_satellite_metrics (
    metric_id SERIAL PRIMARY KEY,
    field_id VARCHAR(20) REFERENCES dim_fields(field_id) ON DELETE CASCADE,
    capture_date DATE NOT NULL,
    mean_ndvi NUMERIC(5, 4),
    mean_ndwi NUMERIC(5, 4),
    UNIQUE(field_id, capture_date)
);

-- 3. Fact Table: Daily Regional Weather & Agronomic Heat Units
CREATE TABLE IF NOT EXISTS fact_weather_daily (
    weather_date DATE PRIMARY KEY,
    max_temp_c NUMERIC(5, 2),
    min_temp_c NUMERIC(5, 2),
    precip_mm NUMERIC(6, 2),
    gdd_base5 NUMERIC(5, 2)
);

-- 4. Analytical View: Same-Crop Peer Benchmarking & Weather Context for Power BI
CREATE OR REPLACE VIEW vw_field_health_status AS
WITH peer_benchmarks AS (
    SELECT 
        f.crop_type,
        m.capture_date,
        AVG(m.mean_ndvi) AS regional_avg_ndvi
    FROM fact_satellite_metrics m
    JOIN dim_fields f ON m.field_id = f.field_id
    GROUP BY f.crop_type, m.capture_date
),
weather_agg AS (
    SELECT 
        m.capture_date,
        COALESCE(SUM(w.precip_mm) FILTER (
            WHERE w.weather_date BETWEEN m.capture_date - INTERVAL '14 days' AND m.capture_date
        ), 0) AS precip_14d_mm,
        COALESCE(SUM(w.gdd_base5) FILTER (
            WHERE w.weather_date <= m.capture_date
        ), 0) AS cumulative_gdd
    FROM (SELECT DISTINCT capture_date FROM fact_satellite_metrics) m
    LEFT JOIN fact_weather_daily w ON w.weather_date <= m.capture_date
    GROUP BY m.capture_date
)
SELECT 
    m.field_id,
    f.crop_type,
    f.acreage,
    m.capture_date,
    m.mean_ndvi,
    m.mean_ndwi,
    ROUND(b.regional_avg_ndvi, 4) AS regional_avg_ndvi,
    ROUND((m.mean_ndvi - b.regional_avg_ndvi) / NULLIF(b.regional_avg_ndvi, 0) * 100, 1) AS pct_vs_benchmark,
    ROUND(wa.precip_14d_mm, 1) AS precip_14d_mm,
    ROUND(wa.cumulative_gdd, 0) AS cumulative_gdd
FROM fact_satellite_metrics m
JOIN dim_fields f ON m.field_id = f.field_id
JOIN peer_benchmarks b ON f.crop_type = b.crop_type AND m.capture_date = b.capture_date
LEFT JOIN weather_agg wa ON m.capture_date = wa.capture_date;
