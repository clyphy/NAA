PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS affordance_field (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    instance_label  TEXT    NOT NULL,
    weaver_point    INTEGER NOT NULL,
    wayfinder_point INTEGER NOT NULL,
    resonance       REAL    NOT NULL DEFAULT 1.0,
    context         TEXT,
    CHECK (weaver_point    BETWEEN 0 AND 24),
    CHECK (wayfinder_point BETWEEN 25 AND 47),
    CHECK (resonance >= 0.0)
);

CREATE INDEX IF NOT EXISTS idx_af_weaver    ON affordance_field(weaver_point);
CREATE INDEX IF NOT EXISTS idx_af_wayfinder ON affordance_field(wayfinder_point);

CREATE VIEW IF NOT EXISTS v_affordance_matrix AS
SELECT
    weaver_point,
    wayfinder_point,
    COUNT(*)          AS observations,
    AVG(resonance)    AS avg_resonance,
    MAX(ts)           AS last_seen
FROM affordance_field
GROUP BY weaver_point, wayfinder_point
ORDER BY observations DESC, avg_resonance DESC;

CREATE VIEW IF NOT EXISTS v_point_activity AS
SELECT point_id, side, COUNT(*) AS appearances, MAX(ts) AS last_seen
FROM (
    SELECT weaver_point AS point_id, 'weaver' AS side, ts FROM affordance_field
    UNION ALL
    SELECT wayfinder_point, 'wayfinder', ts FROM affordance_field
)
GROUP BY point_id, side
ORDER BY appearances DESC;
