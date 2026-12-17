-- 1. Gewerbe- und Großdach-PV-Kataster (>= 500 m2 Grundrissfläche)
DROP MATERIALIZED VIEW IF EXISTS analysis.mv_gewerbedach_pv CASCADE;

CREATE MATERIALIZED VIEW analysis.mv_gewerbedach_pv AS
WITH grosse_daecher AS (
    SELECT
        g.id AS geb_id,
        g.objid,
        g.gfk::text AS gfk,
        g.gfk__bez,
        g.bez AS gebaeude_name,
        ROUND(ST_Area(g.geom)::numeric, 1) AS grundflaeche_m2,
        g.geom
    FROM alkis.gebaeude g
    WHERE g.gfk::text IN ('2000', '2010', '2100', '2500', '2720', '3000')
      AND ST_Area(g.geom) >= 500
)
SELECT DISTINCT ON (d.geb_id)
    d.geb_id,
    d.objid,
    f.gem__bez AS gemeinde,
    f.gmk__bez AS gemarkung,
    f.fsk AS flurstueckskennzeichen,
    d.gfk,
    d.gfk__bez,
    d.gebaeude_name,
    d.grundflaeche_m2,
    ROUND((d.grundflaeche_m2 * 0.65)::numeric, 1) AS nutzbare_dachflaeche_m2,
    ROUND((d.grundflaeche_m2 * 0.65 * 0.20)::numeric, 1) AS kwp_potenzial,
    ROUND((d.grundflaeche_m2 * 0.65 * 0.20 * 0.90)::numeric, 1) AS mwh_jahr_geschaetzt,
    CASE
        WHEN d.grundflaeche_m2 >= 2000 THEN 'A (>= 2.000 m2)'
        WHEN d.grundflaeche_m2 >= 1000 THEN 'B (1.000 - 1.999 m2)'
        ELSE 'C (500 - 999 m2)'
    END AS prioritaetsklasse,
    d.geom
FROM grosse_daecher d
LEFT JOIN alkis.flurstuecke f
  ON ST_Intersects(f.geom, ST_PointOnSurface(d.geom))
ORDER BY d.geb_id, f.id;

CREATE INDEX idx_mv_pv_geom ON analysis.mv_gewerbedach_pv USING GIST (geom);
CREATE INDEX idx_mv_pv_gem  ON analysis.mv_gewerbedach_pv (gemeinde);

-- 2. Flurstücksbezogener Überbauungsgrad (GRZ-Näherung)
DROP MATERIALIZED VIEW IF EXISTS analysis.mv_flurstueck_ueberbauung CASCADE;

CREATE MATERIALIZED VIEW analysis.mv_flurstueck_ueberbauung AS
WITH schnitt AS (
    SELECT
        f.id AS flurstueck_id,
        COUNT(g.id) AS anz_gebaeude,
        SUM(
            CASE
                WHEN ST_Within(g.geom, f.geom) THEN ST_Area(g.geom)
                ELSE ST_Area(ST_Intersection(f.geom, g.geom))
            END
        ) AS gebaeude_flaeche_m2
    FROM alkis.flurstuecke f
    JOIN alkis.gebaeude g
      ON ST_Intersects(f.geom, g.geom)
    GROUP BY f.id
)
SELECT
    f.id AS flurstueck_id,
    f.fsk,
    f.gem__bez AS gemeinde,
    f.gmk__bez AS gemarkung,
    ROUND(ST_Area(f.geom)::numeric, 1) AS flurstueck_flaeche_m2,
    s.anz_gebaeude,
    ROUND(s.gebaeude_flaeche_m2::numeric, 1) AS gebaeude_flaeche_m2,
    LEAST(
        100.0,
        ROUND((s.gebaeude_flaeche_m2 / NULLIF(ST_Area(f.geom), 0) * 100.0)::numeric, 1)
    ) AS ueberbauungsgrad_pct,
    f.geom
FROM alkis.flurstuecke f
JOIN schnitt s ON s.flurstueck_id = f.id
WHERE ST_Area(f.geom) >= 50;

CREATE INDEX idx_mv_ueb_geom ON analysis.mv_flurstueck_ueberbauung USING GIST (geom);
CREATE INDEX idx_mv_ueb_gem  ON analysis.mv_flurstueck_ueberbauung (gemeinde);

-- 3. Gemeinde-Zusammenfassung (Live-View)
CREATE OR REPLACE VIEW analysis.v_gemeinde_uebersicht AS
SELECT
    gemeinde,
    COUNT(*) AS anz_grossdaecher,
    ROUND(SUM(grundflaeche_m2) / 10000.0, 2) AS dachflaeche_ha,
    ROUND(SUM(kwp_potenzial) / 1000.0, 2) AS mwp_potenzial,
    ROUND(SUM(mwh_jahr_geschaetzt) / 1000.0, 2) AS gwh_jahr_geschaetzt
FROM analysis.mv_gewerbedach_pv
WHERE gemeinde IS NOT NULL
GROUP BY gemeinde
ORDER BY mwp_potenzial DESC;