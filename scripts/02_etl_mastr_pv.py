"""
ETL-Pipeline: Lädt aktive PV-Bestandsanlagen (>= 30 kWp) im LK Diepholz
aus dem öffentlichen Marktstammdatenregister (MaStR) nach PostGIS (alkis.mastr_pv).
"""

import json
import os
import urllib.parse
import urllib.request
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from sqlalchemy import create_engine, text

DB_USER = os.getenv("PGUSER", "postgres")
DB_PASS = os.getenv("PGPASSWORD", "postgres")
DB_HOST = os.getenv("PGHOST", "localhost")
DB_PORT = os.getenv("PGPORT", "5432")
DB_NAME = os.getenv("PGDATABASE", "diepholz_gis")

BASE_URL = "https://www.marktstammdatenregister.de/MaStR/Einheit/EinheitJson/GetErweiterteOeffentlicheEinheitStromerzeugung"
# 2495 = Solare Strahlungsenergie, 35 = In Betrieb (Filterung >= 30 kWp erfolgt lokal in Pandas)
FILTER = "Landkreis~eq~'Diepholz'~and~Energieträger~eq~'2495'~and~Betriebs-Status~eq~'35'"


def fetch_mastr():
    rows = []
    page = 1
    page_size = 5000

    while True:
        params = urllib.parse.urlencode({
            "sort": "",
            "page": page,
            "pageSize": page_size,
            "group": "",
            "filter": FILTER,
        })
        url = f"{BASE_URL}?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        batch = data.get("Data", [])
        rows.extend(batch)
        total = data.get("Total", 0)
        print(f"[MaStR] Seite {page}: {len(rows):,} / {total:,} Anlagen geladen")

        if len(rows) >= total or not batch:
            break
        page += 1

    return rows


def main():
    rows = fetch_mastr()
    if not rows:
        print("[WARNUNG] Keine Daten erhalten. API-Filter prüfen.")
        return

    df = pd.DataFrame(rows)
    df["Bruttoleistung"] = pd.to_numeric(df["Bruttoleistung"], errors="coerce")
    df = df[df["Bruttoleistung"] >= 30].copy()

    df["Breitengrad"] = pd.to_numeric(df["Breitengrad"], errors="coerce")
    df["Laengengrad"] = pd.to_numeric(df["Laengengrad"], errors="coerce")
    df = df.dropna(subset=["Breitengrad", "Laengengrad"])

    cols_map = {
        "MaStRNummer": "mastr_nr",
        "EinheitName": "anlagen_name",
        "Ort": "ort",
        "Plz": "plz",
        "Bruttoleistung": "brutto_kwp",
        "Nettonennleistung": "netto_kwp",
        "InbetriebnahmeDatum": "inbetriebnahme",
        "LageEinheitBezeichnung": "lage_typ",
    }
    keep = [c for c in cols_map if c in df.columns]
    clean = df[keep].rename(columns=cols_map)

    gdf = gpd.GeoDataFrame(
        clean,
        geometry=[Point(xy) for xy in zip(df["Laengengrad"], df["Breitengrad"])],
        crs="EPSG:4326",
    ).to_crs("EPSG:25832")
    gdf = gdf.rename_geometry("geom")

    engine = create_engine(f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alkis.mastr_pv CASCADE;"))

    gdf.to_postgis("mastr_pv", engine, schema="alkis", if_exists="replace", index=False)

    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE alkis.mastr_pv ADD COLUMN id BIGSERIAL PRIMARY KEY;"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_mastr_pv_geom ON alkis.mastr_pv USING GIST (geom);"))
        conn.execute(text("VACUUM ANALYZE alkis.mastr_pv;"))

    print(f"[OK] {len(gdf):,} PV-Bestandsanlagen (>= 30 kWp) in alkis.mastr_pv geladen.")


if __name__ == "__main__":
    main()