import pytest

from finance.db import schema_name
from finance.sample import generate, write_csv
from finance.source import ACCOUNT_FIELDS, amount_cents, read_accounts, read_transactions


@pytest.mark.parametrize('value,expected', [('0.01', 1), ('12.34', 1234), ('100', 10000)])
def test_amount(value, expected):
    assert amount_cents(value) == expected


@pytest.mark.parametrize('value', ['0', '-1', 'NaN', 'Infinity', '1.001', 'text', '10000001'])
def test_invalid_amount(value):
    with pytest.raises(ValueError):
        amount_cents(value)


def test_sample_is_reproducible(tmp_path):
    generate(tmp_path, 20)
    first = read_transactions(tmp_path / 'batch_large.csv')
    generate(tmp_path, 20)
    second = read_transactions(tmp_path / 'batch_large.csv')
    assert first.digest == second.digest
    assert first.count == 20
    assert first.rejects == []


def test_invalid_record(sample):
    batch = read_transactions(sample / 'batch_001.csv')
    assert batch.count == 7
    assert len(batch.rows) == 6
    assert batch.rejects[0][0:2] == (5, 'T005')


def test_wrong_header(tmp_path):
    path = tmp_path / 'wrong.csv'
    path.write_text('a,b\n1,2\n')
    with pytest.raises(ValueError, match='CSV header'):
        read_transactions(path)


def test_duplicate_account(tmp_path):
    path = tmp_path / 'account.csv'
    row = ('A1', 'C1', 'AT', 'CURRENT', 'EUR')
    write_csv(path, ACCOUNT_FIELDS, [row, row])
    with pytest.raises(ValueError, match='duplicate'):
        read_accounts(path)


def test_schema_name():
    assert schema_name('fin_demo') == 'FIN_DEMO'
    with pytest.raises(ValueError):
        schema_name('FIN_DEMO; DROP SCHEMA SYS')
