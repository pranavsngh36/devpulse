# MySQL index comparison lab

Reproducible demonstration of how an index changes the execution plan for a selective equality query. Implements [DevPulse issue #5](https://github.com/pranavsngh36/devpulse/issues/5).

## Requirements and safety

- MySQL 8.x server and the `mysql` command-line client.
- A **disposable, isolated database**: the fixture **drops** `events` and `seq_digits` tables, if present. Never use a database containing important data.
- No production or personal data. The fixture deterministically generates 10,000 synthetic rows, with 100 customers and exactly 100 events per customer.

## Run and observe real execution plans

Create an empty database named `devpulse_index_lab` on your local throwaway MySQL instance. Then, from the repository root:

```bash
export MYSQL_HOST=127.0.0.1
export MYSQL_USER=root
export MYSQL_DATABASE=devpulse_index_lab
export MYSQL_PWD='your-local-test-password'
bash labs/sql-index/compare.sh
```

The script reloads the synthetic fixture, runs **the exact same query** before and after creating the index, prints both `EXPLAIN` plans, and checks that the chosen access path changes without changing the result count:

```sql
EXPLAIN SELECT event_id, payload FROM events WHERE customer_id = 42;
CREATE INDEX idx_events_customer ON events (customer_id);
ANALYZE TABLE events;
EXPLAIN SELECT event_id, payload FROM events WHERE customer_id = 42;
```

The `CREATE INDEX` statement runs **between** the two `EXPLAIN` statements; the script checks the `key` column in each plan. The unindexed plan must have no chosen index; the indexed plan must use `idx_events_customer`. If MySQL's optimizer chooses another plan on a different MySQL version, the script fails visibly rather than claiming an improvement.

## Observed results

The first verified run on **2026-12-29** against the GitHub Actions MySQL 8.4 service produced the observed plans below ([workflow run](https://github.com/pranavsngh36/devpulse/actions/runs/52580111776)). These row counts are **optimizer estimates**, not measured rows read or execution time. Later runs print their own plans; different server versions and statistics may produce different estimates. No benchmark timing, latency improvement, or throughput claim is made. The fixture's **exact** expected counts (10,000 rows; 100 matches for customer 42) are verified in the script.

| Observation | Before adding index | After adding index |
| --- | --- | --- |
| Query | Identical `customer_id = 42` predicate | Identical `customer_id = 42` predicate |
| Candidate customer index | Not present | `idx_events_customer` |
| Observed access type | `ALL` (table scan) | `ref` (indexed lookup) |
| Observed selected `key` | `NULL` | `idx_events_customer` |
| Observed estimated rows | 9,803 | 100 |
| Number of matching rows | Verified as 100 | Verified as 100 |
| Measured execution time | Not measured | Not measured |

## Trade-offs: selectivity, reads and writes

- **Selectivity:** Each customer accounts for 100/10,000 rows (1%). A B-tree lookup for a specific customer can reduce rows considered versus a full scan. If most rows match a predicate, the optimizer may prefer a scan instead.
- **Read cost:** MySQL can traverse the secondary index to locate matching primary keys, then read rows for `payload`, since the query is intentionally **not covering**. This highlights that an index is not free and does not guarantee the same plan for other query shapes.
- **Write overhead:** `INSERT`, `UPDATE` (of the indexed column), and `DELETE` also maintain the secondary index. The additional structure consumes disk and buffer-pool memory, and index creation incurs an initial build cost.
- **Limits:** `EXPLAIN` shows optimizer estimates and selected access paths, not wall-clock performance. Comparisons using `EXPLAIN ANALYZE` or actual execution timings require controlled repeated measurement, warm-up, and representative datasets.

## CI

The GitHub Actions `mysql-index` job provisions a disposable MySQL 8.4 service, runs the fixture and comparison, and publishes the **actual server-generated plans** in its job log. No external paid service is required.
