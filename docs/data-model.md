# Data model

```mermaid
erDiagram
    DIM_ACCOUNT ||--o{ FACT_TRANSACTION : holds
    LOAD_BATCH ||--o{ FACT_TRANSACTION : loads
    LOAD_BATCH ||--o{ LOAD_TOTAL : summarizes
    LOAD_BATCH ||--o{ REJECTED_TRANSACTION : records
    DIM_ACCOUNT {
        string account_id PK
        string customer_id
        string region_code
        string account_type
        string currency_code
    }
    FACT_TRANSACTION {
        string transaction_id PK
        string account_id
        date transaction_date
        string direction_code
        decimal amount_cents
        string currency_code
        string batch_id
    }
    LOAD_BATCH {
        string batch_id PK
        string file_sha256
        decimal source_count
        decimal accepted_count
        decimal rejected_count
    }
    LOAD_TOTAL {
        string batch_id PK
        string currency_code PK
        decimal valid_source_cents
        decimal accepted_cents
        decimal rejected_cents
    }
    REJECTED_TRANSACTION {
        string batch_id PK
        decimal record_no PK
        string transaction_id
        string reason
    }
```

One row in the fact table means one accepted source transaction. `DIM_ACCOUNT` holds the account and customer identifier, with region and account type flattened into the account dimension. This is a compact reporting model, not a complete customer master or a historical SCD model. Account metadata changes are refused rather than silently rewriting past reports.

Relationships in the diagram are logical. Primary keys are declared in SQL; the loader checks account references and batch relationships itself. Staging tables are temporary in purpose, but persisted as ordinary tables so migrations and loading use predictable names. They are cleared inside the load transaction. Never run multiple loaders against the same schema concurrently.

## Source-to-target mapping

| Source | Destination | Rule |
| --- | --- | --- |
| accounts.account_id | DIM_ACCOUNT.ACCOUNT_ID | Trim, validate ID, unique |
| accounts.customer_id | DIM_ACCOUNT.CUSTOMER_ID | Trim and validate ID |
| accounts.region | DIM_ACCOUNT.REGION_CODE | Uppercase, two letters |
| accounts.account_type | DIM_ACCOUNT.ACCOUNT_TYPE | CURRENT or SAVINGS |
| accounts.currency | DIM_ACCOUNT.CURRENCY_CODE | EUR or USD |
| transactions.transaction_id | FACT_TRANSACTION.TRANSACTION_ID | Valid ID, global deduplication |
| transactions.account_id | FACT_TRANSACTION.ACCOUNT_ID | Existing account |
| transactions.transaction_date | FACT_TRANSACTION.TRANSACTION_DATE | ISO date |
| transactions.direction | FACT_TRANSACTION.DIRECTION_CODE | CREDIT or DEBIT |
| transactions.amount | FACT_TRANSACTION.AMOUNT_CENTS | Positive, at most two decimal places, converted to integer cents |
| transactions.currency | FACT_TRANSACTION.CURRENCY_CODE | Must match account currency |
| CLI batch ID | FACT_TRANSACTION.BATCH_ID | Traceability to load audit |
| CSV SHA-256 | LOAD_BATCH.FILE_SHA256 | Detect changed content for a reused batch ID |
| CSV record number | REJECTED_TRANSACTION.RECORD_NO | Locate rejected source record |

The view `V_TRANSACTION` derives signed net movement and joins account attributes. Report sums and reconciliations always group by currency. Rows that fail Python validation are included in count reconciliation, but not monetary reconciliation because their amounts or currencies cannot be relied on. SQL-rejected rows with valid amounts remain included in the monetary reconciliation.
