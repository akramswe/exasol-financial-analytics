import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ACCOUNT_FIELDS = ('account_id', 'customer_id', 'region', 'account_type', 'currency')
TRANSACTION_FIELDS = ('transaction_id', 'account_id', 'transaction_date', 'direction', 'amount', 'currency')
CURRENCIES = {'EUR', 'USD'}
ID_PATTERN = re.compile(r'[A-Za-z0-9_-]{1,40}')


def identifier(value):
    value = value.strip()
    if not ID_PATTERN.fullmatch(value):
        raise ValueError('invalid identifier')
    return value


def currency(value):
    value = value.strip().upper()
    if value not in CURRENCIES:
        raise ValueError('unsupported currency')
    return value


def amount_cents(value):
    try:
        amount = Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError('invalid amount') from exc
    if not amount.is_finite() or not 0 < amount <= Decimal('10000000'):
        raise ValueError('amount must be positive and at most 10000000')
    if amount != amount.quantize(Decimal('0.01')):
        raise ValueError('amount has more than two decimal places')
    return int(amount * 100)


def csv_rows(content, fields):
    reader = csv.reader(io.StringIO(content.decode('utf-8-sig'), newline=''), strict=True)
    if tuple(next(reader, [])) != fields:
        raise ValueError(f'expected CSV header: {", ".join(fields)}')
    # Record number, not physical line number (quoted fields may span lines).
    yield from enumerate(reader, start=1)


def read_accounts(path):
    accounts = []
    seen = set()
    for number, row in csv_rows(Path(path).read_bytes(), ACCOUNT_FIELDS):
        try:
            if len(row) != len(ACCOUNT_FIELDS):
                raise ValueError('wrong number of columns')
            account, customer, region, account_type, code = row
            account, customer = identifier(account), identifier(customer)
            region = region.strip().upper()
            account_type = account_type.strip().upper()
            if not re.fullmatch(r'[A-Z]{2}', region):
                raise ValueError('region must be a two-letter code')
            if account_type not in {'CURRENT', 'SAVINGS'}:
                raise ValueError('invalid account type')
            if account in seen:
                raise ValueError('duplicate account ID')
            accounts.append((account, customer, region, account_type, currency(code)))
            seen.add(account)
        except ValueError as exc:
            raise ValueError(f'account record {number}: {exc}') from exc
    return accounts


@dataclass
class Batch:
    digest: str
    rows: list
    rejects: list

    @property
    def count(self):
        return len(self.rows) + len(self.rejects)


def read_transactions(path):
    content = Path(path).read_bytes()
    batch = Batch(hashlib.sha256(content).hexdigest(), [], [])
    for number, row in csv_rows(content, TRANSACTION_FIELDS):
        try:
            if len(row) != len(TRANSACTION_FIELDS):
                raise ValueError('wrong number of columns')
            txn, account, day, direction, amount, code = row
            day = date.fromisoformat(day.strip()).isoformat()
            direction = direction.strip().upper()
            if direction not in {'CREDIT', 'DEBIT'}:
                raise ValueError('direction must be CREDIT or DEBIT')
            batch.rows.append((number, identifier(txn), identifier(account), day,
                               direction, amount_cents(amount), currency(code)))
        except ValueError as exc:
            # Keep the record number so the original file can be checked later.
            batch.rejects.append((number, (row[0].strip()[:40] if row else '') or '-', str(exc)[:200]))
    return batch
