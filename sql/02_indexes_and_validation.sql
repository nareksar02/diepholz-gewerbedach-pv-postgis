-- 1. Ungültige Geometrien prüfen und reparieren
UPDATE alkis.flurstuecke
SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3))
WHERE NOT ST_IsValid(geom);

UPDATE alkis.gebaeude
SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3))
WHERE NOT ST_IsValid(geom);

-- 2. Räumliche GIST-Indizes
CREATE INDEX IF NOT EXISTS idx_flurstuecke_geom ON alkis.flurstuecke USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_gebaeude_geom    ON alkis.gebaeude    USING GIST (geom);

-- 3. Attribut-Indizes (B-Tree) für schnelle Filterung
CREATE INDEX IF NOT EXISTS idx_flurstuecke_gem  ON alkis.flurstuecke (gem__bez);
CREATE INDEX IF NOT EXISTS idx_gebaeude_gfk     ON alkis.gebaeude    (gfk);

-- 4. Tabellenstatistiken für den Query-Planner aktualisieren
VACUUM ANALYZE alkis.flurstuecke;
VACUUM ANALYZE alkis.gebaeude;