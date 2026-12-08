import os
import re
from contextlib import contextmanager
from pathlib import Path

SQL_DIR = Path(__file__).resolve().parents[1] / 'sql'


def schema_name(value):
    name = value.upper()
    if not re.fullmatch(r'FIN_[A-Z0-9_]{1,40}', name):
        raise ValueError('use a dedicated schema named FIN_...')
    return name


def connect():
    import pyexasol

    dsn = os.environ.get('EXASOL_DSN')
    user = os.environ.get('EXASOL_USER')
    password = os.environ.get('EXASOL_PASSWORD')
    if not all((dsn, user, password)):
        raise ValueError('set EXASOL_DSN, EXASOL_USER and EXASOL_PASSWORD')
    db = pyexasol.connect(dsn=dsn, user=user, password=password,
                            autocommit=False, encryption=True,
                            compression=True, verbose_error=False,
                            query_timeout=300, socket_timeout=300)
    try:
        db.execute("ALTER SESSION SET NLS_DATE_FORMAT = 'YYYY-MM-DD'")
        db.commit()
    except BaseException:
        db.close()
        raise
    return db


@contextmanager
def transaction(db):
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def sql_file(path):
    return (SQL_DIR / path).read_text(encoding='utf-8').strip().rstrip(';')


def migrate(db, schema):
    schema = schema_name(schema)
    with transaction(db):
        db.execute(f'CREATE SCHEMA IF NOT EXISTS {schema}')
        db.open_schema(schema)
        db.execute('''CREATE TABLE IF NOT EXISTS SCHEMA_VERSION (
            VERSION_NAME VARCHAR(100) PRIMARY KEY,
            APPLIED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    applied = {row[0] for row in db.execute('SELECT VERSION_NAME FROM SCHEMA_VERSION').fetchall()}
    db.commit()
    for path in sorted((SQL_DIR / 'migrations').glob('*.sql')):
        if path.name in applied:
            continue
        # Each migration is one ordinary SQL statement, so no script parser is needed.
        with transaction(db):
            db.execute(path.read_text(encoding='utf-8').strip().rstrip(';'))
            db.execute('INSERT INTO SCHEMA_VERSION (VERSION_NAME) VALUES ({name})', {'name': path.name})


def bulk_insert(db, table, rows):
    if rows:
        db.import_from_iterable(rows, table)
