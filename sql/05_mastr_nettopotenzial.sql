DROP MATERIALIZED VIEW IF EXISTS analysis.mv_gewerbedach_pv_netto CASCADE;

CREATE MATERIALIZED VIEW analysis.mv_gewerbedach_pv_netto AS
WITH mastr_mit_fsk AS (
    SELECT DISTINCT ON (m.id)
        m.id AS mastr_id,
        m.brutto_kwp,
        f.fsk AS mastr_fsk,
        m.geom
    FROM alkis.mastr_pv m
    LEFT JOIN alkis.flurstuecke f
      ON ST_Intersects(f.geom, m.geom)
    ORDER BY m.id, f.id
),
direkt_match AS (
    SELECT
        d.geb_id,
        COUNT(m.mastr_id) AS anz_direkt,
        ROUND(COALESCE(SUM(m.brutto_kwp), 0)::numeric, 1) AS direkt_kwp
    FROM analysis.mv_gewerbedach_pv d
    JOIN mastr_mit_fsk m
      ON ST_DWithin(d.geom, m.geom, 15)
    GROUP BY d.geb_id
),
fsk_match AS (
    SELECT
        d.geb_id,
        COUNT(m.mastr_id) AS anz_fsk,
        ROUND(COALESCE(SUM(m.brutto_kwp), 0)::numeric, 1) AS fsk_kwp
    FROM analysis.mv_gewerbedach_pv d
    JOIN mastr_mit_fsk m
      ON d.flurstueckskennzeichen IS NOT NULL
     AND d.flurstueckskennzeichen = m.mastr_fsk
    GROUP BY d.geb_id
),
naechste_pv AS (
    SELECT
        d.geb_id,
        ROUND(ST_Distance(d.geom, n.geom)::numeric, 1) AS distanz_naechste_pv_m
    FROM analysis.mv_gewerbedach_pv d
    CROSS JOIN LATERAL (
        SELECT geom
        FROM alkis.mastr_pv
        ORDER BY geom <-> d.geom
        LIMIT 1
    ) n
)
SELECT
    d.geb_id,
    d.objid,
    d.gemeinde,
    d.gemarkung,
    d.flurstueckskennzeichen,
    d.gfk,
    d.gfk__bez,
    d.grundflaeche_m2,
    d.nutzbare_dachflaeche_m2,
    d.kwp_potenzial AS brutto_kwp_potenzial,
    d.mwh_jahr_geschaetzt AS brutto_mwh_jahr,
    COALESCE(dm.anz_direkt, 0) AS anz_pv_direkt,
    COALESCE(dm.direkt_kwp, 0.0) AS bestand_kwp_direkt,
    COALESCE(fm.anz_fsk, 0) AS anz_pv_flurstueck,
    COALESCE(fm.fsk_kwp, 0.0) AS bestand_kwp_flurstueck,
    np.distanz_naechste_pv_m,
    CASE
        WHEN COALESCE(dm.anz_direkt, 0) > 0 THEN 'Bestands-PV (Direkt <= 15m)'
        WHEN COALESCE(fm.anz_fsk, 0) > 0 THEN 'Bestands-PV (Flurstuecks-Match)'
        ELSE 'Freies Nettopotenzial'
    END AS pv_status,
    CASE
        WHEN COALESCE(dm.anz_direkt, 0) > 0 OR COALESCE(fm.anz_fsk, 0) > 0 THEN 0.0
        ELSE d.kwp_potenzial
    END AS netto_kwp_potenzial,
    CASE
        WHEN COALESCE(dm.anz_direkt, 0) > 0 OR COALESCE(fm.anz_fsk, 0) > 0 THEN 0.0
        ELSE d.mwh_jahr_geschaetzt
    END AS netto_mwh_jahr,
    d.prioritaetsklasse,
    d.geom
FROM analysis.mv_gewerbedach_pv d
LEFT JOIN direkt_match dm ON dm.geb_id = d.geb_id
LEFT JOIN fsk_match fm    ON fm.geb_id = d.geb_id
LEFT JOIN naechste_pv np  ON np.geb_id = d.geb_id;

CREATE INDEX idx_mv_pv_netto_geom   ON analysis.mv_gewerbedach_pv_netto USING GIST (geom);
CREATE INDEX idx_mv_pv_netto_status ON analysis.mv_gewerbedach_pv_netto (pv_status);

-- Gesamt-KPIs nach PV-Status
CREATE OR REPLACE VIEW analysis.v_projekt_kennzahlen AS
SELECT
    pv_status,
    COUNT(*) AS anz_daecher,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1) AS anteil_pct,
    ROUND(SUM(grundflaeche_m2) / 10000.0, 2) AS dachflaeche_ha,
    ROUND(SUM(brutto_kwp_potenzial) / 1000.0, 2) AS brutto_mwp,
    ROUND(SUM(netto_kwp_potenzial) / 1000.0, 2) AS netto_mwp,
    ROUND(SUM(netto_mwh_jahr) / 1000.0, 2) AS netto_gwh_jahr
FROM analysis.mv_gewerbedach_pv_netto
GROUP BY pv_status
ORDER BY anz_daecher DESC;

-- Gemeinde-Ranking (Brutto vs. Netto)
CREATE OR REPLACE VIEW analysis.v_gemeinde_nettopotenzial AS
SELECT
    gemeinde,
    COUNT(*) AS daecher_gesamt,
    COUNT(*) FILTER (WHERE pv_status = 'Bestands-PV (Direkt <= 15m)') AS direkt_match,
    COUNT(*) FILTER (WHERE pv_status = 'Bestands-PV (Flurstuecks-Match)') AS fsk_match,
    COUNT(*) FILTER (WHERE pv_status = 'Freies Nettopotenzial') AS frei,
    ROUND(SUM(brutto_kwp_potenzial) / 1000.0, 2) AS brutto_mwp,
    ROUND(SUM(netto_kwp_potenzial) / 1000.0, 2) AS netto_mwp,
    ROUND(SUM(netto_mwh_jahr) / 1000.0, 2) AS netto_gwh_jahr
FROM analysis.mv_gewerbedach_pv_netto
WHERE gemeinde IS NOT NULL
GROUP BY gemeinde
ORDER BY netto_mwp DESC;