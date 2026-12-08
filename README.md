# Exasol financial analytics

A small financial reporting warehouse for studying Exasol SQL and bulk data loading. It imports synthetic account and transaction files, checks incoming records and produces monthly activity, running transaction totals and reconciliation reports.

This is a demo, not a banking system or regulatory reporting solution. The sample data contains no real customer information.

## Data flow

```mermaid
flowchart LR
    A[Accounts CSV] --> B[Python checks]
    T[Transactions CSV] --> B
    B --> C[PyExasol bulk import]
    C --> S[Staging tables]
    S --> D[SQL validation and deduplication]
    D --> F[Account and transaction tables]
    D --> R[Rejected records and load audit]
    F --> V[Reporting SQL]
    R --> V
    V --> E[CSV reports / Streamlit]
```

The account master is deliberately immutable. A transaction ID is unique across batches. When the same ID occurs several times in one file, the first row with a valid account and matching currency is accepted. Previously loaded IDs are rejected. A batch can be rerun safely with its original file; reusing the batch ID for changed content fails.

Amounts are stored as integer cents in exact decimal columns. Credits and debits are separate, and EUR and USD are never added together. The running total starts at zero because the sample has no opening balance. It represents net movement, not an actual bank balance.

## Requirements

- Python 3.11 or 3.12
- An Exasol database, such as [Exasol Personal](https://docs.exasol.com/db/latest/get_started/exasol_personal.htm)
- Network access between the database and the Python client for the bulk import connection
- A database user allowed to create schemas, tables and views, and read/write the demo schema

Install Exasol Personal using the [official launcher instructions](https://github.com/exasol/exasol-personal). The local deployment command is `exasol install local`; `exasol info` shows the connection details. Use the actual host, port, user and password of your installation. Exasol Personal manages the database container separately from this repository.

## Run locally

From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`, copy the sample settings with `Copy-Item .env.example .env` if useful, and set variables using `$env:EXASOL_DSN = 'host:port'`, `$env:EXASOL_USER = 'user'`, `$env:EXASOL_PASSWORD = 'password'` and `$env:EXASOL_SCHEMA = 'FIN_DEMO'`. The Python program reads environment variables, not the `.env` file directly.

For Bash, edit `.env` with your own connection details and run `source .env`. TLS is enabled and certificate checking is left enabled. If your local deployment uses a self-signed certificate, use the SHA-256 fingerprint from your trusted installation in the DSN: `host/fingerprint:port`. See the [PyExasol TLS guide](https://exasol.github.io/pyexasol/master/user_guide/configuration/security.html). Do not commit credentials.

```sh
python -m finance generate data
python -m finance init
python -m finance load-accounts data/accounts.csv
python -m finance load data/batch_001.csv --batch first
python -m finance load data/batch_002.csv --batch second
python -m finance report batches
python -m finance report reconciliation
python -m finance report monthly
```

The sample has 12 incoming transaction records. The expected output is seven accepted and five rejected. The checks include an invalid amount, unknown account, duplicate in the file, duplicate from a previous batch and currency mismatch. Both batch counts and the amounts of syntactically valid transactions should reconcile.

Reconciliation is performed inside the load transaction. If a check fails, the transaction is rolled back. Run the same command again after correcting the underlying issue. Files with a malformed CSV header or invalid CSV syntax abort before loading.

## Reports

| Report | Contents |
| --- | --- |
| `monthly` | Credit, debit and net movement by month and currency |
| `balances` | Running net movement for each account |
| `regions` | Transaction volume and rank by region and currency |
| `batches` | Source, accepted and rejected record counts |
| `reconciliation` | Amount checks by batch and currency |
| `rejects` | Rejected transaction IDs, source record numbers and reasons |

SQL files are in `sql/reports/`. For a CSV copy of all reports and the optional dashboard:

```sh
python -m finance export output
python -m pip install -r requirements-dashboard.txt
streamlit run dashboard.py
```

The dashboard reads exported files rather than connecting directly to the database. Export again after loading more data.

## Query profiling

To compare two equivalent queries using a larger dataset:

```sh
python -m finance generate data --extra 100000
python -m finance load data/batch_large.csv --batch large_100k
python -m finance profile --repeats 5 --output output/profile.json
```

The first query extracts the year from the transaction date; the second uses a date range. Both return the same grouped transaction volumes. The profiling command disables the query result cache, warms up the queries, alternates their execution order, checks result equality and saves client timings plus the native Exasol execution profile. It does not assume that one query is faster. Record the database version, hardware and dataset size when interpreting the results. A single-node demo does not establish distributed production performance.

## Tests

```sh
python -m pytest -q -m 'not exasol'
```

The local tests use a small SQLite adapter to check the portable SQL and Python logic without a database installation. They cover validation, duplicate handling, replay, reporting, reconciliation and rollback. They do not prove Exasol syntax, networking or bulk transport behavior.

To run the same pipeline tests against Exasol, configure the connection variables first:

```sh
RUN_EXASOL_TESTS=1 python -m pytest -q -m exasol
```

PowerShell: `$env:RUN_EXASOL_TESTS = '1'`, then `python -m pytest -q -m exasol`. Integration tests create and drop uniquely named `FIN_TEST_...` schemas. Use a disposable development database with permission to do this. The additional profiling test requires native Exasol profiling access.

**Verification status:** the local suite has been executed; live Exasol tests, native profiling, the Docker image, GitHub Actions and the Streamlit UI still need to be run in the target environment. No Exasol performance numbers are included.

## Docker and releases

The Dockerfile packages the CLI, not the Exasol database. Running the CLI on the host is easiest because bulk imports need database-to-client connectivity. To build the client image:

```sh
docker build -t exasol-financial-analytics .
docker run --rm exasol-financial-analytics --help
```

For a containerized load, provide credentials via environment variables, mount the CSV directory, and configure networking so Exasol can reach the client's bulk transport endpoint. See the [PyExasol import/export guide](https://exasol.github.io/pyexasol/master/user_guide/exploring_features/import_and_export/index.html). `localhost` inside a client container is not the host database.

GitHub Actions runs the offline tests on pushes and pull requests. A `v*` tag triggers a tested source ZIP release; this does not automatically deploy a live database. For database updates, `python -m finance init` applies numbered SQL migrations in order and records their names. Do not edit an applied migration; create a new numbered file instead. Review schema changes in a disposable environment before applying them to a persistent one.

## More details

- [Data model and lineage](docs/data-model.md)
- [Operating the loader](docs/operations.md)

The design targets a single writer and moderate file sizes. Incoming files are read into memory to validate and fingerprint one batch consistently. For a larger production workload, use isolated staging by batch, a streaming ingest process, a dedicated service identity, orchestration, backups and operational monitoring.
