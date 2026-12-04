"""Raster route: clip to Nigeria, zonal stats per LGA/state polygon, load via the allowed_levels-guarded table.
Needs: pip install rasterstats rasterio geopandas. Example:
  python -m pipeline.zonal_stats chirps_extreme_days.tif data/boundaries/lgas.geojson extreme_rain_days chirps-2025"""
import sys, sqlite3
def main(raster, polygons, indicator, release_id, stat="mean", period="2025-season"):
    import geopandas as gpd
    from rasterstats import zonal_stats
    g = gpd.read_file(polygons).to_crs(4326)
    z = zonal_stats(g, raster, stats=[stat], nodata=-9999)
    c = sqlite3.connect("data/atlas.db")
    for (_, row), s in zip(g.iterrows(), z):
        if s[stat] is None: continue  # coverage gap: store nothing, never guess
        c.execute("insert into indicator_value values(?,?,?,?,?,?,'checked',1)", (row["area_code"], indicator, period, period, s[stat], release_id))
    c.commit()
if __name__ == "__main__": main(*sys.argv[1:5])
