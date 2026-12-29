-- Deterministic, disposable fixture: 10,000 synthetic events, 100 customers.
-- Run only against a throwaway database; this script drops existing fixture tables.
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS seq_digits;

CREATE TABLE seq_digits (
  n TINYINT UNSIGNED NOT NULL PRIMARY KEY
) ENGINE=InnoDB;
INSERT INTO seq_digits (n) VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9);

CREATE TABLE events (
  event_id INT UNSIGNED NOT NULL PRIMARY KEY,
  customer_id INT UNSIGNED NOT NULL,
  event_kind VARCHAR(24) NOT NULL,
  created_at DATETIME NOT NULL,
  payload VARCHAR(120) NOT NULL
) ENGINE=InnoDB;

-- Cartesian product of four ten-digit sets gives exactly 10,000 rows.
INSERT INTO events (event_id, customer_id, event_kind, created_at, payload)
SELECT x.event_id,
       MOD(x.event_id - 1, 100) + 1,
       CASE WHEN MOD(x.event_id, 5) = 0 THEN 'purchase' ELSE 'view' END,
       TIMESTAMP('2026-01-01 00:00:00') + INTERVAL MOD(x.event_id, 1440) MINUTE,
       CONCAT('synthetic-', x.event_id)
FROM (
  SELECT a.n * 1000 + b.n * 100 + c.n * 10 + d.n + 1 AS event_id
  FROM seq_digits AS a
  CROSS JOIN seq_digits AS b
  CROSS JOIN seq_digits AS c
  CROSS JOIN seq_digits AS d
) AS x;

DROP TABLE seq_digits;
ANALYZE TABLE events;
