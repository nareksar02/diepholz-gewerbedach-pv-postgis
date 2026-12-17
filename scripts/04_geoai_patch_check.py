import io
import os
import time
import requests
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, text
import torch
from transformers import CLIPProcessor, CLIPModel

DB_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/diepholz_gis"
WMS_URL = "https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms"
REVIEW_DIR = os.path.join("data", "geoai_patch_review")
os.makedirs(REVIEW_DIR, exist_ok=True)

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

device = "cpu"
model_id = "openai/clip-vit-base-patch32"
print(f"[INFO] Lade Modell {model_id} ...")
model = CLIPModel.from_pretrained(model_id).to(device)
processor = CLIPProcessor.from_pretrained(model_id)
model.eval()

PV_PROMPTS = [
    "aerial photo of dark blue or black photovoltaic solar panels arranged in rows on a roof",
    "overhead orthoimage of solar panel arrays installed on a building roof",
    "rooftop solar modules seen from directly above",
]
NO_PV_PROMPTS = [
    "overhead orthoimage of an empty commercial roof without solar panels",
    "aerial view of a plain roof with skylights or ventilation units, no solar panels",
    "empty roof surface without photovoltaic panels",
]
ALL_PROMPTS = PV_PROMPTS + NO_PV_PROMPTS

def fetch_full_crop(geom, pad_m=2.0, px_per_m=4.0):
    minx, miny, maxx, maxy = geom.bounds
    b_minx = minx - pad_m
    b_miny = miny - pad_m
    b_maxx = maxx + pad_m
    b_maxy = maxy + pad_m

    w_px = int(np.clip(round((b_maxx - b_minx) * px_per_m), 128, 1024))
    h_px = int(np.clip(round((b_maxy - b_miny) * px_per_m), 128, 1024))

    params = {
        "SERVICE": "WMS",
        "VERSION": "1.1.1",
        "REQUEST": "GetMap",
        "LAYERS": "ni_dop20",
        "STYLES": "",
        "SRS": "EPSG:25832",
        "BBOX": f"{b_minx:.2f},{b_miny:.2f},{b_maxx:.2f},{b_maxy:.2f}",
        "WIDTH": str(w_px),
        "HEIGHT": str(h_px),
        "FORMAT": "image/jpeg",
    }
    r = requests.get(WMS_URL, params=params, timeout=15)
    r.raise_for_status()
    img = Image.open(io.BytesIO(r.content)).convert("RGB")
    return img, (b_minx, b_miny, b_maxx, b_maxy), (w_px, h_px)

def generate_roof_patches(geom, bbox, img_size_wh, patch_px=128, stride_px=64, min_overlap=0.25):
    b_minx, b_miny, b_maxx, b_maxy = bbox
    w_px, h_px = img_size_wh
    sx = (b_maxx - b_minx) / w_px
    sy = (b_maxy - b_miny) / h_px

    xs = list(range(0, max(1, w_px - patch_px + 1), stride_px))
    ys = list(range(0, max(1, h_px - patch_px + 1), stride_px))
    if w_px <= patch_px:
        xs = [0]
    if h_px <= patch_px:
        ys = [0]

    patches = []
    for py in ys:
        for px in xs:
            x0, y0 = px, py
            x1, y1 = min(w_px, px + patch_px), min(h_px, py + patch_px)
            if (x1 - x0) < 48 or (y1 - y0) < 48:
                continue

            gx0 = b_minx + x0 * sx
            gx1 = b_minx + x1 * sx
            gy1 = b_maxy - y0 * sy
            gy0 = b_maxy - y1 * sy
            p_geom = box(gx0, gy0, gx1, gy1)

            if not p_geom.intersects(geom):
                continue
            inter_area = p_geom.intersection(geom).area
            if (inter_area / p_geom.area) < min_overlap:
                continue

            patches.append((x0, y0, x1, y1))

    return patches

@torch.no_grad()
def score_patches_batch(patch_imgs, batch_size=16):
    scores = []
    for i in range(0, len(patch_imgs), batch_size):
        chunk = patch_imgs[i : i + batch_size]
        inputs = processor(text=ALL_PROMPTS, images=chunk, return_tensors="pt", padding=True).to(device)
        outputs = model(**inputs)
        probs = outputs.logits_per_image.softmax(dim=1).cpu().numpy()
        pv_probs = probs[:, : len(PV_PROMPTS)].sum(axis=1)
        scores.extend([float(s) for s in pv_probs])
    return scores

rows = []
review_candidates = []
t0 = time.time()

for idx, row in gdf.iterrows():
    geb_id = int(row["geb_id"])
    try:
        full_img, bbox, wh = fetch_full_crop(row["geom"])
        patch_boxes = generate_roof_patches(row["geom"], bbox, wh)

        if not patch_boxes:
            patch_boxes = [(0, 0, wh[0], wh[1])]

        patch_imgs = [full_img.crop(b).resize((224, 224)) for b in patch_boxes]
        p_scores = score_patches_batch(patch_imgs)
        sorted_scores = sorted(p_scores, reverse=True)

        max_sc = round(float(sorted_scores[0]), 4)
        top3_sc = round(float(np.mean(sorted_scores[:3])), 4)
        best_idx = int(np.argmax(p_scores))
        best_box = patch_boxes[best_idx]

        rows.append({
            "geb_id": geb_id,
            "objid": row["objid"],
            "pv_status_mastr": row["pv_status"],
            "grundflaeche_m2": float(row["grundflaeche_m2"]),
            "netto_kwp_mastr": float(row["netto_kwp_potenzial"]),
            "distanz_naechste_pv_m": float(row["distanz_naechste_pv_m"]) if pd.notna(row["distanz_naechste_pv_m"]) else None,
            "anz_patches": len(patch_boxes),
            "max_patch_score": max_sc,
            "top3_mean_score": top3_sc,
        })

        if row["pv_status"] == "Freies Nettopotenzial" and (max_sc >= 0.80 or geb_id == 180523):
            vis = full_img.copy()
            draw = ImageDraw.Draw(vis)
            draw.rectangle(best_box, outline=(255, 40, 40), width=3)
            best_crop = full_img.crop(best_box).resize((224, 224))
            vis_resized = vis.resize((224, 224))
            combo = Image.new("RGB", (448, 224))
            combo.paste(vis_resized, (0, 0))
            combo.paste(best_crop, (224, 0))
            review_candidates.append((max_sc, geb_id, combo))

    except Exception as e:
        print(f"[WARN] geb_id={geb_id} fehlgeschlagen: {e}")

    if (idx + 1) % 50 == 0 or (idx + 1) == len(gdf):
        print(f"  Fortschritt: {idx + 1}/{len(gdf)} ({time.time() - t0:.1f}s)")

res_df = pd.DataFrame(rows)

with engine.begin() as conn:
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS geoai;"))
res_df.to_sql("twistringen_pv_patch_check", engine, schema="geoai", if_exists="replace", index=False)

view_sql = """
CREATE OR REPLACE VIEW geoai.v_twistringen_pv_patch_check AS
SELECT
    c.*,
    CASE
        WHEN c.pv_status_mastr = 'Freies Nettopotenzial' AND c.max_patch_score >= 0.85
            THEN 'Verdacht: Übersehene Bestands-PV (Patch)'
        WHEN c.pv_status_mastr = 'Freies Nettopotenzial'
            THEN 'Bestätigt frei (Patch)'
        ELSE 'Kontrollgruppe: MaStR-Bestand'
    END AS patch_klasse,
    m.geom
FROM geoai.twistringen_pv_patch_check c
JOIN analysis.mv_gewerbedach_pv_netto m ON m.geb_id = c.geb_id;
"""
with engine.begin() as conn:
    conn.execute(text(view_sql))

review_candidates.sort(key=lambda x: x[0], reverse=True)
for sc, gid, img_out in review_candidates[:20]:
    img_out.save(os.path.join(REVIEW_DIR, f"geb_{gid}_max_{sc:.2f}.png"))

print("\n=== PATCH-AUSWERTUNG TWISTRINGEN ===")
for col in ["max_patch_score", "top3_mean_score"]:
    print(f"\n-- Metrik: {col} --")
    s = res_df.groupby("pv_status_mastr")[col].agg(
        ["count", "mean", "median", lambda x: (x >= 0.85).mean() * 100]
    )
    s.columns = ["anzahl", "mean", "median", "anteil_ueber_0_85_pct"]
    print(s.round(2))

print("\n=== TESTFALL GEB_ID 180523 ===")
print(
    res_df[res_df["geb_id"] == 180523][
        ["geb_id", "pv_status_mastr", "distanz_naechste_pv_m", "anz_patches", "max_patch_score", "top3_mean_score"]
    ].to_string(index=False)
)