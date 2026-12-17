import json
import os
import geopandas as gpd
import folium
from sqlalchemy import create_engine

DB_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/diepholz_gis"
os.makedirs("docs", exist_ok=True)
engine = create_engine(DB_URL)

print("[1/3] Lade Großdächer aus PostGIS ...")
q_all = """
SELECT
    geb_id,
    gemeinde,
    pv_status,
    ROUND(grundflaeche_m2::numeric, 0) AS flaeche_m2,
    ROUND(netto_kwp_potenzial::numeric, 1) AS netto_kwp,
    ROUND((netto_kwp_potenzial * 0.9)::numeric, 1) AS netto_mwh_jahr,
    ROUND(COALESCE(distanz_naechste_pv_m, -1)::numeric, 1) AS distanz_pv_m,
    ST_Transform(ST_SimplifyPreserveTopology(geom, 0.5), 4326) AS geom
FROM analysis.mv_gewerbedach_pv_netto;
"""
gdf = gpd.read_postgis(q_all, engine, geom_col="geom")

q_geoai = """
SELECT
    geb_id,
    pv_status_mastr,
    ROUND(grundflaeche_m2::numeric, 0) AS flaeche_m2,
    ROUND(max_patch_score::numeric, 2) AS max_patch_score,
    ROUND(top3_mean_score::numeric, 2) AS top3_mean_score,
    patch_klasse,
    ST_Transform(ST_SimplifyPreserveTopology(geom, 0.5), 4326) AS geom
FROM geoai.v_twistringen_pv_patch_check
WHERE pv_status_mastr = 'Freies Nettopotenzial' AND top3_mean_score >= 0.85;
"""
gdf_geoai = gpd.read_postgis(q_geoai, engine, geom_col="geom")


def round_coords(obj, prec=5):
    if isinstance(obj, float):
        return round(obj, prec)
    if isinstance(obj, list):
        return [round_coords(x, prec) for x in obj]
    if isinstance(obj, dict):
        return {k: round_coords(v, prec) for k, v in obj.items()}
    return obj


def to_compact_geojson(df):
    raw = json.loads(df.to_json())
    raw["features"] = [round_coords(f, 5) for f in raw["features"]]
    return raw


print("[2/3] Erzeuge interaktive Karte (docs/index.html) ...")
m = folium.Map(
    location=[52.73, 8.75],
    zoom_start=11,
    tiles=None,
    prefer_canvas=True,
)

folium.TileLayer("CartoDB positron", name="Karte (Hell)", control=True).add_to(m)
folium.TileLayer("OpenStreetMap", name="OpenStreetMap", control=True).add_to(m)
folium.WmsTileLayer(
    url="https://opendata.lgln.niedersachsen.de/doorman/noauth/dop_wms",
    layers="ni_dop20",
    fmt="image/jpeg",
    name="Amtliches Luftbild (LGLN DOP20)",
    overlay=False,
    control=True,
    attr="LGLN Niedersachsen (CC BY 4.0)",
).add_to(m)

layers_cfg = [
    ("Freies Nettopotenzial", "Freies Nettopotenzial (4.450 Dächer)", "#16a34a", True),
    ("Bestands-PV (Direkt <= 15m)", "Bestands-PV Direkt <= 15 m (770 Dächer)", "#2563eb", True),
    ("Bestands-PV (Flurstuecks-Match)", "Bestands-PV Flurstücks-Match (826 Dächer)", "#f59e0b", True),
]

for status_val, label, color, show_default in layers_cfg:
    sub = gdf[gdf["pv_status"] == status_val]
    fg = folium.FeatureGroup(name=label, show=show_default)
    folium.GeoJson(
        to_compact_geojson(sub),
        style_function=lambda _, c=color: {
            "fillColor": c,
            "color": c,
            "weight": 1,
            "fillOpacity": 0.65,
        },
        popup=folium.GeoJsonPopup(
            fields=["geb_id", "gemeinde", "pv_status", "flaeche_m2", "netto_kwp", "netto_mwh_jahr", "distanz_pv_m"],
            aliases=["Gebäude-ID:", "Gemeinde:", "Status:", "Grundfläche (m²):", "Netto-Potenzial (kWp):", "Ertrag (MWh/a):", "Distanz nächste PV (m):"],
            localize=True,
        ),
    ).add_to(fg)
    fg.add_to(m)

if len(gdf_geoai) > 0:
    fg_ai = folium.FeatureGroup(name=f"GeoAI-Verdacht Twistringen ({len(gdf_geoai)} Dächer)", show=True)
    folium.GeoJson(
        to_compact_geojson(gdf_geoai),
        style_function=lambda _: {
            "fillColor": "#dc2626",
            "color": "#991b1b",
            "weight": 2,
            "fillOpacity": 0.75,
        },
        popup=folium.GeoJsonPopup(
            fields=["geb_id", "flaeche_m2", "max_patch_score", "top3_mean_score", "patch_klasse"],
            aliases=["Gebäude-ID:", "Grundfläche (m²):", "Max-Patch-Score:", "Top3-Mean-Score:", "GeoAI-Klasse:"],
            localize=True,
        ),
    ).add_to(fg_ai)
    fg_ai.add_to(m)

folium.LayerControl(collapsed=False).add_to(m)

legend_html = """
<div style="position: fixed; bottom: 25px; left: 25px; z-index: 9999; background: white;
            padding: 12px 15px; border: 1px solid #ccc; border-radius: 6px; font-family: Arial, sans-serif;
            font-size: 13px; box-shadow: 0 2px 6px rgba(0,0,0,0.2);">
  <div style="font-weight: bold; margin-bottom: 6px;">PV-Potenzial Großdächer LK Diepholz</div>
  <div><span style="background:#16a34a;width:12px;height:12px;display:inline-block;margin-right:6px;"></span>Freies Nettopotenzial (4.450)</div>
  <div><span style="background:#2563eb;width:12px;height:12px;display:inline-block;margin-right:6px;"></span>Bestands-PV Direkt &le; 15 m (770)</div>
  <div><span style="background:#f59e0b;width:12px;height:12px;display:inline-block;margin-right:6px;"></span>Bestands-PV Flurstücks-Match (826)</div>
  <div><span style="background:#dc2626;width:12px;height:12px;display:inline-block;margin-right:6px;"></span>GeoAI-Verdacht Twistringen (Top-3 &ge; 0,85)</div>
  <div style="margin-top:6px;font-size:11px;color:#555;">Gebäude anklicken für Kennzahlen | Oben rechts auf DOP20-Luftbild umschalten</div>
</div>
"""
m.get_root().html.add_child(folium.Element(legend_html))
m.save("docs/index.html")
size_mb = os.path.getsize("docs/index.html") / (1024 * 1024)
print(f"[OK] Karte gespeichert: docs/index.html ({size_mb:.2f} MB)")

print("[3/3] Schreibe saubere README.md ...")
BT = chr(96) * 3
readme = f"""# Solarpotenzial auf Gewerbedächern im Landkreis Diepholz

**[Zur interaktiven Web-Karte (alle 6.046 Großdächer + Luftbild-Umschalter)](https://nareksar02.github.io/diepholz-gewerbedach-pv-postgis/)**

## Worum geht es in diesem Projekt?

Viele Klimaziele scheitern in der Praxis nicht an der Technik, sondern an einer einfachen Frage: **Auf welchen großen Hallen- und Gewerbedächern liegt noch keine Photovoltaik, und wie viel Strom ließe sich dort erzeugen?**

Dieses Projekt beantwortet diese Frage für den gesamten **Landkreis Diepholz** auf Basis offener Behördendaten. Statt nur eine statische Karte zu erzeugen, dokumentiert das Projekt den gesamten analytischen Weg: von der Datenbereinigung über Fehler in amtlichen Registern bis hin zu einem KI-Test auf Luftbildern.

---

## Zentrale Ergebnisse auf einen Blick

Aus über **430.000 amtlichen Gebäude- und Grundstücksdaten** wurden alle großen Gewerbe-, Industrie- und Wirtschaftsgebäude ab **500 m² Grundfläche** herausgefiltert und mit dem offiziellen Marktstammdatenregister (MaStR) abgeglichen.

| Kategorie | Anzahl Großdächer | Anteil | Dachfläche | Brutto-Potenzial | Verbleibendes Netto-Potenzial | Geschätzter Jahresertrag |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Freies Nettopotenzial** | 4.450 | 73,6 % | 521,51 ha | 677,96 MWp | 677,96 MWp | 610,16 GWh/a |
| **Bereits belegt (Direkt <= 15 m)** | 770 | 12,7 % | 151,48 ha | 196,93 MWp | 0,00 MWp | 0,00 GWh/a |
| **Bereits belegt (gleiches Flurstück)** | 826 | 13,7 % | 107,18 ha | 139,33 MWp | 0,00 MWp | 0,00 GWh/a |
| **Gesamt** | **6.046** | **100,0 %** | **780,17 ha** | **1.014,22 MWp** | **677,96 MWp** | **610,16 GWh/a** |

**Wichtigste Erkenntnis:** Rund ein Viertel der großen Hallen (26,4 %) trägt bereits PV-Anlagen. Diese bereits genutzten Dächer machen aber ein Drittel (33,2 %) des gesamten Potenzials aus. Sehr große Hallen sind also überdurchschnittlich oft schon erschlossen, während bei mittelgroßen Gewerbedächern noch viel Fläche frei ist.

### Top-10-Gemeinden mit dem größten freien Potenzial

| Gemeinde | Großdächer gesamt | Direkt erkannt | Über Flurstück erkannt | Frei | Brutto (MWp) | Netto (MWp) | Netto-Ertrag (GWh/a) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stuhr | 661 | 90 | 61 | 510 | 152,06 | 112,92 | 101,63 |
| Diepholz, Stadt | 466 | 53 | 66 | 347 | 79,41 | 55,36 | 49,82 |
| Syke, Stadt | 408 | 32 | 27 | 349 | 63,90 | 52,46 | 47,22 |
| Bassum, Stadt | 470 | 48 | 45 | 377 | 76,45 | 51,46 | 46,32 |
| Weyhe | 303 | 38 | 12 | 253 | 71,60 | 47,77 | 42,99 |
| Bruchhausen-Vilsen, Flecken | 318 | 33 | 27 | 258 | 56,06 | 45,40 | 40,86 |
| Sulingen, Stadt | 346 | 41 | 42 | 263 | 56,42 | 40,57 | 36,51 |
| Twistringen, Stadt | 443 | 72 | 93 | 278 | 71,41 | 38,31 | 34,48 |
| Wagenfeld | 306 | 51 | 46 | 209 | 50,47 | 27,11 | 24,40 |
| Asendorf | 164 | 16 | 28 | 120 | 24,27 | 15,98 | 14,38 |

---

## Mein Denkprozess: Schritt für Schritt

Ein häufiges Problem bei Datenprojekten ist blindes Vertrauen in automatische Auswertungen. Deshalb habe ich die Ergebnisse nach jedem Schritt kritisch auf der Karte und am Luftbild geprüft und die Methodik angepasst.

### Schritt 1: Die Grunddaten sauber aufsetzen
- **Frage:** Welche Gebäude sind relevant, und wie verarbeitet man hunderttausende Objekte schnell?
- **Vorgehen:** Alle Daten wurden automatisiert per Python in eine räumliche Datenbank (PostgreSQL/PostGIS) geladen. Durch räumliche Indizes (GIST) ließen sich Abfragen etwa **22-mal schneller** ausführen als ohne Index.
- **Berechnungsannahmen:** Pro Großdach (>= 500 m²) werden konservativ 65 % als nutzbare Fläche angesetzt (Abzug für Ränder, Lichtkuppeln und Wartungswege), 0,20 kWp Leistung pro Quadratmeter und 900 kWh Jahresertrag pro kWp.

### Schritt 2: Das erste Problem (unsichtbare Bestandsanlagen)
- **Beobachtung:** Im ersten Durchlauf habe ich geprüft, ob eine bekannte PV-Anlage aus dem Marktstammdatenregister (ab 30 kWp) innerhalb von 15 Metern um ein Gebäude liegt. Bei der Kontrolle auf dem Luftbild fiel sofort auf: Manche Hallen waren klar mit Solarmodulen belegt, wurden aber als frei angezeigt.
- **Ursachenforschung am konkreten Beispiel (`geb_id = 180523`, Twistringen):** Eine Distanzprüfung zeigte, dass die passende 99,63-kWp-Anlage (`SEE942597660208`) durchaus im Register steht. Ihre Koordinate lag jedoch **48,3 Meter entfernt** (oft wird im Register die Adresse des Hauptgebäudes oder der Hofzufahrt hinterlegt, nicht die einzelne Lagerhalle).
- **Lösung:** Statt den Suchradius blind auf 50 Meter zu vergrößern (was fremde Nachbarhallen falsch markieren würde), habe ich einen **2-stufigen Abgleich** gebaut:
  1. **Direkt-Treffer (<= 15 m):** Anlage liegt direkt auf oder an der Halle.
  2. **Flurstücks-Treffer:** Anlage liegt auf demselben Grundstück (Flurstück) wie die Halle.
- **Ergebnis & bewusste Abwägung:** Die Zahl der erkannten Bestandsdächer hat sich dadurch mehr als verdoppelt (von 770 auf 1.596). Da auf sehr großen Grundstücken mehrere Hallen stehen können, markiert der Flurstücks-Abgleich im Zweifel eher konservativ. Beide Stufen werden deshalb getrennt ausgewiesen.

### Schritt 3: Grenzen der 2D-Daten und Prüfung des Solarkatasters
- **Frage:** Kann ich Dachneigung und Himmelsrichtung (Süd vs. Nord) automatisch aus dem offiziellen Solarkataster des Landkreises ergänzen?
- **Prüfung:** Ich habe die offene Schnittstelle (ArcGIS REST API) des Landkreises direkt abgefragt. Ergebnis: Die Schnittstelle liefert zwar die Dachneigung (`Slope`), aber **keine Himmelsrichtung (Azimut)** und keine Einstrahlungswerte. Eine Neigung von 25 Grad ohne Himmelsrichtung sagt nichts darüber aus, ob es ein sehr gutes Süddach oder ein ungeeignetes Norddach ist.
- **Entscheidung:** Statt hunderttausende unvollständige Datensätze herunterzuladen, wird das offizielle Solarkataster als Hintergrundkarte (WMS) in QGIS zur Sichtprüfung eingebunden. Das Projekt bleibt ehrlich ein 2D-Flächen-Screening und täuscht keine 3D-Genauigkeit vor.

### Schritt 4: KI-Test auf Luftbildern (Pilotgemeinde Twistringen)
- **Frage:** Wenn selbst der Flurstücks-Abgleich noch einzelne Anlagen übersieht (wie Testfall `180523`, bei dem die Register-Koordinate auf einem Nachbarflurstück lag), kann eine Bilderkennungs-KI direkt auf 20-cm-Luftbildern (DOP20) helfen?
- **Vorgehen:** Statt blind über den gesamten Landkreis zu rechnen, habe ich erst eine Pilotgemeinde (**Twistringen**: 278 als frei eingestufte Dächer + 72 bekannte PV-Dächer als Kontrollgruppe) getestet.
- **Versuch 1 (Ganzes Dach auf einmal):** Ein vortrainiertes Vision-Modell (CLIP) bewertete das gesamte freigestellte Dachbild. **Ergebnis: Gescheitert.** Selbst in der Kontrollgruppe mit sicherer PV wurden nur **13,89 %** erkannt (Median-Score 0,16; Testfall `180523` lag bei 0,19). Ursache: Wenn nur ein Teil einer großen Halle mit Modulen belegt ist, dominiert die leere graue Dachfläche das Gesamtbild.
- **Versuch 2 (Zerlegung in Bildkacheln / Patches):** Jedes Dach wurde in kleinere überlappende Ausschnitte (128x128 Pixel) zerlegt und einzeln bewertet. **Ergebnis: Deutlicher Sprung.**

| KI-Ansatz (Twistringen) | Kontrollgruppe (72 bekannte PV-Dächer) | Freie Dächer laut Register (278) | Testfall `180523` |
| :--- | :--- | :--- | :--- |
| **Versuch 1: Gesamtdach** | Median 0,16 (13,89 % >= 0,75) | Median 0,07 (1,44 % >= 0,75) | 0,19 |
| **Versuch 2: Kacheln (bester Ausschnitt)** | Median **0,93** (**73,61 %** >= 0,85) | Median 0,65 (23,02 % >= 0,85) | **0,76** |
| **Versuch 2: Kacheln (Schnitt Top-3)** | Median **0,90** (**68,06 %** >= 0,85) | Median 0,59 (16,19 % >= 0,85) | **0,69** |

- **Ehrliches Fazit zum KI-Test:** Der Kachel-Ansatz löst das Problem der Teilbelegung deutlich besser. Gleichzeitig steigt die Zahl der Fehlalarme (z. B. dunkle Trapezblechdächer oder Oberlichtbänder). Die KI eignet sich daher gut als **Vorfilter** für eine schnelle menschliche Prüfung, ersetzt aber kein speziell auf Luftbilder trainiertes Modell.

---

## Projektstruktur & verwendete Werkzeuge

- **Datenbank & Analyse:** PostgreSQL + PostGIS (Spatial SQL), QGIS
- **Automatisierung, Web-Karte & KI:** Python (`geopandas`, `sqlalchemy`, `folium`, `requests`, `pillow`, `torch`, `transformers`)
- **Datenquellen (Open Data):** ALKIS Niedersachsen (LGLN), Marktstammdatenregister (Bundesnetzagentur), DOP20-Luftbilder (LGLN WMS), Solarkataster Landkreis Diepholz (WMS)

{BT}text
Projekt2/
├── docs/
│   └── index.html                    # Interaktive Web-Karte (GitHub Pages)
├── scripts/
│   ├── 01_etl_alkis.py               # Lädt ALKIS-Flurstücke und Gebäude in PostGIS
│   ├── 02_etl_mastr_pv.py            # Lädt aktive PV-Anlagen (>= 30 kWp) aus dem MaStR
│   ├── 03_geoai_dop20_pv_check.py    # KI-Versuch 1: Gesamtdach-Bewertung (Twistringen)
│   ├── 04_geoai_patch_check.py       # KI-Versuch 2: Kachel-Bewertung (Twistringen)
│   └── 05_build_webmap_and_readme.py # Erzeugt interaktive Web-Karte & README
├── sql/
│   ├── 01_init_schemas.sql           # Datenbank-Schemas (alkis, analysis, geoai)
│   ├── 03_spatial_analysis.sql       # Gebäudefilter, Brutto-Potenzial & Flurstücks-Überbauung
│   ├── 04_benchmark.sql              # Performance-Test mit und ohne GIST-Index
│   └── 05_mastr_nettopotenzial.sql   # 2-stufiger Bestandsabgleich & KPI-Views
├── requirements.txt
└── README.md
{BT}
"""

with open("README.md", "w", encoding="utf-8", newline="\n") as f:
    f.write(readme.strip() + "\n")

print("[OK] README.md sauber geschrieben.")