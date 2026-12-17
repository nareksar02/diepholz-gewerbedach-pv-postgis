EXPLAIN ANALYZE
SELECT f.fsk, g.objid, ST_Area(g.geom) AS area_m2
FROM alkis.flurstuecke f
JOIN alkis.gebaeude g
  ON ST_Intersects(f.geom, g.geom)
WHERE f.gem__bez LIKE 'Twistringen%'
  AND ST_Area(g.geom) >= 500;