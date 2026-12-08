import pytest

from finance.load import load_accounts, load_transactions
from finance.reports import report, export_reports
from finance.sample import write_csv
from finance.source import ACCOUNT_FIELDS, TRANSACTION_FIELDS


def load_sample(db, sample):
    load_accounts(db, sample / 'accounts.csv')
    first = load_transactions(db, sample / 'batch_001.csv', 'first')
    second = load_transactions(db, sample / 'batch_002.csv', 'second')
    return first, second


def test_batches(database, sample):
    first, second = load_sample(database, sample)
    assert first == {'source': 7, 'accepted': 4, 'rejected': 3, 'replayed': False}
    assert second == {'source': 5, 'accepted': 3, 'rejected': 2, 'replayed': False}
    assert all(row[-1] == 'OK' for row in report(database, 'reconciliation')[1])
    assert all(row[-1] == 'OK' for row in report(database, 'batches')[1])
    assert {row[-1] for row in report(database, 'rejects')[1]} == {
        'unknown account', 'duplicate in file', 'already loaded transaction', 'currency mismatch',
        'amount must be positive and at most 10000000'}


def test_replay_and_conflicting_batch(database, sample):
    load_sample(database, sample)
    result = load_transactions(database, sample / 'batch_001.csv', 'first')
    assert result['replayed'] is True
    with pytest.raises(ValueError, match='different file'):
        load_transactions(database, sample / 'batch_002.csv', 'first')
    assert int(database.execute('SELECT COUNT(*) FROM FACT_TRANSACTION').fetchval()) == 7


def test_amounts_and_reports(database, sample):
    load_sample(database, sample)
    rows = report(database, 'monthly')[1]
    actual = {(str(row[0]), row[1]): tuple(map(int, row[2:])) for row in rows}
    assert actual == {('2025-01', 'EUR'): (3, 30000, 2550, 27450),
                      ('2025-01', 'USD'): (1, 8000, 0, 8000),
                      ('2025-02', 'EUR'): (2, 6001, 0, 6001),
                      ('2025-02', 'USD'): (1, 0, 2000, -2000)}
    balance = [int(row[-1]) for row in report(database, 'balances')[1] if row[0] == 'A001']
    assert balance == [10000, 7450, 12450]
    assert len(report(database, 'regions')[1]) == 3
    export_reports(database, sample / 'output')
    assert (sample / 'output' / 'monthly.csv').exists()


def test_immutable_account_master(database, sample):
    path = sample / 'accounts.csv'
    load_accounts(database, path)
    load_accounts(database, path)
    write_csv(path, ACCOUNT_FIELDS, [('A001', 'C001', 'DE', 'CURRENT', 'EUR')])
    with pytest.raises(ValueError, match='master data changed'):
        load_accounts(database, path)
    assert int(database.execute('SELECT COUNT(*) FROM DIM_ACCOUNT').fetchval()) == 3


def test_first_eligible_duplicate_wins(database, sample):
    load_accounts(database, sample / 'accounts.csv')
    path = sample / 'duplicates.csv'
    write_csv(path, TRANSACTION_FIELDS, [
        ('T1', 'missing', '2025-01-01', 'CREDIT', '20', 'EUR'),
        ('T1', 'A001', '2025-01-01', 'CREDIT', '21', 'EUR'),
        ('T1', 'A001', '2025-01-01', 'CREDIT', '22', 'EUR')])
    result = load_transactions(database, path, 'duplicates')
    assert result['accepted'] == 1
    assert int(database.execute('SELECT AMOUNT_CENTS FROM FACT_TRANSACTION').fetchval()) == 2100


def test_empty_file(database, sample):
    path = sample / 'empty.csv'
    write_csv(path, TRANSACTION_FIELDS, [])
    assert load_transactions(database, path, 'empty')['source'] == 0
    assert report(database, 'batches')[1][0][-1] == 'OK'


def test_failed_batch_rolls_back(database, sample, monkeypatch):
    import finance.load as loader

    load_accounts(database, sample / 'accounts.csv')
    original = loader.check_amounts

    def fail(*args):
        raise RuntimeError('simulated reconciliation failure')

    monkeypatch.setattr(loader, 'check_amounts', fail)
    with pytest.raises(RuntimeError, match='simulated'):
        load_transactions(database, sample / 'batch_001.csv', 'retry')
    for table in ('FACT_TRANSACTION', 'LOAD_BATCH', 'LOAD_TOTAL', 'REJECTED_TRANSACTION'):
        assert int(database.execute(f'SELECT COUNT(*) FROM {table}').fetchval()) == 0
    monkeypatch.setattr(loader, 'check_amounts', original)
    assert load_transactions(database, sample / 'batch_001.csv', 'retry')['accepted'] == 4


@pytest.mark.exasol
@pytest.mark.parametrize('database', ['exasol'], indirect=True)
def test_native_profile(database, sample):
    from finance.reports import profile

    load_sample(database, sample)
    results = profile(database, sample / 'profile.json', repeats=2)
    assert set(results) == {'year_function', 'date_range'}
    assert (sample / 'profile.json').exists()


def test_detect_changed_report_total(database, sample):
    load_sample(database, sample)
    database.execute("UPDATE FACT_TRANSACTION SET AMOUNT_CENTS = 1 WHERE TRANSACTION_ID = 'T001'")
    assert any(row[-1] == 'MISMATCH' for row in report(database, 'reconciliation')[1])
    database.rollback()
