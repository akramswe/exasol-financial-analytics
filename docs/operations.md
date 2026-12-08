# Operating the demo

Use a dedicated `FIN_...` schema and a disposable database for testing. The loader assumes one writer. Keep source files unchanged after assigning a batch ID.

## Before a load

1. Apply migrations with `python -m finance init`.
2. Load or verify the account master.
3. Choose a new batch ID for a new file, or reuse the original ID only for the exact same bytes.

## After a load

Run `report batches`, `report reconciliation` and `report rejects`. The status columns should be `OK`; a rejected row is not necessarily a batch failure. Compare the source record number to the original CSV if a rejection needs investigation.

If a load raises an exception, the program rolls back its data transaction. Check the connection, credentials, permissions or source file before retrying. If a successful batch needs correction, use a fresh batch for newly issued transaction IDs. The demo has no update or reversal workflow for existing transactions.

If bulk import fails while ordinary SQL works, check routing and firewall rules for the HTTP transport used by PyExasol. Do not disable TLS validation to work around certificate problems. Verify the trusted certificate fingerprint instead.

## Releases

Run the local tests and the Exasol integration tests before tagging a release. To check a schema upgrade, apply migrations to an isolated database, load the sample, inspect the reports and then apply the same migration files in the intended environment. The schema version table tracks applied filenames. It does not implement a downgrade mechanism; back up persistent data before applying an incompatible change.

GitHub Actions publishes a source archive for a version tag. A source release is not a production deployment. Record actual deployment and profiling results separately.
