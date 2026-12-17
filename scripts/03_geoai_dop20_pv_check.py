import io
import os
import time
import requests
import numpy as np
import pandas as pd
import geopandas as gpd
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, text
import torch
from transformers import CLIPProcessor, CLIPModel

DB_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/diepholz_gis"
WMS_URL = "https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms"
REVIEW_DIR = os.path.join("data", "geoai_review")
os.makedirs(REVIEW_DIR, exist_ok=True)

# 1. Dächer in Twistringen aus PostGIS laden (Frei + Direkt-Match als Kontrollgruppe)
engine = create_engine(DB_URL)
query = """
SELECT
    geb_id,
    objid,
    pv_status,
    grundflaeche_m2,
    netto_kwp_potenzial,
    distanz_naechste_pv_m,
    geom
FROM analysis.mv_gewerbedach_pv_netto
WHERE gemeinde = 'Twistringen, Stadt'
  AND pv_status IN ('Freies Nettopotenzial', 'Bestands-PV (Direkt <= 15m)')
ORDER BY geb_id;
"""
gdf = gpd.read_postgis(query, engine, geom_col="geom")
print(f"[INFO] {len(gdf)} Dächer in Twistringen geladen.")

# 2. CLIP-Modell laden (CPU)
device = "cpu"
model_id = "openai/clip-vit-base-patch32"
print(f"[INFO] Lade Modell {model_id} ...")
model = CLIPModel.from_pretrained(model_id).to(device)
processor = CLIPProcessor.from_pretrained(model_id)
model.eval()

PV_PROMPTS = [
    "aerial photo of a building roof covered with dark blue or black photovoltaic solar panels in rows",
    "top-down satellite view of solar panels mounted on a commercial warehouse roof",
    "rooftop solar power array on an industrial hall seen from above",
]
NO_PV_PROMPTS = [
    "aerial photo of an empty flat gray gravel or bitumen commercial roof without solar panels",
    "top-down satellite view of a plain red tile or corrugated metal warehouse roof without solar panels",
    "empty industrial building roof with skylights and ventilation units, no solar panels",
]
ALL_PROMPTS = PV_PROMPTS + NO_PV_PROMPTS

def fetch_masked_roof(geom, img_size=224, pad_m=2.0):
    minx, miny, maxx, maxy = geom.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    half = max(maxx - minx, maxy - miny) / 2.0 + pad_m
    b_minx, b_miny, b_maxx, b_maxy = cx - half, cy - half, cx + half, cy + half

    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": "ni_dop20",
        "STYLES": "",
        "SRS": "EPSG:25832",
        "BBOX": f"{b_minx:.2f},{b_miny:.2f},{b_maxx:.2f},{b_maxy:.2f}",
        "WIDTH": str(img_size),
        "HEIGHT": str(img_size),
        "FORMAT": "image/jpeg",
    }
    r = requests.get(WMS_URL, params=params, timeout=15)
    r.raise_for_status()
    img = Image.open(io.BytesIO(r.content)).convert("RGB")

    # Polygon-Maske erstellen (Umgebung neutral grau ausblenden)
    mask = Image.new("L", (img_size, img_size), 0)
    draw = ImageDraw.Draw(mask)
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    scale_x = img_size / (b_maxx - b_minx)
    scale_y = img_size / (b_maxy - b_miny)

    for poly in polys:
        coords = [((x - b_minx) * scale_x, (b_maxy - y) * scale_y) for x, y in poly.exterior.coords]
        draw.polygon(coords, fill=255)

    bg = Image.new("RGB", (img_size, img_size), (128, 128, 128))
    masked = Image.composite(img, bg, mask)
    return masked, img

@torch.no_grad()
def score_image(img):
    inputs = processor(text=ALL_PROMPTS, images=img, return_tensors="pt", padding=True).to(device)
    outputs = model(**inputs)
    probs = outputs.logits_per_image.softmax(dim=1).cpu().numpy()[0]
    pv_prob = float(probs[: len(PV_PROMPTS)].sum())
    return round(pv_prob, 4)

# 3. Inferenz-Schleife
results = []
saved_imgs = {}
t0 = time.time()

for idx, row in gdf.iterrows():
    geb_id = int(row["geb_id"])
    try:
        masked_img, raw_img = fetch_masked_roof(row["geom"])
        pv_score = score_image(masked_img)
        results.append({
            "geb_id": geb_id,
            "objid": row["objid"],
            "pv_status_mastr": row["pv_status"],
            "grundflaeche_m2": float(row["grundflaeche_m2"]),
            "netto_kwp_mastr": float(row["netto_kwp_potenzial"]),
            "distanz_naechste_pv_m": float(row["distanz_naechste_pv_m"]) if pd.notna(row["distanz_naechste_pv_m"]) else None,
            "geoai_pv_score": pv_score,
        })
        if row["pv_status"] == "Freies Nettopotenzial" and (pv_score >= 0.70 or geb_id == 180523):
            saved_imgs[geb_id] = (pv_score, raw_img, masked_img)
    except Exception as e:
        print(f"[WARN] geb_id={geb_id} fehlgeschlagen: {e}")

    if (idx + 1) % 50 == 0 or (idx + 1) == len(gdf):
        print(f"  Fortschritt: {idx + 1}/{len(gdf)} ({time.time() - t0:.1f}s)")

res_df = pd.DataFrame(results)

# 4. In PostGIS (Schema geoai) speichern
with engine.begin() as conn:
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS geoai;"))
res_df.to_sql("twistringen_pv_check", engine, schema="geoai", if_exists="replace", index=False)

# Geometrie-View für QGIS anlegen
view_sql = """
CREATE OR REPLACE VIEW geoai.v_twistringen_pv_check AS
SELECT
    c.*,
    CASE
        WHEN c.pv_status_mastr = 'Freies Nettopotenzial' AND c.geoai_pv_score >= 0.75
            THEN 'Verdacht: Übersehene Bestands-PV (GeoAI)'
        WHEN c.pv_status_mastr = 'Freies Nettopotenzial'
            THEN 'Bestätigt frei (GeoAI)'
        ELSE 'Kontrollgruppe: MaStR-Bestand'
    END AS geoai_klasse,
    m.geom
FROM geoai.twistringen_pv_check c
JOIN analysis.mv_gewerbedach_pv_netto m ON m.geb_id = c.geb_id;
"""
with engine.begin() as conn:
    conn.execute(text(view_sql))

# 5. Top-20-Verdachtsfälle + Testfall 180523 als PNG speichern
top_save = sorted(saved_imgs.items(), key=lambda x: x[1][0], reverse=True)[:20]
for geb_id, (sc, raw_img, masked_img) in top_save:
    combo = Image.new("RGB", (448, 224))
    combo.paste(raw_img, (0, 0))
    combo.paste(masked_img, (224, 0))
    combo.save(os.path.join(REVIEW_DIR, f"geb_{geb_id}_score_{sc:.2f}.png"))

# 6. Auswertung ausgeben
print("\n=== GEOAI AUSWERTUNG TWISTRINGEN ===")
summary = res_df.groupby("pv_status_mastr")["geoai_pv_score"].agg(["count", "mean", "median", lambda s: (s >= 0.75).mean() * 100])
summary.columns = ["anzahl", "mean_score", "median_score", "anteil_ueber_0_75_pct"]
print(summary.round(2))

print("\n=== TESTFALL GEB_ID 180523 ===")
print(res_df[res_df["geb_id"] == 180523][["geb_id", "pv_status_mastr", "distanz_naechste_pv_m", "geoai_pv_score"]].to_string(index=False))

print(f"\n[OK] Ergebnisse in geoai.v_twistringen_pv_check gespeichert. Review-Bilder in {REVIEW_DIR}")