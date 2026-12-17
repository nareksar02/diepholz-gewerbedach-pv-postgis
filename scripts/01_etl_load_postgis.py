"""
ETL-Pipeline: Lädt ALKIS-Flurstücke und -Gebäude (LK Diepholz) in PostgreSQL/PostGIS.
Ziel-CRS: EPSG:25832 (ETRS89 / UTM Zone 32N)
"""

import os
import time
from pathlib import Path
import geopandas as gpd
import pyogrio
from shapely.geometry import MultiPolygon, Polygon
from sqlalchemy import create_engine, text

BASE_DIR = Path(__file__).resolve().parent.parent
ALKIS_PATH = BASE_DIR / "data" / "raw" / "Landkreis_Diepholz_ALKIS" / "lkr_03251_Diepholz_kon.gpkg"

DB_USER = os.getenv("PGUSER", "postgres")
DB_PASS = os.getenv("PGPASSWORD", "postgres")
DB_HOST = os.getenv("PGHOST", "localhost")
DB_PORT = os.getenv("PGPORT", "5432")
DB_NAME = os.getenv("PGDATABASE", "diepholz_gis")

TARGET_CRS = "EPSG:25832"


def to_multipolygon(geom):
    if geom is None or geom.is_empty:
        return geom
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    return geom


def load_layer(engine, layer_name: str, table_name: str, columns: list[str], chunk_size: int = 25000):
    t0 = time.perf_counter()
    info = pyogrio.read_info(ALKIS_PATH, layer=layer_name)
    total = info["features"]
    print(f"[ETL] Lade {layer_name} ({total:,} Objekte) -> alkis.{table_name} ...")

    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS alkis.{table_name} CASCADE;"))

    loaded = 0
    for start in range(0, total, chunk_size):
        gdf = gpd.read_file(
            ALKIS_PATH,
            layer=layer_name,
            columns=columns,
            rows=slice(start, start + chunk_size),
        )
        if gdf.crs is None or gdf.crs.to_epsg() != 25832:
            gdf = gdf.to_crs(TARGET_CRS)

        gdf = gdf.rename_geometry("geom")
        gdf["geom"] = gdf["geom"].apply(to_multipolygon)
        gdf.columns = [c.lower() for c in gdf.columns]

        gdf.to_postgis(
            name=table_name,
            con=engine,
            schema="alkis",
            if_exists="replace" if start == 0 else "append",
            index=False,
            chunksize=5000,
        )
        loaded += len(gdf)
        print(f"      {loaded:,} / {total:,} Zeilen geladen", end="\r")

    dt = time.perf_counter() - t0
    print(f"\n[OK] alkis.{table_name}: {loaded:,} Objekte in {dt:.1f} s geladen.")


def main():
    engine = create_engine(f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

    load_layer(
        engine,
        layer_name="flurstuecke",
        table_name="flurstuecke",
        columns=["fsk", "gem__bez", "gmk__bez", "fln", "afl", "fs_text"],
    )
    load_layer(
        engine,
        layer_name="gebaeude",
        table_name="gebaeude",
        columns=["objid", "gfk", "gfk__bez", "baw__bez", "bez", "hnr"],
    )

    with engine.begin() as conn:
        for tbl in ("flurstuecke", "gebaeude"):
            conn.execute(text(f"ALTER TABLE alkis.{tbl} ADD COLUMN id BIGSERIAL PRIMARY KEY;"))
            conn.execute(text(f"DROP INDEX IF EXISTS alkis.idx_{tbl}_geom;"))

    print("[FERTIG] Rohdaten erfolgreich in PostGIS geladen (ohne GIST-Index für Benchmark).")


if __name__ == "__main__":
    main()