import csv
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .db import sql_file

REPORTS = ('monthly', 'balances', 'regions', 'reconciliation', 'batches', 'rejects')


def report(db, name):
    if name not in REPORTS:
        raise ValueError('unknown report')
    stmt = db.execute(sql_file(f'reports/{name}.sql'))
    return list(stmt.columns()), stmt.fetchall()


def export_reports(db, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name in REPORTS:
        columns, rows = report(db, name)
        with (directory / f'{name}.csv').open('w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)


def profile(db, output, repeats=3):
    if not 1 <= repeats <= 20:
        raise ValueError('repeats must be between 1 and 20')
    queries = {name: sql_file(f'profile/{name}.sql') for name in ('year_function', 'date_range')}
    db.execute("ALTER SESSION SET QUERY_CACHE = 'OFF'")
    db.execute("ALTER SESSION SET PROFILE = 'ON'")
    timings = {name: [] for name in queries}
    profiles = {}
    expected = None
    # Warm both queries, then alternate their order to reduce cache-order bias.
    for query in queries.values():
        db.execute(query).fetchall()
    for i in range(repeats):
        names = list(queries) if i % 2 == 0 else list(reversed(queries))
        for name in names:
            start = perf_counter()
            rows = db.execute(queries[name]).fetchall()
            timings[name].append(round((perf_counter() - start) * 1000, 3))
            if expected is None:
                expected = rows
            elif rows != expected:
                raise RuntimeError('the two queries returned different results')
            profiles[name] = db.ext.explain_last()
            if not profiles[name]:
                raise RuntimeError('Exasol returned no profiling data; check profiling permissions')
    if not expected:
        raise ValueError('load 2025 transactions before profiling')
    result = {name: {'elapsed_ms': timings[name], 'median_ms': median(timings[name]),
                     'last_exasol_profile': profiles[name]} for name in queries}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, default=str) + '\n', encoding='utf-8')
    return {name: result[name]['median_ms'] for name in result}
