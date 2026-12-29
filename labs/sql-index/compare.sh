#!/usr/bin/env bash
# Compare the exact same query before/after adding an index.
# WARNING: fixture.sql drops and rebuilds the events and seq_digits tables.
set -euo pipefail

: "${MYSQL_HOST:?Set MYSQL_HOST to a disposable MySQL instance}"
: "${MYSQL_USER:?Set MYSQL_USER}"
: "${MYSQL_DATABASE:?Set MYSQL_DATABASE to a disposable database}"
: "${MYSQL_PWD:?Set MYSQL_PWD (MySQL password)}"

mysql_cmd=(mysql --protocol=tcp --host="$MYSQL_HOST" --user="$MYSQL_USER" --database="$MYSQL_DATABASE" --batch --raw)
query="SELECT event_id, payload FROM events WHERE customer_id = 42"

echo "Loading deterministic 10,000-row fixture into disposable database: $MYSQL_DATABASE"
"${mysql_cmd[@]}" < "$(dirname "$0")/fixture.sql"

rows=$("${mysql_cmd[@]}" --skip-column-names --execute="SELECT COUNT(*) FROM events")
matches=$("${mysql_cmd[@]}" --skip-column-names --execute="SELECT COUNT(*) FROM events WHERE customer_id = 42")
[[ "$rows" == "10000" && "$matches" == "100" ]] || {
  echo "Unexpected fixture size or selectivity: rows=$rows matches=$matches" >&2
  exit 1
}

echo "=== BEFORE: EXPLAIN (no customer_id index) ==="
"${mysql_cmd[@]}" --execute="EXPLAIN $query"
before=$("${mysql_cmd[@]}" --skip-column-names --execute="EXPLAIN $query")
before_key=$(printf '%s\n' "$before" | awk -F '\t' 'NR==1 {print $7}')
[[ "$before_key" == "NULL" ]] || {
  echo "Expected no selected secondary index before CREATE INDEX; got $before_key" >&2
  exit 1
}

"${mysql_cmd[@]}" --execute="CREATE INDEX idx_events_customer ON events (customer_id)"
"${mysql_cmd[@]}" --execute="ANALYZE TABLE events" >/dev/null

echo "=== AFTER: EXPLAIN (customer_id indexed) ==="
"${mysql_cmd[@]}" --execute="EXPLAIN $query"
after=$("${mysql_cmd[@]}" --skip-column-names --execute="EXPLAIN $query")
after_key=$(printf '%s\n' "$after" | awk -F '\t' 'NR==1 {print $7}')
[[ "$after_key" == "idx_events_customer" ]] || {
  echo "Expected selected idx_events_customer; got $after_key" >&2
  exit 1
}
after_matches=$("${mysql_cmd[@]}" --skip-column-names --execute="SELECT COUNT(*) FROM events WHERE customer_id = 42")
[[ "$after_matches" == "$matches" ]] || {
  echo "Query results changed after indexing" >&2
  exit 1
}
echo "PASS: before key=$before_key; after key=$after_key; matching rows=$matches/$rows"
echo "Plans above are observed from this MySQL instance; no timing measurements are claimed."
