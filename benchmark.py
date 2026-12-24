"""Compare real PostgreSQL execution plans in disposable session-local tables."""
import argparse
import json
import os
import statistics
from pathlib import Path

CASES = {
    "recent": (
        "SELECT id, score FROM attempts WHERE learner = 42 ORDER BY id DESC LIMIT 5",
        "CREATE INDEX recent ON attempts(learner, id DESC) INCLUDE(score)"),
    "failed": (
        "SELECT id, score FROM attempts WHERE topic = 7 AND score < 40 ORDER BY id DESC LIMIT 25",
        "CREATE INDEX failed ON attempts(topic, id DESC) INCLUDE(score) WHERE score < 40"),
    "summary": (
        "SELECT topic, count(*), sum(score) FROM attempts GROUP BY topic ORDER BY topic",
        "CREATE INDEX summary ON attempts(topic) INCLUDE(score)")
}


def nodes(plan):
    yield plan["Node Type"]
    for child in plan.get("Plans", []):
        yield from nodes(child)


def measure(db, query, repeats):
    rows = db.execute(query).fetchall()
    plans = [db.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]
             for _ in range(repeats)]
    times = [p["Execution Time"] for p in plans]
    representative = sorted(plans, key=lambda p: p["Execution Time"])[len(plans)//2]
    root = representative["Plan"]
    return rows, dict(ms=times, median=statistics.median(times),
                      nodes=list(nodes(root)), local_hits=root["Local Hit Blocks"],
                      local_reads=root["Local Read Blocks"], plan=representative)


def run(db, size, repeats):
    db.execute("SET jit = off")
    db.execute("SET max_parallel_workers_per_gather = 0")
    db.execute("""CREATE TEMP TABLE attempts AS
        SELECT n AS id, (n * 37::bigint) %% 10000 AS learner,
               (n * 13::bigint) %% 53 AS topic, (n * 71::bigint) %% 101 AS score
        FROM generate_series(1,%s::int) n""", (size,))
    db.execute("VACUUM ANALYZE pg_temp.attempts")
    result = dict(rows=size, repeats=repeats, version=db.execute("SHOW server_version").fetchone()[0],
                  table_bytes=db.execute("SELECT pg_relation_size('pg_temp.attempts')").fetchone()[0],
                  cases={})
    for case, (query, ddl) in CASES.items():
        before, base = measure(db, query, repeats)
        db.execute(ddl)
        index_size = db.execute("SELECT pg_relation_size(%s::regclass)", ("pg_temp." + case,)).fetchone()[0]
        after, indexed = measure(db, query, repeats)
        if before != after or not before:
            raise RuntimeError(f"Result verification failed for {case}")
        result["cases"][case] = dict(query=query, ddl=ddl, before=base, after=indexed,
                                     result_rows=len(before), index_bytes=index_size)
        db.execute("DROP INDEX pg_temp." + case)
    return result


def markdown(result):
    lines = ["# PostgreSQL benchmark", "",
             f"PostgreSQL {result['version']} · {result['rows']:,} rows · {result['repeats']} timed runs per variant",
             "", "Median execution time in milliseconds. All result rows matched.", "",
             "| Workload | Before | After | Index MiB | Plan before → after |",
             "|---|---:|---:|---:|---|"]
    for case, item in result["cases"].items():
        a, b = item["before"], item["after"]
        lines.append(f"| {case} | {a['median']:.3f} | {b['median']:.3f} | "
                     f"{item['index_bytes']/1048576:.2f} | "
                     f"{' / '.join(a['nodes'])} → {' / '.join(b['nodes'])} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import psycopg
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=1000000)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 10000 <= args.rows <= 5000000 or not 1 <= args.repeats <= 25:
        parser.error("Use 10,000–5,000,000 rows and 1–25 repetitions")
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        report = run(conn, args.rows, args.repeats)
    output = Path("results")
    output.mkdir(exist_ok=True)
    (output / "plans.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    (output / "summary.md").write_text(markdown(report), encoding="utf8")
    print(markdown(report))
