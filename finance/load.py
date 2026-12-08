from collections import defaultdict

from .db import bulk_insert, sql_file, transaction
from .source import identifier, read_accounts, read_transactions


def scalar(db, sql, params=None):
    return db.execute(sql, params).fetchval()


def load_accounts(db, path):
    rows = read_accounts(path)
    with transaction(db):
        db.execute('DELETE FROM STG_ACCOUNT')
        bulk_insert(db, 'STG_ACCOUNT', rows)
        conflicts = scalar(db, '''SELECT COUNT(*) FROM STG_ACCOUNT s
            JOIN DIM_ACCOUNT a ON a.ACCOUNT_ID = s.ACCOUNT_ID
            WHERE a.CUSTOMER_ID <> s.CUSTOMER_ID OR a.REGION_CODE <> s.REGION_CODE
               OR a.ACCOUNT_TYPE <> s.ACCOUNT_TYPE OR a.CURRENCY_CODE <> s.CURRENCY_CODE''')
        if int(conflicts):
            raise ValueError('account master data changed; this demo treats accounts as immutable')
        db.execute('''INSERT INTO DIM_ACCOUNT SELECT s.* FROM STG_ACCOUNT s
            WHERE NOT EXISTS (SELECT 1 FROM DIM_ACCOUNT a WHERE a.ACCOUNT_ID = s.ACCOUNT_ID)''')
        db.execute('DELETE FROM STG_ACCOUNT')
    return len(rows)


def load_transactions(db, path, batch_id):
    batch_id = identifier(batch_id)
    batch = read_transactions(path)
    params = {'batch': batch_id}
    with transaction(db):
        previous = db.execute('''SELECT FILE_SHA256, SOURCE_COUNT, ACCEPTED_COUNT, REJECTED_COUNT
            FROM LOAD_BATCH WHERE BATCH_ID = {batch}''', params).fetchall()
        if previous:
            digest, source, accepted, rejected = previous[0]
            if digest != batch.digest:
                raise ValueError('batch ID already used for a different file')
            return {'source': int(source), 'accepted': int(accepted),
                    'rejected': int(rejected), 'replayed': True}

        db.execute('DELETE FROM STG_TRANSACTION')
        db.execute('DELETE FROM STG_DECISION')
        bulk_insert(db, 'STG_TRANSACTION', batch.rows)
        db.execute(sql_file('classify.sql'))
        bulk_insert(db, 'REJECTED_TRANSACTION', [(batch_id, *row) for row in batch.rejects])
        db.execute('''INSERT INTO REJECTED_TRANSACTION
            SELECT {batch}, RECORD_NO, TRANSACTION_ID, REASON FROM STG_DECISION
            WHERE REASON IS NOT NULL''', params)
        db.execute('''INSERT INTO FACT_TRANSACTION
            SELECT TRANSACTION_ID, ACCOUNT_ID, TRANSACTION_DATE, DIRECTION_CODE,
                   AMOUNT_CENTS, CURRENCY_CODE, {batch}
            FROM STG_DECISION WHERE REASON IS NULL''', params)

        accepted = int(scalar(db, 'SELECT COUNT(*) FROM FACT_TRANSACTION WHERE BATCH_ID = {batch}', params))
        rejected = int(scalar(db, 'SELECT COUNT(*) FROM REJECTED_TRANSACTION WHERE BATCH_ID = {batch}', params))
        if accepted + rejected != batch.count:
            raise RuntimeError('source and destination row counts do not reconcile')

        db.execute('''INSERT INTO LOAD_TOTAL
            SELECT {batch}, CURRENCY_CODE, SUM(AMOUNT_CENTS),
                   SUM(CASE WHEN REASON IS NULL THEN AMOUNT_CENTS ELSE 0 END),
                   SUM(CASE WHEN REASON IS NOT NULL THEN AMOUNT_CENTS ELSE 0 END)
            FROM STG_DECISION GROUP BY CURRENCY_CODE''', params)
        check_amounts(db, batch, params)
        db.execute('''INSERT INTO LOAD_BATCH
            (BATCH_ID, FILE_SHA256, SOURCE_COUNT, ACCEPTED_COUNT, REJECTED_COUNT)
            VALUES ({batch}, {digest}, {source!d}, {accepted!d}, {rejected!d})''',
            {**params, 'digest': batch.digest, 'source': batch.count,
             'accepted': accepted, 'rejected': rejected})
        db.execute('DELETE FROM STG_DECISION')
        db.execute('DELETE FROM STG_TRANSACTION')
    return {'source': batch.count, 'accepted': accepted, 'rejected': rejected, 'replayed': False}


def check_amounts(db, batch, params):
    source_totals = defaultdict(int)
    for row in batch.rows:
        source_totals[row[6]] += row[5]
    totals = db.execute('''SELECT CURRENCY_CODE, VALID_SOURCE_CENTS, ACCEPTED_CENTS, REJECTED_CENTS
        FROM LOAD_TOTAL WHERE BATCH_ID = {batch}''', params).fetchall()
    actual = {code: int(cents) for code, cents in db.execute('''SELECT CURRENCY_CODE, SUM(AMOUNT_CENTS)
        FROM FACT_TRANSACTION WHERE BATCH_ID = {batch} GROUP BY CURRENCY_CODE''', params).fetchall()}
    if set(source_totals) != {row[0] for row in totals} or set(actual) - set(source_totals):
        raise RuntimeError('currency totals do not reconcile')
    for code, source, accepted, rejected in totals:
        source, accepted, rejected = map(int, (source, accepted, rejected))
        if source != source_totals[code] or source != accepted + rejected or accepted != actual.get(code, 0):
            raise RuntimeError(f'amount reconciliation failed for {code}')
