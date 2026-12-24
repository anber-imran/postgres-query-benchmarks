# PostgreSQL Query Benchmarks

[![Benchmark](https://github.com/anber-imran/postgres-query-benchmarks/actions/workflows/check.yml/badge.svg)](https://github.com/anber-imran/postgres-query-benchmarks/actions/workflows/check.yml)

**Which index is worth keeping?** Run three queries over a million synthetic quiz attempts. Compare execution plans, measured latency and storage costs. The Python runner checks every returned row before reporting a result.

## Measured results

[Reference run on GitHub Actions](https://github.com/anber-imran/postgres-query-benchmarks/actions/runs/51681013388) · PostgreSQL 16.16 · 1,000,000 rows · five timed executions per variant. Times are median server execution times in milliseconds.

| Workload | Before | After | Index size | Scan before → after |
|---|---:|---:|---:|---|
| Latest five attempts for learner 42 | 51.190 | 0.013 | 38.70 MiB | Sequential → Index only |
| Latest 25 failures in topic 7 | 61.757 | 0.017 | 15.34 MiB | Sequential → Index only |
| Totals for all 53 topics | 215.734 | 214.919 | 30.10 MiB | Sequential → Sequential |

The third index consumed 30.10 MiB and the planner ignored it. The aggregate needs every row. A difference under one millisecond in this short run gives little reason to keep that index for this query alone.

## Quick start

Install Docker and Compose v2. No local PostgreSQL installation is required.

~~~sh
git clone https://github.com/anber-imran/postgres-query-benchmarks.git
cd postgres-query-benchmarks
docker compose build
docker compose run --rm bench
~~~

Open **results/summary.md** for the comparison and **results/plans.json** for the SQL, index definitions, raw timings, representative plans, buffer counts and relation sizes. Each invocation replaces the previous local output. The [workflow](.github/workflows/check.yml) also saves both files as an execution-plans artifact.

For a smaller run and report validation with Python 3.11 or newer:

~~~sh
docker compose run --rm bench --rows 100000 --repeats 7
python -m unittest -v
docker compose down
~~~

Use 10,000 to 5,000,000 rows and 1 to 25 repetitions. The benchmark table exists only for the database session.

## Read the plans

[The runner](benchmark.py) generates deterministic rows for 10,000 learners, 53 topics and integer scores from 0 through 100. Larger IDs represent later attempts.

1. **Recent attempts.** A B-tree on learner and descending ID can stop after five matches. Including score puts the requested values in the index.
2. **Failed attempts.** A partial index covers only scores below 40. Its order matches the topic filter and descending ID. Change the threshold to 50 and inspect whether PostgreSQL can still use it.
3. **Topic summary.** A covering index is available, but a sequential scan plus aggregation may cost less when the query consumes the entire table.

## Measurement protocol

Each run creates a fresh temporary table and executes VACUUM ANALYZE. JIT and parallel workers are disabled. Each query runs once to warm up and capture its rows, followed by EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) samples. After creating one index, the runner repeats the process, checks exact result equality and drops that index before moving on.

The plan example is the middle sample sorted by execution time, using the upper middle for even counts. The median timing uses both middle values for even counts. PostgreSQL uses local buffers for temporary tables.

This is a warm, single-session comparison on synthetic data. Index builds, application latency, concurrent writes, cold starts and ongoing index maintenance are outside the measurement. Rerun on representative data before adopting an index.
