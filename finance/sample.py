import csv
import random
from datetime import date, timedelta
from pathlib import Path

from .source import ACCOUNT_FIELDS, TRANSACTION_FIELDS


def write_csv(path, header, rows):
    with Path(path).open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def generate(directory, extra=0):
    if not 0 <= extra <= 1000000:
        raise ValueError('extra must be between 0 and 1000000')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    accounts = [
        ('A001', 'C001', 'AT', 'CURRENT', 'EUR'),
        ('A002', 'C002', 'DE', 'SAVINGS', 'EUR'),
        ('A003', 'C003', 'US', 'CURRENT', 'USD'),
    ]
    first = [
        ('T001', 'A001', '2025-01-02', 'CREDIT', '100.00', 'EUR'),
        ('T002', 'A001', '2025-01-04', 'DEBIT', '25.50', 'EUR'),
        ('T003', 'A002', '2025-01-05', 'CREDIT', '200.00', 'EUR'),
        ('T004', 'A003', '2025-01-06', 'CREDIT', '80.00', 'USD'),
        ('T005', 'A001', '2025-01-07', 'DEBIT', '-3.00', 'EUR'),
        ('T006', 'A999', '2025-01-08', 'CREDIT', '10.00', 'EUR'),
        ('T002', 'A001', '2025-01-04', 'DEBIT', '25.50', 'EUR'),
    ]
    second = [
        ('T007', 'A001', '2025-02-01', 'CREDIT', '50.00', 'EUR'),
        ('T008', 'A003', '2025-02-02', 'DEBIT', '20.00', 'USD'),
        ('T009', 'A003', '2025-02-03', 'CREDIT', '30.00', 'EUR'),
        ('T001', 'A001', '2025-01-02', 'CREDIT', '100.00', 'EUR'),
        ('T010', 'A002', '2025-02-05', 'CREDIT', '10.01', 'EUR'),
    ]
    write_csv(directory / 'accounts.csv', ACCOUNT_FIELDS, accounts)
    write_csv(directory / 'batch_001.csv', TRANSACTION_FIELDS, first)
    write_csv(directory / 'batch_002.csv', TRANSACTION_FIELDS, second)
    if extra:
        rng = random.Random(42)

        def extra_rows():
            for i in range(extra):
                account, _, _, _, code = rng.choice(accounts)
                day = date(2024, 1, 1) + timedelta(days=rng.randrange(1096))
                cents = rng.randint(1, 500000)
                amount = f'{cents // 100}.{cents % 100:02d}'
                yield (f'X{i:08}', account, day.isoformat(), rng.choice(['CREDIT', 'DEBIT']), amount, code)

        write_csv(directory / 'batch_large.csv', TRANSACTION_FIELDS, extra_rows())
